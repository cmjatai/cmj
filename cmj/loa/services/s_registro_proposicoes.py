"""Registro em lote das proposições das emendas liberadas (LOA-LST-097 e 098).

O registro tem duas etapas. Primeiro, o documento de cada emenda é ajustado (o
espaçamento das linhas até caber), a parte cara, que roda em paralelo. Depois que
todas terminam, as proposições são criadas em sequência, na ordem das emendas,
com o número seguinte ao maior do autor no ano e o PDF renderizado uma vez no
espaçamento encontrado no ajuste.

Peças:
- ``SelecaoDoLote`` (Query Object): as emendas do lote, na ordem de numeração;
- ``TravaDaLoa`` (guarda de recurso): uma gravação de emenda do lote por vez na LOA;
- ``AjusteDoDocumento`` (Command): a primeira etapa, para uma emenda;
- ``RegistroEmOrdem`` (Command): a segunda etapa, para o lote;
- ``DespachoSincrono`` e ``DespachoPorChord`` (Strategy): como as etapas rodam,
  no processo ou no Celery;
- ``RegistroDoLote`` (Facade): marca as emendas e entrega as etapas ao despacho.
"""

import io

from celery.utils.log import get_task_logger
from django.conf import settings
from django.db import connection

from cmj.loa.models import EmendaLoa, Loa

# o mesmo destino das mensagens de antes: o log do nó do Celery que roda a task
logger = get_task_logger(__name__)

# Marca da emenda em registro (a listagem recusa outro registro enquanto ela existe,
# LOA-LST-017) e, dentro dela, o espaçamento do documento ajustado
MARCA = "register_emendaloa_proposicao_task"
ALTURA = "lineHeight_do_documento"


class SelecaoDoLote:
    """As emendas que o registro do usuário processa: as da LOA, na fase 17, de
    dono operador do mesmo autor que ele, na ordem tipo e id (LOA-FASE-041)."""

    def operadores_do_autor(self, user_id):
        from sapl.base.models import OperadorAutor

        operador = OperadorAutor.objects.filter(user_id=user_id).first()
        if not operador:
            return None
        return OperadorAutor.objects.filter(autor=operador.autor).values_list(
            "user_id", flat=True
        )

    def emendas(self, loa_id, operadores):
        loa = Loa.objects.get(id=loa_id)
        return list(
            loa.emendaloa_set.filter(
                fase=EmendaLoa.LIBERACAO_CONTABIL, owner_id__in=operadores
            )
            .order_by("tipo", "id")
            .distinct()
        )

    def ja_tem_proposicao_enviada(self, emenda):
        return bool(
            emenda.proposicao
            and (emenda.proposicao.data_envio or emenda.proposicao.data_recebimento)
        )

    def precisa_de_ajuste(self, emenda):
        # o registro pula a emenda já ligada a matéria ou a proposição enviada, e
        # recusa a de dono sem autor antes do PDF (LOA-FASE-070)
        return (
            not emenda.materia
            and not self.ja_tem_proposicao_enviada(emenda)
            and EmendaLoa.service.vira_proposicao(emenda)
        )


class TravaDaLoa:
    """Guarda de recurso sobre a trava consultiva do PostgreSQL, de sessão, por LOA.

    Com a LOA em tramitação, gravar uma emenda que está num agrupamento apaga e recria
    os registros contábeis de todas as emendas do agrupamento, sem transação
    (``Agrupamento.sync``). Duas gravações ao mesmo tempo duplicariam ou perderiam
    registros: as do lote passam por esta trava, uma por vez (LOA-LST-099). O banco
    solta a trava se o processo morrer. Só inteiros do sistema entram na consulta."""

    CLASSE = 7017

    def __init__(self, loa_id, conexao=None):
        self._loa_id = int(loa_id)
        self._conexao = conexao or connection

    def __enter__(self):
        with self._conexao.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_lock(%s, %s)", [self.CLASSE, self._loa_id]
            )
        return self

    def __exit__(self, *erro):
        with self._conexao.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_unlock(%s, %s)", [self.CLASSE, self._loa_id]
            )
        return False


class AjusteDoDocumento:
    """Primeira etapa: ajusta o documento de uma emenda e guarda, na marca do
    registro, o espaçamento do PDF encontrado. Grava só o ``metadata``, direto no
    banco: não passa pelo ``save()`` da emenda, que refaz registros contábeis, e por
    isso pode rodar em paralelo (LOA-LST-098 e 099). A gravação completa, com
    auditoria e sincronização, é a do registro, na segunda etapa. Não levanta
    exceção: a emenda que falha aqui é ajustada de novo na segunda etapa, como antes
    do registro em duas etapas."""

    def ajustar(self, emenda_id):
        emenda = EmendaLoa.objects.filter(pk=emenda_id).first()
        if emenda is None:
            return
        try:
            _, _, altura, _ = emenda.ajustar_documento()
            marca = (emenda.metadata or {}).get(MARCA)
            if altura is not None and isinstance(marca, dict):
                marca[ALTURA] = altura
            EmendaLoa.objects.filter(pk=emenda.pk).update(metadata=emenda.metadata)
        except Exception:
            logger.exception(
                f"Erro ao ajustar o documento da EmendaLoa ID: {emenda_id}"
            )


