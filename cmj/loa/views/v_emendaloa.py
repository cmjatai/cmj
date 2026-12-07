import logging
import tempfile
import zipfile
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.http import Http404
from django.http.response import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect
from django.template import loader
from django.template.loader import render_to_string
from django.urls.base import reverse, reverse_lazy
from django.utils import formats
from django.utils.functional import cached_property
from django.utils.html import escape
from django.utils.text import slugify
from django_filters.views import FilterView

from cmj.core.models import AuditLog
from cmj.core.services.s_exportacao import GeradorXlsx
from cmj.loa import tasks
from cmj.loa.forms.f_emendaloa import EmendaLoaFilterSet, EmendaLoaForm
from cmj.loa.models import (
    EmendaLoa,
    EmendaLoaParlamentar,
    EmendaLoaRegistroContabil,
    Loa,
)
from cmj.loa.services.s_listagem_emendas import (
    AvisoDaEmenda,
    CalculoDaListagem,
    PlanilhasDaListagem,
    PoliticaDeExportacaoDaListagem,
)
from cmj.loa.views.v_mixins import LoaContextDataMixin
from cmj.mixins import MultiFormatOutputMixin
from cmj.utils import TimeExecution
from cmj.utils.utils_report import make_pdf, pdf_base_url
from sapl.crud.base import RP_DETAIL, RP_LIST, MasterDetailCrud
from sapl.parlamentares.models import Parlamentar

logger = logging.getLogger(__name__)


def alinhar_valor(texto, largura):
    """Alinha "R$ <valor>" à largura, com espaços depois do primeiro espaço
    (LOA-LST-060); sem espaço, alinha o texto inteiro à direita."""
    if " " not in texto:
        return texto.rjust(largura)
    cabeca, resto = texto.split(" ", 1)
    return f"{cabeca} {resto.rjust(largura - len(cabeca) - 1)}"


ARQUIVO_NAO_INCLUIDAS = "LEIA-ME_emendas_nao_incluidas.txt"


def texto_emendas_nao_incluidas(emendas):
    linhas = [
        "Não foi possível gerar o PDF das emendas abaixo, que ficaram fora deste "
        "arquivo. Tente baixar novamente; se o problema continuar, procure o "
        "suporte informando os números abaixo.",
        "",
    ]
    for emenda in emendas:
        materia = emenda.materia.epigrafe_short if emenda.materia else "sem matéria"
        linhas.append(f"- Emenda {emenda.id} ({materia})")
    return "\n".join(linhas) + "\n"


