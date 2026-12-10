"""Pesquisa de documentos administrativos: resultado em raízes, caixa única de texto e
numeração, índice de texto, filtros, ordem, cartão, exportação, parâmetros que chegam pela
URL, texto levado ao índice e epígrafe padrão (docs/specs/protocoloadm/pesquisa-documentos.md,
PADM-PSQ-051 a 079).

Nenhum teste consulta o Solr: a fixture ``indice`` troca o índice de texto da tela por um
dublê programável, e os testes do serviço recebem o mesmo dublê no construtor.

O documento gravado sem epígrafe recebe a padrão (PADM-PSQ-079): "<descrição do tipo> nº
<numero>/<ano>". É nela que a pesquisa acha a numeração do documento criado sem epígrafe.
"""

import csv
import importlib
import io
from datetime import date, datetime, timedelta
from unittest import mock

import pytest
from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.http import QueryDict
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from model_bakery import baker

from cmj.core.models import AreaTrabalho, CertidaoPublicacao
from cmj.diarios.models import DiarioOficial, VinculoDocDiarioOficial
from sapl.materia.models import UnidadeTramitacao
from sapl.protocoloadm.forms_pesquisa import (
    AtalhosDaPesquisa,
    EtiquetasDosFiltros,
    PesquisaDocumentoForm,
)
from sapl.protocoloadm.models import (
    Anexado,
    DocumentoAcessorioAdministrativo,
    DocumentoAdministrativo,
    GrupoTipoDocumentoAdministrativo,
    Protocolo,
    StatusTramitacaoAdministrativo,
    TipoDocumentoAdministrativo,
    TramitacaoAdministrativo,
)
from sapl.protocoloadm.services.s_documentoadministrativo import EpigrafePadrao
from sapl.protocoloadm.services.s_exibicao import MarcacaoPermitida, TrechoEncontrado
from sapl.protocoloadm.services.s_pesquisa import (
    CriteriosDaPesquisa,
    FiltrosDaPesquisa,
    IndiceDeTexto,
    IndiceIndisponivel,
    InterpreteDeReferencia,
    OpcoesDaPesquisa,
    OrdenacaoDaPesquisa,
    PaginaDaPesquisa,
    PesquisaDeDocumentos,
    RaizEncontrada,
    ReferenciaNumerica,
)
from sapl.protocoloadm.templatetags.docadm_tags import (
    assunto_seguro,
    trecho_encontrado,
)
from sapl.protocoloadm.tests.test_acesso_documentos import (
    PRIVADO,
    PUBLICO,
    RESTRITO,
    Navegador,
    Permissoes,
    Usuarios,
)
from sapl.protocoloadm.views import DocumentoAdministrativoCrud
from sapl.relatorios import views_old

pytestmark = pytest.mark.django_db

Grupo = GrupoTipoDocumentoAdministrativo


# ------------------------------------------------------------------ dublês


class IndiceFalso:
    """Dublê do índice de texto: devolve os ids e os trechos programados e guarda as
    chamadas. ``fora_do_ar`` faz as duas consultas levantarem ``IndiceIndisponivel``."""

    def __init__(self):
        self.resposta_ids = []
        self.resposta_trechos = {}
        self.fora_do_ar = False
        self.chamadas_ids = []
        self.chamadas_trechos = []

    def ids(self, texto, areas):
        self.chamadas_ids.append((texto, frozenset(areas)))
        if self.fora_do_ar:
            raise IndiceIndisponivel()
        return list(self.resposta_ids)

    def trechos(self, texto, ids):
        self.chamadas_trechos.append((texto, frozenset(ids)))
        if self.fora_do_ar:
            raise IndiceIndisponivel()
        return {pk: t for pk, t in self.resposta_trechos.items() if pk in ids}


class RespostaDoSolr(list):
    """Resposta do cliente do Solr: os documentos e o destaque de cada um."""

    def __init__(self, documentos=(), destaques=None):
        super().__init__(documentos)
        self.highlighting = destaques or {}


class ClienteDoSolrFalso:
    """Cliente do Solr que devolve a resposta programada, ou levanta o erro dado."""

    def __init__(self, resposta=None, erro=None):
        self.resposta = resposta if resposta is not None else RespostaDoSolr()
        self.erro = erro
        self.chamadas = []

    def search(self, consulta, **parametros):
        self.chamadas.append((consulta, parametros))
        if self.erro is not None:
            raise self.erro
        return self.resposta


# ------------------------------------------------------------------ apoio


class Datas:
    @staticmethod
    def momento(dia):
        """Meio-dia do dia, no fuso do projeto."""
        return timezone.make_aware(datetime(dia.year, dia.month, dia.day, 12))

    @staticmethod
    def hoje():
        return timezone.localdate()

    @staticmethod
    def br(dia):
        return dia.strftime("%d/%m/%Y")


class Acervo:
    """Áreas, tipos, documentos e usuários da pesquisa:

    - ``publica``: área pública ativa;
    - ``privada``: área do operador;
    - ``outra``: outra área privada.

    Cada documento tem a data de última atualização fixada (``atualizacao``, por padrão a
    própria data do documento), para o andamento não depender do relógio. Os campos de
    ``SEM_SINAIS`` são gravados depois da criação, sem passar pelos ``pre_save`` que
    refazem as assinaturas dos metadados e limpam o HTML dos textos: assim o registro
    fica como os que já estão na base. O documento criado sem ``epigrafe`` fica com a
    padrão, "Tipo <sigla> nº <numero>/<ano>" (PADM-PSQ-079).
    """

    SEM_SINAIS = ("metadata", "assunto")

    PRIMEIRO_NUMERO = 50000

    def __init__(self):
        self._numero = self.PRIMEIRO_NUMERO
        self._tipos = {}
        self.areas = {
            "publica": baker.make(
                AreaTrabalho,
                nome="Transparencia",
                tipo=AreaTrabalho.TIPO_PUBLICO,
                ativo=True,
            ),
            "privada": baker.make(
                AreaTrabalho,
                nome="Setor de Compras",
                tipo=AreaTrabalho.TIPO_ADMINISTRATIVO,
                ativo=True,
            ),
            "outra": baker.make(
                AreaTrabalho,
                nome="Procuradoria",
                tipo=AreaTrabalho.TIPO_PROCURADORIA,
                ativo=True,
            ),
        }
        self.anonimo = AnonymousUser()
        self.operador = Usuarios.criar(
            "operador-pesquisa",
            area=self.areas["privada"],
            permissoes=Usuarios.DO_OPERADOR,
        )

    def usuario(self, perfil):
        """Os perfis que não operam área nenhuma."""
        if perfil == "anonimo":
            return self.anonimo
        if perfil == "operador":
            return self.operador
        if perfil == "sem_area":
            return Usuarios.criar("pesquisa-sem-area", permissoes=Usuarios.DO_OPERADOR)
        if perfil == "sem_permissao":
            return Usuarios.criar("pesquisa-sem-permissao", area=self.areas["privada"])
        raise LookupError(perfil)

    def tipo(
        self, area="publica", sigla="DOC", descricao=None, processo=False, grupo=None
    ):
        chave = (area, sigla)
        if chave not in self._tipos:
            self._tipos[chave] = baker.make(
                TipoDocumentoAdministrativo,
                sigla=sigla,
                descricao=descricao or f"Tipo {sigla}",
                prioridade=processo,
                workspace=self.areas[area],
                grupo=grupo,
            )
        return self._tipos[chave]

    def documento(
        self,
        area="publica",
        sigla="DOC",
        tipo=None,
        numero=None,
        ano=2026,
        data=date(2026, 1, 10),
        atualizacao=None,
        visibilidade=PUBLICO,
        **campos,
    ):
        if numero is None:
            self._numero += 1
            numero = self._numero
        diretos = {
            campo: campos.pop(campo) for campo in self.SEM_SINAIS if campo in campos
        }
        doc = baker.make(
            DocumentoAdministrativo,
            tipo=tipo or self.tipo(area, sigla),
            workspace=self.areas[area],
            numero=numero,
            ano=ano,
            data=data,
            visibilidade=visibilidade,
            **campos,
        )
        DocumentoAdministrativo.objects.filter(pk=doc.pk).update(
            data_ultima_atualizacao=Datas.momento(atualizacao or data), **diretos
        )
        return DocumentoAdministrativo.objects.get(pk=doc.pk)

    @staticmethod
    def anexar(processo, documento, data):
        baker.make(
            Anexado,
            documento_principal=processo,
            documento_anexado=documento,
            data_anexacao=data,
        )
        return documento

    @staticmethod
    def protocolar(documento, numero, ano=2026):
        tipo = ContentType.objects.get_for_model(DocumentoAdministrativo)
        return baker.make(
            Protocolo,
            numero=numero,
            ano=ano,
            tipo_processo=0,
            email="",
            conteudo_content_type=tipo,
            conteudo_object_id=documento.pk,
        )


class Tramitacoes:
    """Situações da área dada, duas unidades e tramitações gravadas com ``bulk_create``:
    o ``post_save`` da tramitação procura uma requisição na pilha para enviar e-mail."""

    NOMES = ("Em andamento", "Encerrada", "Suspensa")

    def __init__(self, acervo, area="publica"):
        self.status = {
            nome: baker.make(
                StatusTramitacaoAdministrativo,
                workspace=acervo.areas[area],
                sigla=nome[:3].upper(),
                descricao=nome,
                indicador="R",
                filtro=True,
            )
            for nome in self.NOMES
        }
        self.unidades = [baker.make(UnidadeTramitacao) for _ in range(2)]

    def tramitar(self, documento, data, situacao, unidade=0):
        return TramitacaoAdministrativo.objects.bulk_create(
            [
                TramitacaoAdministrativo(
                    status=self.status[situacao],
                    documento=documento,
                    data_tramitacao=data,
                    unidade_tramitacao_local=self.unidades[unidade],
                    unidade_tramitacao_destino=self.unidades[unidade],
                    texto="Encaminhamento",
                )
            ]
        )[0]


class Relacionados:
    """Registros que o cartão mostra de cada documento (certidão, diário, protocolo,
    acessório e tramitação), para medir as consultas de uma página cheia."""

    def __init__(self, acervo):
        self.acervo = acervo
        self.tipo_do_documento = ContentType.objects.get_for_model(
            DocumentoAdministrativo
        )
        self.tramitacoes = Tramitacoes(acervo)
        self.diario = baker.make(DiarioOficial, descricao="Diário de teste")
        self._protocolo = 0

    def completar(self, documento):
        baker.make(
            CertidaoPublicacao,
            content_type=self.tipo_do_documento,
            object_id=documento.pk,
            owner=self.acervo.operador,
            modifier=self.acervo.operador,
        )
        baker.make(
            VinculoDocDiarioOficial,
            diario=self.diario,
            content_type=self.tipo_do_documento,
            object_id=documento.pk,
        )
        self._protocolo += 1
        Acervo.protocolar(documento, self._protocolo)
        baker.make(
            DocumentoAcessorioAdministrativo, documento=documento, tipo=documento.tipo
        )
        self.tramitacoes.tramitar(documento, date(2026, 1, 15), "Em andamento")
        return documento

    def processos(self, quantidade, por_processo):
        """Processos da área pública, cada um com documentos dentro, metade deles num
        subprocesso."""
        raizes = []
        for _ in range(quantidade):
            raiz = self.completar(self.acervo.documento(sigla="PROC"))
            pai = raiz
            for indice in range(por_processo):
                dentro = self.completar(self.acervo.documento())
                self.acervo.anexar(
                    pai, dentro, date(2026, 2, 1) + timedelta(days=indice)
                )
                pai = dentro if indice % 2 == 0 else raiz
            raizes.append(raiz)
        return raizes


class Pesquisa:
    """A pesquisa no serviço, com o dublê do índice."""

    def __init__(self, indice):
        self.indice = indice

    def executar(self, usuario, **criterios):
        return PesquisaDeDocumentos(self.indice).executar(
            usuario, CriteriosDaPesquisa(**criterios)
        )

    def raizes(self, usuario, **criterios):
        return Ids.raizes(self.executar(usuario, **criterios))

    def cartoes(self, usuario, **criterios):
        resultado = self.executar(usuario, **criterios)
        return PaginaDaPesquisa(self.indice).montar(resultado, resultado.raizes)


class Ids:
    @staticmethod
    def raizes(resultado):
        return [raiz.id for raiz in resultado.raizes]

    @staticmethod
    def de(*documentos):
        return [documento.pk for documento in documentos]

    @staticmethod
    def conjunto(*documentos):
        return {documento.pk for documento in documentos}

    @staticmethod
    def encontrados(raiz):
        return {pk for pk, _, _ in raiz.encontrados}


class Tela:
    """A pesquisa pela rota da tela."""

    @staticmethod
    def url():
        return reverse("sapl.protocoloadm:documentoadministrativo_list")

    @classmethod
    def abrir(cls, usuario, consulta="", cliente=None):
        cliente = cliente or Navegador.de(usuario)
        return cliente.get(cls.url() + (f"?{consulta}" if consulta else ""))

    @staticmethod
    def raizes(resposta):
        return [cartao.raiz.documento.pk for cartao in resposta.context["cartoes"]]

    @staticmethod
    def estrutura(resposta):
        return [
            (cartao.raiz.documento.pk, [item.documento.pk for item in cartao.itens])
            for cartao in resposta.context["cartoes"]
        ]

    @staticmethod
    def html(resposta):
        return resposta.content.decode()

    @classmethod
    def resultado_html(cls, resposta):
        """O HTML da lista de cartões, sem a moldura da página nem o formulário."""
        html = cls.html(resposta)
        inicio = html.find("docadm-resultado")
        return html[inicio:] if inicio >= 0 else ""


class Formulario:
    @staticmethod
    def de(consulta, areas, operador=False):
        return PesquisaDocumentoForm(
            QueryDict(consulta), OpcoesDaPesquisa(areas), operador
        )


class Consultas:
    """Consultas ao banco feitas pela pesquisa e pela montagem de uma página."""

    ESCRITA = ("UPDATE", "INSERT", "DELETE")

    def __init__(self, indice):
        self.indice = indice

    def medir(self, usuario, acesso, criterios):
        with CaptureQueriesContext(connection) as capturadas:
            resultado = PesquisaDeDocumentos(self.indice).executar(
                usuario, criterios, acesso=acesso
            )
            cartoes = PaginaDaPesquisa(self.indice).montar(
                resultado, resultado.raizes[:20]
            )
        return [q["sql"] for q in capturadas.captured_queries], cartoes

    @classmethod
    def escritas(cls, sqls, tabela=""):
        return [
            sql
            for sql in sqls
            if sql.lstrip().upper().startswith(cls.ESCRITA) and tabela in sql
        ]


class Csv:
    @staticmethod
    def ids(resposta):
        texto = resposta.content.decode("utf-8-sig")
        linhas = list(csv.reader(io.StringIO(texto), delimiter=";"))
        return [int(float(linha[0])) for linha in linhas[1:] if linha]


# ------------------------------------------------------------------ fixtures


@pytest.fixture(autouse=True)
def indice(monkeypatch):
    """Nenhum teste alcança o Solr: a tela recebe o dublê no lugar do índice."""
    falso = IndiceFalso()
    monkeypatch.setattr(
        "sapl.protocoloadm.services.s_pesquisa.IndiceDeTexto.from_settings",
        staticmethod(lambda: falso),
    )
    return falso


@pytest.fixture
def acervo():
    return Acervo()


@pytest.fixture
def pesquisa(indice):
    return Pesquisa(indice)


@pytest.fixture
def tramitacoes(acervo):
    return Tramitacoes(acervo)


@pytest.fixture
def relacionados(acervo):
    return Relacionados(acervo)


# ------------------------------------------------------------------ PADM-PSQ-051


@pytest.mark.spec("PADM-PSQ-051")
def test_documento_de_subprocesso_que_atende_leva_a_raiz_de_mais_alto_nivel(
    acervo, pesquisa
):
    processo = acervo.documento(sigla="PROC")
    subprocesso = acervo.anexar(
        processo, acervo.documento(sigla="SUB"), date(2026, 2, 1)
    )
    dentro = acervo.anexar(subprocesso, acervo.documento(numero=708), date(2026, 3, 1))
    acervo.documento()

    resultado = pesquisa.executar(acervo.anonimo, q="708")

    assert Ids.raizes(resultado) == [processo.pk]
    assert Ids.encontrados(resultado.raizes[0]) == {dentro.pk}


