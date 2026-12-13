"""Template tags do v8.

As tags calculam o que faltar no contexto, de modo que um template que estende
um layout do v8 renderiza só com o que os context processors fornecem. Os
dados e as decisões vêm de ``cmj/v8/services``.
"""

import itertools
from datetime import date

from django import template
from django.contrib.auth.models import AnonymousUser
from django.utils.html import format_html, json_script

from cmj.v8.services import s_casa, s_global, s_menu, s_portal
from cmj.v8.services.s_avatar import AvatarNaTela
from cmj.v8.services.s_fontawesome import IconePronto, IconesFontAwesome
from cmj.v8.services.s_imagens import ImagensDoV8

register = template.Library()

ID_DADOS_GLOBAIS = "v8-global"
ID_MENSAGENS = "v8-messages"
PREFIXO_ID_ILHA = "v8-island"

_CHAVE_CONTADOR_ILHAS = "v8_contador_ilhas"
_ATRIBUTO_IDENTIDADE = "_v8_identidade_da_casa"

# Nível da mensagem do Django para o modificador de ``v8-alerta``.
_ALERTAS = {
    "success": "sucesso",
    "warning": "aviso",
    "error": "erro",
}


def _usuario(context):
    usuario = context.get("user")
    if usuario is None:
        usuario = getattr(context.get("request"), "user", None)
    return usuario if usuario is not None else AnonymousUser()


def _dados_v8(context):
    """Dados de layout que a view informa em ``v8``. Ausente, um dict vazio."""
    dados = context.get("v8")
    return dados if isinstance(dados, dict) else {}


def _preferencias(context):
    return s_global.preferencias(
        getattr(context.get("request"), "COOKIES", None),
        tema=_dados_v8(context).get("tema"),
    )


@register.simple_tag(takes_context=True)
def v8_preferencias(context):
    """Tema, modo e sidebar, só com valores da lista válida.

    O tema é o que a view fixa em ``v8.tema`` (prévia), senão o do cookie.
    """
    return _preferencias(context)


@register.simple_tag(takes_context=True)
def v8_identidade(context):
    """Nome, nome curto, subtítulo e brasão da casa, para a faixa e a marca compacta
    do cabeçalho (V8-SHELL-060). Guardada na requisição: as duas leem a mesma."""
    request = context.get("request")
    identidade = getattr(request, _ATRIBUTO_IDENTIDADE, None)
    if identidade is None:
        identidade = s_casa.FonteDaIdentidade.from_settings().identidade()
        if request is not None:
            setattr(request, _ATRIBUTO_IDENTIDADE, identidade)
    return identidade


@register.simple_tag
def v8_localizacao():
    """Endereço e contatos da casa, para o rodapé (V8-TPL-027), ou ``None`` sem casa
    cadastrada."""
    return s_casa.FonteDaLocalizacao.from_settings().localizacao()


@register.simple_tag(takes_context=True)
def v8_usuario(context):
    """Dados de exibição do usuário (``None`` para anônimo)."""
    return s_global.dados_usuario(_usuario(context))


@register.simple_tag(takes_context=True)
def v8_dados_globais(context):
    """Emite ``<script id="v8-global" type="application/json">``."""
    dados = s_global.dados_globais(
        _usuario(context),
        zona=_dados_v8(context).get("zona"),
        preferencias=_preferencias(context),
    )
    return json_script(dados, ID_DADOS_GLOBAIS)


@register.simple_tag(takes_context=True)
def v8_mensagens(context):
    """Emite ``<script id="v8-messages" type="application/json">``."""
    mensagens = [
        {"nivel": mensagem.level_tag, "texto": str(mensagem)}
        for mensagem in context.get("messages") or ()
    ]
    return json_script(mensagens, ID_MENSAGENS)


@register.simple_tag
def v8_menu_versao():
    """Versão do menu, para a chave de cache."""
    return s_menu.VERSAO_MENU


