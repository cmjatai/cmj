"""Pesquisa de documentos administrativos (docs/specs/protocoloadm/pesquisa-documentos.md).

O resultado é uma lista de raízes: processos e publicações isoladas. Um documento de dentro
de um processo que atende à pesquisa leva ao processo de mais alto nível que o contém.

Peças, cada uma com uma responsabilidade:

- ``CriteriosDaPesquisa`` (Value Object): o que foi pedido, já validado pelo formulário.
- ``ReferenciaNumerica`` (Value Object) e ``InterpreteDeReferencia`` (Interpreter): a
  numeração digitada na caixa única.
- ``IndiceDeTexto`` (Gateway) e ``IndiceDeTextoNulo`` (Null Object): o conteúdo dos
  arquivos, no Solr.
- ``ArvoreDosProcessos`` (Repository): de cada documento à raiz que o contém.
- ``FiltrosDaPesquisa`` (Specification): as condições conferidas em cada documento.
- ``OrdenacaoDaPesquisa`` (Strategy): a ordem das raízes.
- ``RaizEncontrada`` e ``ResultadoDaPesquisa`` (Value Objects): o que a pesquisa devolve.
- ``PesquisaDeDocumentos`` (Facade): junta acesso, critérios, texto, filtros e ordem.
- ``PaginaDaPesquisa`` (Builder): os registros de uma página, em número fixo de consultas.

Este módulo não é importado pelo ``models.py`` do app, e pode importar os models.
"""

import logging
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from django.conf import settings
from django.db import connection
from django.db.models import Case, IntegerField, Q, TextField, Value, When
from django.db.models.functions import Concat
from django.utils import timezone

from sapl.protocoloadm.models import (
    Anexado,
    DocumentoAdministrativo,
    StatusTramitacaoAdministrativo,
    TipoDocumentoAdministrativo,
    TramitacaoAdministrativo,
)

logger = logging.getLogger(__name__)


class TextoDeBusca:
    """Normalização do que o usuário digita (PADM-PSQ-056)."""

    @staticmethod
    def sem_acento(texto):
        decomposto = unicodedata.normalize("NFD", str(texto or ""))
        return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")


@dataclass(frozen=True)
class CriteriosDaPesquisa:
    """O que foi pedido à pesquisa. Os valores chegam validados pelo formulário."""

    q: str = ""
    ano: Optional[int] = None
    processo: Optional[int] = None
    documento: Optional[int] = None
    grupo: Optional[int] = None
    data_inicial: Optional[date] = None
    data_final: Optional[date] = None
    vencimento_inicial: Optional[date] = None
    vencimento_final: Optional[date] = None
    dv: str = ""
    situacao: Optional[int] = None
    localizacao: Optional[int] = None
    interessado: str = ""
    protocolo: Optional[int] = None
    numero_externo: Optional[int] = None
    assinatura: str = ""
    ordem: str = ""
    area_publica: bool = False

    CAMPOS_DO_DOCUMENTO = (
        "q",
        "ano",
        "documento",
        "data_inicial",
        "data_final",
        "vencimento_inicial",
        "vencimento_final",
        "dv",
        "situacao",
        "localizacao",
        "interessado",
        "protocolo",
        "numero_externo",
        "assinatura",
    )

    @property
    def olha_documentos(self):
        """A pesquisa confere alguma coisa em cada documento, e não só na raiz."""
        return any(
            getattr(self, campo) not in (None, "") for campo in self.CAMPOS_DO_DOCUMENTO
        )

    @property
    def por_vencimento(self):
        return bool(self.vencimento_inicial or self.vencimento_final or self.dv)


