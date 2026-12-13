"""Serviço do documento administrativo: quem alcança um documento e o que entra no ZIP de um
processo (docs/specs/protocoloadm/acesso-documentos.md).

- ``AcessoAosDocumentos`` (Value Object): as áreas de trabalho que um usuário alcança.
- ``ArquivosDoProcesso`` (Specification): os registros cujos arquivos entram numa parte do
  ZIP de um documento, para o operador da área ou para quem chega pelo link.
- ``ContagemDePaginas`` (Gateway) e ``CodigoDoLink`` (Value Object): a contagem de páginas
  do arquivo, feita na gravação, e o código do link de compartilhamento.
- ``EpigrafePadrao`` (Factory): a epígrafe do documento gravado sem uma.
- ``DocumentoAdministrativoService`` (serviço do model, contrato de
  docs/specs/servico/contrato.md): o ``visiveis`` que as telas, a API e a Pesquisa Textual
  consultam.

Este módulo é importado pelo ``models.py`` do app: os models são alcançados por
``self.model`` e pelas relações, nunca por import direto.
"""

import re
import secrets

from cmj.core.models import AreaTrabalho
from cmj.core.services.s_model import CmjServicoDoModel


class AcessoAosDocumentos:
    """Áreas de trabalho cujos documentos um usuário alcança (PADM-ACS-038).

    Qualquer pessoa alcança as áreas públicas ativas. O operador, que é o usuário ligado a
    uma área e com a permissão de listar documento administrativo, alcança também a dele.
    """

    PERMISSAO_DO_OPERADOR = "protocoloadm.list_documentoadministrativo"

    def __init__(self, areas_publicas, areas_do_operador):
        self.areas_publicas = frozenset(areas_publicas)
        self.areas_do_operador = frozenset(areas_do_operador)

    @classmethod
    def de(cls, usuario):
        """O acesso do usuário, lido do banco a cada chamada: nada fica guardado no
        objeto de usuário, que pode viver mais que uma requisição."""
        if usuario is None or not usuario.is_authenticated:
            return cls(cls.ids_das_publicas(), ())
        return cls(cls.ids_das_publicas(), cls.ids_do_operador(usuario))

    @staticmethod
    def ids_das_publicas():
        return AreaTrabalho.objects.areatrabalho_publica().values_list("id", flat=True)

    @classmethod
    def ids_do_operador(cls, usuario):
        if not usuario.has_perm(cls.PERMISSAO_DO_OPERADOR):
            return ()
        return AreaTrabalho.objects.filter(operadores=usuario).values_list(
            "id", flat=True
        )

    @property
    def operador(self):
        return bool(self.areas_do_operador)

    @property
    def areas(self):
        return self.areas_publicas | self.areas_do_operador

    def alcanca(self, area_id):
        return area_id in self.areas

    def opera(self, area_id):
        return area_id in self.areas_do_operador

    def filtrar(self, queryset, caminho_da_area="workspace"):
        """Restringe o queryset às áreas alcançadas; ``caminho_da_area`` é o caminho do
        model do queryset até a área de trabalho do documento."""
        return queryset.filter(**{f"{caminho_da_area}__in": self.areas})


class ArquivosDoProcesso:
    """Registros cujos arquivos entram numa parte do ZIP de um documento (PADM-ACS-043).

    As partes vêm de ``metadata["zipfile"]``, refeito a cada gravação do documento. O
    operador da área recebe tudo. Quem chega pelo link de compartilhamento recebe o arquivo
    do documento compartilhado e, de dentro dele, só o que está marcado como "Público":
    o que fica dentro de um documento não público também sai.
    """

    def __init__(self, documento, parte, so_publicos):
        self.documento = documento
        self.so_publicos = so_publicos
        self.ids = (documento.metadata or {}).get("zipfile", {})[parte]

    def permitidos(self):
        """Ids dos documentos que o link alcança: o compartilhado e os "Público" ligados a
        ele por uma cadeia só de documentos "Público"."""
        publico = self.documento.STATUS_DOC_ADM_PUBLICO
        permitidos = {self.documento.pk}
        fronteira = [self.documento.pk]
        vinculo = self.documento.documento_principal_set.model
        while fronteira:
            filhos = set(
                vinculo.objects.filter(
                    documento_principal_id__in=fronteira,
                    documento_anexado__visibilidade=publico,
                ).values_list("documento_anexado_id", flat=True)
            )
            fronteira = list(filhos - permitidos)
            permitidos |= filhos
        return permitidos

    def documentos(self):
        ids = set(self.ids.get("da", []))
        if self.so_publicos:
            ids &= self.permitidos()
        return type(self.documento).objects.filter(id__in=ids).order_by("id")

    def acessorios(self):
        acessorio = self.documento.documentoacessorioadministrativo_set.model
        queryset = acessorio.objects.filter(id__in=self.ids.get("daa", []))
        if self.so_publicos:
            queryset = queryset.filter(documento_id__in=self.permitidos())
        return queryset.order_by("id")

    def materias(self):
        materia = type(self.documento)._meta.get_field("materia").related_model
        queryset = materia.objects.filter(id__in=self.ids.get("ml", []))
        if self.so_publicos:
            queryset = queryset.filter(
                documentoadministrativo_set__in=self.permitidos()
            ).distinct()
        return queryset.order_by("id")