@pytest.mark.spec("PADM-PSQ-051")
def test_documento_de_dentro_que_atende_leva_ao_processo(acervo, pesquisa):
    processo = acervo.documento(sigla="PROC")
    dentro = acervo.anexar(processo, acervo.documento(numero=708), date(2026, 2, 1))

    resultado = pesquisa.executar(acervo.anonimo, q="708")

    assert Ids.raizes(resultado) == [processo.pk]
    assert Ids.encontrados(resultado.raizes[0]) == {dentro.pk}


@pytest.mark.spec("PADM-PSQ-051")
def test_publicacao_isolada_que_atende_e_a_propria_raiz(acervo, pesquisa):
    isolada = acervo.documento(numero=708)
    processo = acervo.documento(sigla="PROC")
    acervo.anexar(processo, acervo.documento(), date(2026, 2, 1))

    resultado = pesquisa.executar(acervo.anonimo, q="708")

    assert Ids.raizes(resultado) == [isolada.pk]
    assert Ids.encontrados(resultado.raizes[0]) == {isolada.pk}


@pytest.mark.spec("PADM-PSQ-051")
@pytest.mark.parametrize(
    "criterios",
    [{}, {"ordem": "dataPUBd"}, {"ordem": "data_desc"}, {"ano": 2026}, {"q": "tipo"}],
)
def test_documento_de_dentro_de_processo_nunca_e_item(acervo, pesquisa, criterios):
    processo = acervo.documento(sigla="PROC")
    subprocesso = acervo.anexar(
        processo, acervo.documento(sigla="SUB"), date(2026, 2, 1)
    )
    acervo.anexar(subprocesso, acervo.documento(), date(2026, 3, 1))
    acervo.anexar(processo, acervo.documento(), date(2026, 3, 2))
    isolada = acervo.documento()

    raizes = pesquisa.raizes(acervo.anonimo, **criterios)

    assert sorted(raizes) == sorted(Ids.de(processo, isolada))


@pytest.mark.spec("PADM-PSQ-051")
def test_tela_lista_a_raiz_com_o_documento_de_dentro_no_cartao(acervo):
    processo = acervo.documento(sigla="PROC")
    dentro = acervo.anexar(processo, acervo.documento(numero=708), date(2026, 2, 1))
    acervo.anexar(processo, acervo.documento(), date(2026, 2, 2))

    resposta = Tela.abrir(acervo.anonimo, "q=708")

    assert resposta.status_code == 200
    assert Tela.estrutura(resposta) == [(processo.pk, [dentro.pk])]
    assert resposta.context["cartoes"][0].itens[0].encontrado is True


@pytest.mark.spec("PADM-PSQ-051")
def test_tela_em_todas_as_areas_lista_so_raizes(acervo):
    processo = acervo.documento("privada", sigla="PROC")
    acervo.anexar(processo, acervo.documento("privada"), date(2026, 2, 1))
    isolada = acervo.documento("privada")

    resposta = Tela.abrir(acervo.operador, "o=dataPUBd")

    assert sorted(Tela.raizes(resposta)) == sorted(Ids.de(processo, isolada))


# ------------------------------------------------------------------ PADM-PSQ-052


@pytest.mark.spec("PADM-PSQ-052")
def test_andamento_e_a_data_mais_recente_entre_a_raiz_e_os_documentos_de_dentro(
    acervo, pesquisa
):
    # os documentos de dentro têm a própria atualização mais recente que tudo: o que
    # conta para o andamento é a data em que entraram no processo
    depois = date(2026, 9, 1)
    processo = acervo.documento(sigla="PROC", atualizacao=date(2026, 1, 5))
    subprocesso = acervo.anexar(
        processo, acervo.documento(atualizacao=depois), date(2026, 2, 1)
    )
    acervo.anexar(subprocesso, acervo.documento(atualizacao=depois), date(2026, 3, 10))
    recente = acervo.documento(sigla="PROC", atualizacao=date(2026, 4, 1))
    acervo.anexar(recente, acervo.documento(atualizacao=depois), date(2026, 2, 1))
    isolada = acervo.documento(atualizacao=date(2026, 3, 1))

    resultado = pesquisa.executar(acervo.anonimo)

    assert {raiz.id: raiz.andamento for raiz in resultado.raizes} == {
        processo.pk: date(2026, 3, 10),
        recente.pk: date(2026, 4, 1),
        isolada.pk: date(2026, 3, 1),
    }
    assert Ids.raizes(resultado) == Ids.de(recente, processo, isolada)


@pytest.mark.spec("PADM-PSQ-052")
def test_andamento_de_raiz_sem_data_de_atualizacao_vem_dos_documentos_de_dentro(
    acervo, pesquisa
):
    processo = acervo.documento(sigla="PROC")
    acervo.anexar(processo, acervo.documento(), date(2026, 6, 1))
    DocumentoAdministrativo.objects.filter(pk=processo.pk).update(
        data_ultima_atualizacao=None
    )

    resultado = pesquisa.executar(acervo.anonimo)

    assert resultado.raizes[0].andamento == date(2026, 6, 1)


# ------------------------------------------------------------------ PADM-PSQ-053


@pytest.mark.spec("PADM-PSQ-053")
def test_tela_sem_parametros_mostra_o_formulario_e_as_raizes(acervo):
    antiga = acervo.documento(atualizacao=date(2026, 1, 1))
    recente = acervo.documento(atualizacao=date(2026, 5, 1))

    resposta = Tela.abrir(acervo.anonimo)

    assert resposta.status_code == 200
    assert isinstance(resposta.context["form"], PesquisaDocumentoForm)
    assert 'name="q"' in Tela.html(resposta)
    assert Tela.raizes(resposta) == Ids.de(recente, antiga)


@pytest.mark.spec("PADM-PSQ-053")
def test_formulario_fica_na_pagina_com_resultado_e_com_resultado_vazio(acervo):
    doc = acervo.documento(assunto="Aquisição de cadeiras")

    com_resultado = Tela.abrir(acervo.anonimo, "q=cadeiras")
    sem_resultado = Tela.abrir(acervo.anonimo, "q=inexistente")

    assert Tela.raizes(com_resultado) == [doc.pk]
    assert Tela.raizes(sem_resultado) == []
    assert "Nenhum documento encontrado" in Tela.html(sem_resultado)
    for resposta in (com_resultado, sem_resultado):
        assert resposta.status_code == 200
        assert 'name="q"' in Tela.html(resposta)


# ------------------------------------------------------------------ PADM-PSQ-054


@pytest.mark.spec("PADM-PSQ-054")
def test_operador_pesquisa_na_area_dele_por_padrao(acervo):
    publico = acervo.documento("publica")
    privado = acervo.documento("privada")
    acervo.documento("outra")

    padrao = Tela.abrir(acervo.operador)
    nas_publicas = Tela.abrir(acervo.operador, "area=publica")

    assert Tela.raizes(padrao) == [privado.pk]
    assert Tela.raizes(nas_publicas) == [publico.pk]
    assert 'name="area"' in Tela.html(padrao)


@pytest.mark.spec("PADM-PSQ-054")
def test_servico_escolhe_as_areas_pelo_operador_e_pelo_pedido(acervo):
    servico = PesquisaDeDocumentos(IndiceFalso())
    do_operador = DocumentoAdministrativo.service.acesso(acervo.operador)
    do_anonimo = DocumentoAdministrativo.service.acesso(acervo.anonimo)
    publica = {acervo.areas["publica"].pk}

    assert servico.areas(do_operador, False) == {acervo.areas["privada"].pk}
    assert servico.areas(do_operador, True) == publica
    assert servico.areas(do_anonimo, False) == publica
    assert servico.areas(do_anonimo, True) == publica


@pytest.mark.spec("PADM-PSQ-054")
@pytest.mark.parametrize("perfil", ["anonimo", "sem_area", "sem_permissao"])
def test_quem_nao_e_operador_pesquisa_nas_publicas_e_ignora_o_parametro_area(
    acervo, perfil
):
    publico = acervo.documento("publica")
    acervo.documento("privada")
    usuario = acervo.usuario(perfil)
    cliente = Navegador.de(usuario)

    for consulta in ("", "area=publica", "area=", f"area={acervo.areas['privada'].pk}"):
        resposta = Tela.abrir(usuario, consulta, cliente=cliente)
        assert resposta.status_code == 200, consulta
        assert Tela.raizes(resposta) == [publico.pk], consulta
        assert 'name="area"' not in Tela.html(resposta), consulta


# ------------------------------------------------------------------ PADM-PSQ-055


@pytest.mark.spec("PADM-PSQ-055")
def test_pagina_traz_vinte_raizes_e_o_total_de_raizes(acervo):
    docs = [
        acervo.documento(atualizacao=date(2026, 1, 1) + timedelta(days=dia))
        for dia in range(21)
    ]
    cliente = Navegador.de(acervo.anonimo)

    primeira = Tela.abrir(acervo.anonimo, cliente=cliente)
    segunda = Tela.abrir(acervo.anonimo, "page=2", cliente=cliente)

    assert Tela.raizes(primeira) == Ids.de(*reversed(docs[1:]))
    assert Tela.raizes(segunda) == [docs[0].pk]
    assert primeira.context["paginator"].count == 21
    assert "<strong>21</strong> processos e publicações" in Tela.html(primeira)


@pytest.mark.spec("PADM-PSQ-055")
@pytest.mark.parametrize("pagina", ["3", "0", "-1"])
def test_pagina_fora_do_intervalo_responde_404(acervo, pagina):
    for dia in range(21):
        acervo.documento(atualizacao=date(2026, 1, 1) + timedelta(days=dia))

    resposta = Tela.abrir(acervo.anonimo, f"page={pagina}")

    assert resposta.status_code == 404


@pytest.mark.spec("PADM-PSQ-055")
def test_total_mostra_os_documentos_encontrados_quando_a_pesquisa_olha_os_documentos(
    acervo, pesquisa
):
    processo = acervo.documento(sigla="PROC", ano=2026)
    for dia in range(3):
        acervo.anexar(processo, acervo.documento(ano=2025), date(2026, 2, 1 + dia))
    acervo.anexar(processo, acervo.documento(ano=2026), date(2026, 2, 9))
    acervo.documento(ano=2025)
    acervo.documento(ano=2026)

    resultado = pesquisa.executar(acervo.anonimo, ano=2025)
    resposta = Tela.abrir(acervo.anonimo, "ano=2025")

    assert len(resultado.raizes) == 2
    assert resultado.olha_documentos is True
    assert resultado.total_de_documentos_encontrados == 4
    html = Tela.html(resposta)
    assert "<strong>2</strong> processos e publicações" in html
    assert "com <strong>4</strong> documentos que atendem à pesquisa" in html


@pytest.mark.spec("PADM-PSQ-055")
def test_total_sem_filtro_de_documento_mostra_so_as_raizes(acervo, pesquisa):
    processo = acervo.documento(sigla="PROC")
    acervo.anexar(processo, acervo.documento(), date(2026, 2, 1))

    resultado = pesquisa.executar(acervo.anonimo)
    resposta = Tela.abrir(acervo.anonimo)

    assert resultado.olha_documentos is False
    assert "documentos que atendem à pesquisa" not in Tela.html(resposta)
    assert "documento que atende à pesquisa" not in Tela.html(resposta)


# ------------------------------------------------------------------ PADM-PSQ-056


@pytest.mark.spec("PADM-PSQ-056")
@pytest.mark.parametrize(
    "texto", ["escritorio aquisicao", "ESCRITÓRIO Aquisição", "Aquisicao escritório"]
)
def test_palavras_em_qualquer_ordem_sem_acento_nem_caixa(acervo, pesquisa, texto):
    doc = acervo.documento(assunto="Aquisição de material de ESCRITÓRIO")
    acervo.documento(assunto="Aquisição de veículos")

    assert pesquisa.raizes(acervo.anonimo, q=texto) == [doc.pk]


@pytest.mark.spec("PADM-PSQ-056")
def test_todas_as_palavras_sao_exigidas(acervo, pesquisa):
    escritorio = acervo.documento(assunto="Aquisição de material de escritório")
    veiculos = acervo.documento(assunto="Aquisição de veículos")

    assert set(pesquisa.raizes(acervo.anonimo, q="aquisicao")) == Ids.conjunto(
        escritorio, veiculos
    )
    assert pesquisa.raizes(acervo.anonimo, q="escritorio veiculos") == []


@pytest.mark.spec("PADM-PSQ-056")
@pytest.mark.parametrize("campo", ["epigrafe", "assunto", "interessado", "observacao"])
def test_palavra_e_procurada_em_cada_campo_de_texto(acervo, pesquisa, campo):
    doc = acervo.documento(**{campo: "Termo singular do teste"})
    acervo.documento()

    assert pesquisa.raizes(acervo.anonimo, q="singular") == [doc.pk]


@pytest.mark.spec("PADM-PSQ-056")
def test_palavras_podem_estar_em_campos_diferentes(acervo, pesquisa):
    doc = acervo.documento(epigrafe="Pregão eletrônico", interessado="Papelaria Beta")
    acervo.documento(epigrafe="Pregão eletrônico")

    assert pesquisa.raizes(acervo.anonimo, q="beta pregao") == [doc.pk]


@pytest.mark.spec("PADM-PSQ-056")
@pytest.mark.parametrize("texto", ["PREGE", "prege", "Eletrônico", "pregao eletronico"])
def test_palavra_e_procurada_na_sigla_e_na_descricao_do_tipo(acervo, pesquisa, texto):
    pregao = acervo.tipo("publica", "PREGE", "Pregão Eletrônico")
    doc = acervo.documento(tipo=pregao)
    acervo.documento(sigla="AV")

    assert pesquisa.raizes(acervo.anonimo, q=texto) == [doc.pk]


@pytest.mark.spec("PADM-PSQ-056")
def test_parametro_assunto_vale_como_q(acervo, indice):
    doc = acervo.documento(assunto="Aquisição de material de escritório")
    acervo.documento(assunto="Aquisição de veículos")

    resposta = Tela.abrir(acervo.anonimo, "assunto=escritorio")

    assert Tela.raizes(resposta) == [doc.pk]
    assert resposta.context["form"].cleaned_data["q"] == "escritorio"
    assert indice.chamadas_ids[-1][0] == "escritorio"


# ------------------------------------------------------------------ PADM-PSQ-057


@pytest.mark.spec("PADM-PSQ-057")
@pytest.mark.parametrize(
    "texto, referencias, palavras",
    [
        ("708/2026", [ReferenciaNumerica(708, 2026)], []),
        ("708 / 2026", [ReferenciaNumerica(708, 2026)], []),
        ("PADL 708/2026", [ReferenciaNumerica(708, 2026)], ["PADL"]),
        ("padl 708/2026", [ReferenciaNumerica(708, 2026)], ["padl"]),
        ("PADL 708", [ReferenciaNumerica(708)], ["PADL"]),
        ("nº 081/2026", [ReferenciaNumerica(81, 2026)], []),
        ("N° 081/2026", [ReferenciaNumerica(81, 2026)], []),
        ("n. 81/2026", [ReferenciaNumerica(81, 2026)], []),
        ("4433", [ReferenciaNumerica(4433)], []),
        ("0042", [ReferenciaNumerica(42)], []),
        ("contrato 17", [ReferenciaNumerica(17)], ["contrato"]),
        ("contrato 023/2026", [ReferenciaNumerica(23, 2026)], ["contrato"]),
        (
            "aditivo PADL 5 papel",
            [ReferenciaNumerica(5)],
            ["aditivo", "PADL", "papel"],
        ),
        ("papel timbrado", [], ["papel", "timbrado"]),
    ],
)
def test_interprete_separa_a_numeracao_das_palavras(texto, referencias, palavras):
    assert InterpreteDeReferencia().ler(texto) == (referencias, palavras)


@pytest.fixture
def numeracao(acervo):
    """Documentos que trazem "708/2026" escrito na epígrafe ou no assunto, e os que não:
    o campo ``numero`` do registro não conta."""
    padl = acervo.tipo("publica", "PADL", "Processo Administrativo")
    return {
        # epígrafe padrão: "Processo Administrativo nº 708/2026"
        "epigrafe_padrao": acervo.documento(tipo=padl, numero=708, ano=2026),
        "na_epigrafe": acervo.documento(
            sigla="CTR", epigrafe="Contrato referente ao PADL 708/2026"
        ),
        "no_assunto": acervo.documento(
            sigla="CTR", assunto="Conforme o processo 0708/2026"
        ),
        "so_o_campo": acervo.documento(
            tipo=padl,
            numero=708,
            ano=2026,
            epigrafe="Processo Administrativo nº 015/2026",
        ),
        "de_outro_ano": acervo.documento(tipo=padl, numero=708, ano=2025),
        "numero_maior": acervo.documento(sigla="CTR", epigrafe="Processo 1708/2026"),
        "outro_numero": acervo.documento(sigla="CTR", numero=7080, ano=2026),
    }


