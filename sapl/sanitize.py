"""
https://github.com/interlegis/sapl/commit/37a248c63d3e7d453d644c39ffe61fddbb5e3b9b

Sanitização de HTML/JavaScript nos campos de texto livre do SAPL.

Módulo sem dependências internas do SAPL de propósito: é importado por
``sapl.crispy_layout_mixin``, ``sapl.base.receivers`` e pelos templatetags,
e ``sapl.utils`` já importa ``sapl.crispy_layout_mixin``.

Duas políticas:

* ``plain`` — remove toda a marcação e guarda texto puro, com as entidades
  já decodificadas: o escape fica por conta da renderização. É o padrão para
  qualquer ``TextField``.
* ``rich`` — allowlist para os campos editados via TinyMCE, que contêm HTML
  legítimo (negrito, listas, tabelas e links).

Uma terceira, a ``EmbedPolicy``, vale só para o campo que guarda o código de
incorporação colado pela redação (parte de vídeo ou de áudio do CMS): é a
``rich`` acrescida do <iframe>, de qualquer origem.

A ``rich`` é idempotente, o que permite aplicá-la tanto no ``pre_save`` quanto
na renderização. A ``plain`` só não é idempotente para texto que seja HTML
codificado em entidades (``&lt;b&gt;``): a primeira passada decodifica, a
segunda remove a tag. Na renderização, campos ``plain`` são escapados em vez
de re-sanitizados.
"""

import html
import re
from html.parser import HTMLParser

import nh3

SANITIZE_RICH_TAGS = {
    "p",
    "br",
    "hr",
    "div",
    "span",
    "b",
    "strong",
    "i",
    "em",
    "u",
    "s",
    "strike",
    "sub",
    "sup",
    "ul",
    "ol",
    "li",
    "dl",
    "dt",
    "dd",
    "blockquote",
    "pre",
    "code",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "table",
    "thead",
    "tbody",
    "tfoot",
    "tr",
    "th",
    "td",
    "caption",
    "col",
    "colgroup",
    "a",
    "img",
}

# 'style' mantém o alinhamento produzido pelos botões do TinyMCE;
# 'target' mantém o "abrir em nova aba" dos links já cadastrados.
# 'rel' não pode entrar aqui: o nh3 aborta se a tag 'a' declarar 'rel'
# ao mesmo tempo em que link_rel está definido — ele mesmo escreve o atributo.
SANITIZE_RICH_ATTRS = {
    "*": {"style", "class", "align", "title", "dir", "lang"},
    "a": {"href", "target", "name"},
    "img": {"src", "alt", "width", "height"},
    "td": {"colspan", "rowspan", "headers"},
    "th": {"colspan", "rowspan", "scope", "headers"},
    "col": {"span"},
    "colgroup": {"span"},
    "table": {"border", "cellpadding", "cellspacing", "summary"},
}

SANITIZE_URL_SCHEMES = {"http", "https", "mailto", "tel"}

# O conteúdo destas tags é descartado junto com a tag. Sem isso o texto de
# dentro de um <script> sobreviveria como texto solto.
SANITIZE_CLEAN_CONTENT_TAGS = {"script", "style"}

