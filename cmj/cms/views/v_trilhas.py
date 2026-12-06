"""Telas das trilhas de rota (docs/specs/cms/trilhas.md, CMS-TRI-040 a 042).

- O CRUD gerado do ``TrilhaDeRota``, com o form que oferece as rotas do portal como
  escolha.
- ``ConferenciaDeTrilhasView``: a tela de conferência das rotas, só de leitura.
"""

from dataclasses import dataclass
from urllib.parse import urlencode

from django import forms
from django.core.paginator import Paginator
from django.urls import reverse

from autocrud.autocrud import AutoCrudConstructor, customize_crud
from cmj.cms.models import TrilhaDeRota
from cmj.cms.services.s_trilha_registro import CatalogoDeRotas
from cmj.cms.services.s_trilhas import ConferenciaDeTrilhas
from cmj.v8.services import s_global
from cmj.v8.views import PaginaV8View, dados_layout, responder_pagina

AutoCrudConstructor.build_class([TrilhaDeRota])


class EscolhasDeRota:
    """As rotas de página e os namespaces do portal, como escolhas de um campo: o
    usuário escolhe, não digita padrão de endereço (CMS-TRI-031)."""

    def __init__(self, catalogo=None):
        self.catalogo = catalogo or CatalogoDeRotas()

    def __call__(self):
        return [
            ("", "---------"),
            (
                "Namespaces",
                [(nome, nome) for nome in self.catalogo.namespaces_de_pagina()],
            ),
            ("Rotas", [(nome, nome) for nome in self.catalogo.rotas_de_pagina()]),
        ]


class TrilhaDeRotaForm(forms.ModelForm):
    nome = forms.ChoiceField(label="Rota ou namespace", choices=EscolhasDeRota())

    class Meta:
        model = TrilhaDeRota
        fields = ["alcance", "nome", "parametros", "ancora", "rotulo", "ativo"]


@customize_crud(TrilhaDeRota)
class _TrilhaDeRota:
    form_class = TrilhaDeRotaForm

    class CreateView:
        """Aceita a rota ou o namespace no endereço, para o link "Criar registro" da
        tela de conferência. Só vale nome que existe no portal; o resto é ignorado."""

        catalogo = CatalogoDeRotas()

        def get_initial(self):
            iniciais = super().get_initial()
            alcance = self.request.GET.get("alcance", TrilhaDeRota.Alcance.ROTA)
            nome = self.request.GET.get("nome", "")
            if alcance in TrilhaDeRota.Alcance.values and self.catalogo.existe(
                alcance, nome
            ):
                iniciais.update({"alcance": alcance, "nome": nome})
            return iniciais


@dataclass(frozen=True)
class AcaoDaLinha:
    rotulo: str
    url: str


class AcoesDaConferencia:
    """Os links que a conferência oferece a quem pode segui-los: editar o registro que
    decide a trilha da rota, ver os registros dela, ou criar um já com a rota
    preenchida (CMS-TRI-043)."""

    ROTAS = "autocrud:cms:trilhaderota_"

    def __init__(self, usuario, resolver=reverse):
        self.resolver = resolver
        self.edita = usuario.has_perm("cms.change_trilhaderota")
        self.cria = usuario.has_perm("cms.add_trilhaderota")

    def editar(self, registro_id):
        if not self.edita or registro_id is None:
            return None
        return self.resolver(f"{self.ROTAS}update", args=[registro_id])

    def da_linha(self, linha):
        acoes = []
        url = self.editar(linha.registro_id)
        if url:
            acoes.append(AcaoDaLinha("Editar registro", url))
        if linha.registros > 1 or (linha.registros and not url):
            consulta = urlencode({"nome": linha.rota})
            acoes.append(
                AcaoDaLinha(
                    (
                        f"Ver os {linha.registros} registros da rota"
                        if linha.registros > 1
                        else "Ver o registro da rota"
                    ),
                    f"{self.resolver(f'{self.ROTAS}list')}?{consulta}",
                )
            )
        if not linha.registros and self.cria:
            consulta = urlencode({"alcance": "rota", "nome": linha.rota})
            acoes.append(
                AcaoDaLinha(
                    "Criar registro da rota",
                    f"{self.resolver(f'{self.ROTAS}create')}?{consulta}",
                )
            )
        return tuple(acoes)


class ConferenciaDeTrilhasView(PaginaV8View):
    """Lista as rotas de página do portal, com a trilha que cada uma recebe e de onde
    ela veio. Só lê, e só responde a quem lista os registros de trilha."""

    exige = "cms.list_trilhaderota"
    template = "v8/cms/trilhas_conferencia.html"
    por_pagina = 50
    conferencia = None

    def get(self, request):
        conferencia = self.conferencia or ConferenciaDeTrilhas()
        busca = request.GET.get("q", "")[:100]
        so_sem_registro = request.GET.get("sem") == "1"
        paginador = Paginator(
            conferencia.rotas(busca, so_sem_registro), self.por_pagina
        )
        pagina = paginador.get_page(request.GET.get("page"))
        orfaos, sem_ancora = conferencia.pendencias()
        acoes = AcoesDaConferencia(request.user)
        linhas = conferencia.linhas(pagina.object_list, request.user)
        return responder_pagina(
            request,
            self.template,
            dados_layout(
                "Conferência de trilhas",
                "cms-trilhas-conferencia",
                niveis=(),
                contexto=s_global.CONTEXTO_ADMINISTRACAO,
            ),
            {
                "linhas": linhas,
                "linhas_com_acoes": [
                    (linha, acoes.da_linha(linha)) for linha in linhas
                ],
                "orfaos_com_url": [(r, acoes.editar(r.pk)) for r in orfaos],
                "sem_ancora_com_url": [(r, acoes.editar(r.pk)) for r in sem_ancora],
                "busca": busca,
                "so_sem_registro": so_sem_registro,
                "orfaos": orfaos,
                "sem_ancora": sem_ancora,
                "paginator": paginador,
                "page_obj": pagina,
                "is_paginated": pagina.has_other_pages(),
                "page_range": paginador.get_elided_page_range(pagina.number),
            },
        )