class Numeracao:
    @staticmethod
    def nomes(numeracao, ids):
        return {nome for nome, doc in numeracao.items() if doc.pk in set(ids)}


@pytest.mark.spec("PADM-PSQ-057")
@pytest.mark.parametrize(
    "texto, esperados",
    [
        ("708/2026", {"epigrafe_padrao", "na_epigrafe", "no_assunto"}),
        ("nº 708/2026", {"epigrafe_padrao", "na_epigrafe", "no_assunto"}),
        ("PADL 708/2026", {"epigrafe_padrao", "na_epigrafe"}),
        ("PADL 708", {"epigrafe_padrao", "de_outro_ano", "na_epigrafe"}),
        ("708", {"epigrafe_padrao", "de_outro_ano", "na_epigrafe"}),
    ],
)
def test_referencia_casa_pelo_que_esta_escrito_e_nao_pelo_campo_numero(
    acervo, pesquisa, numeracao, texto, esperados
):
    raizes = pesquisa.raizes(acervo.anonimo, q=texto)

    assert Numeracao.nomes(numeracao, raizes) == esperados


@pytest.mark.spec("PADM-PSQ-057")
@pytest.mark.parametrize(
    "texto, achado",
    [
        ("contrato 17", True),
        ("contrato 17/2026", True),
        ("contrato 017/2026", True),
        ("Contrato nº 017/2026", True),
        ("contrato 67", False),
        ("contrato 67/2026", False),
    ],
)
def test_numeracao_da_epigrafe_vale_mais_que_o_numero_do_registro(
    acervo, pesquisa, texto, achado
):
    contrato = acervo.tipo("publica", "CT", "Contrato")
    doc = acervo.documento(
        tipo=contrato, numero=67, ano=2026, epigrafe="Contrato nº 017/2026"
    )
    acervo.documento(tipo=contrato, numero=18, ano=2026)

    raizes = pesquisa.raizes(acervo.anonimo, q=texto)

    assert raizes == ([doc.pk] if achado else [])


@pytest.mark.spec("PADM-PSQ-057")
def test_zeros_a_esquerda_nao_contam_e_o_numero_nao_casa_dentro_de_outro(
    acervo, pesquisa
):
    oitenta_e_um = acervo.documento(epigrafe="Contrato nº 081/2026")
    acervo.documento(epigrafe="Contrato 181/2026")
    acervo.documento(epigrafe="Contrato 810/2026")
    acervo.documento(numero=81, ano=2026, epigrafe="Contrato nº 015/2026")

    for texto in ("81/2026", "081/2026", "nº 0081/2026", "81", "0081"):
        assert pesquisa.raizes(acervo.anonimo, q=texto) == [oitenta_e_um.pk], texto


@pytest.mark.spec("PADM-PSQ-057")
def test_numero_sozinho_so_e_procurado_na_epigrafe(acervo, pesquisa):
    citado = acervo.documento(epigrafe="Ofício 4433 da Secretaria")
    acervo.documento(assunto="Resposta ao ofício 4433")
    acervo.documento(epigrafe="Ofício 14433")
    acervo.documento(numero=4433, ano=2024, epigrafe="Ofício da Secretaria")

    assert pesquisa.raizes(acervo.anonimo, q="4433") == [citado.pk]
    # o ano de uma numeração "N/AAAA" não é um número sozinho
    assert pesquisa.raizes(acervo.anonimo, q="2026") == []


@pytest.mark.spec("PADM-PSQ-057")
def test_numero_com_ano_e_procurado_tambem_no_assunto(acervo, pesquisa):
    na_epigrafe = acervo.documento(epigrafe="Ofício 4433/2026")
    no_assunto = acervo.documento(assunto="Resposta ao ofício 4433/2026")
    acervo.documento(assunto="Resposta ao ofício 4433/2025")
    acervo.documento(observacao="Resposta ao ofício 4433/2026")

    raizes = pesquisa.raizes(acervo.anonimo, q="4433/2026")

    assert set(raizes) == Ids.conjunto(na_epigrafe, no_assunto)


@pytest.mark.spec("PADM-PSQ-057")
@pytest.mark.parametrize(
    "texto", ["PADL 640/2026", "padl 640/2026", "parecer 640/2026"]
)
def test_sigla_ou_nome_do_tipo_junto_do_numero_e_palavra_da_busca(
    acervo, pesquisa, texto
):
    padl = acervo.tipo("publica", "PADL", "Parecer de Proposições Legislativas")
    alvo = acervo.documento(tipo=padl, numero=640, ano=2026)
    acervo.documento(sigla="CTR", epigrafe="Contrato 640/2026")
    acervo.documento(tipo=padl, numero=641, ano=2026)

    assert pesquisa.raizes(acervo.anonimo, q=texto) == [alvo.pk]


@pytest.mark.spec("PADM-PSQ-057")
def test_texto_misto_exige_a_palavra_e_a_referencia(acervo, pesquisa):
    contrato = acervo.tipo("publica", "CT", "Contrato")
    alvo = acervo.documento(tipo=contrato, numero=23, ano=2026)
    acervo.documento(sigla="PT", numero=23, ano=2026)
    acervo.documento(tipo=contrato, numero=24, ano=2026)

    assert pesquisa.raizes(acervo.anonimo, q="contrato 023/2026") == [alvo.pk]


@pytest.mark.spec("PADM-PSQ-057")
def test_referencia_pela_tela(acervo, numeracao):
    resposta = Tela.abrir(acervo.anonimo, "q=PADL+708%2F2026")

    assert Numeracao.nomes(numeracao, Tela.raizes(resposta)) == {
        "epigrafe_padrao",
        "na_epigrafe",
    }


@pytest.mark.spec("PADM-PSQ-057")
def test_parametro_numero_vale_como_texto_da_caixa_unica(acervo, indice):
    citado = acervo.documento(epigrafe="Contrato nº 708/2026")
    acervo.documento(numero=708, epigrafe="Contrato nº 015/2026")
    acervo.documento(epigrafe="Contrato nº 1708/2026")

    resposta = Tela.abrir(acervo.anonimo, "numero=708")

    form = resposta.context["form"]
    assert resposta.status_code == 200
    assert "numero" not in form.fields
    assert form.errors == {}
    assert form.cleaned_data["q"] == "708"
    assert Tela.raizes(resposta) == [citado.pk]


@pytest.mark.spec("PADM-PSQ-057")
@pytest.mark.parametrize(
    "consulta, q",
    [
        ("numero=708", "708"),
        ("q=contrato&numero=708", "contrato 708"),
        ("assunto=contrato&numero=708", "contrato 708"),
        ("numero=abc", "abc"),
        ("numero=", ""),
    ],
)
def test_parametro_numero_e_acrescentado_ao_texto_da_caixa_unica(acervo, consulta, q):
    form = Formulario.de(consulta, [acervo.areas["publica"].pk])

    assert form.errors == {}
    assert form.criterios().q == q


@pytest.mark.spec("PADM-PSQ-057", "PADM-PSQ-066")
@pytest.mark.parametrize("perfil", ["anonimo", "operador"])
def test_numero_com_texto_na_url_vira_texto_da_caixa_unica_sem_erro(acervo, perfil):
    area = "privada" if perfil == "operador" else "publica"
    alvo = acervo.documento(area, assunto="Material abc de escritório")
    acervo.documento(area)

    resposta = Tela.abrir(acervo.usuario(perfil), "numero=abc")

    assert resposta.status_code == 200
    assert resposta.context["form"].errors == {}
    assert resposta.context["form"].cleaned_data["q"] == "abc"
    assert Tela.raizes(resposta) == [alvo.pk]
    assert 'name="numero"' not in Tela.html(resposta)


@pytest.mark.spec("PADM-PSQ-057", "PADM-PSQ-058")
@pytest.mark.parametrize(
    "texto, ao_indice",
    [
        ("contrato 17", "contrato"),
        ("PADL nº 640/2026 papel", "PADL papel"),
        ("017/2026 aditivo", "aditivo"),
    ],
)
def test_indice_recebe_so_as_palavras_sem_a_numeracao(
    acervo, pesquisa, indice, texto, ao_indice
):
    pesquisa.executar(acervo.anonimo, q=texto)

    assert indice.chamadas_ids == [(ao_indice, {acervo.areas["publica"].pk})]


@pytest.mark.spec("PADM-PSQ-057", "PADM-PSQ-058")
def test_busca_so_de_numeracao_nao_consulta_o_indice(acervo, pesquisa, indice):
    citado = acervo.documento(epigrafe="Contrato nº 640/2026")
    outro = acervo.documento(epigrafe="Contrato nº 641/2026")
    indice.resposta_ids = [outro.pk]

    resultado = pesquisa.executar(acervo.anonimo, q="640/2026")
    resposta = Tela.abrir(acervo.anonimo, "q=640%2F2026")

    assert Ids.raizes(resultado) == [citado.pk]
    assert resultado.texto_do_indice == ""
    assert Tela.raizes(resposta) == [citado.pk]
    assert indice.chamadas_ids == []
    assert indice.chamadas_trechos == []


@pytest.mark.spec("PADM-PSQ-057", "PADM-PSQ-058")
def test_documento_do_indice_so_entra_com_a_numeracao_pedida(acervo, pesquisa, indice):
    # "papel" está só no conteúdo dos arquivos: quem entra vem do índice
    na_epigrafe = acervo.documento(epigrafe="Contrato nº 017/2026")
    no_assunto = acervo.documento(epigrafe="Aditivo", assunto="Ao contrato 17/2026")
    sem_a_numeracao = acervo.documento(epigrafe="Contrato nº 018/2026")
    so_o_campo = acervo.documento(numero=17, ano=2026, epigrafe="Contrato nº 9/2026")
    indice.resposta_ids = Ids.de(sem_a_numeracao, so_o_campo, no_assunto, na_epigrafe)

    sem_ano = pesquisa.raizes(acervo.anonimo, q="papel 17")
    com_ano = pesquisa.raizes(acervo.anonimo, q="papel 17/2026")

    assert sem_ano == [na_epigrafe.pk]
    assert set(com_ano) == Ids.conjunto(na_epigrafe, no_assunto)


@pytest.mark.spec("PADM-PSQ-057", "PADM-PSQ-059")
def test_trechos_sao_pedidos_so_com_as_palavras(acervo, indice):
    doc = acervo.documento(epigrafe="Contrato nº 017/2026")
    indice.resposta_ids = [doc.pk]
    indice.resposta_trechos = {doc.pk: "compra de [[papel]]"}

    resposta = Tela.abrir(acervo.anonimo, "q=papel+17")

    assert Tela.raizes(resposta) == [doc.pk]
    assert indice.chamadas_ids[-1][0] == "papel"
    assert indice.chamadas_trechos == [("papel", frozenset([doc.pk]))]
    assert "compra de <mark>papel</mark>" in Tela.resultado_html(resposta)


# ------------------------------------------------------------------ PADM-PSQ-058


@pytest.mark.spec("PADM-PSQ-058")
def test_indice_soma_ids_ao_que_o_banco_achou(acervo, pesquisa, indice):
    no_banco = acervo.documento(assunto="Compra de papel")
    so_no_arquivo = acervo.documento(assunto="Outro assunto")
    acervo.documento(assunto="Nada a ver")
    indice.resposta_ids = [so_no_arquivo.pk]

    raizes = pesquisa.raizes(acervo.anonimo, q="papel")

    assert set(raizes) == Ids.conjunto(no_banco, so_no_arquivo)


@pytest.mark.spec("PADM-PSQ-058")
def test_sem_numeracao_o_indice_recebe_as_palavras_e_os_documentos_dele_entram(
    acervo, pesquisa, indice
):
    no_banco = acervo.documento(assunto="Compra de papel timbrado")
    so_no_arquivo = acervo.documento(epigrafe="Ata da reunião")
    indice.resposta_ids = [so_no_arquivo.pk]

    resultado = pesquisa.executar(acervo.anonimo, q="papel timbrado")

    assert indice.chamadas_ids == [("papel timbrado", {acervo.areas["publica"].pk})]
    assert resultado.texto_do_indice == "papel timbrado"
    assert Ids.raizes(resultado) == Ids.de(so_no_arquivo, no_banco)
    assert {raiz.id: raiz.relevancia for raiz in resultado.raizes} == {
        so_no_arquivo.pk: FiltrosDaPesquisa.PRIMEIRA_DO_INDICE,
        no_banco.pk: FiltrosDaPesquisa.SO_DO_BANCO,
    }


@pytest.mark.spec("PADM-PSQ-058")
def test_documento_de_dentro_achado_no_indice_leva_ao_processo(
    acervo, pesquisa, indice
):
    processo = acervo.documento(sigla="PROC")
    dentro = acervo.anexar(processo, acervo.documento(), date(2026, 2, 1))
    indice.resposta_ids = [dentro.pk]

    resultado = pesquisa.executar(acervo.anonimo, q="papel")

    assert Ids.raizes(resultado) == [processo.pk]
    assert Ids.encontrados(resultado.raizes[0]) == {dentro.pk}


@pytest.mark.spec("PADM-PSQ-058")
@pytest.mark.parametrize(
    "perfil, area_publica, area_esperada",
    [
        ("operador", False, "privada"),
        ("operador", True, "publica"),
        ("anonimo", False, "publica"),
    ],
)
def test_indice_recebe_so_as_areas_da_pesquisa(
    acervo, pesquisa, indice, perfil, area_publica, area_esperada
):
    pesquisa.executar(acervo.usuario(perfil), q="papel", area_publica=area_publica)

    assert indice.chamadas_ids == [("papel", {acervo.areas[area_esperada].pk})]


@pytest.mark.spec("PADM-PSQ-058")
def test_documento_de_fora_das_areas_devolvido_pelo_indice_nao_entra(
    acervo, pesquisa, indice
):
    de_outra_area = acervo.documento("outra")
    privado = acervo.documento("privada")
    indice.resposta_ids = [de_outra_area.pk, privado.pk]

    assert pesquisa.raizes(acervo.anonimo, q="papel") == []
    assert pesquisa.raizes(acervo.operador, q="papel") == [privado.pk]


@pytest.mark.spec("PADM-PSQ-058")
def test_indice_respeita_os_demais_filtros(acervo, pesquisa, indice):
    de_2025 = acervo.documento(ano=2025)
    de_2026 = acervo.documento(ano=2026)
    indice.resposta_ids = [de_2025.pk, de_2026.pk]

    assert pesquisa.raizes(acervo.anonimo, q="papel", ano=2026) == [de_2026.pk]


@pytest.mark.spec("PADM-PSQ-058")
def test_pesquisa_sem_texto_nao_consulta_o_indice(acervo, pesquisa, indice):
    acervo.documento()

    pesquisa.executar(acervo.anonimo, ano=2026)

    assert indice.chamadas_ids == []


@pytest.mark.spec("PADM-PSQ-058")
def test_indice_fora_do_ar_deixa_o_resultado_do_banco(acervo, pesquisa, indice):
    indice.fora_do_ar = True
    doc = acervo.documento(assunto="Compra de papel")
    acervo.documento(assunto="Outro assunto")

    resultado = pesquisa.executar(acervo.anonimo, q="papel")

    assert Ids.raizes(resultado) == [doc.pk]
    assert resultado.indice_indisponivel is True


@pytest.mark.spec("PADM-PSQ-058")
def test_tela_avisa_quando_o_indice_esta_fora_do_ar(acervo, indice):
    doc = acervo.documento(assunto="Compra de papel")
    aviso = "O conteúdo dos arquivos não foi consultado"

    no_ar = Tela.abrir(acervo.anonimo, "q=papel")
    indice.fora_do_ar = True
    fora_do_ar = Tela.abrir(acervo.anonimo, "q=papel")

    assert aviso not in Tela.html(no_ar)
    assert fora_do_ar.status_code == 200
    assert aviso in Tela.html(fora_do_ar)
    assert Tela.raizes(fora_do_ar) == [doc.pk]