@dataclass(frozen=True)
class ReferenciaNumerica:
    """Numeração lida na caixa única: o número e, quando veio, o ano.

    É procurada no que está escrito no documento, a epígrafe e, com ano, o assunto: o
    campo ``numero`` do registro não entra na busca (PADM-PSQ-057)."""

    numero: int
    ano: Optional[int] = None

    def padrao_da_citacao(self):
        """Expressão regular da citação no texto, sem contar zeros à esquerda."""
        if self.ano:
            return r"(^|[^0-9])0*%d ?/ ?%d([^0-9]|$)" % (self.numero, self.ano)
        return r"(^|[^0-9/])0*%d([^0-9]|$)" % self.numero

    def na_epigrafe(self):
        return Q(epigrafe__iregex=self.padrao_da_citacao())

    def no_assunto(self):
        """Só a numeração com ano é procurada no assunto: um número sozinho, ali,
        traria texto demais."""
        if not self.ano:
            return Q(pk__in=[])
        return Q(assunto__iregex=self.padrao_da_citacao())


class InterpreteDeReferencia:
    """Separa, no texto da caixa única, a numeração das palavras (PADM-PSQ-057).

    "N/AAAA" é número e ano; um número sozinho é só o número. Zeros à esquerda não
    contam. A sigla ou o nome do tipo que acompanha o número continua sendo palavra, e é
    procurada como as demais.
    """

    MARCA_DE_NUMERO = re.compile(r"\bn[º°]\.?\s*(?=\d)|\bn\.\s*(?=\d)", re.I)
    NUMERO_E_ANO = re.compile(r"^(\d{1,7})/(\d{4})$")
    NUMERO = re.compile(r"^\d{1,7}$")

    def ler(self, texto):
        texto = self.MARCA_DE_NUMERO.sub(" ", str(texto or ""))
        texto = re.sub(r"\s*/\s*", "/", texto)
        referencias, palavras = [], []
        for termo in texto.split():
            termo = termo.strip(".,;:()[]\"'")
            if not termo:
                continue
            com_ano = self.NUMERO_E_ANO.match(termo)
            if com_ano:
                referencias.append(
                    ReferenciaNumerica(int(com_ano.group(1)), int(com_ano.group(2)))
                )
            elif self.NUMERO.match(termo):
                referencias.append(ReferenciaNumerica(int(termo)))
            else:
                palavras.append(termo)
        return referencias, palavras


class IndiceIndisponivel(Exception):
    """O índice de texto não respondeu."""


class IndiceDeTexto:
    """Conteúdo dos arquivos no Solr (PADM-PSQ-058 e 059).

    Fala direto com o Solr, pelo cliente do Haystack: uma requisição só com os ids, por
    relevância, e outra com os trechos dos documentos de uma página. A consulta leva só as
    palavras digitadas, sem a sintaxe do Solr, e é restrita às áreas da pesquisa.
    """

    LIMITE = 2000
    TEMPO_LIMITE = 5
    SINTAXE = re.compile(r'[+\-&|!(){}\[\]^"~*?:\\/]')
    MODELO = "protocoloadm.documentoadministrativo"

    def __init__(self, cliente):
        self.cliente = cliente

    @classmethod
    def from_settings(cls):
        import pysolr

        conexao = settings.HAYSTACK_CONNECTIONS["default"]
        return cls(
            pysolr.Solr(
                conexao["URL"],
                timeout=cls.TEMPO_LIMITE,
                **conexao.get("KWARGS", {}),
            )
        )

    def consulta(self, texto):
        """Só as palavras, em minúsculas: sem a sintaxe do Solr nem os operadores
        ``AND``, ``OR`` e ``NOT``, que só valem em maiúsculas."""
        return " ".join(self.SINTAXE.sub(" ", str(texto or "")).lower().split())

    def filtros(self, areas):
        areas = " OR ".join(str(int(a)) for a in sorted(areas))
        return [f"django_ct:{self.MODELO}", f"at:({areas})"]

    def buscar(self, consulta, **parametros):
        try:
            return self.cliente.search(
                consulta,
                **{"defType": "edismax", "qf": "text", "q.op": "AND", **parametros},
            )
        except Exception as erro:
            logger.warning("Índice de texto indisponível: %s", erro)
            raise IndiceIndisponivel() from erro

    def ids(self, texto, areas):
        """Ids dos documentos que têm as palavras, do mais para o menos relevante."""
        consulta = self.consulta(texto)
        if not consulta or not areas:
            return []
        resposta = self.buscar(
            consulta, fq=self.filtros(areas), fl="django_id", rows=self.LIMITE
        )
        return [int(doc["django_id"]) for doc in resposta]

    def trechos(self, texto, ids):
        """Trecho do arquivo com as palavras, por id de documento."""
        consulta = self.consulta(texto)
        if not consulta or not ids:
            return {}
        escolhidos = " OR ".join(str(int(i)) for i in ids)
        resposta = self.buscar(
            consulta,
            fq=[f"django_ct:{self.MODELO}", f"django_id:({escolhidos})"],
            fl="django_id,id",
            rows=len(ids),
            **{
                "hl": "true",
                "hl.fl": "text",
                "hl.fragsize": 240,
                "hl.snippets": 1,
                "hl.simple.pre": "[[",
                "hl.simple.post": "]]",
            },
        )
        trechos = {}
        for doc in resposta:
            partes = resposta.highlighting.get(doc["id"], {}).get("text") or []
            if partes:
                trechos[int(doc["django_id"])] = " ".join(partes[0].split())
        return trechos