# Campos que guardam HTML legítimo, indexados por '<app_label>.<Model>'.
# Os de sessao e compilacao.Dispositivo são editados no TinyMCE; os de
# compilacao.TipoDispositivo são fragmentos de template configurados por
# administradores.
RICH_TEXT_FIELDS = {
    "base.CasaLegislativa": {"informacao_geral"},
    "norma.NormaRelacionada": {"resumo"},
    "materia.MateriaLegislativa": {"ementa"},
    "materia.DocumentoAcessorio": {"ementa"},
    "protocoloadm.DocumentoAdministrativo": {"assunto"},
    "parlamentares.Legislatura": {"observacao"},
    "parlamentares.Parlamentar": {"biografia"},
    "sessao.ExpedienteSessao": {"conteudo"},
    "sessao.OcorrenciaSessao": {"conteudo"},
    "sessao.ConsideracoesFinais": {"conteudo"},
    "compilacao.Dispositivo": {"texto", "texto_atualizador"},
    "compilacao.TipoDispositivo": {
        "rotulo_prefixo_html",
        "rotulo_sufixo_html",
        "texto_prefixo_html",
        "texto_sufixo_html",
        "nota_automatica_prefixo_html",
        "nota_automatica_sufixo_html",
    },
    "sigad.Classe": {
        "subtitle",
        "descricao",
    },
    "search.Embedding": {"chunk"},
    "sigad.Documento": {"subtitle", "descricao", "texto"},
    # cms: o serviço saneia pela política do app, mais estreita; aqui os campos só deixam
    # de perder a marcação no sinal global (docs/specs/cms/fundacao.md, CMS-FUN-044).
    "cms.Secao": {"descricao"},
    "cms.Pagina": {"descricao"},
    "cms.Bloco": {"descricao", "texto"},
    "cms.Midia": {"descricao"},
    "cms.Atalho": {"subtitulo", "descricao"},
    "cms.Album": {"descricao"},
    "cms.ItemDeGaleria": {"descricao"},
}

# Campos que não devem ser tocados em hipótese alguma.
SANITIZE_EXEMPT_FIELDS = {
    # xml é XML fornecido pela equipe do LexML; já é escapado em pretty_xml
    "lexml.LexmlProvedor": {"xml"},
    # rodape_global é interpolado dentro de um content: de CSS
    "compilacao.TipoTextoArticulado": {"rodape_global"},
}


# Campos que guardam o código de incorporação que a redação cola (player de
# vídeo ou de áudio, mapa, formulário). Só neles, e só quando o atributo do
# registro tem um dos valores listados, o <iframe> é aceito, de qualquer
# origem. Os números são os tipos de parte de vídeo e de áudio do CMS
# (TPD_VIDEO e TPD_AUDIO de cmj.sigad.models.CMSMixin): este módulo não
# importa models, e um teste confere que os valores continuam iguais.
EMBED_TEXT_FIELDS = {
    "sigad.Documento": {"texto": ("tipo", frozenset({800, 850}))},
}

# Atributos do <iframe> que a incorporação usa. Ficam de fora os que executam
# código na página do portal: ``srcdoc`` e os manipuladores de evento.
EMBED_IFRAME_ATTRS = frozenset(
    {
        "src",
        "width",
        "height",
        "frameborder",
        "allow",
        "allowfullscreen",
        "referrerpolicy",
        "scrolling",
        "marginheight",
        "marginwidth",
        "loading",
        "sandbox",
    }
)


def model_key(model):
    return "{}.{}".format(model._meta.app_label, model.__name__)


class EmbedPolicy:
    """Política dos campos que guardam código de incorporação.

    Strategy escolhida por ``sanitize_field`` no lugar da ``rich``. Aplica a
    mesma allowlist, acrescida do <iframe>, sem restrição de origem. O
    endereço passa pela mesma regra de esquemas dos links (``javascript:`` e
    ``data:`` são descartados), o <iframe> que fica sem endereço é removido e
    o que vier escrito dentro de um <iframe> é descartado. É idempotente,
    como a ``rich``.
    """

    # A saída do nh3 é HTML serializado: atributos sempre entre aspas duplas,
    # com as aspas do valor escapadas. Por isso a expressão separa os
    # atributos sem ambiguidade. O conteúdo do <iframe> é texto cru e termina
    # no primeiro </iframe>.
    _IFRAME = re.compile(
        r'<iframe((?:\s+[^\s=>"]+(?:="[^"]*")?)*)\s*>.*?</iframe>', re.DOTALL
    )
    _SRC = re.compile(r'\ssrc="[^"]+"')

    def __init__(self, fields, iframe_attrs):
        self.fields = fields
        self.iframe_attrs = frozenset(iframe_attrs)

    def applies_to(self, instance, fieldname):
        """Indica se o campo deste registro guarda código de incorporação."""
        if instance is None:
            return False
        rule = self.fields.get(model_key(type(instance)), {}).get(fieldname)
        if not rule:
            return False
        attribute, values = rule
        return getattr(instance, attribute, None) in values

    def clean(self, value):
        if not value:
            return value

        cleaned = nh3.clean(
            str(value),
            tags=SANITIZE_RICH_TAGS | {"iframe"},
            attributes={**SANITIZE_RICH_ATTRS, "iframe": set(self.iframe_attrs)},
            url_schemes=SANITIZE_URL_SCHEMES,
            clean_content_tags=SANITIZE_CLEAN_CONTENT_TAGS,
            link_rel="noopener noreferrer",
            strip_comments=True,
        )
        return self._IFRAME.sub(self._keep_only_with_src, cleaned)

    def _keep_only_with_src(self, match):
        attributes = match.group(1)
        if not self._SRC.search(attributes):
            return ""
        return "<iframe{}></iframe>".format(attributes)


