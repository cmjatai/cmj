"""Acesso aos documentos administrativos: regra única de acesso, telas ligadas, API,
Pesquisa Textual, ZIP do processo, link de compartilhamento e área na gravação
(docs/specs/protocoloadm/acesso-documentos.md, PADM-ACS-038 a 048)."""

import io
import zipfile
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.http import FileResponse
from django.test import Client, RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker
from rest_framework.test import APIClient

from cmj.core.models import AreaTrabalho, OperadorAreaTrabalho
from cmj.search.views import CmjSearchView
from sapl.materia.models import MateriaLegislativa, UnidadeTramitacao
from sapl.protocoloadm.forms import DocumentoAdministrativoForm
from sapl.protocoloadm.models import (
    Anexado,
    DocumentoAcessorioAdministrativo,
    DocumentoAdministrativo,
    StatusTramitacaoAdministrativo,
    TipoDocumentoAdministrativo,
    TramitacaoAdministrativo,
    VinculoDocAdminMateria,
)

pytestmark = pytest.mark.django_db

NS = "sapl.protocoloadm"
PUBLICO = DocumentoAdministrativo.STATUS_DOC_ADM_PUBLICO
RESTRITO = DocumentoAdministrativo.STATUS_DOC_ADM_RESTRITO
PRIVADO = DocumentoAdministrativo.STATUS_DOC_ADM_PRIVADO


class Permissoes:
    """Permissões de model, criadas no banco de teste quando ainda não existem."""

    @staticmethod
    def de(model, *codenames):
        tipo = ContentType.objects.get_for_model(model)
        return [
            Permission.objects.get_or_create(
                content_type=tipo, codename=codename, defaults={"name": codename}
            )[0]
            for codename in codenames
        ]


class Usuarios:
    """Usuários dos testes: ``area`` liga o usuário a uma área de trabalho, e
    ``permissoes`` são codenames do documento administrativo."""

    DO_OPERADOR = ("list_documentoadministrativo", "detail_documentoadministrativo")
    LINK = "link_share_create_documentoadministrativo"
    ALTERAR = "change_documentoadministrativo"

    @staticmethod
    def criar(nome, area=None, permissoes=()):
        modelo = get_user_model()
        usuario = modelo.objects.create_user(
            email=f"{nome}@acesso-docadm.teste", password="senha-de-teste"
        )
        if permissoes:
            usuario.user_permissions.add(
                *Permissoes.de(DocumentoAdministrativo, *permissoes)
            )
        if area is not None:
            baker.make(OperadorAreaTrabalho, user=usuario, areatrabalho=area)
        # objeto novo: sem cache de permissões nem do acesso calculado
        return modelo.objects.get(pk=usuario.pk)