class IndiceDeTextoNulo:
    """Pesquisa sem índice de texto: só o banco responde."""

    def ids(self, texto, areas):
        return []

    def trechos(self, texto, ids):
        return {}


class ArvoreDosProcessos:
    """De cada documento à raiz que o contém, e de cada raiz aos documentos de dentro dela,
    em qualquer nível, com a data de publicação de cada um (PADM-PSQ-051 e 052).

    Uma consulta recursiva sobre os vínculos das áreas da pesquisa.
    """

    NIVEIS = 20

    def __init__(self, areas):
        self.raizes_de = defaultdict(list)
        self.dentro_de = defaultdict(list)
        if areas:
            self.carregar(list(areas))

    def carregar(self, areas):
        vinculo = Anexado._meta.db_table
        documento = DocumentoAdministrativo._meta.db_table
        sql = f"""
            WITH RECURSIVE sobe(doc, raiz, data, nivel) AS (
                SELECT a.documento_anexado_id, a.documento_principal_id, a.data_anexacao, 1
                FROM {vinculo} a
                JOIN {documento} d ON d.id = a.documento_anexado_id
                WHERE d.workspace_id = ANY(%s)
                UNION ALL
                SELECT s.doc, a.documento_principal_id, s.data, s.nivel + 1
                FROM sobe s
                JOIN {vinculo} a ON a.documento_anexado_id = s.raiz
                WHERE s.nivel < %s
            )
            SELECT s.doc, s.raiz, s.data FROM sobe s
            WHERE NOT EXISTS (
                SELECT 1 FROM {vinculo} a WHERE a.documento_anexado_id = s.raiz
            )
        """
        with connection.cursor() as cursor:
            cursor.execute(sql, [areas, self.NIVEIS])
            for doc, raiz, data in cursor.fetchall():
                self.raizes_de[doc].append(raiz)
                self.dentro_de[raiz].append((doc, data))

    def raizes(self, documento_id):
        """Raízes de um documento: ele mesmo, quando não está em processo nenhum."""
        return self.raizes_de.get(documento_id) or [documento_id]

    def e_raiz(self, documento_id):
        return documento_id not in self.raizes_de

    def documentos(self, raiz_id):
        """Documentos de dentro da raiz, da publicação mais recente para a mais antiga."""
        return sorted(
            self.dentro_de.get(raiz_id, ()),
            key=lambda item: (item[1], item[0]),
            reverse=True,
        )

    def ultima_publicacao(self, raiz_id):
        datas = [data for _, data in self.dentro_de.get(raiz_id, ())]
        return max(datas) if datas else None