@pytest.mark.spec("PADM-PSQ-058")
def test_indice_de_texto_pede_os_ids_das_areas_por_relevancia():
    cliente = ClienteDoSolrFalso(
        RespostaDoSolr([{"django_id": "7"}, {"django_id": "3"}])
    )

    ids = IndiceDeTexto(cliente).ids("contrato aditivo", {5, 2})

    assert ids == [7, 3]
    consulta, parametros = cliente.chamadas[0]
    assert consulta == "contrato aditivo"
    assert parametros["fq"] == [
        "django_ct:protocoloadm.documentoadministrativo",
        "at:(2 OR 5)",
    ]
    assert parametros["fl"] == "django_id"
    assert parametros["rows"] == 2000
    assert parametros["q.op"] == "AND"


@pytest.mark.spec("PADM-PSQ-058")
@pytest.mark.parametrize(
    "texto, consulta",
    [
        ('contrato "aditivo" (2026)', "contrato aditivo 2026"),
        ("text:papel", "text papel"),
        ("+papel -tinta", "papel tinta"),
        ("pap* tint? ~2 ^3", "pap tint 2 3"),
        ("[1 TO 9] {a}", "1 to 9 a"),
        ("708/2026", "708 2026"),
        ("a\\b && c || !d", "a b c d"),
        ("Papel AND Tinta OR NOT Caneta", "papel and tinta or not caneta"),
    ],
)
def test_consulta_ao_indice_sai_sem_a_sintaxe_do_solr(texto, consulta):
    cliente = ClienteDoSolrFalso()

    IndiceDeTexto(cliente).ids(texto, {1})

    assert cliente.chamadas[0][0] == consulta


@pytest.mark.spec("PADM-PSQ-058")
def test_indice_sem_palavras_ou_sem_areas_nao_consulta_o_solr():
    cliente = ClienteDoSolrFalso()
    indice = IndiceDeTexto(cliente)

    assert indice.ids('() "" *', {1}) == []
    assert indice.ids("papel", set()) == []
    assert indice.trechos("papel", []) == {}
    assert cliente.chamadas == []


@pytest.mark.spec("PADM-PSQ-058")
def test_falha_do_solr_vira_indice_indisponivel():
    indice = IndiceDeTexto(ClienteDoSolrFalso(erro=ConnectionError("recusada")))

    with pytest.raises(IndiceIndisponivel):
        indice.ids("papel", {1})
    with pytest.raises(IndiceIndisponivel):
        indice.trechos("papel", [1])


# ------------------------------------------------------------------ PADM-PSQ-059


@pytest.mark.spec("PADM-PSQ-059")
def test_indice_de_texto_devolve_o_trecho_destacado_de_cada_documento():
    chave = "protocoloadm.documentoadministrativo.%d"
    cliente = ClienteDoSolrFalso(
        RespostaDoSolr(
            [
                {"django_id": "7", "id": chave % 7},
                {"django_id": "8", "id": chave % 8},
            ],
            {chave % 7: {"text": ["compra  de [[papel]]\n timbrado"]}, chave % 8: {}},
        )
    )

    trechos = IndiceDeTexto(cliente).trechos("papel", [7, 8])

    assert trechos == {7: "compra de [[papel]] timbrado"}
    consulta, parametros = cliente.chamadas[0]
    assert consulta == "papel"
    assert parametros["fq"] == [
        "django_ct:protocoloadm.documentoadministrativo",
        "django_id:(7 OR 8)",
    ]
    assert parametros["hl"] == "true"
    assert parametros["hl.simple.pre"] == "[["
    assert parametros["hl.simple.post"] == "]]"
    assert parametros["rows"] == 2


@pytest.mark.spec("PADM-PSQ-059")
def test_trecho_do_arquivo_aparece_no_cartao(acervo, indice):
    processo = acervo.documento(sigla="PROC")
    dentro = acervo.anexar(processo, acervo.documento(), date(2026, 2, 1))
    isolada = acervo.documento()
    privado = acervo.documento("privada")
    indice.resposta_ids = [dentro.pk, isolada.pk, privado.pk]
    indice.resposta_trechos = {
        dentro.pk: "contrato de [[papel]] timbrado",
        isolada.pk: "<b>[[papel]]</b> & tinta",
        privado.pk: "trecho de documento [[privado]]",
    }

    resposta = Tela.abrir(acervo.anonimo, "q=papel")

    cartoes = {c.raiz.documento.pk: c for c in resposta.context["cartoes"]}
    assert set(cartoes) == Ids.conjunto(processo, isolada)
    assert cartoes[processo.pk].itens[0].trecho == "contrato de [[papel]] timbrado"
    assert cartoes[isolada.pk].raiz.trecho == "<b>[[papel]]</b> & tinta"
    html = Tela.resultado_html(resposta)
    assert "contrato de <mark>papel</mark> timbrado" in html
    assert "&lt;b&gt;<mark>papel</mark>&lt;/b&gt; &amp; tinta" in html
    assert "trecho de documento" not in html
    # os trechos são pedidos só para os documentos da página, que o usuário alcança
    assert indice.chamadas_trechos == [
        ("papel", frozenset(Ids.de(processo, dentro, isolada)))
    ]


@pytest.mark.spec("PADM-PSQ-059")
def test_sem_texto_os_trechos_nao_sao_pedidos(acervo, indice):
    acervo.documento()

    Tela.abrir(acervo.anonimo, "ano=2026")

    assert indice.chamadas_trechos == []


@pytest.mark.spec("PADM-PSQ-059")
def test_trecho_encontrado_escapa_o_html_e_destaca_so_as_marcas():
    html = TrechoEncontrado(
        '<script>alert("x")</script> [[papel]] & <i>tinta</i>'
    ).html()

    assert html == (
        "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; <mark>papel</mark> "
        "&amp; &lt;i&gt;tinta&lt;/i&gt;"
    )


@pytest.mark.spec("PADM-PSQ-059")
def test_trecho_longo_e_encurtado_sem_deixar_marca_aberta():
    longo = "x" * 300 + " [[um dois tres quatro]] fim"

    html = TrechoEncontrado(longo).html()

    assert html == "x" * 300
    assert "<mark>" not in html


@pytest.mark.spec("PADM-PSQ-059")
def test_trecho_longo_mantem_a_marca_fechada():
    longo = "[[papel]] " + "palavra " * 60

    html = TrechoEncontrado(longo).html()

    assert html.startswith("<mark>papel</mark> palavra")
    assert len(TrechoEncontrado(longo).encurtado()) <= TrechoEncontrado.TAMANHO
    assert html.count("<mark>") == html.count("</mark>") == 1


@pytest.mark.spec("PADM-PSQ-059")
def test_filtro_de_template_do_trecho():
    assert trecho_encontrado("a [[b]] <c>") == "a <mark>b</mark> &lt;c&gt;"


# ------------------------------------------------------------------ PADM-PSQ-061


@pytest.fixture
def processos_e_contratos(acervo):
    proc = acervo.tipo("publica", "PROC", "Processo de compra", processo=True)
    ctr = acervo.tipo("publica", "CTR", "Contrato")
    processo = acervo.documento(tipo=proc)
    acervo.anexar(processo, acervo.documento(tipo=ctr), date(2026, 2, 1))
    return {
        "proc": proc,
        "ctr": ctr,
        "processo": processo,
        "contrato_isolado": acervo.documento(tipo=ctr),
        "aviso": acervo.documento(sigla="AV"),
    }


@pytest.mark.spec("PADM-PSQ-061")
def test_documento_filtra_pelo_tipo_de_qualquer_documento(
    acervo, pesquisa, processos_e_contratos
):
    dados = processos_e_contratos

    raizes = pesquisa.raizes(acervo.anonimo, documento=dados["ctr"].pk)

    assert set(raizes) == Ids.conjunto(dados["processo"], dados["contrato_isolado"])


@pytest.mark.spec("PADM-PSQ-061")
def test_processo_filtra_pelo_tipo_da_raiz(acervo, pesquisa, processos_e_contratos):
    dados = processos_e_contratos

    assert pesquisa.raizes(acervo.anonimo, processo=dados["proc"].pk) == [
        dados["processo"].pk
    ]
    assert pesquisa.raizes(acervo.anonimo, processo=dados["ctr"].pk) == [
        dados["contrato_isolado"].pk
    ]
    assert pesquisa.raizes(
        acervo.anonimo, processo=dados["proc"].pk, documento=dados["ctr"].pk
    ) == [dados["processo"].pk]


@pytest.mark.spec("PADM-PSQ-061")
def test_parametro_tipo_vale_como_documento(acervo, processos_e_contratos):
    dados = processos_e_contratos

    resposta = Tela.abrir(acervo.anonimo, f"tipo={dados['ctr'].pk}")

    assert set(Tela.raizes(resposta)) == Ids.conjunto(
        dados["processo"], dados["contrato_isolado"]
    )
    assert resposta.context["form"].cleaned_data["documento"] == dados["ctr"].pk


@pytest.mark.spec("PADM-PSQ-061")
def test_processo_e_documento_pela_tela(acervo, processos_e_contratos):
    dados = processos_e_contratos

    processo = Tela.abrir(acervo.anonimo, f"processo={dados['proc'].pk}")
    documento = Tela.abrir(acervo.anonimo, f"documento={dados['ctr'].pk}")

    assert Tela.raizes(processo) == [dados["processo"].pk]
    assert set(Tela.raizes(documento)) == Ids.conjunto(
        dados["processo"], dados["contrato_isolado"]
    )


@pytest.mark.spec("PADM-PSQ-061")
def test_opcoes_trazem_so_tipos_com_documento_nas_areas(acervo):
    com_documento = acervo.tipo("publica", "CT", "Contrato")
    acervo.documento(tipo=com_documento)
    acervo.tipo("publica", "XX", "Sem documento")
    de_outra_area = acervo.tipo("privada", "PR", "Da área privada")
    acervo.documento("privada", tipo=de_outra_area)

    tipos = OpcoesDaPesquisa([acervo.areas["publica"].pk]).tipos()

    assert tipos == [com_documento]


@pytest.mark.spec("PADM-PSQ-061")
def test_selects_agrupam_os_tipos_e_processo_traz_so_tipos_de_processo(acervo):
    publica = acervo.areas["publica"]
    licitacoes = baker.make(Grupo, workspace=publica, nome="Licitações", ordem=10)
    contratos = baker.make(Grupo, workspace=publica, nome="Contratos", ordem=20)
    pregao = acervo.tipo("publica", "PRE", "Pregão", processo=True, grupo=licitacoes)
    contrato = acervo.tipo("publica", "CT", "Contrato", grupo=contratos)
    aviso = acervo.tipo("publica", "AV", "Aviso")
    for tipo in (pregao, contrato, aviso):
        acervo.documento(tipo=tipo)

    form = Tela.abrir(acervo.anonimo).context["form"]

    vazio = ("", "---------")
    assert form.fields["documento"].choices == [
        vazio,
        ("Licitações", [(pregao.pk, "Pregão (PRE)")]),
        ("Contratos", [(contrato.pk, "Contrato (CT)")]),
        ("Outros", [(aviso.pk, "Aviso (AV)")]),
    ]
    assert form.fields["processo"].choices == [
        vazio,
        ("Licitações", [(pregao.pk, "Pregão (PRE)")]),
    ]


@pytest.mark.spec("PADM-PSQ-061")
def test_tipo_de_outra_area_e_valor_invalido(acervo):
    alvo = acervo.documento()
    privado = acervo.tipo("privada", "PR", "Da área privada")
    acervo.documento("privada", tipo=privado)

    resposta = Tela.abrir(acervo.anonimo, f"tipo={privado.pk}")

    assert resposta.status_code == 200
    assert "documento" in resposta.context["form"].errors
    assert Tela.raizes(resposta) == [alvo.pk]


# ------------------------------------------------------------------ PADM-PSQ-062


@pytest.mark.spec("PADM-PSQ-062")
@pytest.mark.parametrize(
    "criterios, atende, nao_atende",
    [
        ({"ano": 2025}, {"ano": 2025}, {"ano": 2026}),
        (
            {"data_inicial": date(2026, 3, 1)},
            {"data": date(2026, 3, 10)},
            {"data": date(2026, 2, 10)},
        ),
        (
            {"data_final": date(2026, 2, 28)},
            {"data": date(2026, 2, 10)},
            {"data": date(2026, 3, 10)},
        ),
        (
            {"vencimento_inicial": date(2026, 6, 1)},
            {"data_vencimento": date(2026, 6, 30)},
            {"data_vencimento": date(2026, 5, 30)},
        ),
        (
            {"vencimento_final": date(2026, 6, 1)},
            {"data_vencimento": date(2026, 5, 30)},
            {"data_vencimento": date(2026, 6, 30)},
        ),
        ({"interessado": "omega"}, {"interessado": "Construtora Ômega"}, {}),
        ({"numero_externo": 9001}, {"numero_externo": 9001}, {"numero_externo": 9002}),
    ],
)
def test_filtro_e_conferido_no_documento(
    acervo, pesquisa, criterios, atende, nao_atende
):
    alvo = acervo.documento(**atende)
    acervo.documento(**nao_atende)

    assert pesquisa.raizes(acervo.anonimo, **criterios) == [alvo.pk]


@pytest.mark.spec("PADM-PSQ-062")
@pytest.mark.parametrize("dv, dias", [("1", 10), ("1", 0), ("-1", -10), ("-1", 0)])
def test_dv_filtra_pelo_vencimento_em_relacao_a_hoje(acervo, pesquisa, dv, dias):
    hoje = Datas.hoje()
    alvo = acervo.documento(data_vencimento=hoje + timedelta(days=dias))
    oposto = -10 if dv == "1" else 10
    acervo.documento(data_vencimento=hoje + timedelta(days=oposto))
    acervo.documento()

    assert pesquisa.raizes(acervo.anonimo, dv=dv) == [alvo.pk]


@pytest.mark.spec("PADM-PSQ-062")
def test_protocolo_filtra_pelo_numero_do_protocolo_do_documento(acervo, pesquisa):
    alvo = acervo.documento()
    outro = acervo.documento()
    acervo.documento()
    for doc, numero in ((alvo, 555), (outro, 556)):
        protocolo = baker.make(
            Protocolo, numero=numero, ano=2026, tipo_processo=0, email=""
        )
        DocumentoAdministrativo.objects.filter(pk=doc.pk).update(protocolo=protocolo)

    assert pesquisa.raizes(acervo.anonimo, protocolo=555) == [alvo.pk]


@pytest.mark.spec("PADM-PSQ-062")
def test_filtros_sao_conferidos_no_mesmo_documento(acervo, pesquisa):
    processo = acervo.documento(sigla="PROC", ano=2026)
    acervo.anexar(
        processo,
        acervo.documento(ano=2025, interessado="Construtora Alfa"),
        date(2026, 2, 1),
    )
    acervo.anexar(
        processo,
        acervo.documento(ano=2026, interessado="Papelaria Beta"),
        date(2026, 2, 2),
    )

    assert pesquisa.raizes(acervo.anonimo, ano=2026, interessado="alfa") == []
    assert pesquisa.raizes(acervo.anonimo, ano=2025, interessado="alfa") == [
        processo.pk
    ]
    assert pesquisa.raizes(acervo.anonimo, ano=2026, interessado="beta") == [
        processo.pk
    ]


@pytest.mark.spec("PADM-PSQ-062")
def test_raiz_entra_quando_ela_mesma_atende(acervo, pesquisa):
    processo = acervo.documento(sigla="PROC", ano=2025)
    acervo.anexar(processo, acervo.documento(ano=2026), date(2026, 2, 1))

    resultado = pesquisa.executar(acervo.anonimo, ano=2025)

    assert Ids.raizes(resultado) == [processo.pk]
    assert Ids.encontrados(resultado.raizes[0]) == {processo.pk}


@pytest.mark.spec("PADM-PSQ-062")
def test_filtros_pela_tela(acervo):
    alvo = acervo.documento(
        ano=2025,
        data=date(2025, 3, 10),
        data_vencimento=date(2026, 6, 30),
        interessado="Construtora Ômega",
        numero_externo=9001,
    )
    acervo.documento(ano=2025, data=date(2025, 3, 10), interessado="Papelaria")
    consulta = (
        "ano=2025&data_0=01/03/2025&data_1=31/03/2025&data_vencimento_0=01/06/2026"
        "&data_vencimento_1=01/07/2026&interessado=omega&numero_externo=9001"
    )

    resposta = Tela.abrir(acervo.anonimo, consulta)

    assert resposta.context["form"].errors == {}
    assert Tela.raizes(resposta) == [alvo.pk]


