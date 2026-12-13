from celery.utils.log import get_task_logger
from django.conf import settings
from django.db.models import F, Q
from django.utils import timezone

from cmj.celery import app as cmj_celery_app
from cmj.utils import start_task
from cmj.utils.genia.classificacao import IAClassificacaoMateriaService
from cmj.utils.genia.similaridade import IAAnaliseSimilaridadeService
from sapl.base.email_utils import do_envia_email_tramitacao
from sapl.base.models import Metadata
from sapl.materia.models import (
    AnaliseSimilaridade,
    AssuntoMateria,
    MateriaAssunto,
    MateriaLegislativa,
    StatusTramitacao,
    UnidadeTramitacao,
)
from sapl.parlamentares.models import Legislatura
from sapl.protocoloadm.models import (
    DocumentoAdministrativo,
    StatusTramitacaoAdministrativo,
)

logger = get_task_logger(__name__)


@cmj_celery_app.task(queue="cq_core")
def task_envia_email_tramitacao(kwargs):
    logger.info(f"task_envia_email_tramitacao: {kwargs}")

    tipo = kwargs.get("tipo")
    doc_mat_id = kwargs.get("doc_mat_id")
    tramitacao_status_id = kwargs.get("tramitacao_status_id")
    tramitacao_unidade_tramitacao_destino_id = kwargs.get(
        "tramitacao_unidade_tramitacao_destino_id"
    )
    base_url = kwargs.get("base_url")

    if tipo == "documento":
        doc_mat = DocumentoAdministrativo.objects.get(id=doc_mat_id)
        status = StatusTramitacaoAdministrativo.objects.get(id=tramitacao_status_id)

    elif tipo == "materia":
        doc_mat = MateriaLegislativa.objects.get(id=doc_mat_id)
        status = StatusTramitacao.objects.get(id=tramitacao_status_id)

    unidade_destino = UnidadeTramitacao.objects.get(
        id=tramitacao_unidade_tramitacao_destino_id
    )

    do_envia_email_tramitacao(base_url, tipo, doc_mat, status, unidade_destino)


def task_classifica_materialegislativa_function():
    """
    Função para classificar o materias legislativas que seus tipos possuem prompt definido.
    """
    gen = IAClassificacaoMateriaService()
    gen.model = MateriaLegislativa

    ultimo_metadata = (
        Metadata.objects.filter(content_type__model="materialegislativa")
        .order_by("-id")
        .first()
    )
    if ultimo_metadata:
        tempo = timezone.now() - ultimo_metadata.created
        if tempo.seconds < 60:
            return

    metadata_de_materias = Metadata.objects.filter(
        content_type__model="materialegislativa"
    ).values_list("object_id", flat=True)

    materias = (
        MateriaLegislativa.objects.exclude(
            Q(tipo__prompt="") | Q(tipo__prompt=None) | Q(id__in=metadata_de_materias),
        )
        .filter(ano__lte=2024)
        .values_list("id", flat=True)
        .order_by("-ano", "-numero")
    )

    md = None
    for mid in materias[:1]:
        gen.object = mid

        analise = gen.get_analise()

        if analise:
            continue

        md = gen.run(action="generate")

        if md and md.metadata:
            temas = md.metadata.get("genia", {}).get("temas", [])

            obj = md.content_object

            for tema in temas:
                assunto, created = AssuntoMateria.objects.get_or_create(assunto=tema)

                mass, created = MateriaAssunto.objects.get_or_create(
                    assunto=assunto, materia=obj
                )
            obj.save()

        task_analise_similaridade_entre_materias_function(only_materia_id=mid)


@cmj_celery_app.task(queue="cq_base", bind=True)
def task_classifica_materialegislativa(self, *args, **kwargs):
    # desativada, não sendo chamada - ja processou toda a base de antes de 2025.
    try:
        task_classifica_materialegislativa_function()
    except Exception as e:
        logger.error(f"Erro ao executar task_classifica_materialegislativa: {e}")

    start_task(
        "sapl.base.tasks.task_classifica_materialegislativa",
        task_classifica_materialegislativa,
        timezone.now() + timezone.timedelta(seconds=120),
    )