EMBED_POLICY = EmbedPolicy(EMBED_TEXT_FIELDS, EMBED_IFRAME_ATTRS)


def sanitize_scope(model, fieldname):
    """Retorna 'exempt', 'rich' ou 'plain' para um campo de um modelo."""
    key = model_key(model)
    if fieldname in SANITIZE_EXEMPT_FIELDS.get(key, ()):
        return "exempt"
    if fieldname in RICH_TEXT_FIELDS.get(key, ()):
        return "rich"
    return "plain"


def sanitize_html(value, rich=False):
    """Remove HTML/JavaScript perigoso de ``value``.

    Com ``rich=False`` toda a marcação é removida e apenas o texto sobra,
    sem escape: ``&`` continua ``&``.
    Com ``rich=True`` aplica-se a allowlist: links são preservados, mas
    esquemas de URL fora de SANITIZE_URL_SCHEMES (javascript:, data:) e
    manipuladores de evento (onclick, onerror) são descartados.
    """
    if not value:
        return value

    if not isinstance(value, str):
        value = str(value)

    if rich:
        return nh3.clean(
            value,
            tags=SANITIZE_RICH_TAGS,
            attributes=SANITIZE_RICH_ATTRS,
            url_schemes=SANITIZE_URL_SCHEMES,
            clean_content_tags=SANITIZE_CLEAN_CONTENT_TAGS,
            link_rel="noopener noreferrer",
            strip_comments=True,
        )

    return html.unescape(
        nh3.clean(
            value,
            tags=set(),
            attributes={},
            clean_content_tags=SANITIZE_CLEAN_CONTENT_TAGS,
            link_rel=None,
            strip_comments=True,
        )
    )


def sanitize_field(model, fieldname, value, instance=None):
    """Sanitiza ``value`` conforme a política do campo.

    Campos isentos atravessam sem modificação. Com ``instance``, o campo que
    guarda código de incorporação naquele registro usa a ``EMBED_POLICY``.
    """
    scope = sanitize_scope(model, fieldname)
    if scope == "exempt":
        return value
    if scope == "rich" and EMBED_POLICY.applies_to(instance, fieldname):
        return EMBED_POLICY.clean(value)
    return sanitize_html(value, rich=(scope == "rich"))


_VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


class _BalanceChecker(HTMLParser):

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.balanced = True

    def handle_starttag(self, tag, attrs):
        if tag not in _VOID_TAGS:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag in _VOID_TAGS:
            return
        if not self.stack or self.stack.pop() != tag:
            self.balanced = False


def html_fragment_is_balanced(value):
    """Indica se toda tag aberta em ``value`` é fechada nele mesmo.

    Fragmentos desbalanceados (``<span>`` num campo, ``</span>`` em outro)
    são reescritos pela sanitização ``rich``, que fecha ou descarta as tags.
    """
    checker = _BalanceChecker()
    checker.feed(value)
    checker.close()
    return checker.balanced and not checker.stack