# ------------------------------------------------------------------ PADM-PSQ-063


@pytest.mark.spec("PADM-PSQ-063")
def test_ultima_tramitacao_e_a_mais_recente_pela_data(acervo, pesquisa, tramitacoes):
    doc = acervo.documento()
    # a mais recente pela data é gravada antes, com o id menor
    tramitacoes.tramitar(doc, date(2026, 3, 1), "Encerrada", unidade=1)
    tramitacoes.tramitar(doc, date(2026, 1, 1), "Em andamento", unidade=0)
    status = tramitacoes.status
    unidades = tramitacoes.unidades

    assert pesquisa.raizes(acervo.anonimo, situacao=status["Encerrada"].pk) == [doc.pk]
    assert pesquisa.raizes(acervo.anonimo, situacao=status["Em andamento"].pk) == []
    assert pesquisa.raizes(acervo.anonimo, localizacao=unidades[1].pk) == [doc.pk]
    assert pesquisa.raizes(acervo.anonimo, localizacao=unidades[0].pk) == []


@pytest.mark.spec("PADM-PSQ-063")
def test_ultima_tramitacao_desempata_pelo_id(acervo, pesquisa, tramitacoes):
    doc = acervo.documento()
    tramitacoes.tramitar(doc, date(2026, 2, 1), "Suspensa")
    tramitacoes.tramitar(doc, date(2026, 2, 1), "Encerrada")
    status = tramitacoes.status

    assert pesquisa.raizes(acervo.anonimo, situacao=status["Encerrada"].pk) == [doc.pk]
    assert pesquisa.raizes(acervo.anonimo, situacao=status["Suspensa"].pk) == []


@pytest.mark.spec("PADM-PSQ-063")
def test_situacao_e_localizacao_conferem_a_mesma_ultima_tramitacao(
    acervo, pesquisa, tramitacoes
):
    doc = acervo.documento()
    tramitacoes.tramitar(doc, date(2026, 1, 1), "Encerrada", unidade=0)
    tramitacoes.tramitar(doc, date(2026, 3, 1), "Encerrada", unidade=1)
    encerrada = tramitacoes.status["Encerrada"].pk
    unidades = tramitacoes.unidades

    assert pesquisa.raizes(
        acervo.anonimo, situacao=encerrada, localizacao=unidades[1].pk
    ) == [doc.pk]
    assert (
        pesquisa.raizes(acervo.anonimo, situacao=encerrada, localizacao=unidades[0].pk)
        == []
    )


@pytest.mark.spec("PADM-PSQ-063")
def test_situacao_do_documento_de_dentro_leva_ao_processo(
    acervo, pesquisa, tramitacoes
):
    processo = acervo.documento(sigla="PROC")
    dentro = acervo.anexar(processo, acervo.documento(), date(2026, 2, 1))
    tramitacoes.tramitar(processo, date(2026, 3, 1), "Em andamento")
    tramitacoes.tramitar(dentro, date(2026, 3, 1), "Encerrada")

    raizes = pesquisa.raizes(
        acervo.anonimo, situacao=tramitacoes.status["Encerrada"].pk
    )

    assert raizes == [processo.pk]


@pytest.mark.spec("PADM-PSQ-063")
def test_cartao_mostra_a_ultima_tramitacao(acervo, tramitacoes):
    doc = acervo.documento()
    ultima = tramitacoes.tramitar(doc, date(2026, 3, 1), "Encerrada", unidade=1)
    tramitacoes.tramitar(doc, date(2026, 1, 1), "Em andamento", unidade=0)

    resposta = Tela.abrir(acervo.anonimo)

    cartao = resposta.context["cartoes"][0]
    assert cartao.raiz.tramitacao.pk == ultima.pk
    assert "<strong>Situação:</strong> Encerrada" in Tela.resultado_html(resposta)


@pytest.mark.spec("PADM-PSQ-063")
def test_situacao_pela_tela_com_o_rotulo_situacao(acervo, tramitacoes):
    doc = acervo.documento()
    acervo.documento()
    tramitacoes.tramitar(doc, date(2026, 3, 1), "Encerrada")

    resposta = Tela.abrir(acervo.anonimo, f"tas={tramitacoes.status['Encerrada'].pk}")

    assert Tela.raizes(resposta) == [doc.pk]
    assert str(resposta.context["form"].fields["tas"].label) == "Situação"


@pytest.mark.spec("PADM-PSQ-063")
def test_situacao_nao_e_campo_do_formulario_e_vale_pela_url(acervo, tramitacoes):
    doc = acervo.documento()
    acervo.documento()
    tramitacoes.tramitar(doc, date(2026, 3, 1), "Encerrada")

    sem_filtro = Tela.abrir(acervo.anonimo)
    filtrada = Tela.abrir(acervo.anonimo, f"tas={tramitacoes.status['Encerrada'].pk}")

    assert 'name="tas"' not in Tela.html(sem_filtro)
    assert 'name="tas"' not in Tela.html(filtrada)
    assert Tela.raizes(filtrada) == [doc.pk]
    assert "Situação" in [str(e["rotulo"]) for e in filtrada.context["etiquetas"]]


@pytest.mark.spec("PADM-PSQ-063")
def test_situacao_nao_e_campo_do_formulario_do_operador(acervo):
    acervo.documento("privada")

    resposta = Tela.abrir(acervo.usuario("operador"))

    assert 'name="tas"' not in Tela.html(resposta)


# ------------------------------------------------------------------ PADM-PSQ-064


@pytest.fixture
def assinaturas(acervo):
    return {
        "sem_metadados": acervo.documento(),
        "sem_a_chave": acervo.documento(metadata={"zipfile": {}}),
        "lista_vazia": acervo.documento(
            metadata={"signs": {"texto_integral": {"signs": []}}}
        ),
        "assinado": acervo.documento(
            metadata={"signs": {"texto_integral": {"signs": [{"autor": "Fulano"}]}}}
        ),
    }


@pytest.mark.spec("PADM-PSQ-064")
@pytest.mark.parametrize(
    "assinatura, esperados",
    [
        ("0", {"sem_metadados", "sem_a_chave", "lista_vazia"}),
        ("1", {"assinado"}),
        ("", {"sem_metadados", "sem_a_chave", "lista_vazia", "assinado"}),
    ],
)
def test_filtro_de_assinatura(acervo, pesquisa, assinaturas, assinatura, esperados):
    raizes = set(pesquisa.raizes(acervo.anonimo, assinatura=assinatura))

    assert {nome for nome, doc in assinaturas.items() if doc.pk in raizes} == esperados


@pytest.mark.spec("PADM-PSQ-064")
def test_filtro_de_assinatura_pela_tela(acervo, assinaturas):
    sem = set(Tela.raizes(Tela.abrir(acervo.anonimo, "signeds=0")))
    com = set(Tela.raizes(Tela.abrir(acervo.anonimo, "signeds=1")))

    assert sem == {
        assinaturas[nome].pk for nome in ("sem_metadados", "sem_a_chave", "lista_vazia")
    }
    assert com == {assinaturas["assinado"].pk}


@pytest.mark.spec("PADM-PSQ-064")
@pytest.mark.parametrize("perfil", ["anonimo", "operador"])
def test_assinatura_nao_e_campo_do_formulario(acervo, perfil):
    area = "privada" if perfil == "operador" else "publica"
    acervo.documento(area)

    resposta = Tela.abrir(acervo.usuario(perfil))

    assert 'name="signeds"' not in Tela.html(resposta)


# ------------------------------------------------------------------ PADM-PSQ-065


@pytest.mark.spec("PADM-PSQ-065")
def test_anos_sao_so_dos_documentos_das_areas_da_pesquisa(acervo):
    acervo.documento("publica", ano=2024)
    acervo.documento("publica", ano=2026)
    acervo.documento("publica", ano=2026)
    acervo.documento("privada", ano=2019)
    acervo.documento("outra", ano=2010)
    vazio = ("", "---------")

    anonimo = Tela.abrir(acervo.anonimo).context["form"]
    operador = Tela.abrir(acervo.operador).context["form"]
    operador_nas_publicas = Tela.abrir(acervo.operador, "area=publica").context["form"]

    assert OpcoesDaPesquisa([acervo.areas["publica"].pk]).anos() == [2026, 2024]
    assert anonimo.fields["ano"].choices == [vazio, (2026, 2026), (2024, 2024)]
    assert operador.fields["ano"].choices == [vazio, (2019, 2019)]
    assert operador_nas_publicas.fields["ano"].choices == [
        vazio,
        (2026, 2026),
        (2024, 2024),
    ]


# ------------------------------------------------------------------ PADM-PSQ-066


@pytest.mark.spec("PADM-PSQ-066")
def test_campos_do_operador_so_aparecem_para_o_operador(acervo):
    campos = PesquisaDocumentoForm.CAMPOS_DO_OPERADOR + ("area",)

    do_operador = Tela.html(Tela.abrir(acervo.operador))
    do_anonimo = Tela.html(Tela.abrir(acervo.anonimo))

    for campo in campos:
        assert f'name="{campo}"' in do_operador, campo
        assert f'name="{campo}"' not in do_anonimo, campo


@pytest.mark.spec("PADM-PSQ-066")
@pytest.mark.parametrize(
    "consulta, campo",
    [
        ("tas=abc", "tas"),
        ("ano=xx", "ano"),
        ("ano=1900", "ano"),
        ("data_0=31/02/2026", "data_0"),
        ("data_vencimento_1=amanha", "data_vencimento_1"),
        ("signeds=talvez", "signeds"),
        ("dv=2", "dv"),
    ],
)
@pytest.mark.parametrize("perfil", ["anonimo", "operador"])
def test_valor_invalido_e_ignorado_e_o_erro_aparece_no_campo(
    acervo, perfil, consulta, campo
):
    area = "privada" if perfil == "operador" else "publica"
    doc = acervo.documento(area)

    resposta = Tela.abrir(acervo.usuario(perfil), consulta)

    assert resposta.status_code == 200
    erros = resposta.context["form"].errors
    assert campo in erros
    assert Tela.raizes(resposta) == [doc.pk]
    no_formulario = campo not in ("dv", "tas", "signeds") and (
        perfil == "operador" or campo not in PesquisaDocumentoForm.CAMPOS_DO_OPERADOR
    )
    if no_formulario:
        assert escape(erros[campo][0]) in Tela.html(resposta)


@pytest.mark.spec("PADM-PSQ-066")
@pytest.mark.parametrize("perfil", ["anonimo", "sem_area", "sem_permissao"])
def test_filtros_do_operador_valem_pela_url_para_quem_nao_e_operador(
    acervo, tramitacoes, perfil
):
    alvo = acervo.documento(
        interessado="Construtora Ômega",
        numero_externo=9001,
        metadata={"signs": {"texto_integral": {"signs": [{"autor": "Fulano"}]}}},
    )
    outro = acervo.documento(interessado="Papelaria", numero_externo=9002)
    protocolo = baker.make(Protocolo, numero=555, ano=2026, tipo_processo=0, email="")
    DocumentoAdministrativo.objects.filter(pk=alvo.pk).update(protocolo=protocolo)
    tramitacoes.tramitar(alvo, date(2026, 3, 1), "Encerrada", unidade=1)
    tramitacoes.tramitar(outro, date(2026, 3, 1), "Encerrada", unidade=0)
    usuario = acervo.usuario(perfil)
    cliente = Navegador.de(usuario)
    unidade = tramitacoes.unidades[1].pk

    for consulta in (
        "interessado=omega",
        "numero_externo=9001",
        "protocolo__numero=555",
        f"tramitacaoadministrativo__unidade_tramitacao_destino={unidade}",
        "signeds=1",
    ):
        resposta = Tela.abrir(usuario, consulta, cliente=cliente)
        assert resposta.context["form"].errors == {}, consulta
        assert Tela.raizes(resposta) == [alvo.pk], consulta


# ------------------------------------------------------------------ PADM-PSQ-067


@pytest.mark.spec("PADM-PSQ-067")
def test_etiquetas_mostram_os_filtros_em_uso_e_o_endereco_sem_cada_um(acervo):
    contrato = acervo.tipo("publica", "CTR", "Contrato")
    acervo.documento(tipo=contrato, ano=2026)
    dados = QueryDict(
        f"q=papel&tipo={contrato.pk}&ano=2026&data_vencimento_0=01/02/2026&dv=1"
        "&o=data_desc&page=2"
    )
    form = Formulario.de(dados.urlencode(), [acervo.areas["publica"].pk])

    etiquetas = {
        str(e["rotulo"]): e for e in EtiquetasDosFiltros(form, dados, {}).lista()
    }

    assert set(etiquetas) == {
        "Busca",
        "Documento",
        "Ano",
        "Vencimento a partir de",
        "Vencimento",
    }
    assert etiquetas["Busca"]["valor"] == "papel"
    assert etiquetas["Documento"]["valor"] == "Contrato (CTR)"
    assert etiquetas["Ano"]["valor"] == 2026
    assert etiquetas["Vencimento a partir de"]["valor"] == "01/02/2026"
    assert str(etiquetas["Vencimento"]["valor"]) == "a vencer"
    sem_documento = QueryDict(etiquetas["Documento"]["url"].lstrip("?"))
    assert "tipo" not in sem_documento and "documento" not in sem_documento
    assert "page" not in sem_documento
    assert sem_documento["q"] == "papel"
    assert sem_documento["o"] == "data_desc"
    sem_ano = QueryDict(etiquetas["Ano"]["url"].lstrip("?"))
    assert "ano" not in sem_ano
    assert sem_ano["tipo"] == str(contrato.pk)


@pytest.mark.spec("PADM-PSQ-067")
@pytest.mark.parametrize(
    "consulta, busca",
    [
        ("assunto=papel&ano=2026", "papel"),
        ("numero=708&ano=2026", "708"),
        ("q=contrato&numero=708&ano=2026", "contrato 708"),
        ("assunto=papel&numero=708&ano=2026", "papel 708"),
    ],
)
def test_etiqueta_da_busca_remove_tambem_os_parametros_antigos(acervo, consulta, busca):
    acervo.documento()
    dados = QueryDict(consulta)
    form = Formulario.de(dados.urlencode(), [acervo.areas["publica"].pk])

    etiquetas = {
        str(e["rotulo"]): e for e in EtiquetasDosFiltros(form, dados, {}).lista()
    }

    assert set(etiquetas) == {"Busca", "Ano"}
    assert etiquetas["Busca"]["valor"] == busca
    assert QueryDict(etiquetas["Busca"]["url"].lstrip("?")).dict() == {"ano": "2026"}


@pytest.mark.spec("PADM-PSQ-067")
def test_etiqueta_do_grupo_mostra_o_nome_do_grupo(acervo):
    grupo = baker.make(Grupo, workspace=acervo.areas["publica"], nome="Licitações")
    acervo.documento(tipo=acervo.tipo("publica", "PRE", "Pregão", grupo=grupo))
    dados = QueryDict(f"grupo={grupo.pk}")
    form = Formulario.de(dados.urlencode(), [acervo.areas["publica"].pk])

    etiquetas = EtiquetasDosFiltros(form, dados, {grupo.pk: "Licitações"}).lista()

    assert [(str(e["rotulo"]), e["valor"]) for e in etiquetas] == [
        ("Grupo", "Licitações")
    ]


@pytest.mark.spec("PADM-PSQ-067")
def test_atalhos_contam_as_raizes_por_grupo_e_por_ano(acervo, pesquisa):
    publica = acervo.areas["publica"]
    licitacoes = baker.make(Grupo, workspace=publica, nome="Licitações", ordem=10)
    contratos = baker.make(Grupo, workspace=publica, nome="Contratos", ordem=20)
    pregao = acervo.tipo("publica", "PRE", "Pregão", grupo=licitacoes)
    contrato = acervo.tipo("publica", "CT", "Contrato", grupo=contratos)
    acervo.documento(tipo=pregao, ano=2026)
    acervo.documento(tipo=pregao, ano=2026)
    acervo.documento(tipo=contrato, ano=2025)
    acervo.documento(sigla="AV", ano=2025)
    resultado = pesquisa.executar(acervo.anonimo)
    nomes = {licitacoes.pk: "Licitações", contratos.pk: "Contratos"}

    atalhos = AtalhosDaPesquisa(resultado, QueryDict("q=x&page=3"), nomes)

    grupos = atalhos.grupos()
    assert [(a["nome"], a["quantidade"]) for a in grupos] == [
        ("Licitações", 2),
        ("Contratos", 1),
    ]
    assert QueryDict(grupos[0]["url"].lstrip("?")).dict() == {
        "q": "x",
        "grupo": str(licitacoes.pk),
    }
    anos = atalhos.anos()
    assert [(a["nome"], a["quantidade"]) for a in anos] == [(2026, 2), (2025, 2)]
    assert QueryDict(anos[1]["url"].lstrip("?")).dict() == {"q": "x", "ano": "2025"}