class Cenario:
    """Quatro áreas de trabalho, com um tipo e um documento em cada:

    - ``publica``: área pública ativa; o documento dela está marcado "Privado";
    - ``publica_inativa``: área pública desativada;
    - ``privada``: a área do operador; o documento dela está marcado "Público";
    - ``outra``: outra área privada; o documento dela está marcado "Público".

    E os perfis: anônimo, usuário sem área (com a permissão de listar), usuário com
    área e sem a permissão, e operador da área privada.
    """

    PERFIS = ("anonimo", "sem_area", "sem_permissao", "operador")

    # PADM-ACS-038: documentos que cada perfil alcança
    ALCANCE = {
        "anonimo": {"publico"},
        "sem_area": {"publico"},
        "sem_permissao": {"publico"},
        "operador": {"publico", "privado"},
    }
    AREAS_ALCANCADAS = {
        "anonimo": {"publica"},
        "sem_area": {"publica"},
        "sem_permissao": {"publica"},
        "operador": {"publica", "privada"},
    }

    def __init__(self):
        self._numero = 0
        self.areas = {
            "publica": baker.make(
                AreaTrabalho,
                nome="Documentos Publicos",
                tipo=AreaTrabalho.TIPO_PUBLICO,
                ativo=True,
            ),
            "publica_inativa": baker.make(
                AreaTrabalho,
                nome="Arquivo Desativado",
                tipo=AreaTrabalho.TIPO_PUBLICO,
                ativo=False,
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
        self.tipos = {
            nome: baker.make(
                TipoDocumentoAdministrativo,
                sigla=f"T{indice}",
                descricao=f"Tipo {nome}",
                workspace=area,
            )
            for indice, (nome, area) in enumerate(self.areas.items())
        }
        self.docs = {
            "publico": self.documento("publica", visibilidade=PRIVADO),
            "inativo": self.documento("publica_inativa", visibilidade=PUBLICO),
            "privado": self.documento("privada", visibilidade=PUBLICO),
            "outro": self.documento("outra", visibilidade=PUBLICO),
        }
        self.usuarios = {
            "anonimo": AnonymousUser(),
            "sem_area": Usuarios.criar("sem-area", permissoes=Usuarios.DO_OPERADOR),
            "sem_permissao": Usuarios.criar(
                "sem-permissao", area=self.areas["privada"]
            ),
            "operador": Usuarios.criar(
                "operador",
                area=self.areas["privada"],
                permissoes=Usuarios.DO_OPERADOR,
            ),
        }

    def documento(self, area, visibilidade=PRIVADO, **campos):
        self._numero += 1
        return baker.make(
            DocumentoAdministrativo,
            tipo=self.tipos[area],
            workspace=self.areas[area],
            numero=self._numero,
            ano=2025,
            data=date(2025, 1, 10),
            visibilidade=visibilidade,
            **campos,
        )

    def nomes(self, documentos):
        """Nomes, no cenário, dos documentos dados (registros ou ids)."""
        ids = {getattr(d, "pk", d) for d in documentos}
        return {nome for nome, doc in self.docs.items() if doc.pk in ids}

    def com_zip(self, nome):
        """Regrava o documento: o ``pre_save`` refaz ``metadata["zipfile"]``."""
        doc = DocumentoAdministrativo.objects.get(pk=self.docs[nome].pk)
        doc.save()
        self.docs[nome] = doc
        return doc


class Ligados:
    """Um registro de cada tela ligada ao documento: anexação, tramitação, acessório e
    vínculo com matéria."""

    TELAS = (
        "anexado",
        "tramitacaoadministrativo",
        "documentoacessorioadministrativo",
        "vinculodocadminmateria",
    )
    AREA_DO_DOCUMENTO = {"publico": "publica", "privado": "privada", "outro": "outra"}

    def __init__(self, cenario):
        self.cenario = cenario
        self.status = baker.make(StatusTramitacaoAdministrativo, indicador="R")
        self.unidade = baker.make(UnidadeTramitacao)

    def de(self, nome):
        doc = self.cenario.docs[nome]
        dentro = self.cenario.documento(self.AREA_DO_DOCUMENTO[nome])
        return {
            "anexado": baker.make(
                Anexado, documento_principal=doc, documento_anexado=dentro
            ),
            "tramitacaoadministrativo": self.tramitacao(doc),
            "documentoacessorioadministrativo": baker.make(
                DocumentoAcessorioAdministrativo, documento=doc, tipo=doc.tipo
            ),
            "vinculodocadminmateria": baker.make(
                VinculoDocAdminMateria,
                documento=doc,
                materia=baker.make(MateriaLegislativa),
            ),
        }

    def tramitacao(self, doc):
        # bulk_create: o post_save da tramitação procura uma requisição na pilha para
        # enviar e-mail, e a do pytest não é uma requisição HTTP
        return TramitacaoAdministrativo.objects.bulk_create(
            [
                TramitacaoAdministrativo(
                    status=self.status,
                    documento=doc,
                    data_tramitacao=date(2025, 1, 10),
                    unidade_tramitacao_local=self.unidade,
                    unidade_tramitacao_destino=self.unidade,
                    texto="Encaminhamento",
                )
            ]
        )[0]


class Processo:
    """Processo da área privada, com link de compartilhamento e documentos dentro:

    P (Público)
    ├── a (Público)
    │   ├── a1 (Público)
    │   └── a2 (Privado)
    └── b (Privado)
        └── b1 (Público)

    Acessórios em P, a e b; matéria vinculada em a e b.
    """

    VISIBILIDADE = {
        "P": PUBLICO,
        "a": PUBLICO,
        "a1": PUBLICO,
        "a2": PRIVADO,
        "b": PRIVADO,
        "b1": PUBLICO,
    }
    ESTRUTURA = (("P", "a"), ("a", "a1"), ("a", "a2"), ("P", "b"), ("b", "b1"))
    COM_ACESSORIO = ("P", "a", "b")
    COM_MATERIA = ("a", "b")

    # PADM-ACS-043: o que o link alcança
    PELO_LINK = {"P", "a", "a1"}

    def __init__(self, cenario):
        self.docs = {
            nome: cenario.documento("privada", visibilidade=visibilidade)
            for nome, visibilidade in self.VISIBILIDADE.items()
        }
        for pai, filho in self.ESTRUTURA:
            baker.make(
                Anexado,
                documento_principal=self.docs[pai],
                documento_anexado=self.docs[filho],
            )
        self.acessorios = {
            nome: baker.make(
                DocumentoAcessorioAdministrativo,
                documento=self.docs[nome],
                tipo=self.docs[nome].tipo,
            )
            for nome in self.COM_ACESSORIO
        }
        self.materias = {}
        for nome in self.COM_MATERIA:
            materia = baker.make(MateriaLegislativa)
            DocumentoAdministrativo.objects.filter(pk=self.docs[nome].pk).update(
                materia=materia
            )
            self.materias[nome] = materia
        self.raiz.link_share_create()

    @property
    def raiz(self):
        return self.docs["P"]

    def com_metadata_montado(self):
        """A raiz com ``metadata["zipfile"]`` montado à mão, com todos os registros."""
        self.raiz.metadata = {
            "zipfile": {
                "001": {
                    "da": [doc.pk for doc in self.docs.values()],
                    "daa": [acessorio.pk for acessorio in self.acessorios.values()],
                    "ml": [materia.pk for materia in self.materias.values()],
                }
            }
        }
        return self.raiz

    def regravar(self):
        """Regrava a raiz: o ``pre_save`` refaz ``metadata["zipfile"]`` com os arquivos
        que existem."""
        raiz = DocumentoAdministrativo.objects.get(pk=self.raiz.pk)
        raiz.save()
        self.docs["P"] = raiz
        return raiz

    @staticmethod
    def nomes(registros, por_nome):
        ids = {registro.pk for registro in registros}
        return {nome for nome, registro in por_nome.items() if registro.pk in ids}

    def nomes_no_zip(self, nomes_de_arquivo, doc_nomes, acessorio_nomes):
        """Nomes de arquivo que o ZIP traz para os documentos e acessórios dados, no
        formato de ``DetailView.resposta_do_zip``."""
        esperado = {
            f"DA-{self.docs[n].pk}-documentoadministrativo-{self.docs[n].pk}.pdf"
            for n in doc_nomes
        }
        esperado |= {
            f"DA-{self.docs[n].pk}-DAA-{self.acessorios[n].pk}-"
            f"documentoacessorioadministrativo-{self.acessorios[n].pk}.pdf"
            for n in acessorio_nomes
        }
        return set(nomes_de_arquivo) == esperado


class ArquivosEmDisco:
    """Arquivos de teste numa pasta temporária, que faz as vezes da mídia: grava o
    arquivo e a cópia ``original__`` que o ZIP lê, e aponta o campo para ele sem
    passar pelo storage."""

    CONTEUDO = b"%PDF-1.4 conteudo de teste"

    def __init__(self, raiz):
        self.raiz = raiz

    def anexar(self, registro, campo):
        nome = f"protocoloadm/{registro._meta.model_name}-{registro.pk}.pdf"
        for prefixo in ("", "original__"):
            caminho = self.raiz / f"{prefixo}{nome}"
            caminho.parent.mkdir(parents=True, exist_ok=True)
            caminho.write_bytes(self.CONTEUDO)
        type(registro).objects.filter(pk=registro.pk).update(**{campo: nome})


class Rotas:
    @staticmethod
    def detalhe(doc):
        return reverse(f"{NS}:documentoadministrativo_detail", kwargs={"pk": doc.pk})

    @staticmethod
    def detalhe_pelo_link(doc):
        return reverse(
            f"{NS}:documentoadministrativo_detail_hash",
            kwargs={"hash": doc.link_share, "pk": doc.pk},
        )

    @staticmethod
    def edicao(doc):
        return reverse(f"{NS}:documentoadministrativo_update", kwargs={"pk": doc.pk})

    @staticmethod
    def lista_ligada(tela, doc):
        return reverse(f"{NS}:{tela}_list", kwargs={"pk": doc.pk})

    @staticmethod
    def detalhe_ligado(registro):
        return reverse(
            f"{NS}:{registro._meta.model_name}_detail", kwargs={"pk": registro.pk}
        )

    @staticmethod
    def criacao_ligada(tela, doc):
        return reverse(f"{NS}:{tela}_create", kwargs={"pk": doc.pk})

    @staticmethod
    def api(rota, pk=None):
        return f"/api/protocoloadm/{rota}/" + (f"{pk}/" if pk else "")


class Navegador:
    """Clientes HTTP conectados como o usuário dado (anônimo fica sem login)."""

    @staticmethod
    def de(usuario, **opcoes):
        cliente = Client(**opcoes)
        if usuario.is_authenticated:
            cliente.force_login(usuario)
        return cliente

    @staticmethod
    def api(usuario):
        cliente = APIClient()
        if usuario.is_authenticated:
            cliente.force_authenticate(user=usuario)
        return cliente


class Zip:
    """Leitura da resposta em fluxo do ZIP."""

    @staticmethod
    def nomes(resposta):
        conteudo = b"".join(resposta.streaming_content)
        resposta.close()
        with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
            assert arquivo.testzip() is None
            return arquivo.namelist()

    @staticmethod
    def e_zip(resposta):
        return (
            isinstance(resposta, FileResponse)
            and resposta.streaming
            and resposta["Content-Type"] == "application/zip"
        )


@pytest.fixture
def cenario():
    return Cenario()


@pytest.fixture
def ligados(cenario):
    return Ligados(cenario)


@pytest.fixture
def processo(cenario):
    return Processo(cenario)


@pytest.fixture
def midia(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path / "midia")
    return ArquivosEmDisco(tmp_path / "midia")


@pytest.fixture
def operador_com_link(cenario):
    return Usuarios.criar(
        "operador-link",
        area=cenario.areas["privada"],
        permissoes=Usuarios.DO_OPERADOR + (Usuarios.LINK,),
    )


# PADM-ACS-038: regra única de acesso


@pytest.mark.spec("PADM-ACS-038")
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
def test_visiveis_traz_as_areas_publicas_ativas_e_a_do_operador(cenario, perfil):
    visiveis = DocumentoAdministrativo.service.visiveis(
        cenario.usuarios[perfil], DocumentoAdministrativo.objects.all()
    )

    assert cenario.nomes(visiveis) == Cenario.ALCANCE[perfil]


@pytest.mark.spec("PADM-ACS-038")
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
def test_area_publica_inativa_nao_entra_nas_areas_alcancadas(cenario, perfil):
    acesso = DocumentoAdministrativo.service.acesso(cenario.usuarios[perfil])

    assert acesso.areas == {
        cenario.areas[nome].pk for nome in Cenario.AREAS_ALCANCADAS[perfil]
    }
    assert cenario.areas["publica_inativa"].pk not in acesso.areas


@pytest.mark.spec("PADM-ACS-038")
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
def test_operador_e_so_quem_tem_area_e_permissao(cenario, perfil):
    acesso = DocumentoAdministrativo.service.acesso(cenario.usuarios[perfil])

    assert acesso.operador is (perfil == "operador")


@pytest.mark.spec("PADM-ACS-038")
@pytest.mark.parametrize("visibilidade", [PRIVADO, RESTRITO, PUBLICO])
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
def test_visibilidade_nao_muda_o_alcance(cenario, perfil, visibilidade):
    DocumentoAdministrativo.objects.update(visibilidade=visibilidade)

    visiveis = DocumentoAdministrativo.service.visiveis(
        cenario.usuarios[perfil], DocumentoAdministrativo.objects.all()
    )

    assert cenario.nomes(visiveis) == Cenario.ALCANCE[perfil]


# PADM-ACS-039: o detalhe consulta o serviço


@pytest.mark.spec("PADM-ACS-039")
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
def test_detalhe_do_documento_responde_conforme_o_alcance(cenario, perfil):
    cliente = Navegador.de(cenario.usuarios[perfil])

    obtido = {
        nome: cliente.get(Rotas.detalhe(doc)).status_code
        for nome, doc in cenario.docs.items()
    }

    assert obtido == {
        nome: 200 if nome in Cenario.ALCANCE[perfil] else 404 for nome in cenario.docs
    }


# PADM-ACS-040: telas ligadas ao documento


@pytest.mark.spec("PADM-ACS-040")
@pytest.mark.parametrize("tela", Ligados.TELAS)
def test_lista_ligada_responde_ao_operador_com_as_permissoes_do_documento(
    cenario, ligados, tela
):
    registros = ligados.de("privado")
    operador = cenario.usuarios["operador"]
    assert not operador.has_perm(f"protocoloadm.list_{tela}")

    resposta = Navegador.de(operador).get(
        Rotas.lista_ligada(tela, cenario.docs["privado"])
    )

    assert resposta.status_code == 200
    assert list(resposta.context["object_list"]) == [registros[tela]]


@pytest.mark.spec("PADM-ACS-040")
@pytest.mark.parametrize("tela", Ligados.TELAS)
def test_lista_ligada_de_documento_publico_traz_os_registros_ao_operador(
    cenario, ligados, tela
):
    registros = ligados.de("publico")

    resposta = Navegador.de(cenario.usuarios["operador"]).get(
        Rotas.lista_ligada(tela, cenario.docs["publico"])
    )

    assert resposta.status_code == 200
    assert list(resposta.context["object_list"]) == [registros[tela]]


@pytest.mark.spec("PADM-ACS-040")
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
@pytest.mark.parametrize("tela", Ligados.TELAS)
def test_lista_ligada_segue_o_alcance_do_documento(cenario, ligados, perfil, tela):
    nomes = ("publico", "privado", "outro")
    for nome in nomes:
        ligados.de(nome)
    cliente = Navegador.de(cenario.usuarios[perfil])

    obtido = {
        nome: cliente.get(Rotas.lista_ligada(tela, cenario.docs[nome])).status_code
        for nome in nomes
    }

    assert obtido == {
        nome: 200 if nome in Cenario.ALCANCE[perfil] else 404 for nome in nomes
    }


@pytest.mark.spec("PADM-ACS-040")
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
@pytest.mark.parametrize("tela", Ligados.TELAS)
def test_detalhe_ligado_segue_o_alcance_do_documento(cenario, ligados, perfil, tela):
    nomes = ("publico", "privado", "outro")
    registros = {nome: ligados.de(nome)[tela] for nome in nomes}
    cliente = Navegador.de(cenario.usuarios[perfil])

    obtido = {
        nome: cliente.get(Rotas.detalhe_ligado(registro)).status_code
        for nome, registro in registros.items()
    }

    assert obtido == {
        nome: 200 if nome in Cenario.ALCANCE[perfil] else 404 for nome in nomes
    }


@pytest.mark.spec("PADM-ACS-040")
@pytest.mark.parametrize(
    "tela",
    ["anexado", "tramitacaoadministrativo", "documentoacessorioadministrativo"],
)
def test_criacao_na_tela_ligada_exige_a_permissao_do_model(cenario, tela):
    resposta = Navegador.de(cenario.usuarios["operador"]).get(
        Rotas.criacao_ligada(tela, cenario.docs["privado"])
    )

    assert resposta.status_code == 403


# PADM-ACS-041: Pesquisa Textual


@pytest.mark.spec("PADM-ACS-041")
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
def test_pesquisa_textual_filtra_pelas_areas_da_regra_unica(cenario, perfil):
    requisicao = RequestFactory().get("/pesquisar/")
    requisicao.user = cenario.usuarios[perfil]
    view = CmjSearchView()
    view.request = requisicao

    form = view.build_form()

    assert set(form.workspaces) == {
        cenario.areas[nome] for nome in Cenario.AREAS_ALCANCADAS[perfil]
    }
    rotulo = dict(form.fields["models"].choices)["protocoloadm.documentoadministrativo"]
    for nome, area in cenario.areas.items():
        assert (area.nome in rotulo) is (nome in Cenario.AREAS_ALCANCADAS[perfil]), nome


# PADM-ACS-042: API


@pytest.mark.spec("PADM-ACS-042")
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
def test_api_de_documento_administrativo_segue_a_regra_unica(cenario, perfil):
    cliente = Navegador.api(cenario.usuarios[perfil])
    rota = "documentoadministrativo"

    lista = cliente.get(Rotas.api(rota))
    detalhes = {
        nome: cliente.get(Rotas.api(rota, doc.pk)).status_code
        for nome, doc in cenario.docs.items()
    }

    assert lista.status_code == 200
    assert (
        cenario.nomes(item["id"] for item in lista.json()["results"])
        == Cenario.ALCANCE[perfil]
    )
    assert detalhes == {
        nome: 200 if nome in Cenario.ALCANCE[perfil] else 404 for nome in cenario.docs
    }


@pytest.mark.spec("PADM-ACS-042")
@pytest.mark.parametrize("perfil", Cenario.PERFIS)
@pytest.mark.parametrize(
    "rota",
    ["anexado", "tramitacaoadministrativo", "documentoacessorioadministrativo"],
)
def test_api_das_rotas_ligadas_segue_o_alcance_do_documento(
    cenario, ligados, perfil, rota
):
    nomes = ("publico", "privado", "outro")
    registros = {nome: ligados.de(nome)[rota] for nome in nomes}
    cliente = Navegador.api(cenario.usuarios[perfil])

    lista = cliente.get(Rotas.api(rota))
    detalhes = {
        nome: cliente.get(Rotas.api(rota, registro.pk)).status_code
        for nome, registro in registros.items()
    }

    assert lista.status_code == 200
    ids = {item["id"] for item in lista.json()["results"]}
    assert {nome for nome, registro in registros.items() if registro.pk in ids} == (
        Cenario.ALCANCE[perfil] & set(nomes)
    )
    assert detalhes == {
        nome: 200 if nome in Cenario.ALCANCE[perfil] else 404 for nome in nomes
    }


# PADM-ACS-043: o que entra no ZIP


@pytest.mark.spec("PADM-ACS-043")
def test_zip_pelo_link_traz_so_documentos_publicos(processo):
    raiz = processo.com_metadata_montado()

    arquivos = DocumentoAdministrativo.service.arquivos_do_zip(
        raiz, "001", pelo_link=True
    )

    assert Processo.nomes(arquivos.documentos(), processo.docs) == {"P", "a", "a1"}
    assert Processo.nomes(arquivos.acessorios(), processo.acessorios) == {"P", "a"}
    assert Processo.nomes(arquivos.materias(), processo.materias) == {"a"}


@pytest.mark.spec("PADM-ACS-043")
def test_zip_do_operador_traz_todos_os_arquivos(processo):
    raiz = processo.com_metadata_montado()

    arquivos = DocumentoAdministrativo.service.arquivos_do_zip(
        raiz, "001", pelo_link=False
    )

    assert Processo.nomes(arquivos.documentos(), processo.docs) == set(processo.docs)
    assert Processo.nomes(arquivos.acessorios(), processo.acessorios) == set(
        processo.acessorios
    )
    assert Processo.nomes(arquivos.materias(), processo.materias) == set(
        processo.materias
    )


@pytest.mark.spec("PADM-ACS-043")
def test_documento_publico_dentro_de_documento_nao_publico_fica_fora_do_link(
    processo,
):
    raiz = processo.com_metadata_montado()

    permitidos = DocumentoAdministrativo.service.arquivos_do_zip(
        raiz, "001", pelo_link=True
    ).permitidos()

    assert processo.docs["b1"].pk not in permitidos
    assert processo.docs["b"].pk not in permitidos


@pytest.mark.spec("PADM-ACS-043", "PADM-ACS-044")
def test_zip_baixado_pelo_link_traz_os_arquivos_publicos(cenario, processo, midia):
    for doc in processo.docs.values():
        midia.anexar(doc, "texto_integral")
    for acessorio in processo.acessorios.values():
        midia.anexar(acessorio, "arquivo")
    raiz = processo.regravar()

    resposta = Navegador.de(cenario.usuarios["anonimo"]).get(
        Rotas.detalhe_pelo_link(raiz), {"download": "001"}
    )

    assert resposta.status_code == 200
    assert Zip.e_zip(resposta)
    assert processo.nomes_no_zip(Zip.nomes(resposta), Processo.PELO_LINK, {"P", "a"})


@pytest.mark.spec("PADM-ACS-043", "PADM-ACS-044")
def test_zip_baixado_pelo_operador_traz_todos_os_arquivos(cenario, processo, midia):
    for doc in processo.docs.values():
        midia.anexar(doc, "texto_integral")
    for acessorio in processo.acessorios.values():
        midia.anexar(acessorio, "arquivo")
    raiz = processo.regravar()

    resposta = Navegador.de(cenario.usuarios["operador"]).get(
        Rotas.detalhe(raiz), {"download": "001"}
    )

    assert resposta.status_code == 200
    assert Zip.e_zip(resposta)
    assert processo.nomes_no_zip(
        Zip.nomes(resposta), set(processo.docs), set(processo.acessorios)
    )


# PADM-ACS-044: ZIP em fluxo


@pytest.mark.spec("PADM-ACS-044")
def test_zip_e_enviado_em_fluxo(cenario):
    doc = cenario.com_zip("privado")

    resposta = Navegador.de(cenario.usuarios["operador"]).get(
        Rotas.detalhe(doc), {"download": "001"}
    )

    assert resposta.status_code == 200
    assert Zip.e_zip(resposta)
    assert Zip.nomes(resposta) == []


@pytest.mark.spec("PADM-ACS-044")
def test_parte_inexistente_do_zip_volta_ao_detalhe(cenario):
    doc = cenario.com_zip("privado")

    resposta = Navegador.de(cenario.usuarios["operador"]).get(
        Rotas.detalhe(doc), {"download": "999"}
    )

    assert resposta.status_code == 302
    assert resposta["Location"] == Rotas.detalhe(doc)


# PADM-ACS-045: verificação reCAPTCHA antes do ZIP


@pytest.mark.spec("PADM-ACS-045")
@pytest.mark.parametrize("perfil", ["anonimo", "sem_area", "sem_permissao"])
def test_zip_sem_o_codigo_do_link_passa_pela_verificacao(cenario, perfil):
    doc = cenario.com_zip("publico")

    resposta = Navegador.de(cenario.usuarios[perfil]).get(
        Rotas.detalhe(doc), {"download": "001"}
    )

    assert resposta.status_code == 200
    assert not resposta.streaming
    assert "crud/gate.html" in [t.name for t in resposta.templates]


@pytest.mark.spec("PADM-ACS-045")
@pytest.mark.parametrize("nome", ["publico", "privado"])
def test_operador_recebe_o_zip_sem_verificacao(cenario, nome):
    doc = cenario.com_zip(nome)

    resposta = Navegador.de(cenario.usuarios["operador"]).get(
        Rotas.detalhe(doc), {"download": "001"}
    )

    assert resposta.status_code == 200
    assert Zip.e_zip(resposta)
    resposta.close()


@pytest.mark.spec("PADM-ACS-045")
def test_quem_chega_pelo_link_recebe_o_zip_sem_verificacao(cenario):
    doc = cenario.docs["privado"]
    doc.link_share_create()

    resposta = Navegador.de(cenario.usuarios["anonimo"]).get(
        Rotas.detalhe_pelo_link(doc), {"download": "001"}
    )

    assert resposta.status_code == 200
    assert Zip.e_zip(resposta)
    resposta.close()


@pytest.mark.spec("PADM-ACS-045")
def test_zip_depois_da_verificacao_segue_o_alcance_do_documento(cenario, monkeypatch):
    monkeypatch.setattr("cmj.mixins.recaptcha_confirmado", lambda *args, **kwargs: True)
    publico = cenario.com_zip("publico")
    privado = cenario.com_zip("privado")
    cliente = Navegador.de(cenario.usuarios["anonimo"])

    verificado = cliente.post(
        f"{Rotas.detalhe(publico)}?download=001", {"g-recaptcha-response": "ok"}
    )
    fora_do_alcance = cliente.post(
        f"{Rotas.detalhe(privado)}?download=001", {"g-recaptcha-response": "ok"}
    )

    assert verificado.status_code == 200
    assert Zip.e_zip(verificado)
    verificado.close()
    assert fora_do_alcance.status_code == 404


@pytest.mark.spec("PADM-ACS-045")
def test_em_desenvolvimento_o_zip_sai_sem_verificacao(cenario, settings):
    settings.DEBUG = True
    doc = cenario.com_zip("publico")

    resposta = Navegador.de(cenario.usuarios["anonimo"]).get(
        Rotas.detalhe(doc), {"download": "001"}
    )

    assert resposta.status_code == 200
    assert Zip.e_zip(resposta)
    resposta.close()


# PADM-ACS-046: link de compartilhamento por POST


@pytest.mark.spec("PADM-ACS-046")
def test_get_com_share_create_nao_altera_o_documento(cenario, operador_com_link):
    doc = cenario.documento("privada", visibilidade=PRIVADO)

    resposta = Navegador.de(operador_com_link).get(
        Rotas.detalhe(doc), {"share_create": ""}
    )

    assert resposta.status_code == 200
    doc.refresh_from_db()
    assert doc.link_share == ""
    assert doc.visibilidade == PRIVADO


@pytest.mark.spec("PADM-ACS-046")
def test_post_com_share_create_gera_o_link_e_marca_publico(cenario, operador_com_link):
    doc = cenario.documento("privada", visibilidade=PRIVADO)

    resposta = Navegador.de(operador_com_link).post(
        Rotas.detalhe(doc), {"share_create": "1"}
    )

    assert resposta.status_code == 302
    assert resposta["Location"] == Rotas.detalhe(doc)
    doc.refresh_from_db()
    assert len(doc.link_share) == 32
    assert doc.visibilidade == PUBLICO


@pytest.mark.spec("PADM-ACS-046")
def test_link_nao_e_gerado_para_documento_dentro_de_processo(
    cenario, operador_com_link
):
    processo = cenario.documento("privada", visibilidade=PRIVADO)
    dentro = cenario.documento("privada", visibilidade=PRIVADO)
    baker.make(Anexado, documento_principal=processo, documento_anexado=dentro)

    resposta = Navegador.de(operador_com_link).post(
        Rotas.detalhe(dentro), {"share_create": "1"}
    )

    assert resposta.status_code == 302
    dentro.refresh_from_db()
    assert dentro.link_share == ""
    assert dentro.visibilidade == PRIVADO


@pytest.mark.spec("PADM-ACS-046")
def test_link_nao_e_gerado_por_quem_nao_opera_a_area(cenario, operador_com_link):
    # o documento da área pública é alcançado pelo operador da área privada, que não
    # opera a pública
    doc = cenario.docs["publico"]

    resposta = Navegador.de(operador_com_link).post(
        Rotas.detalhe(doc), {"share_create": "1"}
    )

    assert resposta.status_code == 302
    doc.refresh_from_db()
    assert doc.link_share == ""
    assert doc.visibilidade == PRIVADO


@pytest.mark.spec("PADM-ACS-046")
def test_documento_de_outra_area_privada_responde_404_ao_pedido_de_link(
    cenario, operador_com_link
):
    doc = cenario.docs["outro"]

    resposta = Navegador.de(operador_com_link).post(
        Rotas.detalhe(doc), {"share_create": "1"}
    )

    assert resposta.status_code == 404
    doc.refresh_from_db()
    assert doc.link_share == ""


@pytest.mark.spec("PADM-ACS-046")
def test_link_nao_e_gerado_sem_a_permissao_individual(cenario):
    doc = cenario.documento("privada", visibilidade=PRIVADO)
    operador = cenario.usuarios["operador"]
    assert not operador.has_perm(f"protocoloadm.{Usuarios.LINK}")

    resposta = Navegador.de(operador).post(Rotas.detalhe(doc), {"share_create": "1"})

    assert resposta.status_code == 302
    doc.refresh_from_db()
    assert doc.link_share == ""
    assert doc.visibilidade == PRIVADO


@pytest.mark.spec("PADM-ACS-046")
def test_post_do_link_exige_o_token_csrf(cenario, operador_com_link):
    doc = cenario.documento("privada", visibilidade=PRIVADO)

    resposta = Navegador.de(operador_com_link, enforce_csrf_checks=True).post(
        Rotas.detalhe(doc), {"share_create": "1"}
    )

    assert resposta.status_code == 403
    doc.refresh_from_db()
    assert doc.link_share == ""


@pytest.mark.spec("PADM-ACS-046")
def test_botao_do_link_aparece_so_para_documento_fora_de_processo(
    cenario, operador_com_link
):
    processo = cenario.documento("privada", visibilidade=PRIVADO)
    dentro = cenario.documento("privada", visibilidade=PRIVADO)
    baker.make(Anexado, documento_principal=processo, documento_anexado=dentro)
    cliente = Navegador.de(operador_com_link)

    assert cliente.get(Rotas.detalhe(processo)).context["pode_gerar_link"] is True
    assert cliente.get(Rotas.detalhe(dentro)).context["pode_gerar_link"] is False


# PADM-ACS-047: a alteração mantém a área


@pytest.mark.spec("PADM-ACS-047")
def test_formulario_do_documento_nao_tem_o_campo_de_area():
    assert "workspace" not in DocumentoAdministrativoForm.base_fields


@pytest.mark.spec("PADM-ACS-047")
def test_alteracao_mantem_a_area_do_documento(cenario):
    editor = Usuarios.criar(
        "editor",
        area=cenario.areas["privada"],
        permissoes=Usuarios.DO_OPERADOR + (Usuarios.ALTERAR,),
    )
    doc = cenario.docs["privado"]
    corpo = {
        "tipo": doc.tipo_id,
        "numero": doc.numero,
        "ano": doc.ano,
        "data": "10/01/2025",
        "visibilidade": str(PUBLICO),
        "tramitacao": "False",
        "numero_protocolo": "",
        "ano_protocolo": "",
        "assunto": "Assunto alterado",
        "workspace": cenario.areas["publica"].pk,
    }

    resposta = Navegador.de(editor).post(Rotas.edicao(doc), corpo)

    assert resposta.status_code == 302, (
        resposta.context["form"].errors if resposta.context else resposta
    )
    doc.refresh_from_db()
    assert doc.assunto == "Assunto alterado"
    assert doc.workspace_id == cenario.areas["privada"].pk


@pytest.mark.spec("PADM-ACS-047", "PADM-ACS-048")
def test_criacao_pela_tela_grava_a_area_do_operador(cenario):
    criador = Usuarios.criar(
        "criador",
        area=cenario.areas["privada"],
        permissoes=Usuarios.DO_OPERADOR + ("add_documentoadministrativo",),
    )
    corpo = {
        "tipo": cenario.tipos["privada"].pk,
        "numero": 800,
        "ano": 2025,
        "data": "10/01/2025",
        "visibilidade": str(PRIVADO),
        "tramitacao": "False",
        "numero_protocolo": "",
        "ano_protocolo": "",
        "assunto": "Documento novo",
        "workspace": cenario.areas["publica"].pk,
    }

    resposta = Navegador.de(criador).post(
        reverse(f"{NS}:documentoadministrativo_create"), corpo
    )

    assert resposta.status_code == 302, (
        resposta.context["form"].errors if resposta.context else resposta
    )
    criado = DocumentoAdministrativo.objects.get(assunto="Documento novo")
    assert criado.workspace_id == cenario.areas["privada"].pk


@pytest.mark.spec("PADM-ACS-047", "PADM-ACS-048")
def test_criacao_a_partir_do_protocolo_grava_a_area_do_operador(cenario):
    criador = Usuarios.criar(
        "criador-protocolo",
        area=cenario.areas["privada"],
        permissoes=Usuarios.DO_OPERADOR + ("add_documentoadministrativo",),
    )
    tipo = cenario.tipos["privada"]
    protocolo = baker.make(
        "protocoloadm.Protocolo",
        numero=1,
        ano=2025,
        tipo_processo=0,
        email="",
        tipo_content_type=ContentType.objects.get_for_model(tipo),
        tipo_object_id=tipo.pk,
    )
    corpo = {
        "tipo": tipo.pk,
        "numero": 801,
        "ano": 2025,
        "data": "10/01/2025",
        "visibilidade": str(PRIVADO),
        "tramitacao": "False",
        "numero_protocolo": "",
        "ano_protocolo": "",
        "assunto": "Documento do protocolo",
        "workspace": cenario.areas["publica"].pk,
    }

    resposta = Navegador.de(criador).post(
        reverse(f"{NS}:criar_documento", kwargs={"pk": protocolo.pk}), corpo
    )

    assert resposta.status_code == 302, (
        resposta.context["form"].errors if resposta.context else resposta
    )
    criado = DocumentoAdministrativo.objects.get(assunto="Documento do protocolo")
    assert criado.workspace_id == cenario.areas["privada"].pk


# PADM-ACS-048: área obrigatória


@pytest.mark.spec("PADM-ACS-048")
def test_campo_de_area_do_documento_e_obrigatorio_no_model():
    campo = DocumentoAdministrativo._meta.get_field("workspace")

    assert campo.null is False
    assert campo.blank is False


@pytest.mark.spec("PADM-ACS-048")
def test_banco_exige_area_no_documento(cenario):
    with pytest.raises(IntegrityError), transaction.atomic():
        DocumentoAdministrativo.objects.create(
            tipo=cenario.tipos["privada"], numero=900, ano=2025, data=date(2025, 1, 10)
        )


@pytest.mark.spec("PADM-ACS-048")
def test_validacao_do_model_exige_a_area(cenario):
    doc = DocumentoAdministrativo(
        tipo=cenario.tipos["privada"], numero=901, ano=2025, data=date(2025, 1, 10)
    )

    with pytest.raises(ValidationError) as erro:
        doc.full_clean()

    assert "workspace" in erro.value.message_dict


@pytest.mark.spec("PADM-ACS-045")
def test_pedido_de_zip_de_documento_fora_do_alcance_responde_404(cenario):
    privado = cenario.com_zip("privado")

    resposta = Navegador.de(cenario.usuarios["anonimo"]).get(
        Rotas.detalhe(privado), {"download": "001"}
    )

    assert resposta.status_code == 404


@pytest.mark.spec("PADM-ACS-049")
def test_codigo_do_link_e_aleatorio_e_tem_32_caracteres_hexadecimais(cenario):
    doc = cenario.docs["privado"]

    doc.link_share_create()
    primeiro = doc.link_share
    doc.link_share_create()

    assert len(primeiro) == 32 and int(primeiro, 16) >= 0
    assert doc.link_share != primeiro
    assert len(doc.link_share) == 32


@pytest.mark.spec("PADM-ACS-049")
def test_conferencia_do_codigo_do_link():
    codigo = DocumentoAdministrativo.service.codigo_do_link()
    gravado = codigo.novo()

    assert codigo.confere(gravado, gravado)
    assert not codigo.confere(codigo.novo(), gravado)
    assert not codigo.confere("", gravado)
    assert not codigo.confere(gravado, "")


class ArquivoDeTeste:
    """Faz as vezes do campo de arquivo: só o nome e o caminho."""

    def __init__(self, caminho):
        self.name = caminho.name
        self.path = str(caminho)


@pytest.mark.spec("PADM-PSQ-078")
def test_contagem_de_paginas_le_o_pdf(tmp_path):
    import pymupdf

    from sapl.protocoloadm.services.s_documentoadministrativo import ContagemDePaginas

    caminho = tmp_path / "tres.pdf"
    pdf = pymupdf.open()
    for _ in range(3):
        pdf.new_page()
    pdf.save(str(caminho))
    pdf.close()
    ilegivel = tmp_path / "quebrado.pdf"
    ilegivel.write_bytes(b"nao e um pdf")
    texto = tmp_path / "nota.txt"
    texto.write_bytes(b"texto")

    contagem = ContagemDePaginas()

    assert contagem.contar(ArquivoDeTeste(caminho)) == 3
    assert contagem.contar(ArquivoDeTeste(ilegivel)) == ContagemDePaginas.ILEGIVEL
    assert contagem.contar(ArquivoDeTeste(texto)) == ContagemDePaginas.SEM_CONTAGEM
    assert contagem.contar(None) == ContagemDePaginas.SEM_CONTAGEM


@pytest.mark.spec("PADM-PSQ-078")
def test_gravacao_registra_as_paginas_uma_vez(cenario, midia, monkeypatch):
    chamadas = []

    def paginas(servico, documento):
        chamadas.append(documento.pk)
        return 7

    monkeypatch.setattr(
        type(DocumentoAdministrativo.service), "paginas_do_arquivo", paginas
    )
    doc = cenario.docs["privado"]
    midia.anexar(doc, "texto_integral")
    DocumentoAdministrativo.objects.filter(pk=doc.pk).update(_paginas=0)
    doc = DocumentoAdministrativo.objects.get(pk=doc.pk)

    doc.save()
    doc.save()

    assert chamadas == [doc.pk]
    assert DocumentoAdministrativo.objects.get(pk=doc.pk)._paginas == 7
    assert doc.paginas_registradas == 7


@pytest.mark.spec("PADM-PSQ-078")
def test_detalhe_do_documento_nao_grava_a_contagem_de_paginas(cenario):
    doc = cenario.docs["publico"]
    DocumentoAdministrativo.objects.filter(pk=doc.pk).update(
        texto_integral="protocoloadm/arquivo.pdf", _paginas=0
    )

    with CaptureQueriesContext(connection) as consultas:
        resposta = Navegador.de(cenario.usuarios["anonimo"]).get(Rotas.detalhe(doc))

    assert resposta.status_code == 200
    gravacoes = [
        c["sql"]
        for c in consultas.captured_queries
        if c["sql"].lstrip().lower().startswith("update") and "_paginas" in c["sql"]
    ]
    assert gravacoes == []
    assert DocumentoAdministrativo.objects.get(pk=doc.pk)._paginas == 0


@pytest.mark.spec("PADM-PSQ-073")
def test_detalhe_mostra_o_assunto_com_a_marcacao_permitida(cenario):
    doc = cenario.docs["publico"]
    DocumentoAdministrativo.objects.filter(pk=doc.pk).update(
        assunto="<b>negrito</b><script>window.marca = 1</script><div>bloco</div>"
    )

    resposta = Navegador.de(cenario.usuarios["anonimo"]).get(Rotas.detalhe(doc))
    html = resposta.content.decode()

    assert "<b>negrito</b>" in html
    assert "window.marca" not in html
    assert "<div>bloco</div>" not in html
