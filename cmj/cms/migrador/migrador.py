"""Migrador do sigad para o cms (docs/specs/cms/migrador.md e
docs/specs/cms/operacao-migrador.md).

``MigradorDoSigad`` (Facade) recebe o pedido e conduz uma execução: trava, versão do
transformador, cópia (seções, páginas, capas e exclusão por ausência) e diário. Nesta
versão ele copia as seções e as páginas institucionais
(docs/specs/cms/pagina-institucional.md).
"""

import logging
from dataclasses import dataclass, field

from django.db import connection, transaction
from django.utils import timezone

from cmj.cms.migrador.configuracao import LimiteDeExclusao, PedidoDeExecucao
from cmj.cms.migrador.diario import DiarioDeExecucao
from cmj.cms.migrador.gravacao import GravadorDoDestino
from cmj.cms.migrador.origem import LeitorDaOrigem
from cmj.cms.migrador.projecao import SeloDaVersao
from cmj.cms.migrador.selecao import SelecaoDeCandidatas
from cmj.cms.migrador.transformacao import Relator, Transformadores
from cmj.cms.migrador.trava import TravaDeExecucao
from cmj.cms.services.s_leitura import PUBLICA
from cmj.cms.services.s_virada import EstadoDaVirada

logger = logging.getLogger(__name__)


class MigracaoRecusada(Exception):
    """O migrador só roda com o cms em somente leitura (CMS-MIG-003)."""


@dataclass(frozen=True)
class Resultado:
    """O que uma execução fez. Leva só contagens, tipos e ids."""

    CONCLUIDA = "concluida"
    FALHOU = "falhou"
    VERSAO_ANTIGA = "versao_antiga"
    OCUPADA = "ocupada"

    simulado: bool
    contagens: dict = field(default_factory=dict)
    divergencias: tuple = ()
    situacao: str = CONCLUIDA
    erro: str = ""
    geracao: int = None

    CHAVES_DE_GRAVADOS = (
        "secoes_gravadas",
        "capas_gravadas",
        "caminhos_gravados",
        "paginas_gravadas",
        "paginas_tiradas_do_publico",
        "regras_gravadas",
        "navegacoes_gravadas",
        "atalhos_gravados",
        "itens_gravados",
        "redirecionamentos_gravados",
        "albuns_copiados",
        "destaques_gravados",
        "itens_de_destaque_gravados",
    )
    CHAVES_DE_EXCLUIDOS = (
        "secoes_excluidas",
        "paginas_excluidas",
        "regras_excluidas",
        "itens_excluidos",
        "atalhos_excluidos",
        "redirecionamentos_excluidos",
        "albuns_excluidos",
        "destaques_excluidos",
        "itens_de_destaque_excluidos",
    )
    CHAVES_DE_LIDOS = ("secoes_lidas", "paginas_lidas", "albuns_lidos")

    def _soma(self, chaves):
        return sum(self.contagens.get(chave, 0) for chave in chaves)

    @property
    def gravados(self):
        return self._soma(self.CHAVES_DE_GRAVADOS)

    @property
    def excluidos(self):
        return self._soma(self.CHAVES_DE_EXCLUIDOS)

    @property
    def gravacoes(self):
        """Tudo o que mudou no conteúdo: é o que avança a geração."""
        return self.gravados + self.excluidos

    @property
    def lidos(self):
        return self._soma(self.CHAVES_DE_LIDOS)

    @property
    def candidatos(self):
        return self.contagens.get("paginas_candidatas", 0)

    @property
    def falhas(self):
        return self.contagens.get("falhas", 0)

    @property
    def pendentes(self):
        return self.contagens.get("paginas_pendentes", 0) + self.contagens.get(
            "albuns_pendentes", 0
        )

    @property
    def exclusao_retida(self):
        return self.contagens.get("exclusoes_retidas", 0) > 0

    @property
    def executou(self):
        return self.situacao == self.CONCLUIDA


class Instantaneo:
    """Guarda de recurso: a execução inteira lê e grava numa transação, com a leitura
    num instantâneo só do banco quando é ela que abre a transação (CMS-MIG-022)."""

    def __enter__(self):
        externa = connection.in_atomic_block
        self.transacao = transaction.atomic()
        self.transacao.__enter__()
        if not externa:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        return self

    def __exit__(self, *erro):
        return self.transacao.__exit__(*erro)