class FiltrosDaPesquisa:
    """Condições conferidas em cada documento (PADM-PSQ-056, 057 e 061 a 064)."""

    # Posição na relevância (PADM-PSQ-068): quem traz a numeração na epígrafe, quem a
    # cita só no assunto, os do índice de texto, pela ordem dele, e por fim quem só o
    # banco achou.
    NA_EPIGRAFE = 0
    NO_ASSUNTO = 1
    PRIMEIRA_DO_INDICE = 2
    SO_DO_BANCO = 10**9

    CAMPOS_DE_TEXTO = (
        "epigrafe",
        "assunto",
        "interessado",
        "observacao",
        "tipo__sigla",
        "tipo__descricao",
    )

    def __init__(self, criterios, referencias, palavras):
        self.c = criterios
        self.referencias = referencias
        self.palavras = palavras

    def campos(self, queryset):
        """Os filtros de campo, sem o texto da caixa única."""
        c = self.c
        if c.ano is not None:
            queryset = queryset.filter(ano=c.ano)
        if c.documento is not None:
            queryset = queryset.filter(tipo_id=c.documento)
        if c.data_inicial:
            queryset = queryset.filter(data__gte=c.data_inicial)
        if c.data_final:
            queryset = queryset.filter(data__lte=c.data_final)
        if c.vencimento_inicial:
            queryset = queryset.filter(data_vencimento__gte=c.vencimento_inicial)
        if c.vencimento_final:
            queryset = queryset.filter(data_vencimento__lte=c.vencimento_final)
        if c.dv == "1" and not (c.vencimento_inicial or c.vencimento_final):
            queryset = queryset.filter(data_vencimento__gte=timezone.localdate())
        elif c.dv == "-1" and not (c.vencimento_inicial or c.vencimento_final):
            queryset = queryset.filter(data_vencimento__lte=timezone.localdate())
        if c.interessado:
            queryset = queryset.filter(
                interessado__unaccent__icontains=TextoDeBusca.sem_acento(c.interessado)
            )
        if c.protocolo is not None:
            queryset = queryset.filter(protocolo__numero=c.protocolo)
        if c.numero_externo is not None:
            queryset = queryset.filter(numero_externo=c.numero_externo)
        if c.assinatura == "1":
            queryset = queryset.filter(
                metadata__signs__texto_integral__signs__0__isnull=False
            )
        elif c.assinatura == "0":
            queryset = queryset.exclude(
                metadata__signs__texto_integral__signs__0__isnull=False
            )
        if c.situacao is not None or c.localizacao is not None:
            queryset = queryset.filter(id__in=self.pela_ultima_tramitacao())
        return queryset

    def pela_ultima_tramitacao(self):
        """Ids dos documentos cuja última tramitação tem a situação e a localização
        pedidas. A última é a mais recente pela data, com desempate pelo id."""
        ultimas = (
            TramitacaoAdministrativo.objects.order_by(
                "documento_id", "-data_tramitacao", "-id"
            )
            .distinct("documento_id")
            .values_list("id", flat=True)
        )
        tramitacoes = TramitacaoAdministrativo.objects.filter(id__in=ultimas)
        if self.c.situacao is not None:
            tramitacoes = tramitacoes.filter(status_id=self.c.situacao)
        if self.c.localizacao is not None:
            tramitacoes = tramitacoes.filter(
                unidade_tramitacao_destino_id=self.c.localizacao
            )
        return tramitacoes.values_list("documento_id", flat=True)

    @property
    def tem_texto(self):
        return bool(self.referencias or self.palavras)

    def texto(self, queryset):
        """A caixa única no banco: cada palavra tem de estar no texto do documento, e
        cada referência tem de estar escrita na epígrafe ou, com ano, no assunto. O
        campo ``numero`` não é consultado. A anotação ``casa`` é a posição do documento
        na relevância."""
        if not self.tem_texto:
            return queryset.annotate(
                casa=Value(self.SO_DO_BANCO, output_field=IntegerField())
            )
        if self.palavras:
            partes = []
            for campo in self.CAMPOS_DE_TEXTO:
                partes += [campo, Value(" ")]
            queryset = queryset.annotate(
                texto_de_busca=Concat(*partes, output_field=TextField())
            )
            for palavra in self.palavras:
                queryset = queryset.filter(
                    texto_de_busca__unaccent__icontains=TextoDeBusca.sem_acento(palavra)
                )
        return self.numeracao(queryset)

    @property
    def texto_do_indice(self):
        """O que vai ao índice de texto: só as palavras. A numeração é sempre conferida
        no banco, na epígrafe e no assunto, e nunca no conteúdo dos arquivos."""
        return " ".join(self.palavras)

    def numeracao(self, queryset):
        """Exige cada referência escrita na epígrafe ou, com ano, no assunto, e anota
        ``casa``: quem traz todas na epígrafe vem antes de quem cita alguma só no
        assunto. Sem referência, ``casa`` é a de quem só o banco achou."""
        if not self.referencias:
            return queryset.annotate(
                casa=Value(self.SO_DO_BANCO, output_field=IntegerField())
            )
        na_epigrafe = Q()
        for referencia in self.referencias:
            queryset = queryset.filter(
                referencia.na_epigrafe() | referencia.no_assunto()
            )
            na_epigrafe &= referencia.na_epigrafe()
        return queryset.annotate(
            casa=Case(
                When(na_epigrafe, then=Value(self.NA_EPIGRAFE)),
                default=Value(self.NO_ASSUNTO),
                output_field=IntegerField(),
            )
        )