def task_analise_similaridade_entre_materias_function(only_materia_id=None):
    # Função para analisar a similaridade entre matérias

    legislatura_atual = Legislatura.cache_legislatura_atual()
    if not legislatura_atual:
        return

    hoje = timezone.now()

    def gera_registros_de_analise_vazios():
        # gera registros de analise com similaridade -1
        # para todas as materias que não possuem analise
        requerimentos = (
            MateriaLegislativa.objects.filter(
                tipo_id=3,
                ano__gte=legislatura_atual["data_inicio"].year,
                ano__lte=legislatura_atual["data_fim"].year,
            )
            .prefetch_related("autores", "assuntos")
            .order_by("-id")
            .distinct()
        )

        # cria uma lista de tuplas contendo o id do requerimento, uma tupla com os ids dos autores e uma tupla com os ids dos assuntos
        requerimentos_ids = []
        for requerimento in requerimentos:
            requerimentos_ids.append(
                (
                    requerimento.id,
                    tuple(requerimento.autores.values_list("id", flat=True)),
                    tuple(requerimento.assuntos.values_list("id", flat=True)),
                )
            )

        # ordena a lista pela quantidade de assuntos
        requerimentos_ids = sorted(
            requerimentos_ids, key=lambda x: (len(x[2]), len(x[1])), reverse=True
        )

        # ordena internamente cada tupla e assuntos
        for i, r in enumerate(requerimentos_ids):
            requerimentos_ids[i] = (r[0], tuple(sorted(r[1])), tuple(sorted(r[2])))

        # cria uma lista dois a dois de todos os requerimentos com todos menos com ele mesmo, e se o autor for o mesmo
        requerimentos_comparacao = {}
        for i, r1 in enumerate(requerimentos_ids):
            for j, r2 in enumerate(requerimentos_ids):
                if i == j:  # mesmo requerimento
                    continue

                if (
                    r1[0] < r2[0]
                ):  # para evitar duplicidade, descarta matéria com id menor
                    continue

                if (
                    len(r1[1]) >= 5 or len(r2[1]) >= 5
                ):  # de cinco autores para cima, não compara
                    continue

                # se existe interseção entre os autores, não compara
                set1 = set(r1[1])
                set2 = set(r2[1])
                if set1.intersection(set2):
                    continue

                # se um dos requerimentos não possui assuntos, inclui na comparação com interseção vazia
                if not r1[2] or not r2[2]:
                    requerimentos_comparacao[(r1[0], r2[0])] = tuple()
                    continue

                set1 = set(r1[2])
                set2 = set(r2[2])
                intersection = set1.intersection(set2)

                requerimentos_comparacao[(r1[0], r2[0])] = tuple(intersection)

        # remove os requerimentos que possuem chave invertida
        # ou seja, dado (a, b), remove (b, a)

        requerimentos_comparados = {}
        for k, v in requerimentos_comparacao.items():
            if (k[1], k[0]) in requerimentos_comparados:
                continue
            requerimentos_comparados[k] = v

        # ordena a comparação pela quantidade de elementos na interseção
        requerimentos_comparados = sorted(
            requerimentos_comparados.items(), key=lambda x: len(x[1]), reverse=True
        )

        for i, r in enumerate(requerimentos_comparados):
            if only_materia_id and r[0][0] != only_materia_id:
                continue
            analise, created = AnaliseSimilaridade.objects.get_or_create(
                materia_1_id=r[0][0],
                materia_2_id=r[0][1],
            )
            if created:
                analise.data_analise = hoje

            analise.qtd_assuntos_comuns = len(r[1])
            analise.save()
        return

    q = Q()
    if only_materia_id:
        gera_registros_de_analise_vazios()
        q = Q(Q(materia_1_id=only_materia_id) | Q(materia_2_id=only_materia_id))

    analises = AnaliseSimilaridade.objects.filter(
        q,
        similaridade=-1,
        qtd_assuntos_comuns__gt=0,
        materia_1_id__gt=F(
            "materia_2_id"
        ),  # Analises agendadas em que materia_1_id > materia_2_id, ou seja, não checa com materia geradas depois de materia_1_id
    ).order_by(
        "-materia_1__ano",
        "-data_analise__year",
        "-data_analise__month",
        "-qtd_assuntos_comuns",
        "-materia_1_id",
        "-materia_2_id",
        "-id",
    )

    gen = IAAnaliseSimilaridadeService()
    if only_materia_id:
        # a cota só limita o início: depois de obtida, não interrompe o laço
        quota = gen.retrieve_quota_if_available(ascending=False)
        for analise in analises[:100]:
            try:
                gen.run(analise, quota=quota)
            except Exception as e:
                logger.error(f"Erro ao analisar similaridade {analise.pk}: {e}")
    else:
        gen.batch_run(analises, logger=logger)


# GENIA-SIM-010: as tasks de similaridade têm fila e nó próprios
@cmj_celery_app.task(queue="cq_ia", bind=True)
def task_analise_similaridade_entre_materias(self, *args, **kwargs):
    if settings.DEBUG:
        return

    only_materia_id = args[0] if args else None
    logger.info(f"Executando... only_materia_id={only_materia_id}")

    try:
        task_analise_similaridade_entre_materias_function(
            only_materia_id=only_materia_id
        )
    except Exception as e:
        logger.error(f"Erro ao executar task_analise_similaridade_entre_materias: {e}")


@cmj_celery_app.task(queue="cq_ia", bind=True)
def task_analise_similaridade_entre_materia_via_classificacao(self, *args, **kwargs):
    if settings.DEBUG:
        return

    only_materia_id = args[0] if args else None
    logger.info(f"Executando... only_materia_id={only_materia_id}")

    try:
        task_analise_similaridade_entre_materias_function(
            only_materia_id=only_materia_id
        )
    except Exception as e:
        logger.error(
            f"Erro ao executar task_analise_similaridade_entre_materia_via_classificacao: {e}"
        )
