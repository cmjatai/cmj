"""Tags de template do cms (docs/specs/cms/fundacao.md, CMS-FUN-014)."""

from django import template

from cmj.cms.services.s_html import PoliticaDeHtml

register = template.Library()


@register.simple_tag
def cms_html(valor):
    """HTML de conteúdo do cms, saneado pela política na hora de exibir. É o único
    caminho do HTML de conteúdo até o template."""
    return PoliticaDeHtml.from_settings().seguro(valor)