@dataclass
class RaizEncontrada:
    """Uma raiz do resultado, com o que a pesquisa achou dentro dela."""

    id: int
    tipo_id: int
    grupo_id: Optional[int]
    ano: int
    data: date
    atualizacao: Optional[object]
    andamento: Optional[date] = None
    total_de_documentos: int = 0
    # (id do documento, posição na relevância, vencimento) da raiz e dos documentos de
    # dentro dela que atendem à pesquisa; sem filtro de documento, são todos
    encontrados: list = field(default_factory=list)

    @property
    def relevancia(self):
        return min((posicao for _, posicao, _ in self.encontrados), default=10**9)

    def vencimentos(self):
        return [v for _, _, v in self.encontrados if v]


class OrdenacaoDaPesquisa:
    """Ordem das raízes (PADM-PSQ-068). Os valores antigos de ``o`` continuam aceitos."""

    ANDAMENTO = "andamento"
    RELEVANCIA = "relevancia"
    OPCOES = (
        (ANDAMENTO, "Andamento mais recente"),
        (RELEVANCIA, "Relevância"),
        ("data_desc", "Data do documento, da mais recente"),
        ("data_asc", "Data do documento, da mais antiga"),
        ("venc_asc", "Vencimento, do mais próximo"),
        ("venc_desc", "Vencimento, do mais distante"),
    )
    ANTIGOS = {
        "dataPUBd": ANDAMENTO,
        "dataDOCd": "data_desc",
        "dataDOCc": "data_asc",
        "dataVENd": "venc_desc",
        "dataVENc": "venc_asc",
    }
    MINIMA = date(1, 1, 1)
    MAXIMA = date(9999, 12, 31)

    def escolhida(self, criterios, tem_texto):
        ordem = self.ANTIGOS.get(criterios.ordem, criterios.ordem)
        if ordem in dict(self.OPCOES):
            return ordem
        if tem_texto:
            return self.RELEVANCIA
        if criterios.por_vencimento:
            if criterios.dv == "-1" or (
                criterios.vencimento_final and not criterios.vencimento_inicial
            ):
                return "venc_desc"
            return "venc_asc"
        return self.ANDAMENTO

    def ordenar(self, raizes, ordem):
        if ordem == self.RELEVANCIA:
            chave = lambda r: (r.relevancia, self.inverso(r.andamento), -r.id)
        elif ordem == "data_desc":
            chave = lambda r: (self.inverso(r.data), -r.id)
        elif ordem == "data_asc":
            chave = lambda r: (r.data or self.MAXIMA, r.id)
        elif ordem == "venc_asc":
            chave = lambda r: (min(r.vencimentos(), default=self.MAXIMA), -r.id)
        elif ordem == "venc_desc":
            chave = lambda r: (
                self.inverso(max(r.vencimentos(), default=self.MINIMA)),
                -r.id,
            )
        else:
            chave = lambda r: (self.inverso(r.andamento), -r.id)
        return sorted(raizes, key=chave)

    def inverso(self, data):
        """Chave que põe a data mais recente primeiro."""
        return -(data or self.MINIMA).toordinal()