class ContagemDePaginas:
    """Quantidade de páginas do arquivo de um documento, lida do próprio arquivo
    (PADM-PSQ-078). É chamada na gravação do documento, nunca na exibição."""

    SEM_CONTAGEM = 0
    ILEGIVEL = -1

    def contar(self, arquivo):
        """Páginas de um PDF; ``SEM_CONTAGEM`` para outro tipo de arquivo e ``ILEGIVEL``
        para o PDF que não abre."""
        if not arquivo or not str(arquivo.name).lower().endswith(".pdf"):
            return self.SEM_CONTAGEM
        try:
            import pymupdf

            with pymupdf.open(arquivo.path) as pdf:
                return pdf.page_count or self.ILEGIVEL
        except Exception:
            return self.ILEGIVEL


class EpigrafePadrao:
    """Epígrafe do documento que não recebeu uma: a descrição do tipo com o número e o
    ano do registro (PADM-PSQ-079). A pesquisa procura a numeração na epígrafe, então
    todo documento tem de ter uma, e a que o sistema escreveu acompanha o registro."""

    FORMATO = "%(tipo)s nº %(numero)s/%(ano)s"
    FORMA = re.compile(r".+ nº \d+/\d{4}")
    CAMPOS_DE_ORIGEM = ("tipo", "numero", "ano", "epigrafe")

    def de(self, documento):
        return self.FORMATO % {
            "tipo": documento.tipo.descricao,
            "numero": documento.numero,
            "ano": documento.ano,
        }

    def era_a_gravada(self, documento):
        """A epígrafe do registro, como está gravada, é a padrão dos valores gravados, e
        o documento em mãos não a trocou: foi o sistema que a escreveu."""
        gravado = (
            type(documento)
            .objects.filter(pk=documento.pk)
            .values("tipo__descricao", "numero", "ano", "epigrafe")
            .first()
        )
        if not gravado or gravado["epigrafe"] != documento.epigrafe:
            return False
        return gravado["epigrafe"] == self.FORMATO % {
            "tipo": gravado["tipo__descricao"],
            "numero": gravado["numero"],
            "ano": gravado["ano"],
        }

    def acertar(self, documento, campos_gravados=None):
        """Antes da gravação: dá a epígrafe padrão ao documento que está sem epígrafe, e
        refaz a padrão quando o tipo, o número ou o ano do registro mudam. A epígrafe
        escrita por alguém não é tocada. Devolve os campos a gravar, com a epígrafe
        quando a gravação é parcial."""
        if not documento.tipo_id:
            return campos_gravados
        atual = (documento.epigrafe or "").strip()
        if atual:
            parcial = campos_gravados is not None and not (
                set(campos_gravados) & set(self.CAMPOS_DE_ORIGEM)
            )
            if (
                parcial
                or not documento.pk
                or not self.FORMA.fullmatch(atual)
                or atual == self.de(documento)
                or not self.era_a_gravada(documento)
            ):
                return campos_gravados
        documento.epigrafe = self.de(documento)
        if campos_gravados is not None and "epigrafe" not in campos_gravados:
            campos_gravados = [*campos_gravados, "epigrafe"]
        return campos_gravados


class CodigoDoLink:
    """Código do link de compartilhamento: 32 caracteres hexadecimais aleatórios,
    comparados em tempo constante (PADM-ACS-049)."""

    BYTES = 16

    def novo(self):
        return secrets.token_hex(self.BYTES)

    def confere(self, informado, gravado):
        if not informado or not gravado:
            return False
        return secrets.compare_digest(str(informado), str(gravado))


class DocumentoAdministrativoService(CmjServicoDoModel):
    """Regra de acesso aos documentos administrativos, num lugar só (PADM-ACS-039)."""

    def acesso(self, usuario):
        return AcessoAosDocumentos.de(usuario)

    def visiveis(self, usuario, queryset):
        return self.acesso(usuario).filtrar(queryset)

    def visiveis_pelo_documento(self, usuario, queryset, caminho_do_documento):
        """O mesmo recorte para os models ligados ao documento (anexação, tramitação,
        acessório, vínculo com matéria): ``caminho_do_documento`` leva do model ao
        documento."""
        return self.acesso(usuario).filtrar(
            queryset, f"{caminho_do_documento}__workspace"
        )

    def alcanca(self, usuario, documento):
        return self.acesso(usuario).alcanca(documento.workspace_id)

    def opera(self, usuario, documento):
        return self.acesso(usuario).opera(documento.workspace_id)

    def codigo_do_link(self):
        return CodigoDoLink()

    def epigrafe_padrao(self, documento):
        return EpigrafePadrao().de(documento)

    def acertar_epigrafe(self, documento, campos_gravados=None):
        return EpigrafePadrao().acertar(documento, campos_gravados)

    def paginas_do_arquivo(self, documento):
        return ContagemDePaginas().contar(documento.texto_integral)

    def arquivos_do_zip(self, documento, parte, pelo_link):
        return ArquivosDoProcesso(documento, parte, so_publicos=pelo_link)

    def pode_gerar_link(self, usuario, documento):
        """O link é do processo ou da publicação isolada, nunca de um documento que está
        dentro de um processo; exige a permissão individual e que o usuário opere a área
        do documento (PADM-ACS-046)."""
        return (
            usuario.is_authenticated
            and usuario.has_perm(
                "protocoloadm.link_share_create_documentoadministrativo"
            )
            and self.opera(usuario, documento)
            and not documento.documento_anexado_set.exists()
        )
