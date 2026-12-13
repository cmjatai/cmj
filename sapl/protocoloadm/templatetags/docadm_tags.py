from django import template

from sapl.protocoloadm.services.s_exibicao import MarcacaoPermitida, TrechoEncontrado

register = template.Library()


@register.filter
def assunto_seguro(texto):
    """Assunto do documento com a marcação permitida (PADM-PSQ-073)."""
    return MarcacaoPermitida().limpar(texto)


@register.filter
def trecho_encontrado(texto):
    """Trecho do arquivo com as palavras achadas em destaque (PADM-PSQ-059)."""
    return TrechoEncontrado(texto).html()