@dataclass
class ResultadoDaPesquisa:
    raizes: list
    arvore: ArvoreDosProcessos
    ordem: str
    olha_documentos: bool
    total_de_documentos_encontrados: int
    indice_indisponivel: bool
    texto_do_indice: str
    acesso: object
    areas: frozenset

    def por_grupo(self):
        return Counter(r.grupo_id for r in self.raizes)

    def por_ano(self):
        return Counter(r.ano for r in self.raizes)


class PesquisaDeDocumentos:
    """A pesquisa: do pedido às raízes ordenadas."""

    def __init__(self, indice, ordenacao=None):
        self.indice = indice
        self.ordenacao = ordenacao or OrdenacaoDaPesquisa()

    @classmethod
    def from_settings(cls):
        return cls(IndiceDeTexto.from_settings())

    def areas(self, acesso, area_publica):
        """Áreas da pesquisa: a do operador, por padrão, ou as públicas (PADM-PSQ-054)."""
        if acesso.operador and not area_publica:
            return acesso.areas_do_operador
        return acesso.areas_publicas

    def executar(self, usuario, criterios, acesso=None):
        acesso = acesso or DocumentoAdministrativo.service.acesso(usuario)
        areas = self.areas(acesso, criterios.area_publica)
        base = DocumentoAdministrativo.objects.filter(workspace_id__in=areas)
        referencias, palavras = InterpreteDeReferencia().ler(criterios.q)
        filtros = FiltrosDaPesquisa(criterios, referencias, palavras)
        nos_campos = filtros.campos(base)

        # id -> (posição na relevância, vencimento)
        achados = {}
        for pk, vencimento, casa in filtros.texto(nos_campos).values_list(
            "id", "data_vencimento", "casa"
        ):
            achados[pk] = (casa, vencimento)

        # o índice só recebe as palavras; quem ele acha também tem de trazer a
        # numeração pedida na epígrafe ou no assunto (PADM-PSQ-057 e 058)
        indisponivel = False
        if filtros.texto_do_indice:
            try:
                do_indice = self.indice.ids(filtros.texto_do_indice, areas)
            except IndiceIndisponivel:
                do_indice, indisponivel = [], True
            if do_indice:
                posicao = {pk: i for i, pk in enumerate(do_indice)}
                for pk, vencimento, casa in (
                    filtros.numeracao(nos_campos)
                    .filter(id__in=do_indice)
                    .values_list("id", "data_vencimento", "casa")
                ):
                    if pk in achados and achados[pk][0] != filtros.SO_DO_BANCO:
                        continue
                    if casa == filtros.SO_DO_BANCO:
                        casa = filtros.PRIMEIRA_DO_INDICE + posicao[pk]
                    achados[pk] = (casa, vencimento)

        arvore = ArvoreDosProcessos(areas)
        por_raiz = defaultdict(list)
        for pk, (posicao, vencimento) in achados.items():
            for raiz in arvore.raizes(pk):
                por_raiz[raiz].append((pk, posicao, vencimento))

        raizes = self.raizes(base, por_raiz, arvore, criterios)
        ordem = self.ordenacao.escolhida(criterios, filtros.tem_texto)
        return ResultadoDaPesquisa(
            raizes=self.ordenacao.ordenar(raizes, ordem),
            arvore=arvore,
            ordem=ordem,
            olha_documentos=criterios.olha_documentos,
            total_de_documentos_encontrados=(
                len({pk for r in raizes for pk, _, _ in r.encontrados})
                if criterios.olha_documentos
                else 0
            ),
            indice_indisponivel=indisponivel,
            texto_do_indice=filtros.texto_do_indice,
            acesso=acesso,
            areas=frozenset(areas),
        )

    def raizes(self, base, por_raiz, arvore, criterios):
        """As raízes do resultado, com o filtro pelo tipo e pelo grupo da própria raiz
        (PADM-PSQ-061) e o andamento de cada uma (PADM-PSQ-052)."""
        candidatas = base.filter(id__in=list(por_raiz))
        if criterios.processo is not None:
            candidatas = candidatas.filter(tipo_id=criterios.processo)
        if criterios.grupo is not None:
            candidatas = candidatas.filter(tipo__grupo_id=criterios.grupo)
        raizes = []
        for pk, tipo_id, grupo_id, ano, data, atualizacao in candidatas.values_list(
            "id", "tipo_id", "tipo__grupo_id", "ano", "data", "data_ultima_atualizacao"
        ):
            raiz = RaizEncontrada(pk, tipo_id, grupo_id, ano, data, atualizacao)
            dentro = arvore.dentro_de.get(pk, ())
            raiz.total_de_documentos = len(dentro)
            datas = [d for _, d in dentro if d]
            if atualizacao:
                datas.append(timezone.localtime(atualizacao).date())
            raiz.andamento = max(datas) if datas else data
            raiz.encontrados = list(por_raiz[pk])
            raizes.append(raiz)
        return raizes