@pytest.mark.spec("PADM-PSQ-067")
def test_atalho_do_grupo_filtra_pelo_grupo_da_raiz(acervo):
    publica = acervo.areas["publica"]
    licitacoes = baker.make(Grupo, workspace=publica, nome="Licitações", ordem=10)
    contratos = baker.make(Grupo, workspace=publica, nome="Contratos", ordem=20)
    pregoes = [
        acervo.documento(tipo=acervo.tipo("publica", "PRE", grupo=licitacoes))
        for _ in range(2)
    ]
    acervo.documento(tipo=acervo.tipo("publica", "CT", grupo=contratos))

    resposta = Tela.abrir(acervo.anonimo)
    atalho = resposta.context["atalhos_por_grupo"][0]
    filtrada = Tela.abrir(acervo.anonimo, atalho["url"].lstrip("?"))

    assert (atalho["nome"], atalho["quantidade"]) == ("Licitações", 2)
    assert set(Tela.raizes(filtrada)) == Ids.conjunto(*pregoes)
    assert [str(e["rotulo"]) for e in filtrada.context["etiquetas"]] == ["Grupo"]


@pytest.mark.spec("PADM-PSQ-067")
def test_pagina_nao_tem_o_titulo_calculado_pelos_filtros(acervo, tramitacoes):
    doc = acervo.documento(ano=2026)
    tramitacoes.tramitar(doc, date(2026, 3, 1), "Encerrada")
    situacao = tramitacoes.status["Encerrada"]

    resposta = Tela.abrir(
        acervo.anonimo, f"ano=2026&tas={situacao.pk}&data_vencimento_0=01/01/2026"
    )

    titulo = str(resposta.context["title"])
    assert "em 2026" not in titulo
    assert "com vencimento" not in titulo
    assert "Pesquisa de Documentos Administrativos" not in titulo
    assert not hasattr(DocumentoAdministrativoCrud.ListView, "titulo")
    assert [str(e["rotulo"]) for e in resposta.context["etiquetas"]] == [
        "Ano",
        "Vencimento a partir de",
        "Situação",
    ]


# ------------------------------------------------------------------ PADM-PSQ-068


@pytest.mark.spec("PADM-PSQ-068")
@pytest.mark.parametrize(
    "criterios, tem_texto, esperada",
    [
        ({}, False, "andamento"),
        ({}, True, "relevancia"),
        ({"vencimento_inicial": date(2026, 1, 1)}, False, "venc_asc"),
        ({"vencimento_final": date(2026, 1, 1)}, False, "venc_desc"),
        (
            {
                "vencimento_inicial": date(2026, 1, 1),
                "vencimento_final": date(2026, 2, 1),
            },
            False,
            "venc_asc",
        ),
        ({"dv": "1"}, False, "venc_asc"),
        ({"dv": "-1"}, False, "venc_desc"),
        ({"dv": "1"}, True, "relevancia"),
        ({"ano": 2026}, False, "andamento"),
        ({"ordem": "data_desc"}, True, "data_desc"),
        ({"ordem": "data_asc", "dv": "1"}, False, "data_asc"),
        ({"ordem": "venc_desc"}, False, "venc_desc"),
        ({"ordem": "andamento"}, True, "andamento"),
        ({"ordem": "dataPUBd"}, True, "andamento"),
        ({"ordem": "dataDOCd"}, False, "data_desc"),
        ({"ordem": "dataDOCc"}, False, "data_asc"),
        ({"ordem": "dataVENd"}, False, "venc_desc"),
        ({"ordem": "dataVENc"}, False, "venc_asc"),
        ({"ordem": "desconhecida"}, False, "andamento"),
    ],
)
def test_ordem_escolhida(criterios, tem_texto, esperada):
    escolhida = OrdenacaoDaPesquisa().escolhida(
        CriteriosDaPesquisa(**criterios), tem_texto
    )

    assert escolhida == esperada


class Raizes:
    """Raízes prontas para ordenar: id, data do documento, andamento, vencimentos dos
    documentos encontrados e posição na relevância."""

    @staticmethod
    def de(pk, data, andamento, vencimentos=(), posicao=10):
        return RaizEncontrada(
            id=pk,
            tipo_id=1,
            grupo_id=None,
            ano=data.year,
            data=data,
            atualizacao=None,
            andamento=andamento,
            encontrados=[(pk * 100 + i, posicao, v) for i, v in enumerate(vencimentos)]
            or [(pk, posicao, None)],
        )

    @classmethod
    def exemplo(cls):
        return [
            cls.de(1, date(2026, 1, 1), date(2026, 5, 1), [date(2026, 9, 1)], 3),
            cls.de(2, date(2026, 3, 1), date(2026, 2, 1), [date(2026, 7, 1)], 0),
            cls.de(
                3,
                date(2026, 2, 1),
                date(2026, 4, 1),
                [date(2026, 8, 1), date(2026, 6, 1)],
                1,
            ),
        ]


@pytest.mark.spec("PADM-PSQ-068")
@pytest.mark.parametrize(
    "ordem, ids",
    [
        ("andamento", [1, 3, 2]),
        ("relevancia", [2, 3, 1]),
        ("data_desc", [2, 3, 1]),
        ("data_asc", [1, 3, 2]),
        ("venc_asc", [3, 2, 1]),
        ("venc_desc", [1, 3, 2]),
    ],
)
def test_ordenar_as_raizes(ordem, ids):
    ordenadas = OrdenacaoDaPesquisa().ordenar(Raizes.exemplo(), ordem)

    assert [raiz.id for raiz in ordenadas] == ids


@pytest.mark.spec("PADM-PSQ-068")
def test_relevancia_poe_a_numeracao_na_epigrafe_antes_da_citada_so_no_assunto(
    acervo, pesquisa
):
    # o andamento vai ao contrário da relevância, para a ordem não vir dele
    na_epigrafe = acervo.documento(
        epigrafe="Contrato nº 708/2026", atualizacao=date(2026, 1, 1)
    )
    no_assunto = acervo.documento(
        epigrafe="Aditivo",
        assunto="Aditivo ao contrato 708/2026",
        atualizacao=date(2026, 3, 1),
    )
    pelo_padrao = acervo.documento(numero=708, ano=2026, atualizacao=date(2026, 2, 1))

    resultado = pesquisa.executar(acervo.anonimo, q="708/2026")

    assert resultado.ordem == "relevancia"
    assert Ids.raizes(resultado) == Ids.de(pelo_padrao, na_epigrafe, no_assunto)
    assert {raiz.id: raiz.relevancia for raiz in resultado.raizes} == {
        pelo_padrao.pk: FiltrosDaPesquisa.NA_EPIGRAFE,
        na_epigrafe.pk: FiltrosDaPesquisa.NA_EPIGRAFE,
        no_assunto.pk: FiltrosDaPesquisa.NO_ASSUNTO,
    }


@pytest.mark.spec("PADM-PSQ-068")
def test_relevancia_poe_a_numeracao_antes_dos_do_indice_e_dos_so_do_banco(
    acervo, pesquisa, indice
):
    # com numeração, quem o índice acha fica na posição da numeração que traz
    do_indice_no_assunto = acervo.documento(
        epigrafe="Aditivo",
        assunto="Aditivo ao contrato 708/2026",
        atualizacao=date(2026, 1, 1),
    )
    do_banco_na_epigrafe = acervo.documento(
        epigrafe="Contrato nº 708/2026 de papel", atualizacao=date(2026, 2, 1)
    )
    do_indice_na_epigrafe = acervo.documento(
        epigrafe="Contrato nº 708/2026", atualizacao=date(2026, 1, 5)
    )
    indice.resposta_ids = Ids.de(do_indice_no_assunto, do_indice_na_epigrafe)

    com_numeracao = pesquisa.executar(acervo.anonimo, q="papel 708/2026")

    assert Ids.raizes(com_numeracao) == Ids.de(
        do_banco_na_epigrafe, do_indice_na_epigrafe, do_indice_no_assunto
    )
    assert [raiz.relevancia for raiz in com_numeracao.raizes] == [
        FiltrosDaPesquisa.NA_EPIGRAFE,
        FiltrosDaPesquisa.NA_EPIGRAFE,
        FiltrosDaPesquisa.NO_ASSUNTO,
    ]

    # sem numeração, os do índice vêm pela ordem dele, antes dos só do banco
    sem_numeracao = pesquisa.executar(acervo.anonimo, q="papel")

    assert Ids.raizes(sem_numeracao) == Ids.de(
        do_indice_no_assunto, do_indice_na_epigrafe, do_banco_na_epigrafe
    )
    assert [raiz.relevancia for raiz in sem_numeracao.raizes] == [
        FiltrosDaPesquisa.PRIMEIRA_DO_INDICE,
        FiltrosDaPesquisa.PRIMEIRA_DO_INDICE + 1,
        FiltrosDaPesquisa.SO_DO_BANCO,
    ]


@pytest.mark.spec("PADM-PSQ-068")
def test_relevancia_poe_os_do_indice_antes_dos_so_do_banco(acervo, pesquisa, indice):
    so_no_banco = acervo.documento(assunto="papel", atualizacao=date(2026, 5, 1))
    nos_dois = acervo.documento(assunto="papel", atualizacao=date(2026, 1, 1))
    so_no_indice = acervo.documento(atualizacao=date(2026, 2, 1))
    indice.resposta_ids = [so_no_indice.pk, nos_dois.pk]

    raizes = pesquisa.raizes(acervo.anonimo, q="papel")

    assert raizes == Ids.de(so_no_indice, nos_dois, so_no_banco)


@pytest.mark.spec("PADM-PSQ-068")
def test_relevancia_segue_a_posicao_de_cada_documento_no_indice(
    acervo, pesquisa, indice
):
    do_indice = [
        acervo.documento(atualizacao=date(2026, 1, 1) + timedelta(days=dia))
        for dia in range(4)
    ]
    so_no_banco = acervo.documento(assunto="papel", atualizacao=date(2026, 12, 1))
    indice.resposta_ids = Ids.de(*do_indice)

    raizes = pesquisa.raizes(acervo.anonimo, q="papel")

    assert raizes == Ids.de(*do_indice, so_no_banco)


@pytest.mark.spec("PADM-PSQ-068")
@pytest.mark.parametrize("perfil", ["anonimo", "operador"])
def test_vencimento_ordena_em_todas_as_areas(acervo, pesquisa, perfil):
    area = "privada" if perfil == "operador" else "publica"
    tarde = acervo.documento(
        area, data_vencimento=date(2026, 9, 1), atualizacao=date(2026, 1, 1)
    )
    cedo = acervo.documento(
        area, data_vencimento=date(2026, 7, 1), atualizacao=date(2026, 5, 1)
    )
    processo = acervo.documento(area, sigla="PROC", atualizacao=date(2026, 3, 1))
    acervo.anexar(
        processo,
        acervo.documento(area, data_vencimento=date(2026, 8, 1)),
        date(2026, 2, 1),
    )
    usuario = acervo.usuario(perfil)

    crescente = pesquisa.executar(usuario, vencimento_inicial=date(2026, 6, 1))
    decrescente = pesquisa.executar(usuario, vencimento_final=date(2026, 12, 1))

    assert crescente.ordem == "venc_asc"
    assert Ids.raizes(crescente) == Ids.de(cedo, processo, tarde)
    assert decrescente.ordem == "venc_desc"
    assert Ids.raizes(decrescente) == Ids.de(tarde, processo, cedo)


@pytest.mark.spec("PADM-PSQ-068")
def test_valores_antigos_de_o_sao_aceitos_e_nao_aparecem_no_select(acervo):
    acervo.documento()
    areas = [acervo.areas["publica"].pk]

    for antigo in OrdenacaoDaPesquisa.ANTIGOS:
        form = Formulario.de(f"o={antigo}", areas)
        assert form.errors == {}, antigo
        assert form.criterios().ordem == antigo
    form = Formulario.de("", areas)
    no_select = [valor for valor, _ in form.fields["o"].widget.choices]
    assert no_select == [""] + [valor for valor, _ in OrdenacaoDaPesquisa.OPCOES]


@pytest.mark.spec("PADM-PSQ-068")
def test_ordem_escolhida_pela_tela(acervo):
    antiga = acervo.documento(data=date(2026, 1, 1), atualizacao=date(2026, 9, 1))
    nova = acervo.documento(data=date(2026, 6, 1), atualizacao=date(2026, 2, 1))

    padrao = Tela.abrir(acervo.anonimo)
    por_data = Tela.abrir(acervo.anonimo, "o=dataDOCd")

    assert Tela.raizes(padrao) == Ids.de(antiga, nova)
    assert Tela.raizes(por_data) == Ids.de(nova, antiga)


# ------------------------------------------------------------------ PADM-PSQ-069


@pytest.mark.spec("PADM-PSQ-069")
def test_cartao_mostra_identificacao_andamento_e_total_de_documentos(acervo):
    padl = acervo.tipo("publica", "PADL", "Processo Administrativo", processo=True)
    processo = acervo.documento(
        tipo=padl,
        numero=708,
        ano=2026,
        epigrafe="Aquisição de papel",
        assunto="Compra de <b>papel</b> A4",
        atualizacao=date(2026, 1, 5),
    )
    for dia in (1, 3, 2):
        acervo.anexar(processo, acervo.documento(), date(2026, 2, dia))

    resposta = Tela.abrir(acervo.anonimo)

    cartao = resposta.context["cartoes"][0]
    assert cartao.total_de_documentos == 3
    assert cartao.andamento == date(2026, 2, 3)
    html = Tela.resultado_html(resposta)
    assert "<strong>PADL 708/2026</strong> &middot; Processo Administrativo" in html
    assert "Aquisição de papel" in html
    assert "Compra de <b>papel</b> A4" in html
    assert "Andamento: 03/02/2026" in html
    assert "Processo com 3 documentos" in html


# ------------------------------------------------------------------ PADM-PSQ-070


@pytest.mark.spec("PADM-PSQ-070")
def test_sem_filtro_de_documento_o_cartao_mostra_os_cinco_mais_recentes(
    acervo, pesquisa
):
    processo = acervo.documento(sigla="PROC")
    dias = (5, 20, 1, 15, 10, 25, 3)
    dentro = {
        dia: acervo.anexar(processo, acervo.documento(), date(2026, 1, dia))
        for dia in dias
    }

    cartao = pesquisa.cartoes(acervo.anonimo)[0]

    assert [(item.documento.pk, item.publicacao) for item in cartao.itens] == [
        (dentro[dia].pk, date(2026, 1, dia)) for dia in (25, 20, 15, 10, 5)
    ]
    assert all(not item.encontrado for item in cartao.itens)
    assert cartao.total_de_documentos == 7
    assert cartao.restantes == 2


@pytest.mark.spec("PADM-PSQ-070")
def test_com_filtro_de_documento_o_cartao_mostra_ate_dez_encontrados(acervo, pesquisa):
    processo = acervo.documento(sigla="PROC", ano=2026)
    encontrados = [
        acervo.anexar(
            processo,
            acervo.documento(ano=2025),
            date(2026, 1, 1) + timedelta(days=dia),
        )
        for dia in range(12)
    ]
    for dia in range(2):
        acervo.anexar(
            processo, acervo.documento(ano=2026), date(2026, 3, 1) + timedelta(days=dia)
        )

    cartao = pesquisa.cartoes(acervo.anonimo, ano=2025)[0]

    assert [item.documento.pk for item in cartao.itens] == Ids.de(
        *reversed(encontrados[2:])
    )
    assert all(item.encontrado for item in cartao.itens)
    assert cartao.total_de_encontrados == 12
    assert cartao.total_de_documentos == 14
    assert cartao.restantes == 4