class MigradorDoSigad:
    PAPEL_SECAO = GravadorDoDestino.PAPEL_SECAO
    PAPEL_PAGINA = GravadorDoDestino.PAPEL_PAGINA
    PAPEL_DE_PAGINA_NO_DESTINO = "cms.pagina"
    PAPEL_DE_SECAO_NO_DESTINO = "cms.secao"
    PAPEL_DE_ALBUM_NO_DESTINO = "cms.album"
    # um álbum pesa no teto como este número de páginas: tem dezenas de imagens
    PAGINAS_POR_ALBUM = 10
    LOTE_DE_ALBUNS = 20

    def __init__(
        self,
        leitor,
        transformadores,
        gravador,
        relator,
        estado,
        selo=None,
        pedido=None,
        trava=None,
        diario=None,
        limite=None,
        selecao=None,
        relogio=timezone.now,
    ):
        self.selo = selo or SeloDaVersao()
        self.leitor = leitor
        self.transformadores = transformadores
        self.gravador = gravador
        self.relator = relator
        self.estado = estado
        self.pedido = pedido or PedidoDeExecucao(simular=gravador.simular)
        self.trava = trava or TravaDeExecucao()
        self.diario = diario or DiarioDeExecucao.from_settings()
        self.limite = limite or LimiteDeExclusao.from_settings()
        self.selecao = selecao or SelecaoDeCandidatas()
        self.relogio = relogio
        self.paginas_presentes = set()

    @classmethod
    def from_settings(cls, simular=False, pedido=None):
        pedido = pedido or PedidoDeExecucao(simular=simular)
        relator = Relator()
        return cls(
            LeitorDaOrigem(),
            Transformadores(relator),
            GravadorDoDestino(relator, simular=pedido.simular),
            relator,
            EstadoDaVirada.from_settings(),
            pedido=pedido,
        )

    # --- condução ------------------------------------------------------------------

    def executar(self):
        if not self.estado.somente_leitura:
            raise MigracaoRecusada(
                "O cms não está em somente leitura: o migrador não roda."
            )
        if self.pedido.simular:
            with Instantaneo():
                self._copiar()
            return self._resultado()
        inicio = self.relogio()
        try:
            with Instantaneo():
                if not self.trava.pegar():
                    return Resultado(simulado=False, situacao=Resultado.OCUPADA)
                return self._executar_com_a_trava(inicio)
        except Exception as erro:
            # do erro sai só o nome da classe: a mensagem pode trazer conteúdo
            logger.error("cms_migrar: a execução falhou (%s)", type(erro).__name__)
            execucao = self.diario.registrar_falha(
                inicio, self.pedido, self.selo.versao, erro
            )
            return Resultado(
                simulado=False,
                situacao=Resultado.FALHOU,
                erro=execucao.erro,
                geracao=execucao.geracao,
            )

    def _executar_com_a_trava(self, inicio):
        if self.diario.versao_em_vigor() > self.selo.versao:
            execucao = self.diario.registrar(
                inicio,
                self.pedido,
                self.selo.versao,
                self.diario.Resultado.VERSAO_ANTIGA,
            )
            return Resultado(
                simulado=False,
                situacao=Resultado.VERSAO_ANTIGA,
                geracao=execucao.geracao,
            )
        self._copiar()
        resultado = self._resultado()
        execucao = self.diario.registrar(
            inicio,
            self.pedido,
            self.selo.versao,
            self.diario.Resultado.CONCLUIDA,
            resultado,
        )
        self.diario.conciliar(
            execucao, self.relator, self.pedido, self.paginas_presentes
        )
        self.diario.limpar()
        return self._resultado(geracao=execucao.geracao)

    def _resultado(self, geracao=None):
        return Resultado(
            simulado=self.pedido.simular,
            contagens=dict(self.relator.contagens),
            divergencias=tuple(self.relator.divergencias),
            geracao=geracao,
        )

    # --- cópia ---------------------------------------------------------------------

    def _copiar(self):
        classes = self.leitor.classes()
        projecoes, secao_de = self.transformadores.secoes.projetar(classes)
        classes_presentes = {projecao.origem_id for projecao in projecoes}
        self.relator.contar("secoes_lidas", len(projecoes))
        if self.pedido.copia_secoes:
            # o que tira conteúdo do público vem primeiro (CMS-MIG-122): a seção que
            # ficou restrita é gravada antes de qualquer página
            self.relator.examinar_papel(self.PAPEL_SECAO)
            secoes = self.gravador.secoes(projecoes)
        else:
            secoes = self.gravador.mapa_de_secoes(projecoes)
        if self.pedido.copia_paginas:
            das_paginas = self.transformadores.secoes.secoes_das_paginas(
                classes, secao_de
            )
            self._paginas(secoes, secao_de, das_paginas)
        if self.pedido.copia_secoes:
            self.gravador.capas(self.leitor.capas())
        if self.pedido.com_recorte:
            return
        self._albuns(secoes, secao_de)
        self._regras(secao_de)
        secoes_ausentes = self._secoes_a_excluir(classes_presentes)
        self._navegacoes(classes, secao_de)
        self._destaques()
        self.gravador.excluir_secoes(secoes_ausentes)
        for origem_id in self.gravador.publicas_sob_secao_restrita():
            self.relator.divergir_geral(
                "pagina_publica_sob_secao_restrita",
                self.PAPEL_PAGINA,
                origem_id,
                "A página é pública e a seção a esconde.",
            )

    def _navegacoes(self, classes, secao_de):
        """Segunda passada: as navegações, todas examinadas a cada execução. Com a
        exclusão retida pelo limite, nada delas é apagado (CMS-NAV-042)."""
        transformador = self.transformadores.navegacoes
        for papel in (
            transformador.PAPEL,
            transformador.PAPEL_DE_ATALHO,
            transformador.PAPEL_DE_ATALHO_DE_DOCUMENTO,
            self.gravador.PAPEL_ENDERECO_DE_SECAO,
        ):
            self.relator.examinar_papel(papel)
        plano = transformador.projetar(
            classes,
            self.leitor.relacoes(),
            secao_de,
            self.leitor.documentos_pntp(),
        )
        self.relator.contar("itens_lidos", len(plano.itens))
        self.gravador.navegacoes(
            plano, apagar=not self.relator.contagens.get("exclusoes_retidas")
        )

    def _destaques(self):
        """Segunda passada, depois das páginas: os destaques, todos examinados a cada
        execução sem recorte. Com a exclusão retida pelo limite, a passada não grava
        nada, e nada deles é apagado (docs/specs/cms/capa-destaques.md, CMS-CAP-013)."""
        transformador = self.transformadores.destaques
        for papel in transformador.PAPEIS:
            self.relator.examinar_papel(papel)
        if self.relator.contagens.get("exclusoes_retidas"):
            return
        caixas = self.leitor.caixas(transformador.chaves.chaves)
        plano = transformador.projetar(
            caixas, self.leitor.documentos_das_caixas([c["id"] for c in caixas])
        )
        self.relator.contar("itens_de_destaque_lidos", len(plano.itens))
        self.gravador.destaques(plano)

    def _regras(self, secao_de):
        """Segunda passada: as regras de acesso, todas examinadas a cada execução."""
        transformador = self.transformadores.regras
        for papel in transformador.PAPEIS:
            self.relator.examinar_papel(papel)
        projecoes = transformador.projetar(
            self.leitor.regras_de_classe(), self.leitor.regras_de_documento(), secao_de
        )
        self.relator.contar("regras_lidas", len(projecoes))
        self.gravador.regras(projecoes)

    def _paginas(self, secoes, secao_de, das_paginas):
        ids, adiadas = self.leitor.ids_de_pagina()
        self.paginas_presentes = ids
        self.relator.contar("paginas_lidas", len(ids))
        self.relator.contar("paginas_adiadas", len(adiadas))
        if not self.pedido.com_recorte:
            # o que tira conteúdo do público vem primeiro (CMS-MIG-122)
            self._excluir_paginas(ids)
        alvo = ids if self.pedido.pagina is None else ids & {self.pedido.pagina}
        digitais = {
            origem_id: self.selo.selar(digital)
            for origem_id, digital in self.leitor.digitais(alvo).items()
        }
        gravadas = self.gravador.paginas_gravadas()
        candidatos = (
            set(alvo)
            if self.pedido.completa
            else {i for i in alvo if gravadas.get(i) != digitais.get(i)}
        )
        self.relator.contar("paginas_candidatas", len(candidatos))
        visibilidades = self.leitor.visibilidades(candidatos)
        escolhidas, pendentes = self.selecao.escolher(
            candidatos,
            visibilidades,
            self.gravador.publicas_no_destino(candidatos),
            self.diario.falharam(),
            self.pedido.teto,
        )
        self.relator.contar("paginas_pendentes", pendentes)
        ordem = {origem_id: posicao for posicao, origem_id in enumerate(escolhidas)}
        agregados = sorted(
            self.leitor.agregados(escolhidas),
            key=lambda a: (a.raiz.visibilidade == PUBLICA, ordem[a.raiz.id]),
        )
        for agregado in agregados:
            with self.relator.examinando(self.PAPEL_PAGINA, agregado.raiz.id):
                self._pagina(agregado, secoes, secao_de, das_paginas, visibilidades)

    def _pagina(self, agregado, secoes, secao_de, das_paginas, visibilidades):
        origem_id = agregado.raiz.id
        try:
            with transaction.atomic():
                projecao = self.transformadores.pagina.projetar(
                    agregado, secao_de, das_paginas
                )
                self.gravador.pagina(
                    projecao, self.selo.selar(agregado.digital), secoes
                )
        except Exception as erro:
            self.relator.contar("falhas")
            self.relator.divergir(
                "falha", self.PAPEL_PAGINA, origem_id, type(erro).__name__
            )
            if visibilidades.get(origem_id) != PUBLICA:
                self.gravador.tirar_do_publico(
                    origem_id,
                    self.transformadores.pagina.VISIBILIDADES.get(
                        visibilidades.get(origem_id), 99
                    ),
                )

    # --- acervo --------------------------------------------------------------------

    def _albuns(self, secoes, secao_de):
        """Os álbuns do Banco de Imagens, cada um uma unidade de cópia, com digital
        própria; o privado não é copiado (docs/specs/cms/acervo.md, CMS-ACV-001 a 006).
        """
        transformador = self.transformadores.album
        ids, privados = self.leitor.ids_de_album()
        self.relator.contar("albuns_lidos", len(ids))
        for origem_id in sorted(privados):
            # só o tipo e o id: nada do título nem da descrição
            self.relator.divergir_geral(
                "album_privado",
                transformador.PAPEL,
                origem_id,
                "O álbum privado não é copiado.",
            )
        self._excluir_albuns(ids, transformador.PAPEL)
        digitais = {
            origem_id: self.selo.selar(digital)
            for origem_id, digital in self.leitor.digitais(ids).items()
        }
        gravados = self.gravador.albuns_gravados()
        candidatos = sorted(
            ids
            if self.pedido.completa
            else {i for i in ids if gravados.get(i) != digitais.get(i)}
        )
        self.relator.contar("albuns_candidatos", len(candidatos))
        teto = (
            None
            if self.pedido.teto is None
            else max(1, self.pedido.teto // self.PAGINAS_POR_ALBUM)
        )
        escolhidos = candidatos if teto is None else candidatos[:teto]
        self.relator.contar("albuns_pendentes", len(candidatos) - len(escolhidos))
        for inicio in range(0, len(escolhidos), self.LOTE_DE_ALBUNS):
            lote = escolhidos[inicio : inicio + self.LOTE_DE_ALBUNS]
            for agregado in self.leitor.agregados(lote):
                with self.relator.examinando(transformador.PAPEL, agregado.raiz.id):
                    self._album(agregado, secoes, secao_de)

    def _album(self, agregado, secoes, secao_de):
        try:
            with transaction.atomic():
                projecao = self.transformadores.album.projetar(agregado, secao_de)
                self.gravador.acervo(
                    projecao, self.selo.selar(agregado.digital), secoes
                )
        except Exception as erro:
            self.relator.contar("falhas")
            self.relator.divergir(
                "falha",
                self.transformadores.album.PAPEL,
                agregado.raiz.id,
                type(erro).__name__,
            )

    def _excluir_albuns(self, presentes, papel):
        ausentes = self.gravador.albuns_ausentes(presentes)
        if not ausentes:
            return
        if not self._cabe(len(ausentes), self.gravador.total_de_albuns()):
            self._reter(self.PAPEL_DE_ALBUM_NO_DESTINO, len(ausentes))
            return
        for _pk, origem_id in ausentes:
            # a divergência do álbum que saiu deixa de valer
            with self.relator.examinando(papel, origem_id):
                pass
        self.gravador.excluir_albuns([pk for pk, _origem in ausentes])

    # --- exclusão por ausência -----------------------------------------------------

    def _cabe(self, a_excluir, no_destino):
        return self.pedido.excluir_acima_do_limite or self.limite.cabe(
            a_excluir, no_destino
        )

    def _reter(self, papel, quantidade):
        """A exclusão que passou do limite não é feita (CMS-OPE-041)."""
        self.relator.contar("exclusoes_retidas", quantidade)
        self.relator.divergir_geral(
            "exclusao_retida",
            papel,
            0,
            "A exclusão por ausência passou do limite e não foi feita.",
        )

    def _excluir_paginas(self, presentes):
        ausentes = self.gravador.paginas_ausentes(presentes)
        if not ausentes:
            return
        if self._cabe(len(ausentes), self.gravador.total_de_paginas()):
            self.gravador.excluir_paginas(ausentes)
        else:
            self._reter(self.PAPEL_DE_PAGINA_NO_DESTINO, len(ausentes))

    def _secoes_a_excluir(self, presentes):
        """As seções que esta execução exclui: nenhuma, quando a exclusão é retida."""
        if self.relator.contagens.get("exclusoes_retidas"):
            # com a exclusão de páginas retida, nenhuma seção é excluída
            return []
        ausentes = self.gravador.secoes_ausentes(presentes)
        if not ausentes:
            return []
        if self._cabe(len(ausentes), self.gravador.total_de_secoes()):
            return ausentes
        self._reter(self.PAPEL_DE_SECAO_NO_DESTINO, len(ausentes))
        return []