@dataclass
class DocumentoNoCartao:
    """Um documento pronto para a tela, com o que o cartão mostra já lido: o template
    não faz consulta nenhuma."""

    documento: object
    publicacao: Optional[date] = None
    encontrado: bool = False
    trecho: str = ""
    tramitacao: Optional[object] = None
    certidao: Optional[object] = None
    diario: Optional[object] = None
    protocolo: Optional[object] = None
    total_de_acessorios: int = 0

    @classmethod
    def de(cls, documento, **dados):
        certidoes = list(documento._certidao.all())
        vinculos_de_diario = list(documento._diario.all())
        protocolos = list(documento.protocolo_gr.all())
        return cls(
            documento=documento,
            certidao=max(certidoes, key=lambda c: c.pk) if certidoes else None,
            diario=vinculos_de_diario[0].diario if vinculos_de_diario else None,
            protocolo=protocolos[0] if protocolos else None,
            total_de_acessorios=len(
                documento.documentoacessorioadministrativo_set.all()
            ),
            **dados,
        )


@dataclass
class CartaoDaRaiz:
    """Uma raiz pronta para a tela: o documento dela e os de dentro que o cartão mostra."""

    raiz: DocumentoNoCartao
    andamento: Optional[date]
    total_de_documentos: int
    itens: list = field(default_factory=list)
    total_de_encontrados: int = 0

    @property
    def restantes(self):
        return self.total_de_documentos - len(self.itens)