@pytest.mark.spec("PADM-PSQ-070")
def test_cartao_mostra_documentos_de_qualquer_nivel(acervo, pesquisa):
    processo = acervo.documento(sigla="PROC")
    subprocesso = acervo.anexar(processo, acervo.documento(), date(2026, 1, 5))
    neto = acervo.anexar(subprocesso, acervo.documento(), date(2026, 1, 9))

    cartao = pesquisa.cartoes(acervo.anonimo)[0]

    assert [item.documento.pk for item in cartao.itens] == Ids.de(neto, subprocesso)
    assert cartao.restantes == 0


@pytest.mark.spec("PADM-PSQ-070")
def test_cartao_da_tela_leva_ao_processo_o_que_nao_coube(acervo):
    processo = acervo.documento(sigla="PROC")
    for dia in range(7):
        acervo.anexar(processo, acervo.documento(), date(2026, 1, 1 + dia))

    resposta = Tela.abrir(acervo.anonimo)

    html = Tela.resultado_html(resposta)
    assert "publicações mais recentes" in html
    assert "Ver os outros 2 documentos no processo" in html
    assert html.count('<li class="docadm-item') == 5


@pytest.mark.spec("PADM-PSQ-070")
def test_mostrar_anexos_nao_muda_a_pagina(acervo):
    processo = acervo.documento(sigla="PROC")
    subprocesso = acervo.anexar(processo, acervo.documento(), date(2026, 1, 5))
    acervo.anexar(subprocesso, acervo.documento(), date(2026, 1, 9))
    acervo.documento()
    cliente = Navegador.de(acervo.anonimo)

    sem = Tela.abrir(acervo.anonimo, "o=", cliente=cliente)
    com = Tela.abrir(acervo.anonimo, "o=&mostrar_anexos=True", cliente=cliente)

    assert com.status_code == 200
    assert Tela.estrutura(com) == Tela.estrutura(sem)
    assert com.context["etiquetas"] == sem.context["etiquetas"]


# ------------------------------------------------------------------ PADM-PSQ-071


@pytest.mark.spec("PADM-PSQ-071")
@pytest.mark.parametrize("criterios", [{}, {"ano": 2026}, {"q": "tipo"}])
def test_pesquisa_e_pagina_fazem_numero_fixo_de_consultas(
    acervo, relacionados, indice, criterios
):
    relacionados.processos(2, 2)
    consultas = Consultas(indice)
    acesso = DocumentoAdministrativo.service.acesso(acervo.anonimo)
    pedido = CriteriosDaPesquisa(**criterios)
    consultas.medir(acervo.anonimo, acesso, pedido)

    poucas, cartoes_de_poucas = consultas.medir(acervo.anonimo, acesso, pedido)
    relacionados.processos(18, 8)
    muitas, cartoes_de_muitas = consultas.medir(acervo.anonimo, acesso, pedido)

    assert len(cartoes_de_poucas) == 2
    assert len(cartoes_de_muitas) == 20
    assert sum(len(c.itens) for c in cartoes_de_muitas) > 20
    assert len(muitas) == len(poucas), "\n".join(muitas)
    assert Consultas.escritas(muitas) == []


@pytest.mark.spec("PADM-PSQ-071")
def test_tela_faz_o_mesmo_numero_de_consultas_com_poucas_e_muitas_raizes(
    acervo, relacionados
):
    relacionados.processos(2, 2)
    cliente = Navegador.de(acervo.anonimo)
    Tela.abrir(acervo.anonimo, cliente=cliente)

    with CaptureQueriesContext(connection) as poucas:
        primeira = Tela.abrir(acervo.anonimo, cliente=cliente)
    relacionados.processos(18, 8)
    with CaptureQueriesContext(connection) as muitas:
        segunda = Tela.abrir(acervo.anonimo, cliente=cliente)

    assert len(primeira.context["cartoes"]) == 2
    assert len(segunda.context["cartoes"]) == 20
    assert len(muitas.captured_queries) == len(poucas.captured_queries)
    sqls = [q["sql"] for q in muitas.captured_queries]
    assert Consultas.escritas(sqls, "protocoloadm_") == []


@pytest.mark.spec("PADM-PSQ-071")
def test_listagem_nao_le_nem_grava_a_quantidade_de_paginas(acervo, relacionados):
    raizes = relacionados.processos(3, 3)
    antes = list(
        DocumentoAdministrativo.objects.order_by("pk").values_list(
            "pk", "metadata", "data_ultima_atualizacao"
        )
    )

    with CaptureQueriesContext(connection) as capturadas:
        resposta = Tela.abrir(acervo.anonimo, "o=&mostrar_anexos=True")

    assert resposta.status_code == 200
    assert len(resposta.context["cartoes"]) == len(raizes)
    sqls = [q["sql"] for q in capturadas.captured_queries]
    assert Consultas.escritas(sqls, "protocoloadm_") == []
    depois = list(
        DocumentoAdministrativo.objects.order_by("pk").values_list(
            "pk", "metadata", "data_ultima_atualizacao"
        )
    )
    assert depois == antes


# ------------------------------------------------------------------ PADM-PSQ-072


@pytest.mark.spec("PADM-PSQ-072")
def test_cor_da_visibilidade_aparece_para_o_operador_na_area_privada(acervo):
    acervo.documento("privada", visibilidade=PUBLICO)
    acervo.documento("privada", visibilidade=PRIVADO)
    acervo.documento("privada", visibilidade=RESTRITO)

    html = Tela.resultado_html(Tela.abrir(acervo.operador))

    assert 'class="bg-green"' in html
    assert 'class="bg-red"' in html
    assert 'class="bg-yellow"' in html


@pytest.mark.spec("PADM-PSQ-072")
@pytest.mark.parametrize(
    "perfil, consulta",
    [("anonimo", ""), ("sem_area", ""), ("operador", "area=publica")],
)
def test_cor_da_visibilidade_nao_aparece_fora_da_area_privada(acervo, perfil, consulta):
    acervo.documento("publica", visibilidade=PUBLICO)
    acervo.documento("publica", visibilidade=PRIVADO)

    resposta = Tela.abrir(acervo.usuario(perfil), consulta)

    html = Tela.resultado_html(resposta)
    assert len(resposta.context["cartoes"]) == 2
    for classe in ("bg-green", "bg-red", "bg-yellow"):
        assert classe not in html, classe


@pytest.mark.spec("PADM-PSQ-072")
def test_operador_da_area_publica_nao_ve_a_cor_da_visibilidade(acervo):
    operador_da_publica = Usuarios.criar(
        "operador-da-publica",
        area=acervo.areas["publica"],
        permissoes=Usuarios.DO_OPERADOR,
    )
    acervo.documento("publica", visibilidade=PUBLICO)
    acervo.documento("publica", visibilidade=PRIVADO)

    resposta = Tela.abrir(operador_da_publica)

    html = Tela.resultado_html(resposta)
    assert len(resposta.context["cartoes"]) == 2
    for classe in ("bg-green", "bg-red", "bg-yellow"):
        assert classe not in html, classe


@pytest.mark.spec("PADM-PSQ-072")
def test_link_do_protocolo_so_para_quem_tem_a_permissao(acervo):
    doc = acervo.documento()
    protocolo = Acervo.protocolar(doc, 321)
    protocolista = Usuarios.criar("protocolista")
    protocolista.user_permissions.add(*Permissoes.de(Protocolo, "detail_protocolo"))
    protocolista = get_user_model().objects.get(pk=protocolista.pk)
    link = reverse("sapl.protocoloadm:protocolo_mostrar", kwargs={"pk": protocolo.pk})

    com_permissao = Tela.resultado_html(Tela.abrir(protocolista))
    sem_permissao = Tela.resultado_html(Tela.abrir(acervo.anonimo))
    do_operador = Tela.resultado_html(Tela.abrir(acervo.operador, "area=publica"))

    assert f'href="{link}"' in com_permissao
    assert f'href="{link}"' not in sem_permissao
    assert f'href="{link}"' not in do_operador
    assert "321/2026" in sem_permissao


@pytest.mark.spec("PADM-PSQ-072")
@pytest.mark.parametrize("perfil", ["anonimo", "operador"])
def test_pagina_nao_tem_o_botao_da_pesquisa_textual(acervo, perfil):
    acervo.documento()

    resposta = Tela.abrir(acervo.usuario(perfil))

    assert "Mudar para Pesquisa Textual" not in Tela.html(resposta)


# ------------------------------------------------------------------ PADM-PSQ-073


@pytest.mark.spec("PADM-PSQ-073")
@pytest.mark.parametrize(
    "assunto, esperado",
    [
        ("linha<br>outra", "linha<br>outra"),
        ("<b>a</b><strong>b</strong><i>c</i><em>d</em>", None),
        ('<a href="https://exemplo.org/x">link</a>', "https://exemplo.org/x"),
        ('<a href="http://exemplo.org/x">link</a>', "http://exemplo.org/x"),
    ],
)
def test_marcacao_permitida_fica(assunto, esperado):
    limpo = MarcacaoPermitida().limpar(assunto)

    assert (esperado or assunto) in limpo


@pytest.mark.spec("PADM-PSQ-073")
@pytest.mark.parametrize(
    "assunto, esperado",
    [
        ("<script>alert(1)</script>texto", "texto"),
        ("<style>b{}</style>texto", "texto"),
        ("<div>um</div><span>dois</span>", "umdois"),
        ('<b onclick="alert(1)">x</b>', "<b>x</b>"),
        ('<img src="x" onerror="alert(1)">texto', "texto"),
        ("<!-- nota -->texto", "texto"),
    ],
)
def test_marcacao_nao_permitida_sai(assunto, esperado):
    assert MarcacaoPermitida().limpar(assunto) == esperado


@pytest.mark.spec("PADM-PSQ-073")
@pytest.mark.parametrize(
    "endereco", ["javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,x"]
)
def test_link_sem_http_ou_https_perde_o_endereco(endereco):
    limpo = MarcacaoPermitida().limpar(f'<a href="{endereco}">link</a>')

    assert "href" not in limpo
    assert endereco.split(":")[0].lower() not in limpo.lower()
    assert "link" in limpo


@pytest.mark.spec("PADM-PSQ-073")
def test_assunto_vazio_fica_vazio():
    assert MarcacaoPermitida().limpar("") == ""
    assert MarcacaoPermitida().limpar(None) == ""


@pytest.mark.spec("PADM-PSQ-073")
def test_filtro_de_template_do_assunto():
    assert assunto_seguro("<b>a</b><script>x</script><span>b</span>") == "<b>a</b>b"


@pytest.mark.spec("PADM-PSQ-073")
def test_tela_limpa_o_assunto_sem_alterar_o_registro(acervo):
    assunto = (
        "Compra de <b>papel</b><br><script>alert('x')</script>"
        '<a href="javascript:alert(1)">aqui</a><div onclick="x">fim</div>'
    )
    doc = acervo.documento(assunto=assunto)
    assert doc.assunto == assunto

    resposta = Tela.abrir(acervo.anonimo)

    html = Tela.resultado_html(resposta)
    assert "Compra de <b>papel</b><br>" in html
    assert "alert(" not in html
    assert "javascript:" not in html
    assert 'onclick="x"' not in html
    assert "<div" not in html.split("text-ementa", 1)[1].split("</div>", 1)[0]
    doc.refresh_from_db()
    assert doc.assunto == assunto


# ------------------------------------------------------------------ PADM-PSQ-074


@pytest.fixture
def exportavel(acervo):
    """Três raízes da área privada, com andamentos conhecidos, e um documento de
    dentro de processo."""
    meio = acervo.documento("privada", atualizacao=date(2026, 3, 1))
    processo = acervo.documento("privada", sigla="PROC", atualizacao=date(2026, 1, 1))
    acervo.anexar(processo, acervo.documento("privada"), date(2026, 5, 1))
    antiga = acervo.documento("privada", atualizacao=date(2026, 2, 1))
    return [processo, meio, antiga]


@pytest.mark.spec("PADM-PSQ-074")
def test_csv_traz_as_raizes_na_ordem_da_tela(acervo, exportavel):
    cliente = Navegador.de(acervo.operador)

    tela = Tela.abrir(acervo.operador, cliente=cliente)
    exportado = Tela.abrir(acervo.operador, "format=csv", cliente=cliente)

    assert exportado.status_code == 200
    assert exportado["Content-Type"] == "text/csv"
    assert Tela.raizes(tela) == Ids.de(*exportavel)
    assert Csv.ids(exportado) == Ids.de(*exportavel)


@pytest.mark.spec("PADM-PSQ-074")
def test_csv_segue_a_ordem_escolhida(acervo, exportavel):
    exportado = Tela.abrir(acervo.operador, "format=csv&o=andamento")
    por_id = Tela.abrir(acervo.operador, "format=csv&o=data_asc")

    assert Csv.ids(exportado) == Ids.de(*exportavel)
    assert Csv.ids(por_id) == sorted(Ids.de(*exportavel))


@pytest.mark.spec("PADM-PSQ-074")
@pytest.mark.parametrize("consulta", ["format=pdf", "relatorio=1", "relatorio=1&tipo="])
def test_pdf_e_o_parametro_antigo_relatorio(acervo, exportavel, consulta):
    with mock.patch("cmj.mixins.make_pdf", return_value=b"%PDF-teste") as gerar:
        resposta = Tela.abrir(acervo.operador, consulta)

    assert resposta.status_code == 200
    assert resposta["Content-Type"] == "application/pdf"
    gerar.assert_called_once()


@pytest.mark.spec("PADM-PSQ-074")
@pytest.mark.parametrize("formato", ["xlsx", "json"])
def test_demais_formatos_da_exportacao(acervo, exportavel, formato):
    resposta = Tela.abrir(acervo.operador, f"format={formato}")

    assert resposta.status_code == 200
    assert formato in resposta["Content-Disposition"]


@pytest.mark.spec("PADM-PSQ-074")
@pytest.mark.parametrize(
    "consulta", ["format=csv", "relatorio=1", "relatorio=1&tipo=", "format=pdf"]
)
def test_anonimo_passa_pela_verificacao_antes_de_exportar(acervo, settings, consulta):
    settings.DEBUG = False
    acervo.documento()

    with mock.patch("cmj.mixins.recaptcha_confirmado") as confirmar, mock.patch(
        "cmj.mixins.make_pdf", return_value=b"%PDF-teste"
    ) as gerar:
        resposta = Tela.abrir(acervo.anonimo, consulta)

    assert resposta.status_code == 200
    assert "crud/gate.html" in [t.name for t in resposta.templates]
    confirmar.assert_not_called()
    gerar.assert_not_called()


@pytest.mark.spec("PADM-PSQ-074")
def test_anonimo_verificado_recebe_as_raizes(acervo, settings):
    settings.DEBUG = False
    processo = acervo.documento(sigla="PROC", atualizacao=date(2026, 2, 1))
    acervo.anexar(processo, acervo.documento(), date(2026, 1, 1))
    isolada = acervo.documento(atualizacao=date(2026, 1, 1))

    with mock.patch("cmj.mixins.recaptcha_confirmado", return_value=True):
        resposta = Navegador.de(acervo.anonimo).post(
            f"{Tela.url()}?format=csv", {"g-recaptcha-response": "ok"}
        )

    assert resposta["Content-Type"] == "text/csv"
    assert Csv.ids(resposta) == Ids.de(processo, isolada)


@pytest.mark.spec("PADM-PSQ-074")
def test_teto_de_linhas_do_pdf_conta_as_raizes(acervo, settings):
    settings.DEBUG = False
    settings.EXPORTACAO_PDF_MAX_ITEMS = 1
    processo = acervo.documento(sigla="PROC")
    for dia in range(3):
        acervo.anexar(processo, acervo.documento(), date(2026, 1, 1 + dia))
    cliente = Navegador.de(acervo.anonimo)
    pedido = f"{Tela.url()}?format=pdf"
    verificado = {"g-recaptcha-response": "ok"}

    with mock.patch("cmj.mixins.recaptcha_confirmado", return_value=True), mock.patch(
        "cmj.mixins.make_pdf", return_value=b"%PDF-teste"
    ):
        uma_raiz = cliente.post(pedido, verificado)
        acervo.documento()
        duas_raizes = cliente.post(pedido, verificado)

    assert uma_raiz["Content-Type"] == "application/pdf"
    assert duas_raizes.status_code == 302