class RegistroEmOrdem:
    """Segunda etapa: cria as proposições do lote em sequência, na ordem recebida."""

    def __init__(self, selecao):
        self._selecao = selecao

    def registrar(self, loa_id, user_id, ids):
        for emenda_id in ids:
            emenda = EmendaLoa.objects.filter(pk=emenda_id).first()
            if emenda is None:
                continue
            # o PDF é renderizado fora da trava; as gravações, dentro dela
            arquivo = self.documento_ajustado(emenda)
            with TravaDaLoa(loa_id):
                self._registrar_uma(emenda, arquivo)
        logger.info(
            f"Registering emendaloa proposicao for LOA ID: {loa_id} by User ID: {user_id}"
        )

    def _registrar_uma(self, emenda, arquivo):
        try:
            if emenda.materia:
                logger.warning(
                    f"EmendaLoa ID: {emenda.id} já está vinculada à Matéria ID: "
                    f"{emenda.materia.id}, pulando registro."
                )
                self._tira_a_marca(emenda)
                return
            if self._selecao.ja_tem_proposicao_enviada(emenda):
                logger.warning(
                    f"EmendaLoa ID: {emenda.id} já está vinculada à Proposição ID: "
                    f"{emenda.proposicao.id} que já foi enviada ou aprovada, "
                    "pulando registro."
                )
                self._tira_a_marca(emenda)
                return
            emenda.registrar_proposicao(arquivo=arquivo)
        except Exception as e:
            self._tira_a_marca(emenda)
            logger.error(
                f"Erro ao registrar proposição para EmendaLoa ID: {emenda.id}: {e}"
            )

    def _tira_a_marca(self, emenda):
        """A emenda pulada ou com erro não fica em registro: a marca que sobrasse
        recusaria todo registro seguinte do autor (LOA-LST-017)."""
        metadata = emenda.metadata or {}
        if MARCA not in metadata:
            return
        metadata.pop(MARCA, None)
        emenda.metadata = metadata
        emenda.save(update_fields=["metadata"])

    def documento_ajustado(self, emenda):
        """O PDF no espaçamento guardado pela primeira etapa, ou ``None`` sem ele
        (o registro então ajusta o documento)."""
        metadata = emenda.metadata or {}
        marca = metadata.get(MARCA)
        altura = marca.get(ALTURA) if isinstance(marca, dict) else None
        if altura is None or not self._selecao.precisa_de_ajuste(emenda):
            return None

        estilo = metadata.setdefault("style", {})
        tinha_altura = "lineHeight" in estilo
        guardada = estilo.get("lineHeight")
        estilo["lineHeight"] = altura
        try:
            conteudo = EmendaLoa.service.documento_pdf(
                emenda, settings.BASE_URL.rstrip("/")
            )
        except Exception:
            # como antes: o erro do PDF é tratado dentro do ajuste que o registro faz
            logger.exception(f"Erro ao gerar o PDF da EmendaLoa ID: {emenda.id}")
            return None
        finally:
            if tinha_altura:
                estilo["lineHeight"] = guardada
            else:
                estilo.pop("lineHeight", None)
        return io.BytesIO(conteudo), EmendaLoa.service.nome_documento(emenda)


class DespachoSincrono:
    """As duas etapas no próprio processo, uma emenda por vez (fora do container)."""

    def __init__(self, ajuste, registro):
        self._ajuste = ajuste
        self._registro = registro

    def despachar(self, para_ajustar, loa_id, user_id, ids):
        for emenda_id in para_ajustar:
            self._ajuste.ajustar(emenda_id)
        self._registro.registrar(loa_id, user_id, ids)


class DespachoPorChord:
    """As duas etapas no Celery: um chord com uma task de ajuste por emenda, que
    rodam em paralelo, e a task do registro em ordem, que roda quando todas terminam.
    O backend ``django-db`` conta as partes do chord no banco, com trava."""

    def despachar(self, para_ajustar, loa_id, user_id, ids):
        from celery import chord

        from cmj.loa import tasks

        registro = tasks.task_registrar_proposicoes_emendaloa.si(loa_id, user_id, ids)
        if not para_ajustar:
            registro.apply_async()
            return
        chord(
            [
                tasks.task_ajustar_documento_emendaloa.si(emenda_id)
                for emenda_id in para_ajustar
            ]
        )(registro)


class RegistroDoLote:
    """Inicia o registro em lote das emendas liberadas de um usuário."""

    def __init__(self, selecao, despacho):
        self._selecao = selecao
        self._despacho = despacho

    @classmethod
    def from_settings(cls):
        return cls(SelecaoDoLote(), DespachoPorChord())

    @classmethod
    def no_processo(cls):
        selecao = SelecaoDoLote()
        return cls(
            selecao, DespachoSincrono(AjusteDoDocumento(), RegistroEmOrdem(selecao))
        )

    def iniciar(self, loa_id, user_id):
        operadores = self._selecao.operadores_do_autor(user_id)
        if operadores is None:
            logger.error(f"User ID: {user_id} não está associado a nenhum Autor.")
            return

        emendas = self._selecao.emendas(loa_id, operadores)
        with TravaDaLoa(loa_id):
            for emenda in emendas:
                md = emenda.metadata or {}
                md[MARCA] = {"user_id": user_id}
                emenda.metadata = md
                emenda.save(update_fields=["metadata"])

        para_ajustar = [e.id for e in emendas if self._selecao.precisa_de_ajuste(e)]
        self._despacho.despachar(para_ajustar, loa_id, user_id, [e.id for e in emendas])
