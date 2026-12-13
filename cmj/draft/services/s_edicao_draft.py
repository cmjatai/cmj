import os
import re
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from django.db import transaction
from django.utils import timezone

from cmj.draft.models import Draft, DraftMidia


class EdicaoRecusada(Exception):
    """A mensagem é para o usuário. Com ``confirmavel``, ele pode mandar prosseguir."""

    confirmavel = False
    codigo = 409


class DraftExcluido(EdicaoRecusada):
    pass


class MidiaEmConversao(EdicaoRecusada):
    pass


class AssinaturaSeraPerdida(EdicaoRecusada):
    confirmavel = True


class LimiteDoDraft(EdicaoRecusada):
    """Tetos bem acima do maior uso medido em 2026-12: arquivo de 212 MB, PDF de 1.275
    páginas e draft com 1.276 mídias."""

    codigo = 400
    ARQUIVO = 500 * 1024 * 1024
    PAGINAS = 3000
    MIDIAS = 2000

    @classmethod
    def conferir_arquivo(cls, tamanho):
        if tamanho > cls.ARQUIVO:
            raise cls(f"O arquivo passa de {cls.ARQUIVO // 1024**2} MB.")

    @classmethod
    def conferir_paginas(cls, paginas):
        if paginas > cls.PAGINAS:
            raise cls(f"O PDF teria {paginas} páginas, e o limite é de {cls.PAGINAS}.")

    @classmethod
    def conferir_midias(cls, draft, novas):
        if draft.draftmidia_set.count() + novas > cls.MIDIAS:
            raise cls(f"O draft passaria de {cls.MIDIAS} arquivos.")


class TrocaDeArquivo:
    """Context manager: um caminho ao lado do arquivo, para gravar o conteúdo novo.

    ``aplicar`` o põe no lugar do anterior, de uma vez. O nome é único, porque uma
    conversão cancelada e uma edição podem gravar ao mesmo tempo.
    """

    def __init__(self, midia):
        self.midia = midia
        self.destino = Path(midia.arquivo.path)
        self.novo = self.destino.with_name(f"{self.destino.name}.{uuid4().hex}.novo")

    def __enter__(self):
        return self

    def aplicar(self):
        os.replace(self.novo, self.destino)
        # a data do arquivo é a da troca: a imagem de página feita antes deixa de valer
        os.utime(self.destino)
        self.midia.clear_cache()

    def __exit__(self, *erro):
        self.novo.unlink(missing_ok=True)


class CamadaOculta(EdicaoRecusada):
    confirmavel = True


class AssinaturaDigital:
    """Se um PDF tem assinatura digital que ainda corresponde ao arquivo."""

    # o intervalo assinado deixa de fora só o valor da assinatura, entre < e >
    _INTERVALO = re.compile(rb"/ByteRange\s*\[\s*0\s+(\d+)\s+(\d+)\s+\d+\s*\]")

    @classmethod
    def existe(cls, caminho):
        try:
            conteudo = Path(caminho).read_bytes()
        except OSError:
            return False
        for intervalo in cls._INTERVALO.finditer(conteudo):
            fim, recomeco = map(int, intervalo.groups())
            if conteudo[fim : fim + 1] == b"<" and (
                conteudo[recomeco - 1 : recomeco] == b">"
            ):
                return True
        return False