class EmendaLoaCrud(MasterDetailCrud):
    model = EmendaLoa
    parent_field = "loa"
    public = [RP_LIST, RP_DETAIL]
    frontend = EmendaLoa._meta.app_label

    class BaseMixin(LoaContextDataMixin, MasterDetailCrud.BaseMixin):
        list_field_names = [("id",)]

        @property
        def ordered_list(self):
            return False

        @property
        def create_url(self):
            url = super().create_url
            if (
                not url
                and not self.request.user.is_anonymous
                and (
                    self.request.user.operadorautor_set.exists()
                    or self.request.user.is_superuser
                )
            ):
                url = self.resolve_url("create", args=(self.kwargs["pk"],))
            return url

        @property
        def update_url(self):

            url = super().update_url
            if url or self.request.user.is_anonymous:
                return url

            if not url and self.object.fase >= EmendaLoa.EM_TRAMITACAO:
                return ""

            url_perm = self.resolve_url("update", args=(self.object.id,))

            if (
                self.request.user.has_perm("loa.emendaloa_full_editor")
                and EmendaLoa.PROPOSTA < self.object.fase < EmendaLoa.EM_TRAMITACAO
            ):
                return url_perm

            # LOA-EMD-076: só o autor do dono; coautores só consultam
            if EmendaLoa.service.e_autor_da_emenda(self.request.user, self.object):
                return url_perm
            return url_perm if self.request.user == self.object.owner else ""

        @property
        def detail_url(self):

            url = super().update_url
            if url or self.request.user.is_anonymous:
                return url

            if (
                self.request.user.has_perm("loa.emendaloa_full_editor")
                or self.request.user.operadorautor_set.exists()
            ):
                url = self.resolve_url("detail", args=(self.object.id,))

            return url

        @property
        def layout_display(self):
            l = super().layout_display

            if not self.object.materia:
                l.pop()

            return l

    class ListView(MultiFormatOutputMixin, FilterView, MasterDetailCrud.ListView):
        filterset_class = EmendaLoaFilterSet
        # LOA-LST-025: filtro inválido é ignorado e o campo mostra o erro
        strict = False

        # LOA-LST-092: "Exportar" abre a página de escolha entre XLSX e PDF;
        # o ?pdf dos endereços antigos continua pedindo o PDF (LOA-LST-043)
        formats_export = ("xlsx", "pdf")
        exportacao_com_escolha = True
        exportacao_apelidos = {"pdf": "pdf"}

        def get_exportacao_politica(self):
            # LOA-LST-085: só quem não está logado passa pelo reCAPTCHA
            return PoliticaDeExportacaoDaListagem.from_settings()

        def get_exportacao_nome(self):
            return f"emendaloa_{self.loa.ano}"

        @cached_property
        def tem_emendas_liberadas(self):
            """LOA-LST-015: operador com emenda liberada do seu autor na LOA."""
            if (
                self.request.user.is_anonymous
                or not self.request.user.operadorautor_set.exists()
            ):
                return False

            return (
                self.get_emendas_criadas_por_operador_mesmo_autor()
                .filter(fase__gte=EmendaLoa.LIBERACAO_CONTABIL)
                .exists()
            )

        def get_emendas_liberadas_para_zip(self):
            # LOA-LST-015 e LOA-LST-096: a regra fica no serviço
            return EmendaLoa.service.liberadas_para_zip(
                self.request.user, self.loa, self.get_queryset()
            )

        @cached_property
        def tem_emendas_para_zip(self):
            """LOA-LST-015 e LOA-LST-096: há emenda liberada para o ZIP do usuário."""
            return self.get_emendas_liberadas_para_zip().exists()

        @property
        def extras_url(self):
            # LOA-LST-015: o registro é um formulário POST no template
            # (LOA-LST-016), não um link
            if not self.tem_emendas_para_zip:
                return []

            return [
                (
                    reverse_lazy(
                        "cmj.loa:emendaloa_list", kwargs={"pk": self.kwargs["pk"]}
                    )
                    + "?zip",
                    "btn-success",
                    """<span title="Baixar Emendas Impositivas/Modificativas em arquivo ZIP">
                        <i class="far fa-file-archive"></i> Baixar Emendas Liberadas</span>
                    """,
                ),
            ]

        def get_emendas_criadas_por_operador_mesmo_autor(self):
            if self.request.user.is_anonymous:
                return self.get_queryset().none()
            # LOA-LST-015: o operador opera um único autor; botões, ZIP e
            # registro consideram as emendas dos operadores desse autor
            operador = self.request.user.operadorautor_set.first()
            if not operador:
                return self.get_queryset().none()
            OperadorAutor = type(operador)

            return self.get_queryset().filter(
                loa=self.loa,
                owner__id__in=OperadorAutor.objects.filter(
                    autor=operador.autor_id
                ).values_list("user", flat=True),
            )

        @property
        def title(self):
            return f"""Emendas Impositivas/Modificativas à LOA {self.loa.ano} <small>({self.loa.materia.epigrafe_short if self.loa.materia else ''})</small>
                """

        def dispatch(self, request, *args, **kwargs):
            # LOA-LST-003: LOA inexistente ou que o usuário não pode ver responde
            # 404, antes até da página de exportação e do reCAPTCHA
            self.loa = get_object_or_404(
                EmendaLoa.service.loas_visiveis(request.user), pk=kwargs["pk"]
            )
            # LOA-LST-087: sem matéria não há emenda a listar
            if not self.loa.materia_id:
                raise Http404("A LOA ainda não tem matéria legislativa vinculada.")
            return super().dispatch(request, *args, **kwargs)

        def get(self, request, *args, **kwargs):
            # LOA-LST-016: o registro altera dados e só é aceito por POST
            if "registrar" in self.request.GET:
                return HttpResponseNotAllowed(["POST"])
            return FilterView.get(self, request, *args, **kwargs)

        def post(self, request, *args, **kwargs):
            # LOA-LST-016: além da exportação (LOA-LST-092, verificada no
            # dispatch do mixin), o POST só registra; o CSRF é exigido pelo
            # middleware
            if "registrar" not in request.POST:
                if self.formato_da_exportacao():
                    return super().post(request, *args, **kwargs)
                return HttpResponseNotAllowed(["GET"])
            # LOA-LST-017: a recusa volta para a listagem com o aviso; o
            # registro iniciado vai para a lista de proposições
            recusa = self.registrar_emendas_liberadas(request)
            if recusa:
                return recusa
            return redirect(reverse_lazy("sapl.materia:proposicao_list"))

        def registrar_emendas_liberadas(self, request, *args, **kwargs):

            from sapl.base.models import OperadorAutor

            # verifica se existe emenda desse usuario que está com metadata setado para register

            if request.user.is_anonymous:
                messages.warning(
                    self.request, "Ação não permitida para usuários anônimos."
                )
                return redirect(
                    reverse_lazy("cmj.loa:emendaloa_list", kwargs={"pk": self.loa.id})
                )

            user_id = request.user.id

            autor_operado = OperadorAutor.objects.filter(user_id=user_id).first()
            if not autor_operado:
                messages.warning(
                    self.request,
                    "Ação não permitida. Usuário não é operador de nenhum autor parlamentar.",
                )

                return redirect(
                    reverse_lazy("cmj.loa:emendaloa_list", kwargs={"pk": self.loa.id})
                )

            autor_operado = autor_operado.autor
            operadores = OperadorAutor.objects.filter(autor=autor_operado).values_list(
                "user_id", flat=True
            )

            emendas_sendo_registradas = EmendaLoa.objects.filter(
                loa=self.loa,
                owner__id__in=operadores,
                fase__gte=EmendaLoa.LIBERACAO_CONTABIL,
                metadata__register_emendaloa_proposicao_task__isnull=False,
            )

            if emendas_sendo_registradas.exists():
                messages.warning(
                    self.request,
                    "Ação não permitida. Existem emendas liberadas que estão sendo registradas no módulo de proposições. Aguarde o término do processo antes de iniciar um novo.",
                )

                return redirect(reverse_lazy("sapl.materia:proposicao_list"))

            messages.info(
                self.request,
                "Iniciando o registro aqui no módulo de proposições das emendas liberadas... atualize esta página para acompanhar o progresso.",
            )
            params_task = (self.loa.id, self.request.user.id)
            if not settings.DEBUG or (
                settings.DEBUG
                and settings.FOLDER_DEBUG_CONTAINER == settings.PROJECT_DIR
            ):
                tasks.task_register_emendaloa_proposicao.apply_async(
                    params_task, countdown=0
                )
            else:
                tasks.task_register_emendaloa_proposicao_function(*params_task)

        def render_to_response(self, context, **response_kwargs):
            if self.formato_da_exportacao():
                # LOA-LST-025: com filtro inválido nenhum arquivo é gerado; a
                # tela mostra os filtros com o aviso no campo
                if self.filterset.is_bound and not self.filterset.is_valid():
                    messages.warning(
                        self.request,
                        "Há filtros inválidos, indicados no formulário. "
                        "Corrija-os para exportar.",
                    )
                    return self.render_da_tela(context, **response_kwargs)
                return super().render_to_response(context, **response_kwargs)
            elif "zip" in self.request.GET:
                return self.makezip(context, **response_kwargs)
            return super().render_to_response(context, **response_kwargs)

        def render_da_tela(self, context, **response_kwargs):
            """A tela da listagem, sem passar pela exportação do mixin, com a
            página do paginador: o contexto da exportação traz a lista inteira
            (CORE-MFO-006)."""
            if context.get("page_obj") is not None:
                context = {**context, "object_list": context["page_obj"].object_list}
            return super(MultiFormatOutputMixin, self).render_to_response(
                context, **response_kwargs
            )

        @cached_property
        def totalizacao(self):
            """LOA-LST-055 a 062: o cálculo do PDF e do XLSX."""
            cd = self.filterset.form.cleaned_data
            return CalculoDaListagem().calcular(
                self.loa,
                self.object_list,
                cd.get("agrupamento", []),
                cd.get("tipo_agrupamento", ""),
            )

        def render_to_pdf(self, context):
            return self.makepdf(context)

        def render_to_xlsx(self, context):
            # LOA-LST-046: erro na geração vai para o log com a causa, e o
            # usuário volta para a tela com os filtros e um aviso
            try:
                planilhas = PlanilhasDaListagem.from_settings().montar(self.totalizacao)
                return GeradorXlsx().gerar(planilhas, self.get_exportacao_nome())
            except Exception:
                logger.exception(
                    f"Erro ao gerar o XLSX da listagem de emendas da LOA {self.loa.id} "
                    f"com os parâmetros: {self.request.GET.urlencode()}"
                )
                messages.error(
                    self.request,
                    "Não foi possível gerar o XLSX com esses filtros e totalizações.",
                )
                return self.render_da_tela(context)

        def makezip(self, context, **response_kwargs):
            user = self.request.user
            # LOA-LST-018 e LOA-LST-096: quem pode pedir o ZIP
            if not EmendaLoa.service.baixa_zip(user, self.loa):
                raise PermissionDenied()

            # LOA-LST-019: o PDF é gerado no processo; a base dos endereços
            # relativos vem da configuração, não do Host da requisição
            base_url = settings.BASE_URL

            emendas = self.get_emendas_liberadas_para_zip()

            if not emendas.exists():
                messages.info(
                    self.request,
                    "Nenhuma Emenda Impositiva/Modificativa disponível para download.",
                )
                return super().render_to_response(context, **response_kwargs)

            with tempfile.SpooledTemporaryFile(max_size=512000000) as tmp:
                with zipfile.ZipFile(tmp, "w") as file:

                    nao_incluidas = []
                    for emenda in emendas:
                        try:
                            pdf = EmendaLoa.service.documento_pdf(emenda, base_url)
                        except Exception:
                            logger.exception(
                                f"Erro ao gerar o PDF da emenda {emenda.id} para o ZIP."
                            )
                            pdf = None
                            nao_incluidas.append(emenda)

                        prefixo = (
                            "coletiva"
                            if emenda.emendaloaparlamentar_set.count() > 1
                            else "individual"
                        )

                        if pdf:
                            nome_emenda = f"{prefixo}_{emenda.id}_sem_vinculo_com_proposicao_{emenda.loa.ano}"
                            if emenda.materia:
                                nome_emenda = f"{prefixo}_{emenda.id}_ja_procolocada_{emenda.materia.tipo.sigla}_{emenda.materia.numero}_{emenda.materia.ano}"
                            elif emenda.proposicao:
                                nome_emenda = f"{prefixo}_{emenda.id}_com_proposicao_gerada_{emenda.proposicao.tipo.descricao}_{emenda.proposicao.numero_proposicao}_{emenda.proposicao.ano}"
                            nome_emenda = slugify(nome_emenda)

                            file.writestr(f"{nome_emenda}.pdf", pdf)

                    # LOA-LST-019: a emenda omitida por falha no PDF é listada
                    # num arquivo do próprio ZIP
                    if nao_incluidas:
                        file.writestr(
                            ARQUIVO_NAO_INCLUIDAS,
                            texto_emendas_nao_incluidas(nao_incluidas),
                        )
                tmp.seek(0)
                response = HttpResponse(tmp.read(), content_type="application/zip")
                nome_do_zip = EmendaLoa.service.nome_do_zip(user, self.loa)
                response["Content-Disposition"] = (
                    f'attachment; filename="{nome_do_zip}"'
                )
                response["Cache-Control"] = "no-cache"
                response["Pragma"] = "no-cache"
                response["Expires"] = 0
                return response

        def makepdf(self, context, **response_kwargs):
            self.paginate_by = 0
            base_url = pdf_base_url(self.request)  # LOA-LST-086
            # LOA-LST-046: erro na geração vai para o log com a causa, e o
            # usuário volta para a tela com os filtros e um aviso
            try:
                with TimeExecution(
                    print_date=settings.DEBUG, label="Make Context PDF EmendaLoa List"
                ):
                    context_pdf = self.get_context_data_makepdf()

                with TimeExecution(
                    print_date=settings.DEBUG, label="Render Html EmendaLoa List"
                ):
                    template = render_to_string(
                        "loa/pdf/emendaloa_list.html", context_pdf
                    )

                with TimeExecution(
                    print_date=settings.DEBUG, label="Generate PDF EmendaLoa List"
                ):
                    pdf_file = make_pdf(base_url=base_url, main_template=template)
            except Exception:
                logger.exception(
                    f"Erro ao gerar o PDF da listagem de emendas da LOA {self.loa.id} "
                    f"com os parâmetros: {self.request.GET.urlencode()}"
                )
                messages.error(
                    self.request,
                    "Não foi possível gerar o PDF com esses filtros e totalizações.",
                )
                return self.render_da_tela(context, **response_kwargs)

            response = HttpResponse(pdf_file, content_type="application/pdf")
            response["Content-Disposition"] = (
                f'inline; filename="emendaloa_{self.loa.ano}.pdf"'
            )
            response["Cache-Control"] = "no-cache"
            response["Pragma"] = "no-cache"
            response["Expires"] = 0
            return response

        def get_context_data_makepdf(self):

            cd = self.filterset.form.cleaned_data

            title = "Listagem Geral das Emendas <small>{}</small>"

            filters = []
            if cd.get("parlamentares", ""):
                filtro = f'<strong>Parlamentares:</strong> {" / ".join(map(lambda x: escape(str(x)), cd["parlamentares"]))}'
                filters.append(filtro)

            if cd.get("finalidade", ""):
                filtro = f'<strong>Finalidade:</strong> {escape(cd["finalidade"])}'
                filters.append(filtro)

            if cd.get("tipo", ""):
                dt = dict(
                    map(lambda x: (str(x[0]), x[1]), EmendaLoa.TIPOEMENDALOA_CHOICE)
                )
                filtro = f'<strong>Tipos de Emenda:</strong> {" / ".join(map(lambda x: escape(str(dt[x])), cd["tipo"]))}'
                filters.append(filtro)

            if cd.get("fase", ""):
                dt = dict(map(lambda x: (str(x[0]), x[1]), EmendaLoa.FASE_CHOICE))
                filtro = f'<strong>Fases de Emenda:</strong> {" / ".join(map(lambda x: escape(str(dt[x])), cd["fase"]))}'
                filters.append(filtro)

            # LOA-LST-047: todo filtro que muda o conteúdo aparece no PDF
            if cd.get("entidade"):
                filtro = (
                    f"<strong>Entidade:</strong> {escape(cd['entidade'].nome_fantasia)}"
                )
                filters.append(filtro)

            if cd.get("unidade"):
                filtro = (
                    f"<strong>Unidade Orçamentária:</strong> {escape(cd['unidade'])}"
                )
                filters.append(filtro)

            if cd.get("autoria") in ("individual", "coletiva"):
                autoria = dict(self.filterset.filters["autoria"].extra["choices"])
                filtro = f"<strong>Autoria:</strong> {escape(autoria[cd['autoria']])}"
                filters.append(filtro)

            if cd.get("indicacao"):
                filtro = f"<strong>Indicação:</strong> {escape(cd['indicacao'])}"
                filters.append(filtro)

            if filters:
                filters.insert(0, "<strong>FILTROS APLICADOS</strong>")

            context = {
                "object": self.loa,
                "loa": self.loa,
                "tipo_agrupamento": cd.get("tipo_agrupamento", ""),
                "title": title,
                "filters": "<br>".join(filters),
                "groups": [],
                "quebrar_pagina": cd.get("quebrar_pagina", False),
            }

            def render_col_emenda(item):

                materia = ""
                if item.materia:
                    materia = f"""
                            <span class="materia">
                                <a href="{reverse('cmj.loa:emendaloa_detail',kwargs={'pk': item.id})}">
                                {escape(item.materia.epigrafe_short)}
                                </a>
                            </span>
                    """
                else:
                    materia = f"""
                            <span class="materia">
                                <a href="{reverse('cmj.loa:emendaloa_detail',kwargs={'pk': item.id})}">
                                Emenda em Elaboração
                                </a>
                            </span>
                    """

                autores = f"""
                    <small>
                        <strong>Autoria:</strong> {' - '.join(map(lambda x: escape(str(x)), item.parlamentares.all()))}
                    </small>
                """

                # LOA-LST-089: a emenda cujo valor final é zero (LOA-FASE-061 e
                # LOA-FASE-044) é sinalizada; o PDF mostra o valor original
                aviso = AvisoDaEmenda().texto(item)
                if aviso:
                    aviso = f'<small class="aviso-ajuste">{aviso}</small>'

                col_emenda = f"""
                    <div class="loa-mat">
                        {materia}
                        - <small class="tipo">{escape(item.get_tipo_display())}</small>
                        - {autores}
                        {aviso}
                        <span class="indicacao">{escape(item.indicacao)}</span>
                        <div>
                            {escape(item.finalidade_format)}
                        </div>
                        <ul></ul>
                    </div>
                """
                return col_emenda

            # LOA-LST-055 a 062: o cálculo fica no serviço; aqui só o HTML
            totalizacao = self.totalizacao
            if not totalizacao.agrupada:
                # LOA-LST-080: o marcador do título é limpo antes do retorno do
                # resultado vazio
                context["title"] = context["title"].replace("{}", "")

                if totalizacao.vazia:
                    return context

                columns = ["Emendas", "Valores"]

                rows = []

                for item in totalizacao.emendas:
                    cols = []
                    col_emenda = render_col_emenda(item)
                    cols.append((col_emenda, ""))
                    cols.append((item.str_valor, "text-right"))
                    rows.append(cols)

                group = {
                    "title": "",
                    "columns": columns,
                    "ncols_menos2": len(columns) - 2,
                    "ncols_menos1": len(columns) - 1,
                    "rows": rows,
                    "sub_total_emendas": formats.number_format(
                        totalizacao.soma, force_grouping=True
                    ),
                    "agrupamento": False,
                }
                context["groups"].append(group)

            else:
                via = ""
                if cd["tipo_agrupamento"] == "insercao":
                    via = "<br>* Agrupado  - Via dotações de inserção."
                elif cd["tipo_agrupamento"] == "deducao":
                    via = "<br>* Agrupado  - Via dotações de dedução."
                else:
                    via = "<br>* Agrupado  - Via Entidades / Unidade Orçamentária."

                context["title"] = context["title"].format(f"{via}")

                for grupo in totalizacao.grupos:
                    codigo, titulo = zip(*grupo.partes())
                    max_lenght_codigo = max(map(len, codigo))
                    codigo = list(
                        map(
                            lambda x: escape(x.rjust(max_lenght_codigo, " ")),
                            codigo,
                        )
                    )
                    codigo = list(map(lambda x: x.replace(" ", "&nbsp;"), codigo))
                    title_parts = []
                    for i in range(len(codigo)):
                        title_parts.append(
                            f"<strong>{codigo[i]}</strong> - {escape(titulo[i])}"
                        )

                    title = "<br>".join(title_parts)

                    columns = ["Emendas", "Valores das Emendas"]

                    rows = []
                    for item in grupo.emendas.values():
                        cols = []
                        rows.append(cols)

                        col_emenda = render_col_emenda(
                            item,
                        )
                        cols.append([col_emenda, ""])
                        cols.append([item.str_valor, "text-right"])

                        qs_rc = item.registrocontabil_set.order_by("valor")

                        registros = []
                        max_lenght_valor = 0
                        for rc in qs_rc:
                            rc = escape(str(rc)).split(" - ")
                            rc[0] = list(filter(lambda x: x, rc[0].split(" ")))
                            if "-" not in rc[0][-1]:
                                rc[0][-1] = f"+{rc[0][-1]}"
                            rc[0] = " ".join(rc[0])
                            if len(rc[0]) > max_lenght_valor:
                                max_lenght_valor = len(rc[0])
                            registros.append(rc)

                        for index, rc in enumerate(registros):
                            rc[0] = alinhar_valor(rc[0], max_lenght_valor)
                            rc[0] = rc[0].replace(" ", "&nbsp;")
                            registros[index] = f'<li>{" - ".join(rc)}</li>'

                        if registros:
                            cols[0][0] = cols[0][0].replace(
                                "<ul></ul>",
                                f'<small class="courier"><small>DOTAÇÕES ORÇAMENTÁRIAS DE ORIGEM(-) E DESTINO(+):</small></small><ul>{"".join(registros)}</ul>',
                            )

                    group = {
                        "title": title,
                        "columns": columns,
                        "ncols_menos2": len(columns) - 2,
                        "ncols_menos1": len(columns) - 1,
                        "rows": rows,
                        "soma_valor_orcamento": formats.number_format(
                            grupo.orcamento, force_grouping=True
                        ),
                        "saldo_orcamento": formats.number_format(
                            grupo.saldo,
                            force_grouping=True,
                        ),
                        "movimentacao_valores": formats.number_format(
                            grupo.movimentacao, force_grouping=True
                        ),
                        "sub_total_emendas": formats.number_format(
                            grupo.soma_das_emendas, force_grouping=True
                        ),
                        "sub_total_agrupado": formats.number_format(
                            grupo.soma_agrupada, force_grouping=True
                        ),
                        "agrupamento": True,
                    }
                    context["groups"].append(group)
            context["total"] = formats.number_format(
                totalizacao.total, force_grouping=True
            )

            return context

        def get_filterset_kwargs(self, filterset_class):
            kw = FilterView.get_filterset_kwargs(self, filterset_class)
            kw["loa"] = self.loa
            return kw

        def get_queryset(self):
            qs = EmendaLoa.service.visiveis(self.request.user, super().get_queryset())
            return qs.order_by("-tipo", "fase", "materia__numero", "-id")

        def get_context_data(self, **kwargs):
            context = MasterDetailCrud.ListView.get_context_data(self, **kwargs)
            path = context.get("path", "")
            context["path"] = f"{path} emendaloa-list"
            context["type_pagination"] = "pagination-static"
            context.pop("title")

            return context

    class CreateView(MasterDetailCrud.CreateView):
        layout_key = None
        form_class = EmendaLoaForm

        def get_context_data(self, **kwargs):
            self.loa = Loa.objects.get(pk=kwargs["root_pk"])
            context = super().get_context_data(**kwargs)
            path = context.get("path", "")
            context["path"] = f"{path} emendaloa-create"
            return context

        def get_success_url(self):
            return self.update_url

        @property
        def cancel_url(self):
            url = super().cancel_url
            if not url and self.request.user.operadorautor_set.exists():
                url = self.resolve_url("list", args=(self.kwargs["pk"],))
            return url

        def has_permission(self):

            u = self.request.user
            if u.is_anonymous:
                return False

            has_perm = MasterDetailCrud.CreateView.has_permission(self)

            self.loa = Loa.objects.get(pk=self.kwargs["pk"])

            # LOA-EMD-082: operador de autor cria, publicada ou não a LOA
            return has_perm or EmendaLoa.service.pode_criar(u)

        def get_initial(self):
            initial = super().get_initial()
            initial["loa"] = self.loa
            initial["user"] = self.request.user
            initial["creating"] = True
            return initial

        def form_invalid(self, form):
            r = MasterDetailCrud.CreateView.form_invalid(self, form)

            err_materia = form.errors.get("materia", None)
            if err_materia:
                err_materia = "Já existe registro de valores para a Matéria Legislativa selecionada."

                self.messages.error(err_materia, fail_silently=True)
            return r

    class UpdateView(MasterDetailCrud.UpdateView):
        layout_key = None
        form_class = EmendaLoaForm
        permission_required = ("loa.emendaloa_full_editor",)

        def get_context_data(self, **kwargs):
            self.loa = Loa.objects.get(pk=kwargs["root_pk"])
            context = super().get_context_data(**kwargs)
            path = context.get("path", "")
            context["path"] = f"{path} emendaloa-update"
            # context['fluid'] ='-fluid'

            return context

        def get_success_url(self):
            return MasterDetailCrud.UpdateView.get_success_url(self)

        @property
        def edita_em_qualquer_fase(self):
            # superusuário e quem tem as permissões do grupo Operador da LOA
            return EmendaLoa.edita_em_qualquer_fase(self.request.user)

        def recusa_na_tramitacao(self, request):
            """O editor contábil não altera a emenda na fase 20 ou acima: volta ao
            detalhe com aviso (LOA-FASE-073). Devolve o redirecionamento, ou None."""
            try:
                EmendaLoa.service.validar_fora_da_tramitacao(request.user, self.object)
            except ValidationError as e:
                messages.warning(request, " ".join(e.messages))
                return redirect(self.detail_url)
            return None

        def post(self, request, *args, **kwargs):
            recusa = self.recusa_na_tramitacao(request)
            if recusa:
                return recusa

            u = request.user
            if not u.is_anonymous and not self.edita_em_qualquer_fase:
                if u.operadorautor_set.exists():
                    if (
                        self.object.fase > EmendaLoa.PROPOSTA_LIBERADA
                        and self.object.fase != EmendaLoa.LIBERACAO_CONTABIL
                    ):
                        messages.warning(
                            request,
                            f'A Emenda está na fase de "{self.object.get_fase_display()}". Não pode ser editada por usuário de autoria.',
                        )
                        return redirect(self.detail_url)

            return MasterDetailCrud.UpdateView.post(self, request, *args, **kwargs)

        def form_valid(self, form):
            u = self.request.user
            if u.has_perm("loa.emendaloa_full_editor"):
                submit_concluir = "submit_concluir" in self.request.POST
                submit_devolver = "submit_devolver" in self.request.POST
                if submit_concluir or submit_devolver:
                    # LOA-FASE-063 e 069: os botões só agem nas fases 15 e 17.
                    # form.initial guarda a fase gravada; form.instance já recebeu a do POST.
                    fase_origem = form.initial.get("fase")
                    if fase_origem not in EmendaLoa.FASES_DOS_BOTOES_CONTABEIS:
                        fases = dict(EmendaLoa.FASE_CHOICE)
                        form.add_error(
                            None,
                            "Concluir ou devolver só é possível nas fases "
                            f'"{fases[EmendaLoa.EDICAO_CONTABIL]}" e '
                            f'"{fases[EmendaLoa.LIBERACAO_CONTABIL]}".',
                        )
                        return self.form_invalid(form)
                    if submit_devolver:  # LOA-FASE-072
                        try:
                            EmendaLoa.service.validar_fase_da_coletiva(
                                form.instance, EmendaLoa.PROPOSTA
                            )
                        except ValidationError as e:
                            form.add_error(None, e.messages)
                            return self.form_invalid(form)
                    form.instance.fase = (
                        EmendaLoa.LIBERACAO_CONTABIL
                        if submit_concluir
                        else EmendaLoa.PROPOSTA
                    )

            return super().form_valid(form)

        def get(self, request, *args, **kwargs):
            recusa = self.recusa_na_tramitacao(request)
            if recusa:
                return recusa

            u = request.user

            if (
                u.has_perm("loa.emendaloa_full_editor")
                and not u.is_superuser  # LOA-FASE-066: captura só para o editor contábil
                and EmendaLoa.PROPOSTA_LIBERADA
                <= self.object.fase
                <= EmendaLoa.LIBERACAO_CONTABIL
            ):
                if self.object.fase == EmendaLoa.PROPOSTA_LIBERADA:
                    self.object.fase = EmendaLoa.EDICAO_CONTABIL
                    self.object._usuario_fase = u  # LOA-FASE-067
                    self.object.save()

            elif not self.edita_em_qualquer_fase:
                if (
                    not u.is_superuser
                    and self.object.fase > EmendaLoa.LIBERACAO_CONTABIL
                ):
                    messages.warning(
                        request,
                        f'A Emenda está na fase de "{self.object.get_fase_display()}". Não pode ser editada por usuário de autoria.',
                    )
                    return redirect(self.detail_url)

                if not u.is_superuser:
                    # LOA-EMD-076
                    if not EmendaLoa.service.e_autor_da_emenda(u, self.object):
                        messages.warning(
                            request,
                            f"Apenas o usuário ligado ao cadastro pode editar esta emenda.",
                        )
                        return redirect(self.detail_url)

                if (
                    self.object.fase > EmendaLoa.PROPOSTA_LIBERADA
                    and self.object.fase < EmendaLoa.LIBERACAO_CONTABIL
                ):
                    messages.warning(
                        request,
                        f'A Emenda está na fase de "{self.object.get_fase_display()}". Não pode ser editada por usuário de autoria.',
                    )
                    return redirect(self.detail_url)

            return MasterDetailCrud.UpdateView.get(self, request, *args, **kwargs)

        def has_permission(self):
            u = self.request.user
            if u.is_anonymous:
                return False

            has_perm = MasterDetailCrud.UpdateView.has_permission(self)

            self.object = (
                self.get_object() if not hasattr(self, "object") else self.object
            )

            if has_perm:
                return True

            # LOA-EMD-076: só o autor do dono; coautores só consultam (resolve D7)
            return EmendaLoa.service.e_autor_da_emenda(u, self.object)

        def get_initial(self):
            initial = super().get_initial()
            initial["loa"] = self.object.loa
            initial["user"] = self.request.user
            initial["creating"] = False
            if self.object.materia:
                initial["tipo_materia"] = self.object.materia.tipo.id
                initial["numero_materia"] = self.object.materia.numero
                initial["ano_materia"] = self.object.materia.ano
            return initial

        @property
        def cancel_url(self):
            url = self.resolve_url("detail", args=(self.kwargs["pk"],))
            return url

    class DetailView(MasterDetailCrud.DetailView):

        @property
        def layout_key(self):
            return "EmendaLoaDetail"

        def get_context_data(self, **kwargs):
            context = super().get_context_data(**kwargs)
            path = context.get("path", "")
            context["path"] = f"{path} emendaloa-detail"
            title = f"""{self.object.materia.epigrafe_short + ' - ' if self.object.materia else ''}
            R$ { self.object.str_valor } -
            { self.object.entidade.nome_fantasia if self.object.entidade else ''}
            {self.object.unidade.especificacao if not self.object.entidade and self.object.unidade else ''}
            <small>{'<br>' + str(self.object) if not self.object.materia else ''}</small>
            <br><small>({self.object.loa})</small>

            """
            context["title"] = title.replace("\n", "")

            return context

        def hook_owner(self, el, verbose_name="", field_display=""):
            if self.request.user.is_anonymous:
                return "", ""
            return verbose_name, field_display

        def hook_str_valor_computado(self, el, verbose_name="", field_display=""):
            if not el.materia:
                return "", ""

            return (
                "Valor Final da Emenda (R$)",
                field_display,
                "form-control-static text-blue text-nowrap text-center font-weight-bold zoom-2",
            )

        def hook_tipo(self, el, verbose_name="", field_display=""):
            if el.tipo:
                return verbose_name, field_display

            return "Emenda Modificativa", "Emenda Modificativa"

        def hook_fase(self, el, verbose_name="", field_display=""):
            classes = "form-control-static text-center font-weight-bold"
            if el.fase == EmendaLoa.IMPEDIMENTO_TECNICO:
                return verbose_name, field_display, f"{classes} text-danger"
            return verbose_name, field_display, classes

        def hook_indicacao(self, el, verbose_name="", field_display=""):
            return f"{verbose_name} (Unidade Orçamentária)", field_display

        def hook_finalidade(self, el, verbose_name="", field_display=""):
            return (
                verbose_name,
                (
                    el.finalidade_format
                    if not el.has_ajustes
                    else f"""
                    <span class="d-block text-gray" style="text-decoration: line-through;">{el.finalidade_format}</span>
                    <span class="badge badge-warning">Finalidade atualizada conforme Registro de Ajuste Técnico</span>
                    """
                ),
            )

        def hook_materia(self, el, verbose_name="", field_display=""):
            if not el.materia:
                return "", ""

            strm = str(el.materia)
            field_display = field_display.replace(strm, el.materia.epigrafe_short)
            return (
                "Processo Legislativo da Emenda Impositiva",
                f"""
                Arquivo PDF: <a href="{el.materia.texto_original.url}" class="btn btn-link" title="Arquivo PDF da Emenda no Processo Legislativo"><i class="fa-solid fa-file-pdf "></i></a>
                | Processo Legislativo: <a href="{reverse_lazy('sapl.materia:materialegislativa_detail', kwargs={'pk': el.materia.id})}">
                    {field_display}
                </a>""",
            )

        def hook_registroajusteloa_set(self, el, verbose_name="", field_display=""):

            if not el.materia:
                return "", ""

            if not el.has_ajustes:
                return (
                    verbose_name,
                    "Esta Emenda não possui registros de Ajuste Técnico",
                )

            ajustes = []
            for ajuste in el.registroajusteloa_set.all():
                url = reverse_lazy(
                    "cmj.loa:registroajusteloa_detail", kwargs={"pk": ajuste.id}
                )

                a_str = f"""
                    <li>
                        <a href="{url}">
                            {ajuste}
                        </a>
                        <small class="text-gray d-block">{ajuste.descricao}</small>
                    </li>
                """
                ajustes.append(a_str)

            return verbose_name, f'<ul>{"".join(ajustes)}</ul>'

        def hook_documentos_acessorios(self, el, verbose_name="", field_display=""):

            if not el.materia or not el.materia.documentoacessorio_set.exists():
                return "", ""

            docs = []

            qs_docs = (
                []
                if not el.materia
                else el.materia.documentoacessorio_set.order_by("-data")
            )
            for doc in qs_docs:
                doc_template = loader.get_template(
                    "materia/documentoacessorio_widget_itemlist.html"
                )
                context = {}
                context["object"] = doc
                rendered = doc_template.render(context, self.request)

                docs.append(f"<tr><td>{rendered}</td></tr>")
            if not docs:
                return (
                    verbose_name,
                    "Esta Emenda não possui outros documentos acessórios cadastrados ao Processo Legislativo",
                )

            return (
                "Documentos Acessórios vinculados ao Processo Legislativo",
                f"""
                <div class="container-table m-0 mx-n3">
                    <table class="table table-form table-bordered table-hover w-100">
                        {"".join(docs)}
                    </table>
                </div>
                """,
            )

        def hook_prestacaocontaregistro_set(
            self, emendaloa, verbose_name="", field_display=""
        ):

            if not emendaloa.materia:
                return "", ""

            pcs = []

            for pc in emendaloa.prestacaocontaregistro_set.all():
                pc_url = reverse_lazy(
                    "cmj.loa:prestacaocontaregistro_detail", kwargs={"pk": pc.id}
                )
                pcs.append(f"""<li>
                        <span class="badge badge-secondary">{formats.date_format(pc.prestacao_conta.data_envio, "SHORT_DATE_FORMAT")}</span>
                        <span class="badge badge-secondary">{pc.situacao}</span>
                        <a href="{ pc_url}" class="d-inline-block font-weight-bold pt-1">
                        {pc.prestacao_conta}
                        </a>
                        <span class="text-gray d-block">{pc.detalhamento}</span>
                    </li>""")

            if not pcs:
                return (
                    verbose_name,
                    "Esta Emenda não possui registros de Prestação de Contas",
                )

            return (
                "Registros de Prestação de Contas",
                f"""
                <ul>
                    {"".join(pcs)}
                </ul>
                """,
                "bg-light",
            )

        def hook_registrocontabil_set(
            self, emendaloa, verbose_name="", field_display=""
        ):
            # renderizar com ul e li
            rcs = []
            for rc in emendaloa.registrocontabil_set.all():
                rcs.append(
                    f"""<li {'class="text-gray" style="text-decoration: line-through;"' if emendaloa.has_ajustes else ''}>
                            {rc}
                    </li>"""
                )
            if not rcs:
                return (
                    verbose_name,
                    "Esta Emenda não possui registros contábeis de inserção ou retirada de recursos.",
                )
            return (
                verbose_name,
                f"""
                <ul>
                    {"".join(rcs)}
                </ul>
                """,
                f"form-control-static",
            )

        def hook_parlamentares(self, emendaloa, verbose_name="", field_display=""):
            pls = []

            for elp in emendaloa.emendaloaparlamentar_set.all():
                if elp.emendaloa.tipo:
                    pls.append(
                        '<tr><td>{}</td><td align="right">R$ {}</td></tr>'.format(
                            elp.parlamentar.nome_parlamentar,
                            formats.number_format(elp.valor, force_grouping=True),
                        )
                    )
                else:
                    pls.append(f"<tr><td>{elp.parlamentar.nome_parlamentar}</td>")

            return (
                verbose_name,
                f"""
                <div class="py-3">
                    <table class="table table-form table-bordered table-hover w-100">
                        {"".join(pls)}
                    </table>
                </div>
                """,
            )

        def hook_emendaloahistoricofase_set(
            self, emendaloa, verbose_name="", field_display=""
        ):
            if not self.request.user.is_superuser:
                return "", ""

            lines = []
            historico = emendaloa.emendaloahistoricofase_set.select_related("usuario")
            for ehf in historico.order_by("-id"):
                # LOA-FASE-067: registros antigos e mudanças automáticas não têm usuário
                usuario = escape(str(ehf.usuario)) if ehf.usuario else "—"
                lines.append(
                    f"{ehf.id} - {ehf.timestamp} - {ehf.get_fase_display()}"
                    f" - {usuario}<br>"
                )

            return verbose_name, "".join(lines), "courier"

        def hook_auditlog(self, emendaloa, verbose_name="", field_display=""):
            if not self.request.user.is_superuser:
                return "", ""
            cts = list(
                ContentType.objects.get_for_models(
                    EmendaLoa, EmendaLoaRegistroContabil, EmendaLoaParlamentar
                ).values()
            )

            al_create = (
                AuditLog.objects.filter(
                    content_type=cts[0],
                    object_id=emendaloa.id,
                )
                .order_by("id")
                .first()
            )
            if not al_create:
                return "", ""

            q = Q()
            q |= Q(obj_id=emendaloa.id, model_name="emendaloa")
            q |= Q(obj__0__fields__emendaloa=emendaloa.id)
            models_name = list(map(lambda ct: ct.model, cts))
            als = AuditLog.objects.filter(q, model_name__in=models_name).order_by("id")

            result = dict(
                emendaloa=[], emendaloaparlamentar=[], emendaloaregistrocontabil=[]
            )

            last_fields = dict(
                emendaloa=None,
                emendaloaparlamentar=None,
                emendaloaregistrocontabil=None,
            )

            for al in als:

                fields = al.obj[0]["fields"]

                if fields != last_fields[al.model_name] or al.operation in ("C", "D"):
                    result[al.model_name].append(al)
                    last_fields[al.model_name] = fields

            results = []
            for k, als in result.items():
                results.extend(als)

            results = sorted(results, key=lambda al: -al.id)

            lines = []
            for al in results:
                lines.append(
                    f"{al.timestamp} - {al.operation} - "
                    f'{al.content_type} - {al.user} - {al.obj[0]["pk"]} - {al.obj[0]["fields"]}<br>'
                )

            return verbose_name, "".join(lines)

        def hook_empenhoemendaajuste_set(
            self, emendaloa, verbose_name="", field_display=""
        ):
            empenhos = []
            for eea in emendaloa.empenhoemendaajuste_set.order_by(
                "-empenho__codigo"
            ).select_related("empenho"):
                empenho = eea.empenho
                url = reverse_lazy("cmj.loa:empenho_detail", kwargs={"pk": empenho.id})
                empenhos.append(f"""
                    <li>
                        <a href="{url}">{empenho.codigo}</a> |
                            {formats.date_format(empenho.data, "SHORT_DATE_FORMAT")} |
                            R$ {empenho.str_valor_empenhado} |
                            {empenho.nome}
                    </li>""")
            return (
                "Empenhos da Emenda",
                f'<ul class="small courier">{"".join(empenhos)}</ul>',
            )