@register.simple_tag(takes_context=True)
def v8_menu_chave(context):
    """Resumo das permissões do usuário, para a chave de cache do menu."""
    return s_global.hash_permissoes(_usuario(context))


# Atributo da requisição que guarda a parte da chave da fonte: calculada uma vez, serve ao
# menu principal e ao painel de Acesso à Informação (docs/specs/cms/acesso-informacao.md,
# CMS-AIN-051).
_CHAVE_DA_FONTE = "_v8_chave_da_fonte"


@register.simple_tag(takes_context=True)
def v8_menu_fonte(context, contexto=s_global.CONTEXTO_PRINCIPAL):
    """A parte da chave de cache que a fonte do menu principal informa; vazia nos
    outros contextos (docs/specs/cms/menu-do-site.md, CMS-MEN-020)."""
    if (contexto or s_global.CONTEXTO_PRINCIPAL) != s_global.CONTEXTO_PRINCIPAL:
        return ""
    request = context.get("request")
    guardada = getattr(request, _CHAVE_DA_FONTE, None)
    if guardada is None:
        guardada = s_menu.PortaDeMenu.chave(_usuario(context))
        if request is not None:
            setattr(request, _CHAVE_DA_FONTE, guardada)
    return guardada


@register.simple_tag(takes_context=True)
def v8_painel_acesso(context):
    """O painel de Acesso à Informação da faixa da marca, da porta de menu; vazio sem
    fonte ou na falha dela (docs/specs/cms/acesso-informacao.md, CMS-AIN-030 e 031)."""
    return s_menu.PortaDeMenu.painel(_usuario(context))


@register.simple_tag(takes_context=True)
def v8_menu(context, contexto=s_global.CONTEXTO_PRINCIPAL):
    """Árvore do menu do contexto visível ao usuário, com o item ativo de
    ``v8.menu_ativo``."""
    return s_menu.menu_para(
        _usuario(context),
        _dados_v8(context).get("menu_ativo"),
        contexto or s_global.CONTEXTO_PRINCIPAL,
    )


@register.simple_tag(takes_context=True)
def v8_menu_lateral(context):
    """Menu da sidebar: ``{"contexto", "titulo"}`` do ``v8.contexto`` da página, se ele
    tem árvore com item visível ao usuário, senão vazio, e a página fica sem barra
    lateral (V8-SHELL-005 e 007). O principal e o do usuário não vão à sidebar."""
    contexto = _dados_v8(context).get("contexto")
    if contexto in (None, "", s_global.CONTEXTO_PRINCIPAL, s_global.CONTEXTO_USUARIO):
        return ""
    menus = s_menu.MenuVisivel(s_menu.MENUS, s_menu.TITULOS)
    if not menus.tem_itens(_usuario(context), contexto):
        return ""
    return {"contexto": contexto, "titulo": menus.titulo(contexto)}


@register.filter
def v8_primeiro_nome(nome):
    """Primeira palavra do nome de exibição, para o gatilho do menu do usuário
    (V8-SHELL-024)."""
    palavras = str(nome or "").split()
    return palavras[0] if palavras else ""


@register.filter
def v8_alerta(nivel):
    """Modificador de ``v8-alerta`` para o nível de uma mensagem do Django."""
    return _ALERTAS.get(nivel, "info")


@register.filter
def v8_data(valor):
    """Data ISO (``AAAA-MM-DD``) no formato ``DD/MM/AAAA``."""
    try:
        return date.fromisoformat(str(valor)).strftime("%d/%m/%Y")
    except ValueError:
        return valor