class SituacaoDaConversao:
    """O que ``metadata.ocrmypdf`` guarda de uma mídia, e as passagens entre os estados.

    ``pedido`` identifica o agendamento: a tarefa só entrega o resultado se a mídia
    ainda estiver no mesmo pedido.
    """

    PRAZO_NA_FILA = timedelta(hours=24)
    # 99,9% das 11 mil conversões medidas em 2026-12 terminaram em até 205 s
    PRAZO_BASE = timedelta(minutes=10)
    PRAZO_POR_PAGINA = timedelta(seconds=10)
    MARGEM = timedelta(minutes=10)

    def __init__(self, midia, relogio=timezone.now):
        self.midia = midia
        self.relogio = relogio

    @property
    def dados(self):
        dados = (self.midia.metadata or {}).get("ocrmypdf")
        return dados if isinstance(dados, dict) else {}

    @property
    def estado(self):
        return self.dados.get("pdfa", DraftMidia.METADATA_PDFA_NONE)

    @property
    def em_andamento(self):
        return self.estado in (
            DraftMidia.METADATA_PDFA_AGND,
            DraftMidia.METADATA_PDFA_PROC,
        )

    @property
    def paginas(self):
        enviado = (self.midia.metadata or {}).get("uploadedfile")
        paginas = enviado.get("paginas") if isinstance(enviado, dict) else 0
        return paginas if isinstance(paginas, int) else 0

    @property
    def desde(self):
        """Quando entrou no estado atual, ou None se a hora não existe ou não se lê."""
        try:
            desde = datetime.fromisoformat(self.dados["desde"])
        except (KeyError, TypeError, ValueError):
            return None
        return desde if timezone.is_aware(desde) else None

    def tempo_limite(self):
        return self.PRAZO_BASE + self.PRAZO_POR_PAGINA * self.paginas

    def agendar(self, modo):
        self._gravar(
            DraftMidia.METADATA_PDFA_AGND,
            modo=modo,
            pedido=uuid4().hex,
            desde=self.relogio().isoformat(),
        )

    def iniciar(self, modo):
        """``modo`` só vale para o pedido feito antes de ele ser guardado na mídia."""
        self._gravar(
            DraftMidia.METADATA_PDFA_PROC,
            modo=self.dados.get("modo") or modo,
            pedido=self.dados.get("pedido") or uuid4().hex,
            desde=self.relogio().isoformat(),
        )

    def concluir(self):
        self._gravar(DraftMidia.METADATA_PDFA_PDFA, modo=self.dados.get("modo"))

    def falhar(self, motivo):
        self._gravar(DraftMidia.METADATA_PDFA_NONE, motivo=motivo)

    def zerar(self):
        self._gravar(DraftMidia.METADATA_PDFA_NONE)

    def liberar_se_parada(self):
        """Volta ao início a conversão que não vai mais terminar."""
        if not self.em_andamento:
            return False
        if self.desde is None:
            # pedido anterior ao registro da hora: o prazo começa a contar agora
            agora = self.relogio().isoformat()
            self._gravar(**{**self.dados, "estado": self.estado, "desde": agora})
            return False
        esperado = (
            self.PRAZO_NA_FILA
            if self.estado == DraftMidia.METADATA_PDFA_AGND
            else self.tempo_limite() + self.MARGEM
        )
        if self.relogio() - self.desde <= esperado:
            return False
        self.falhar("A conversão foi interrompida antes de terminar. Peça de novo.")
        return True

    def _gravar(self, estado, **dados):
        dados.pop("pdfa", None)
        if estado in (DraftMidia.METADATA_PDFA_AGND, DraftMidia.METADATA_PDFA_PROC):
            dados.setdefault("desde", self.relogio().isoformat())
        metadata = self.midia.metadata or {}
        metadata["ocrmypdf"] = {"pdfa": estado, **dados}
        self.midia.metadata = metadata
        self.midia.save(update_fields=["metadata"])


class EdicaoDoDraft:
    """Dá acesso exclusivo a um draft: as edições dele entram em fila.

    Recusa mexer em mídia que está em conversão e, sem confirmação, em PDF assinado.
    """

    def __init__(self, draft):
        self.draft_id = draft.pk

    @contextmanager
    def travar(self):
        with transaction.atomic():
            draft = Draft.objects.select_for_update().filter(pk=self.draft_id).first()
            if draft is None:
                raise DraftExcluido("O draft foi excluído.")
            yield draft

    @contextmanager
    def abrir(self, *ids, confirma=False):
        """As mídias pedidas, ou todas, relidas depois da trava."""
        with self.travar() as draft:
            midias = draft.draftmidia_set.all()
            if ids:
                midias = midias.filter(pk__in=ids)
            midias = list(midias)
            if len(midias) < len(ids):
                raise EdicaoRecusada("A mídia foi apagada ou substituída.")
            self.conferir(midias, confirma)
            yield midias

    def conferir(self, midias, confirma):
        ocupadas = [m for m in midias if SituacaoDaConversao(m).em_andamento]
        if ocupadas:
            raise MidiaEmConversao(
                f"Em conversão para PDF/A: {self._nomes(ocupadas)}. "
                "Aguarde o fim ou cancele a conversão."
            )
        if confirma:
            return
        assinadas = [
            m for m in midias if m.arquivo and AssinaturaDigital.existe(m.arquivo.path)
        ]
        if assinadas:
            raise AssinaturaSeraPerdida(
                f"Tem assinatura digital, que será perdida: {self._nomes(assinadas)}."
            )

    @staticmethod
    def _nomes(midias, mostrar=5):
        nomes = [
            ((m.metadata or {}).get("uploadedfile") or {}).get("name")
            or f"mídia {m.pk}"
            for m in midias
        ]
        resto = len(nomes) - mostrar
        return ", ".join(nomes[:mostrar]) + (f" e mais {resto}" if resto > 0 else "")
