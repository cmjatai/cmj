"""Política de HTML do cms (docs/specs/cms/fundacao.md, CMS-FUN-010 a 015 e 044).

- ``PoliticaDeHtml`` (Facade sobre ``sapl.sanitize``): os dois modos de saneamento e o
  único ponto do cms que marca um texto como HTML seguro.
- ``RegistroDeCamposDeTexto`` (Registry): diz, por model e campo, se o campo guarda HTML
  ou texto puro.
"""

import re

import nh3
from django.db.models.fields import TextField
from django.utils.safestring import mark_safe

from sapl import sanitize


class PoliticaDeHtml:
    """Saneia o HTML de conteúdo do cms.

    Parte da política de texto rico do projeto e é mais estreita: do estilo embutido fica
    só o alinhamento do texto, e o atributo de classe não é aceito. É idempotente.
    """

    PROPRIEDADES_DE_ESTILO = frozenset({"text-align"})
    ATRIBUTOS_RECUSADOS = frozenset({"class"})
    # A saída do nh3 traz os atributos sempre entre aspas duplas: o estilo que ficou sem
    # nenhuma propriedade aceita sai como ``style=""``.
    _ESTILO_VAZIO = re.compile(r'\sstyle=""')

    def __init__(self, tags, atributos, esquemas, tags_sem_conteudo, propriedades):
        self.tags = frozenset(tags)
        self.atributos = {tag: frozenset(nomes) for tag, nomes in atributos.items()}
        self.esquemas = frozenset(esquemas)
        self.tags_sem_conteudo = frozenset(tags_sem_conteudo)
        self.propriedades = frozenset(propriedades)

    @classmethod
    def from_settings(cls):
        return cls(
            tags=sanitize.SANITIZE_RICH_TAGS,
            atributos={
                tag: set(nomes) - cls.ATRIBUTOS_RECUSADOS
                for tag, nomes in sanitize.SANITIZE_RICH_ATTRS.items()
            },
            esquemas=sanitize.SANITIZE_URL_SCHEMES,
            tags_sem_conteudo=sanitize.SANITIZE_CLEAN_CONTENT_TAGS,
            propriedades=cls.PROPRIEDADES_DE_ESTILO,
        )

    def html(self, valor):
        """HTML saneado: sem script, sem estilo além do alinhamento, sem classe."""
        if not valor:
            return ""
        limpo = nh3.clean(
            str(valor),
            tags=set(self.tags),
            attributes={tag: set(nomes) for tag, nomes in self.atributos.items()},
            url_schemes=set(self.esquemas),
            clean_content_tags=set(self.tags_sem_conteudo),
            filter_style_properties=set(self.propriedades),
            link_rel="noopener noreferrer",
            strip_comments=True,
        )
        return self._ESTILO_VAZIO.sub("", limpo)

    def texto(self, valor):
        """Texto puro, sem marcação nenhuma: o modo dos títulos e dos rótulos."""
        if not valor:
            return ""
        return sanitize.sanitize_html(str(valor), rich=False)

    def seguro(self, valor):
        """HTML de conteúdo pronto para o template. Saneia de novo antes de marcar: o que
        chegou ao banco por fora do serviço não passa (CMS-FUN-014 e 051)."""
        return mark_safe(self.html(valor))


class RegistroDeCamposDeTexto:
    """Diz, por model e campo, se um campo de texto do cms guarda HTML ou texto puro.

    Cada parte que cria um model declara aqui os campos de texto dele. ``pendencias``
    aponta o campo não declarado e o campo de HTML que falta no saneamento global do
    projeto, que sem isso tiraria a marcação dele ao gravar (CMS-FUN-044).
    """

    HTML = "html"
    TEXTO = "texto"

    def __init__(self):
        self.campos = {}

    def declarar(self, chave, html=(), texto=()):
        """``chave`` é ``<app_label>.<Model>``, como no saneamento global."""
        modos = self.campos.setdefault(chave, {})
        modos.update({campo: self.HTML for campo in html})
        modos.update({campo: self.TEXTO for campo in texto})
        return self

    def modo(self, chave, campo):
        return self.campos.get(chave, {}).get(campo)

    def pendencias(self, models, campos_ricos_globais):
        faltas = []
        for model in models:
            chave = sanitize.model_key(model)
            ricos = campos_ricos_globais.get(chave, ())
            for campo in model._meta.fields:
                if not isinstance(campo, TextField):
                    continue
                modo = self.modo(chave, campo.name)
                if modo is None:
                    faltas.append(f"{chave}.{campo.name}: campo de texto não declarado")
                elif modo == self.HTML and campo.name not in ricos:
                    faltas.append(
                        f"{chave}.{campo.name}: falta em sapl.sanitize.RICH_TEXT_FIELDS"
                    )
        return faltas


# Registro do app: cada parte que cria um model acrescenta aqui a declaração dele.
CAMPOS_DE_TEXTO = (
    RegistroDeCamposDeTexto()
    .declarar("cms.Secao", html=("descricao",))
    .declarar("cms.Pagina", html=("descricao",))
    .declarar("cms.Bloco", html=("descricao", "texto"))
    .declarar("cms.Midia", html=("descricao",))
    .declarar("cms.Atalho", html=("subtitulo", "descricao"))
    .declarar("cms.Album", html=("descricao",))
    .declarar("cms.ItemDeGaleria", html=("descricao",))
)