def _proximo_id_ilha(context):
    """Id único na renderização da página para o JSON de props de uma ilha.

    O contador fica no escopo do template mais externo do ``render_context``.
    Cada ``{% include %}` abre um escopo próprio, que não serviria: ilhas em
    includes diferentes repetiriam o id.

    ``v8_ilha_prefixo``, informado pelas views de fragmento, diferencia os ids
    de um fragmento dos da página em que ele é inserido.
    """
    escopos = context.render_context.dicts
    contador = next(
        (e[_CHAVE_CONTADOR_ILHAS] for e in escopos if _CHAVE_CONTADOR_ILHAS in e),
        None,
    )
    if contador is None:
        contador = itertools.count(1)
        escopo = escopos[1] if len(escopos) > 1 else escopos[-1]
        escopo[_CHAVE_CONTADOR_ILHAS] = contador
    prefixo = context.get("v8_ilha_prefixo")
    partes = [PREFIXO_ID_ILHA] + ([str(prefixo)] if prefixo else [])
    return "-".join(partes + [str(next(contador))])


class IlhaNode(template.Node):
    def __init__(self, nome, props, nodelist):
        self.nome = nome
        self.props = props
        self.nodelist = nodelist

    def render(self, context):
        nome = self.nome.resolve(context)
        props = (
            self.props.resolve(context, ignore_failures=True)
            if self.props is not None
            else None
        )
        if props is None:
            return format_html(
                '<div data-vue-island="{}">{}</div>',
                nome,
                self.nodelist.render(context),
            )
        id_props = _proximo_id_ilha(context)
        return format_html(
            '{}<div data-vue-island="{}" data-props-id="{}">{}</div>',
            json_script(props, id_props),
            nome,
            id_props,
            self.nodelist.render(context),
        )


@register.tag("v8_island")
def v8_island(parser, token):
    """``{% v8_island "nome" props %}...{% endv8_island %}``

    Emite o elemento da ilha com o conteúdo do bloco como HTML de espera. Com
    ``props``, emite antes o ``json_script`` delas e o aponta em
    ``data-props-id``.
    """
    partes = token.split_contents()
    if len(partes) not in (2, 3):
        raise template.TemplateSyntaxError(
            "Uso: {% v8_island nome [props] %}...{% endv8_island %}"
        )
    nome = parser.compile_filter(partes[1])
    props = parser.compile_filter(partes[2]) if len(partes) == 3 else None
    nodelist = parser.parse(("endv8_island",))
    parser.delete_first_token()
    return IlhaNode(nome, props, nodelist)


@register.simple_tag(takes_context=True)
def v8_portal_pode_ativar(context):
    """Diz se o usuário pode ligar o v8 na raiz do portal (docs/specs/v8/portal.md)."""
    return s_portal.pode_ativar(_usuario(context))


@register.simple_tag(takes_context=True)
def v8_portal_ativo(context):
    """Diz se a requisição está com o v8 ligado na raiz do portal."""
    return bool(getattr(context.get("request"), "v8_portal", False))


@register.inclusion_tag("v8/partials/avatar.html")
def v8_avatar(
    nome="", imagem="", tamanho="md", decorativo=False, contorno=False, adiado=True
):
    """Avatar de pessoa (docs/specs/v8/avatar.md): a mesma marcação do componente
    ``Avatar`` do Vue. ``imagem`` vem de uma fonte de ``s_avatar``, nunca do template.
    """
    return {
        "avatar": AvatarNaTela.de(
            nome,
            imagem,
            tamanho,
            decorativo=bool(decorativo),
            contorno=bool(contorno),
            adiado=bool(adiado),
        )
    }


@register.inclusion_tag("v8/partials/icone_fa.html")
def v8_fa(icone, rotulo=""):
    """Ícone do Font Awesome como SVG no HTML (docs/specs/v8/fontawesome.md). Recebe o
    texto gravado (``fa-solid fa-gear``, ``fas fa-at``, ``fa-info``) ou o ícone já
    resolvido pelo serviço; nome desconhecido não desenha nada."""
    if not isinstance(icone, IconePronto):
        icone = IconesFontAwesome().icone(icone) if icone else None
    return {"icone": icone, "rotulo": rotulo}


@register.simple_tag
def v8_imagem(caminho):
    """Endereço de uma imagem fixa do frontend, relativa a ``imgs/`` (V8-TPL-035)."""
    return ImagensDoV8.from_settings().endereco(caminho)