@pytest.mark.spec("PADM-PSQ-074")
def test_relatorio_proprio_deixou_de_existir():
    assert not hasattr(views_old, "relatorio_doc_administrativos")


# ------------------------------------------------------------------ PADM-PSQ-075


@pytest.mark.spec("PADM-PSQ-075")
@pytest.mark.parametrize(
    "consulta, campo",
    [
        ("tas=abc", "tas"),
        (
            "tramitacaoadministrativo__unidade_tramitacao_destino=abc",
            "tramitacaoadministrativo__unidade_tramitacao_destino",
        ),
        ("tipo=abc", "documento"),
        ("documento=abc", "documento"),
        ("processo=abc", "processo"),
        ("grupo=abc", "grupo"),
        ("protocolo__numero=abc", "protocolo__numero"),
        ("numero_externo=abc", "numero_externo"),
        ("ano=abc", "ano"),
    ],
)
@pytest.mark.parametrize("perfil", ["anonimo", "operador"])
def test_parametro_numerico_com_texto_e_valor_invalido_do_campo(
    acervo, perfil, consulta, campo
):
    area = "privada" if perfil == "operador" else "publica"
    doc = acervo.documento(area)

    resposta = Tela.abrir(acervo.usuario(perfil), consulta)

    assert resposta.status_code == 200
    assert campo in resposta.context["form"].errors
    assert Tela.raizes(resposta) == [doc.pk]


# ------------------------------------------------------------------ PADM-PSQ-076


class Menus:
    """Os documentos que os links fixos dos menus do portal procuram, na área pública."""

    def __init__(self, acervo, tramitacoes):
        hoje = Datas.hoje()
        licitacao = acervo.tipo("publica", "LIC", "Licitação", processo=True)
        dispensa = acervo.tipo("publica", "DIS", "Dispensa", processo=True)
        imprensa = acervo.tipo("publica", "IMP", "Credenciamento da imprensa")
        contrato = acervo.tipo("publica", "CT", "Contrato")
        self.status = tramitacoes.status
        self.tipos = {
            "licitacao": licitacao,
            "dispensa": dispensa,
            "imprensa": imprensa,
        }
        self.docs = {
            "aberta": acervo.documento(tipo=licitacao, atualizacao=date(2026, 3, 1)),
            "encerrada": acervo.documento(tipo=licitacao, atualizacao=date(2026, 2, 1)),
            "dispensa": acervo.documento(tipo=dispensa, atualizacao=date(2026, 1, 1)),
            "imprensa": acervo.documento(tipo=imprensa, atualizacao=date(2026, 1, 2)),
            "processo_de_contrato": acervo.documento(
                sigla="PROC", atualizacao=date(2026, 1, 3)
            ),
            "vencido": acervo.documento(
                tipo=contrato,
                data_vencimento=hoje - timedelta(days=30),
                atualizacao=date(2026, 1, 4),
            ),
        }
        acervo.anexar(
            self.docs["processo_de_contrato"],
            acervo.documento(tipo=contrato, data_vencimento=hoje + timedelta(days=30)),
            date(2026, 1, 3),
        )
        tramitacoes.tramitar(self.docs["aberta"], date(2026, 2, 1), "Em andamento")
        tramitacoes.tramitar(self.docs["encerrada"], date(2026, 1, 1), "Em andamento")
        tramitacoes.tramitar(self.docs["encerrada"], date(2026, 2, 1), "Encerrada")

    def consulta(self, link):
        hoje = Datas.br(Datas.hoje())
        lic = self.tipos["licitacao"].pk
        return {
            "ultimas": "o",
            "ultimas_vazio": "o=",
            "licitacoes_em_andamento": f"tipo={lic}&o=&tas={self.status['Em andamento'].pk}",
            "licitacoes_encerradas": f"tipo={lic}&o=&tas={self.status['Encerrada'].pk}",
            "dispensas": f"tipo={self.tipos['dispensa'].pk}&o=",
            "contratos_em_vigencia": f"data_vencimento_0={hoje}",
            "contratos_encerrados": f"data_vencimento_1={hoje}",
            "imprensa": f"tipo={self.tipos['imprensa'].pk}",
        }[link]

    def esperados(self, link):
        todos = list(self.docs)
        return {
            "ultimas": todos,
            "ultimas_vazio": todos,
            "licitacoes_em_andamento": ["aberta"],
            "licitacoes_encerradas": ["encerrada"],
            "dispensas": ["dispensa"],
            "contratos_em_vigencia": ["processo_de_contrato"],
            "contratos_encerrados": ["vencido"],
            "imprensa": ["imprensa"],
        }[link]


@pytest.mark.spec("PADM-PSQ-076")
@pytest.mark.parametrize(
    "link",
    [
        "ultimas",
        "ultimas_vazio",
        "licitacoes_em_andamento",
        "licitacoes_encerradas",
        "dispensas",
        "contratos_em_vigencia",
        "contratos_encerrados",
        "imprensa",
    ],
)
def test_links_dos_menus_continuam_trazendo_resultado(acervo, tramitacoes, link):
    menus = Menus(acervo, tramitacoes)

    resposta = Tela.abrir(acervo.anonimo, menus.consulta(link))

    assert resposta.status_code == 200
    assert resposta.context["form"].errors == {}
    assert set(Tela.raizes(resposta)) == {
        menus.docs[nome].pk for nome in menus.esperados(link)
    }


# ------------------------------------------------------------------ PADM-PSQ-077


class Identificacao:
    """Documento com tipo, protocolo e interessado, para o texto levado ao índice."""

    @staticmethod
    def documento(numero=4321, epigrafe="Contratação de serviço"):
        area = baker.make(AreaTrabalho, tipo=AreaTrabalho.TIPO_PUBLICO, ativo=True)
        tipo = baker.make(
            TipoDocumentoAdministrativo,
            sigla="PADL",
            descricao="Processo de Dispensa",
            workspace=area,
        )
        protocolo = baker.make(Protocolo, numero=15, ano=2026)
        return baker.make(
            DocumentoAdministrativo,
            tipo=tipo,
            numero=numero,
            ano=2026,
            epigrafe=epigrafe,
            interessado="Fulano de Tal",
            protocolo=protocolo,
            workspace=area,
        )


@pytest.mark.spec("PADM-PSQ-077")
def test_texto_do_indice_traz_a_identificacao_do_documento():
    from cmj.search.search_indexes import DocumentoAdministrativoIndex

    doc = Identificacao.documento()

    identificacao = doc.identificacao_para_busca
    atributos = [a for a, _ in DocumentoAdministrativoIndex().fields["text"].model_attr]

    for parte in (
        "PADL",
        "Processo de Dispensa",
        "Fulano de Tal",
        "protocolo 15/2026",
    ):
        assert parte in identificacao
    for atributo in (
        "__str__",
        "identificacao_para_busca",
        "texto_integral",
        "assunto",
        "observacao",
    ):
        assert atributo in atributos, atributo


@pytest.mark.spec("PADM-PSQ-077")
def test_texto_do_indice_nao_traz_o_numero_do_registro():
    doc = Identificacao.documento(numero=4321)

    identificacao = doc.identificacao_para_busca

    assert "4321" not in identificacao
    assert "nº" not in identificacao
    assert str(doc) == "Contratação de serviço"


@pytest.mark.spec("PADM-PSQ-077")
def test_numeracao_vai_ao_indice_pela_epigrafe():
    doc = Identificacao.documento(numero=4321, epigrafe="")

    assert str(doc) == "Processo de Dispensa nº 4321/2026"
    assert "4321" not in doc.identificacao_para_busca


# ------------------------------------------------------------------ PADM-PSQ-079


class Epigrafes:
    """Documentos de um tipo de descrição conhecida, e a migration que preenche as
    epígrafes vazias. Epígrafe vazia no banco só se consegue por ``update``: o ``save``
    grava a padrão."""

    MIGRATION = "sapl.protocoloadm.migrations.0005_epigrafe_padrao"

    def __init__(self, acervo):
        self.acervo = acervo
        self.parecer = acervo.tipo(
            "publica", "PADL", "Parecer de Proposições Legislativas"
        )
        self.contrato = acervo.tipo("publica", "CT", "Contrato")

    def documento(self, tipo=None, numero=186, ano=2026, **campos):
        return self.acervo.documento(
            tipo=tipo or self.parecer, numero=numero, ano=ano, **campos
        )

    @staticmethod
    def esvaziar(*documentos):
        DocumentoAdministrativo.objects.filter(
            pk__in=[d.pk for d in documentos]
        ).update(epigrafe="")

    @staticmethod
    def do_banco(documento):
        return DocumentoAdministrativo.objects.values_list(
            "epigrafe", "data_ultima_atualizacao"
        ).get(pk=documento.pk)

    @classmethod
    def migration(cls):
        return importlib.import_module(cls.MIGRATION)

    @classmethod
    def preencher(cls):
        cls.migration().preencher_epigrafes(django_apps, None)

    @classmethod
    def desfazer(cls):
        cls.migration().esvaziar_epigrafes(django_apps, None)


@pytest.fixture
def epigrafes(acervo):
    return Epigrafes(acervo)


@pytest.mark.spec("PADM-PSQ-079")
@pytest.mark.parametrize("vazia", ["", "   ", None])
def test_documento_gravado_sem_epigrafe_recebe_a_padrao(acervo, vazia):
    tipo = acervo.tipo("publica", "PADL", "Parecer de Proposições Legislativas")
    doc = baker.prepare(
        DocumentoAdministrativo,
        tipo=tipo,
        workspace=acervo.areas["publica"],
        numero=186,
        ano=2026,
        epigrafe=vazia,
    )

    doc.save()

    doc.refresh_from_db()
    assert doc.epigrafe == "Parecer de Proposições Legislativas nº 186/2026"
    assert str(doc) == "Parecer de Proposições Legislativas nº 186/2026"


@pytest.mark.spec("PADM-PSQ-079")
def test_documento_gravado_com_epigrafe_mantem_a_dele(epigrafes):
    doc = epigrafes.documento(epigrafe="Parecer sobre o projeto de lei 12/2026")

    doc.save()

    doc.refresh_from_db()
    assert doc.epigrafe == "Parecer sobre o projeto de lei 12/2026"


@pytest.mark.spec("PADM-PSQ-079")
def test_documento_que_perde_a_epigrafe_na_alteracao_volta_a_padrao(epigrafes):
    doc = epigrafes.documento(numero=7, epigrafe="Parecer avulso")

    doc.epigrafe = ""
    doc.save()

    doc.refresh_from_db()
    assert doc.epigrafe == "Parecer de Proposições Legislativas nº 7/2026"


@pytest.mark.spec("PADM-PSQ-079")
def test_epigrafe_padrao_acompanha_a_correcao_do_registro(epigrafes):
    doc = epigrafes.documento(numero=7, epigrafe="")
    doc.refresh_from_db()
    assert doc.epigrafe == "Parecer de Proposições Legislativas nº 7/2026"

    doc.numero = 8
    doc.ano = 2025
    doc.save()
    doc.refresh_from_db()
    assert doc.epigrafe == "Parecer de Proposições Legislativas nº 8/2025"

    doc.tipo = epigrafes.contrato
    doc.save()
    doc.refresh_from_db()
    assert doc.epigrafe == f"{epigrafes.contrato.descricao} nº 8/2025"


@pytest.mark.spec("PADM-PSQ-079")
@pytest.mark.parametrize(
    "escrita",
    [
        "Contrato nº 017/2026",
        "Parecer de Proposições Legislativas nº 99/2020",
        "Termo aditivo do contrato 3 - PA nº 5/2026",
    ],
)
def test_epigrafe_escrita_nao_muda_com_a_correcao_do_registro(epigrafes, escrita):
    doc = epigrafes.documento(numero=7, epigrafe=escrita)

    doc.numero = 8
    doc.save()

    doc.refresh_from_db()
    assert doc.epigrafe == escrita


@pytest.mark.spec("PADM-PSQ-079")
def test_gravacao_parcial_tambem_grava_a_epigrafe_padrao(epigrafes):
    doc = epigrafes.documento(numero=7, epigrafe="Parecer avulso")
    DocumentoAdministrativo.objects.filter(pk=doc.pk).update(epigrafe="")
    doc.refresh_from_db()

    doc.assunto = "Assunto novo"
    doc.save(update_fields=["assunto"])

    doc.refresh_from_db()
    assert doc.epigrafe == "Parecer de Proposições Legislativas nº 7/2026"
    assert doc.assunto == "Assunto novo"


@pytest.mark.spec("PADM-PSQ-079")
def test_gravacao_parcial_de_outro_campo_nao_refaz_a_epigrafe(epigrafes):
    doc = epigrafes.documento(numero=7, epigrafe="")
    doc.refresh_from_db()

    doc.numero = 8
    doc.assunto = "Assunto novo"
    doc.save(update_fields=["assunto"])

    doc.refresh_from_db()
    assert doc.numero == 7
    assert doc.epigrafe == "Parecer de Proposições Legislativas nº 7/2026"


@pytest.mark.spec("PADM-PSQ-079")
def test_epigrafe_padrao_e_a_descricao_do_tipo_com_numero_e_ano(epigrafes):
    doc = epigrafes.documento(tipo=epigrafes.contrato, numero=17, ano=2025)

    assert EpigrafePadrao().de(doc) == "Contrato nº 17/2025"
    assert DocumentoAdministrativo.service.epigrafe_padrao(doc) == "Contrato nº 17/2025"
    assert doc.epigrafe == "Contrato nº 17/2025"


@pytest.mark.spec("PADM-PSQ-079")
def test_documento_sem_epigrafe_e_achado_pela_numeracao_dele(
    acervo, pesquisa, epigrafes
):
    doc = epigrafes.documento(numero=186, ano=2026)
    epigrafes.documento(numero=187, ano=2026)

    assert pesquisa.raizes(acervo.anonimo, q="PADL 186/2026") == [doc.pk]
    assert pesquisa.raizes(acervo.anonimo, q="parecer 186") == [doc.pk]


@pytest.mark.spec("PADM-PSQ-079")
def test_migration_preenche_so_as_epigrafes_vazias_sem_mudar_a_atualizacao(epigrafes):
    parecer = epigrafes.documento(numero=186, atualizacao=date(2025, 5, 1))
    contrato = epigrafes.documento(
        tipo=epigrafes.contrato, numero=17, ano=2025, atualizacao=date(2025, 6, 1)
    )
    com_epigrafe = epigrafes.documento(
        numero=190, epigrafe="Parecer avulso", atualizacao=date(2025, 7, 1)
    )
    Epigrafes.esvaziar(parecer, contrato)
    antes = {d.pk: Epigrafes.do_banco(d)[1] for d in (parecer, contrato, com_epigrafe)}

    Epigrafes.preencher()

    assert Epigrafes.do_banco(parecer) == (
        "Parecer de Proposições Legislativas nº 186/2026",
        antes[parecer.pk],
    )
    assert Epigrafes.do_banco(contrato) == ("Contrato nº 17/2025", antes[contrato.pk])
    assert Epigrafes.do_banco(com_epigrafe) == (
        "Parecer avulso",
        antes[com_epigrafe.pk],
    )
    for doc in (parecer, contrato):
        doc.refresh_from_db()
        assert doc.epigrafe == DocumentoAdministrativo.service.epigrafe_padrao(doc)


@pytest.mark.spec("PADM-PSQ-079")
def test_migration_desfeita_esvazia_so_as_epigrafes_que_sao_a_padrao(epigrafes):
    padrao = epigrafes.documento(numero=186)
    parecida = epigrafes.documento(
        numero=187, epigrafe="Parecer de Proposições Legislativas nº 187/2026 (anexo)"
    )
    de_outro_numero = epigrafes.documento(
        numero=188, epigrafe="Parecer de Proposições Legislativas nº 189/2026"
    )
    propria = epigrafes.documento(numero=190, epigrafe="Parecer avulso")
    assert padrao.epigrafe == "Parecer de Proposições Legislativas nº 186/2026"

    Epigrafes.desfazer()

    assert Epigrafes.do_banco(padrao)[0] == ""
    assert Epigrafes.do_banco(parecida)[0] == (
        "Parecer de Proposições Legislativas nº 187/2026 (anexo)"
    )
    assert Epigrafes.do_banco(de_outro_numero)[0] == (
        "Parecer de Proposições Legislativas nº 189/2026"
    )
    assert Epigrafes.do_banco(propria)[0] == "Parecer avulso"
