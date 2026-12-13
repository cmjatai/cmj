"""Rotas do portal com o v8 ligado na raiz (docs/specs/v8/portal.md).

Escolhidas pelo ``PortalV8Middleware`` quando o cookie ``v8_portal`` é válido.
As rotas migradas para o v8 vêm primeiro; todo o resto é o ``cmj.urls``
inteiro, com os mesmos caminhos e nomes. As duas rotas de conteúdo do CMS passam pelo
despachante do cms (docs/specs/cms/despachante.md), que decide quem atende.
"""

from django.urls.conf import include, re_path

import cmj.sigad.urls
import cmj.urls
from autocrud.autocrud import AutoCrudConstructor
from cmj.cms.services.s_despacho import RotasComDespachante
from cmj.cms.views.v_capa import CapaDoCmsView
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_trilhas import ConferenciaDeTrilhasView
from cmj.sigad.views import PathParlamentarView, PathView
from cmj.transferegov.views import v_telas as transferegov
from cmj.v8 import views
from cmj.zoneamento.views import v_arquivos as zon_arquivos
from cmj.zoneamento.views import v_cadastros  # noqa: F401 (registra o CRUD gerado)
from cmj.zoneamento.views import v_conferencia as zon_conferencia
from cmj.zoneamento.views import v_mapa as zoneamento

# Com o cookie, todo 404 e todo 403 de uma navegação é a página de erro do v8, venha da
# resolução de rotas, de uma view do portal atual ou de uma tela do cms; o 429 do limite de
# tentativas continua o do portal atual (docs/specs/cms/apelidos-erros.md, CMS-APE-010 e
# 011). O Django lê os dois do urlconf da requisição.
_erros = views.ErrosDoPortal()
handler404 = _erros.nao_encontrado
handler403 = _erros.acesso_negado
# o 500 é o mesmo do portal atual, com o código do erro (INFRA-ERR-007)
handler500 = cmj.urls.handler500

# Telas do CRUD gerado (docs/specs/crud/telas-v8.md): o prefixo de cada app, ou de cada
# model, é escolhido aqui; com o cookie, o caminho igual ao de uma página do legado leva à
# tela do v8. Os nomes ficam em ``autocrud:<app_label>``, fora dos namespaces do legado.
# ``/admin/<app_label>/`` é o lugar das telas de um CRUD do legado que continua no ar: o
# admin do Django responde em ``/django-admin/`` (``cmj/urls.py``).
# O registro já está cheio: o ``import cmj.urls`` acima carrega as views dos apps.
autocrud = [
    # core: Trecho (docs/specs/core/trecho.md)
    re_path(
        r"^admin/core/",
        include((AutoCrudConstructor.get_urls("core"), "core")),
    ),
    # cms: TrilhaDeRota (docs/specs/cms/trilhas.md)
    re_path(
        r"^admin/cms/",
        include((AutoCrudConstructor.get_urls("cms"), "cms")),
    ),
    # zoneamento: tipos e zonas (docs/specs/zoneamento/atualizacao.md, ZON-ATU-054)
    re_path(
        r"^admin/zoneamento/",
        include((AutoCrudConstructor.get_urls("zoneamento"), "zoneamento")),
    ),
]

# Rotas do CMS com o despachante no lugar das duas views de conteúdo: mesmo padrão e mesmo
# nome, no mesmo namespace. Quem decide se atende o cms ou o portal atual é o serviço.
conteudo = RotasComDespachante(
    cmj.sigad.urls.urlpatterns,
    (PathView, PathParlamentarView),
    DespachanteDoPortal,
).rotas()