class PaginaDaPesquisa:
    """Registros de uma página de raízes, lidos em número fixo de consultas, que não
    cresce com a quantidade de itens nem de documentos por processo (PADM-PSQ-070 e 071).
    """

    ENCONTRADOS_POR_CARTAO = 10
    RECENTES_POR_CARTAO = 5
    RELACOES = (
        "protocolo_gr",
        "_certidao",
        "_diario__diario",
        "documentoacessorioadministrativo_set",
    )

    def __init__(self, indice):
        self.indice = indice

    def montar(self, resultado, raizes):
        """``raizes`` são as ``RaizEncontrada`` da página, na ordem."""
        escolhidos = {raiz.id: self.escolher(resultado, raiz) for raiz in raizes}
        ids = {raiz.id for raiz in raizes}
        for itens in escolhidos.values():
            ids |= {pk for pk, _, _ in itens}

        documentos = {
            d.pk: d
            for d in DocumentoAdministrativo.objects.filter(id__in=ids)
            .select_related("tipo", "workspace", "materia")
            .prefetch_related(*self.RELACOES)
        }
        tramitacoes = self.ultimas_tramitacoes(ids)
        trechos = self.trechos(resultado, ids)

        cartoes = []
        for raiz in raizes:
            documento = documentos.get(raiz.id)
            if documento is None:
                continue
            achados = (
                {pk for pk, _, _ in raiz.encontrados}
                if resultado.olha_documentos
                else set()
            )
            cartao = CartaoDaRaiz(
                raiz=DocumentoNoCartao.de(
                    documento,
                    encontrado=raiz.id in achados,
                    trecho=trechos.get(raiz.id, ""),
                    tramitacao=tramitacoes.get(raiz.id),
                ),
                andamento=raiz.andamento,
                total_de_documentos=raiz.total_de_documentos,
                total_de_encontrados=len(achados - {raiz.id}),
            )
            for pk, publicacao, encontrado in escolhidos[raiz.id]:
                if pk in documentos:
                    cartao.itens.append(
                        DocumentoNoCartao.de(
                            documentos[pk],
                            publicacao=publicacao,
                            encontrado=encontrado,
                            trecho=trechos.get(pk, ""),
                            tramitacao=tramitacoes.get(pk),
                        )
                    )
            cartoes.append(cartao)
        return cartoes

    def escolher(self, resultado, raiz):
        """Documentos de dentro da raiz que aparecem no cartão: os que atendem à
        pesquisa, ou os de publicação mais recente quando ela não olha os documentos."""
        dentro = resultado.arvore.documentos(raiz.id)
        if resultado.olha_documentos:
            achados = {pk for pk, _, _ in raiz.encontrados}
            escolhidos = [(pk, data, True) for pk, data in dentro if pk in achados]
            return escolhidos[: self.ENCONTRADOS_POR_CARTAO]
        return [(pk, data, False) for pk, data in dentro[: self.RECENTES_POR_CARTAO]]

    def ultimas_tramitacoes(self, ids):
        ultimas = {}
        tramitacoes = (
            TramitacaoAdministrativo.objects.filter(documento_id__in=ids)
            .select_related(
                "status",
                "unidade_tramitacao_destino__orgao",
                "unidade_tramitacao_destino__comissao",
                "unidade_tramitacao_destino__parlamentar",
            )
            .order_by("documento_id", "-data_tramitacao", "-id")
        )
        for tramitacao in tramitacoes:
            ultimas.setdefault(tramitacao.documento_id, tramitacao)
        return ultimas

    def trechos(self, resultado, ids):
        if not resultado.texto_do_indice or resultado.indice_indisponivel:
            return {}
        try:
            return self.indice.trechos(resultado.texto_do_indice, ids)
        except IndiceIndisponivel:
            return {}


class OpcoesDaPesquisa:
    """Escolhas dos filtros, restritas ao que as áreas da pesquisa têm (PADM-PSQ-061 e
    065). Cada lista é uma consulta."""

    OUTROS = "Outros"

    def __init__(self, areas):
        self.areas = list(areas)

    def tipos(self):
        """Tipos que têm documento nas áreas, com o grupo, na ordem dos grupos."""
        em_uso = DocumentoAdministrativo.objects.filter(
            workspace_id__in=self.areas
        ).values("tipo_id")
        return list(
            TipoDocumentoAdministrativo.objects.filter(id__in=em_uso)
            .select_related("grupo")
            .order_by("descricao")
        )

    def agrupados(self, tipos):
        """``[(grupo, [(id, rótulo), ...]), ...]``, com o tipo sem grupo em "Outros",
        depois dos demais (PADM-GRP-003 e 006)."""
        grupos = defaultdict(list)
        chaves = {}
        for tipo in tipos:
            grupo = tipo.grupo
            nome = grupo.nome if grupo else self.OUTROS
            chaves[nome] = (
                (0, grupo.ordem, grupo.nome) if grupo else (1, 0, self.OUTROS)
            )
            grupos[nome].append((tipo.pk, f"{tipo.descricao} ({tipo.sigla})"))
        return [(nome, grupos[nome]) for nome in sorted(grupos, key=chaves.get)]

    def anos(self):
        return list(
            DocumentoAdministrativo.objects.filter(workspace_id__in=self.areas)
            .order_by("-ano")
            .values_list("ano", flat=True)
            .distinct()
        )

    def situacoes(self):
        return list(
            StatusTramitacaoAdministrativo.objects.filter(
                workspace_id__in=self.areas, filtro=True
            )
            .order_by("descricao")
            .values_list("id", "descricao")
        )

    def localizacoes(self):
        unidade = TramitacaoAdministrativo._meta.get_field(
            "unidade_tramitacao_destino"
        ).related_model
        unidades = unidade.objects.select_related("orgao", "comissao", "parlamentar")
        return [(u.pk, str(u)) for u in unidades]
