"""O cadastro de tipos e de zonas pelo CRUD gerado (docs/specs/zoneamento/atualizacao.md,
ZON-ATU-054 e 063 a 070; docs/specs/crud/telas-v8.md).

A lista e o detalhe exigem também a permissão de alterar: a de leitura, sozinha, é a de quem
só vê o mapa (ZON-ATU-089).
"""

from django.db.models import Exists, OuterRef
from django.urls import reverse
from django.utils.html import format_html

from autocrud.autocrud import (
    RP_CHANGE,
    RP_DETAIL,
    RP_LIST,
    AutoCrudConstructor,
    customize_crud,
)
from cmj.zoneamento.forms import NovaZonaForm, NovoTipoForm, TipoForm, ZonaForm
from cmj.zoneamento.models import DesenhoDaZona, TipoDeZona, Zona
from cmj.zoneamento.services.s_cadastro import PaletaDeCores

AutoCrudConstructor.build_class([TipoDeZona, Zona])


@customize_crud(TipoDeZona)
class _TipoDeZona:
    url_prefix = "tipos"

    class ListView:
        permission_required = (RP_LIST, RP_CHANGE)

    class DetailView:
        permission_required = (RP_DETAIL, RP_CHANGE)

    class CreateView:
        form_class = NovoTipoForm

    class UpdateView:
        form_class = TipoForm

    def exibir_cor(self, obj, nome):
        """A amostra e o nome da cor. Só a da paleta chega ao estilo."""
        rotulo = PaletaDeCores().nome(obj.cor)
        if not rotulo:
            return obj.cor
        return format_html(
            '<span class="v8-mapa-cor" style="background: var(--cor-{})"'
            ' aria-hidden="true"></span> {}',
            obj.cor,
            rotulo,
        )


class FormDaZona:
    """Mixin: o form só oferece os trechos da lei que esta zona pode ter."""

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.limitar_trechos()
        return form


@customize_crud(Zona)
class _Zona:
    url_prefix = "zonas"

    class ListView:
        permission_required = (RP_LIST, RP_CHANGE)

        def get_queryset(self):
            publicados = DesenhoDaZona.objects.filter(
                zona=OuterRef("pk"), situacao=DesenhoDaZona.Situacao.PUBLICADO
            )
            return (
                super()
                .get_queryset()
                .select_related("tipo")
                .annotate(esta_no_mapa=Exists(publicados))
            )

    class DetailView:
        permission_required = (RP_DETAIL, RP_CHANGE)

    class CreateView(FormDaZona):
        form_class = NovaZonaForm

    class UpdateView(FormDaZona):
        form_class = ZonaForm

    def exibir_no_mapa(self, obj, nome):
        if not hasattr(obj, "esta_no_mapa"):
            obj.esta_no_mapa = DesenhoDaZona.service.publicado(obj) is not None
        return obj.esta_no_mapa

    def exibir_conferencia(self, obj, nome):
        """O link da página em que o desenho é comparado com o texto da lei."""
        return format_html(
            '<a href="{}">Ver o texto e o desenho</a>',
            reverse(
                "zoneamento_conferencia",
                urlconf="cmj.v8.urls_raiz",
                kwargs={"slug": obj.slug},
            ),
        )