urlpatterns = [
    # a capa do cms, com a página "Início" de reserva (docs/specs/cms/capa-destaques.md,
    # CMS-CAP-030)
    re_path(
        r"^$",
        CapaDoCmsView.as_view(reserva=views.InicioView.as_view()),
        name="portal_inicio",
    ),
    # Administração do menu do usuário (docs/specs/v8/portal.md, V8-PORTAL-013)
    re_path(r"^admin$", views.AdminV8View.as_view(), name="portal_admin"),
    # Conferência das trilhas de rota (docs/specs/cms/trilhas.md, CMS-TRI-041)
    re_path(
        r"^admin/cms/trilhas/conferencia$",
        ConferenciaDeTrilhasView.as_view(),
        name="cms_trilhas_conferencia",
    ),
    # Transferegov (docs/specs/transferegov/telas.md, TGV-TEL-001): páginas e o JSON do
    # v8 que alimenta o explorador
    re_path(
        r"^transferencias-federais$",
        transferegov.ExploradorView.as_view(),
        name="transferegov_explorador",
    ),
    re_path(
        r"^transferencias-federais/(?P<pk>\d+)$",
        transferegov.DossieView.as_view(),
        name="transferegov_dossie",
    ),
    # docs/specs/transferegov/programas-abertos.md, TGV-PAB-060
    re_path(
        r"^transferencias-federais/programas-abertos$",
        transferegov.ProgramasAbertosView.as_view(),
        name="transferegov_programas_abertos",
    ),
    # docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-060
    re_path(
        r"^transferencias-federais/sala-de-situacao$",
        transferegov.SalaView.as_view(),
        name="transferegov_sala",
    ),
    re_path(
        r"^v8/transferegov/sala/$",
        transferegov.SalaJsonView.as_view(),
        name="transferegov_json_sala",
    ),
    re_path(
        r"^v8/transferegov/transferencias/$",
        transferegov.ListaJsonView.as_view(),
        name="transferegov_json_lista",
    ),
    re_path(
        r"^v8/transferegov/linha-do-tempo/$",
        transferegov.LinhaDoTempoJsonView.as_view(),
        name="transferegov_json_linha_do_tempo",
    ),
    re_path(
        r"^v8/transferegov/painel/$",
        transferegov.PainelJsonView.as_view(),
        name="transferegov_json_painel",
    ),
    re_path(
        r"^v8/transferegov/transferencias/(?P<pk>\d+)/$",
        transferegov.DossieJsonView.as_view(),
        name="transferegov_json_dossie",
    ),
    re_path(
        r"^admin/transferegov/coletas$",
        transferegov.ColetasView.as_view(),
        name="transferegov_coletas",
    ),
    # Zoneamento (docs/specs/zoneamento/tela.md, ZON-TEL-001 e 003)
    re_path(r"^zoneamento$", zoneamento.MapaView.as_view(), name="zoneamento_mapa"),
    re_path(
        r"^v8/zoneamento/desenhos/$",
        zoneamento.DesenhosJsonView.as_view(),
        name="zoneamento_json_desenhos",
    ),
    # A conferência das zonas (docs/specs/zoneamento/atualizacao.md, ZON-ATU-050 a 057)
    re_path(
        r"^admin/zoneamento/conferencia$",
        zon_conferencia.ConferenciasView.as_view(),
        name="zoneamento_conferencias",
    ),
    re_path(
        r"^admin/zoneamento/conferencia/(?P<slug>[-\w]+)$",
        zon_conferencia.ConferenciaView.as_view(),
        name="zoneamento_conferencia",
    ),
    # O arquivo da Prefeitura (docs/specs/zoneamento/atualizacao.md, ZON-ATU-060): as páginas
    # na Administração e o JSON da revisão
    re_path(
        r"^admin/zoneamento/arquivos$",
        zon_arquivos.ArquivosView.as_view(),
        name="zoneamento_arquivos",
    ),
    re_path(
        r"^admin/zoneamento/arquivos/(?P<pk>\d+)$",
        zon_arquivos.ArquivoView.as_view(),
        name="zoneamento_arquivo",
    ),
    re_path(
        r"^admin/zoneamento/arquivos/(?P<pk>\d+)/original$",
        zon_arquivos.OriginalView.as_view(),
        name="zoneamento_arquivo_original",
    ),
    re_path(
        r"^admin/zoneamento/arquivos/(?P<pk>\d+)/ler-de-novo$",
        zon_arquivos.AcaoNoArquivoView.as_view(
            acao="ler_de_novo", feito="O arquivo voltou para a leitura."
        ),
        name="zoneamento_arquivo_ler_de_novo",
    ),
    re_path(
        r"^admin/zoneamento/arquivos/(?P<pk>\d+)/descartar$",
        zon_arquivos.AcaoNoArquivoView.as_view(
            acao="descartar", feito="Arquivo descartado. O mapa ficou como estava."
        ),
        name="zoneamento_arquivo_descartar",
    ),
    re_path(
        r"^admin/zoneamento/arquivos/(?P<pk>\d+)/corrigir$",
        zon_arquivos.AcaoNoArquivoView.as_view(
            acao="corrigir", feito="Título e data corrigidos."
        ),
        name="zoneamento_arquivo_corrigir",
    ),
    re_path(
        r"^admin/zoneamento/arquivos/(?P<pk>\d+)/desfazer$",
        zon_arquivos.AcaoNoArquivoView.as_view(
            acao="desfazer", feito="A publicação está sendo desfeita."
        ),
        name="zoneamento_arquivo_desfazer",
    ),
    re_path(
        r"^v8/zoneamento/arquivos/(?P<pk>\d+)/$",
        zon_arquivos.RevisaoJsonView.as_view(),
        name="zoneamento_json_arquivo",
    ),
    re_path(
        r"^v8/zoneamento/arquivos/(?P<pk>\d+)/situacao/$",
        zon_arquivos.SituacaoJsonView.as_view(),
        name="zoneamento_json_situacao",
    ),
    re_path(
        r"^v8/zoneamento/arquivos/(?P<pk>\d+)/escolhas/$",
        zon_arquivos.EscolhasJsonView.as_view(),
        name="zoneamento_json_escolhas",
    ),
    re_path(
        r"^v8/zoneamento/arquivos/(?P<pk>\d+)/decisao/$",
        zon_arquivos.DecisaoJsonView.as_view(),
        name="zoneamento_json_decisao",
    ),
    re_path(
        r"^v8/zoneamento/arquivos/(?P<pk>\d+)/grupo/$",
        zon_arquivos.GrupoJsonView.as_view(),
        name="zoneamento_json_grupo",
    ),
    re_path(
        r"^v8/zoneamento/arquivos/(?P<pk>\d+)/zona/$",
        zon_arquivos.ZonaJsonView.as_view(),
        name="zoneamento_json_zona",
    ),
    re_path(
        r"^v8/zoneamento/arquivos/(?P<pk>\d+)/publicar/$",
        zon_arquivos.PublicarJsonView.as_view(),
        name="zoneamento_json_publicar",
    ),
    re_path(r"", include((autocrud, "autocrud"))),
    re_path(r"", include(cmj.urls.urlpatterns_sem_cms)),
    re_path(r"", include((conteudo, cmj.sigad.urls.app_name))),
]
