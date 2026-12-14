"""Arq e auditoria só na rede interna (docs/specs/infra/arq-rede-interna.md)."""

import ipaddress
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from django.apps import apps
from django.contrib import admin
from django.contrib.auth.models import Permission
from django.urls import reverse

from cmj.arq.models import ArqClasse
from cmj.core.services.s_arq_rede_interna import (
    ARQUIVO_DO_NGINX,
    FaixaRecusada,
    ListaDeFaixas,
    RedeInternaDoArq,
    RedesDoContainer,
    RegraDeFaixa,
)
from cmj.draft.models import Draft

pytestmark = [pytest.mark.django_db]

RAIZ = Path(__file__).resolve().parents[3]
CONF = (RAIZ / "docker/nginx/cmj_docker.conf").read_text()

# Cabeçalho, rota padrão e rede 172.18.0.0/16, como o kernel as escreve
ROTAS = (
    "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\n"
    "eth0\t00000000\t010012AC\t0003\t0\t0\t0\t00000000\t0\n"
    "eth0\t000012AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\n"
)


class ConfDoNginx:
    """Escolhe o bloco de um caminho como o nginx: prefixo ``^~``, regex, prefixo."""

    BLOCO = re.compile(
        r"^    location (?:(=|~|\^~) )?(\S+) \{\n(.*?)^    \}", re.M | re.S
    )

    def __init__(self, texto):
        self.blocos = self.BLOCO.findall(texto)

    def bloco_de(self, caminho):
        prefixos = [
            b for b in self.blocos if b[0] in ("", "^~") and caminho.startswith(b[1])
        ]
        melhor = max(prefixos, key=lambda b: len(b[1]))
        if melhor[0] != "^~":
            for bloco in self.blocos:
                if bloco[0] == "~" and re.search(bloco[1], caminho):
                    return bloco
        return melhor

    def restrito(self, caminho):
        corpo = self.bloco_de(caminho)[2]
        return f"include {ARQUIVO_DO_NGINX};" in corpo and "deny all;" in corpo


@pytest.fixture
def rotas(tmp_path):
    arquivo = tmp_path / "route"
    arquivo.write_text(ROTAS)
    return RedesDoContainer(arquivo)


@pytest.fixture
def regra(rotas):
    return RegraDeFaixa(rotas.ler())


def confere_rotas(restritas, abertas):
    conf = ConfDoNginx(CONF)
    assert [c for c in restritas if not conf.restrito(c)] == []
    assert [c for c in abertas if conf.restrito(c)] == []


@pytest.mark.spec("INFRA-ARQ-001")
def test_telas_do_arq_so_para_a_lista():
    confere_rotas(
        restritas=(
            "/arqadmin/classe",
            "/arqadmin/classe/1/doc/2",
            "/arqadmin/pesquisa/",
        ),
        abertas=("/", "/v6/draft", "/v6/arq/draft"),
    )


@pytest.mark.spec("INFRA-ARQ-002")
def test_api_do_arq_so_para_a_lista_e_a_do_draft_aberta():
    confere_rotas(
        restritas=(
            "/api/arq/",
            "/api/arq/arqclasse/1/",
            "/api/arq/arqdoc/",
            "/api/arq/arqdoc.json",
            "/api/arq/arqdoc/1/arquivo/",
            "/api/arq/modelonovo/",
            "/api/arq/draft/",
            "/api/arq/draft.json",
            "/api/arq/draft/1/uploadfiles/",
            "/api/arq/draftmidia/1/arquivo/",
        ),
        abertas=(
            "/api/draft/draft/",
            "/api/draft/draftmidia/1/arquivo/",
            "/api/materia/materialegislativa/",
        ),
    )


@pytest.mark.spec("INFRA-ARQ-003")
def test_auditoria_so_para_a_lista_e_o_resto_da_administracao_aberto():
    confere_rotas(
        restritas=(
            "/sistema/auditlog/",
            "/django-admin/core/auditlog/",
            "/django-admin/core/auditlog/1/change/",
        ),
        abertas=(
            "/sistema/",
            "/sistema/core/trecho",
            "/sistema/usuario",
            "/django-admin/",
            "/django-admin/core/user/",
        ),
    )


@pytest.mark.spec("INFRA-ARQ-001", "INFRA-ARQ-002", "INFRA-ARQ-003")
def test_enderecos_da_aplicacao_caem_nos_blocos_restritos():
    confere_rotas(
        restritas=(
            reverse("cmj.arq:arqclasse_list"),
            reverse("cmj.arq:haystack_arqsearch"),
            reverse("cmj.core:pesquisar_auditlog"),
            reverse("admin:core_auditlog_changelist"),
            "/api/arq/arqdoc/",
        ),
        abertas=(reverse("admin:index"),),
    )


@pytest.mark.spec("INFRA-ARQ-004", "INFRA-ARQ-005")
def test_blocos_restritos_so_filtram_e_entregam_ao_bloco_de_proxy():
    restritos = [b for b in ConfDoNginx(CONF).blocos if ARQUIVO_DO_NGINX in b[2]]
    assert len(restritos) == 4
    for _, caminho, corpo in restritos:
        destino = "@proxy_to_app_api" if "/api/" in caminho else "@proxy_to_app"
        assert [linha.strip() for linha in corpo.splitlines()] == [
            f"include {ARQUIVO_DO_NGINX};",
            "deny all;",
            f"try_files $uri {destino};",
        ]


@pytest.mark.spec("INFRA-ARQ-006")
def test_nginx_recusa_caminho_que_a_aplicacao_leria_de_outro_jeito():
    padrao, corpo = re.search(
        r'^    if \(\$request_uri ~\* "(.+)"\) \{\n(.*?)^    \}', CONF, re.M | re.S
    ).groups()
    assert corpo.strip() == "return 400;"
    recusa = re.compile(padrao, re.I).search
    for caminho in (
        "/a/../b",
        "/a/..",
        "/a/..?x=1",
        "/a%2f..%2fb",
        "/a/%2E%2e/b",
        "/a/.%2e%2Fb",
        "/a\t/b",
        "/a\x7f",
    ):
        assert recusa(caminho), caminho
    for caminho in (
        "/",
        "/arqadmin/classe?view=tree2",
        "/a..b/c...d",
        "/a/.../b",
        "/a/./b",
        "/media/x..pdf",
        "/pesquisa/?q=a/../b",
        "/login/?next=/a%2F..%2Fb",
        "/norma/1%20a",
    ):
        assert not recusa(caminho), caminho


@pytest.mark.spec("INFRA-ARQ-010")
def test_lista_vira_allow_do_nginx(regra):
    texto = " 192.0.2.10, 198.51.100.0/24\n2001:db8:1::/48,192.0.2.10 "
    lista = ListaDeFaixas.do_texto(texto, regra)
    assert lista.para_o_nginx() == (
        "allow 192.0.2.10/32;\nallow 198.51.100.0/24;\nallow 2001:db8:1::/48;\n"
    )
    assert not lista.recusadas


@pytest.mark.spec("INFRA-ARQ-010")
@pytest.mark.parametrize(
    "compose,servicos",
    [
        ("docker-compose.yaml", ("cmj-blue", "cmj-green")),
        ("docker-compose-dev-mode-prod.yaml", ("cmj-blue", "cmj-green")),
    ],
)
def test_composes_passam_a_variavel_do_servidor(compose, servicos):
    dados = yaml.safe_load((RAIZ / "docker" / compose).read_text())
    for servico in servicos:
        ambiente = dados["services"][servico]["environment"]
        assert ambiente["ARQ_REDE_INTERNA"] == "${ARQ_REDE_INTERNA:-}"


@pytest.mark.spec("INFRA-ARQ-010")
def test_modelo_do_ambiente_nao_traz_faixa():
    modelo = (RAIZ / "docker/.env.example").read_text()
    assert re.search(r"^ARQ_REDE_INTERNA=$", modelo, re.M)


@pytest.mark.spec("INFRA-ARQ-011")
@pytest.mark.parametrize("texto", ["", "  ", " , ,", "rede-interna"])
def test_sem_faixa_valida_o_arquivo_fica_vazio(tmp_path, rotas, texto):
    arquivo, avisos = tmp_path / "faixas.conf", []
    RedeInternaDoArq(texto, rotas, arquivo, avisos.append).gravar()
    assert arquivo.read_text() == ""
    assert "fechados para todos" in avisos[-1]


@pytest.mark.spec("INFRA-ARQ-011")
def test_imagem_traz_o_arquivo_vazio():
    dockerfile = (RAIZ / "docker/Dockerfile").read_text()
    assert f"RUN : > {ARQUIVO_DO_NGINX}\n" in dockerfile


@pytest.mark.spec("INFRA-ARQ-012")
@pytest.mark.parametrize(
    "entrada", ["interna", "192.0.2.300", "192.0.2.0/33", "192.0.2.1;", "fe80::1%a;b"]
)
def test_entrada_invalida_e_ignorada_com_aviso(tmp_path, rotas, entrada):
    arquivo, avisos = tmp_path / "faixas.conf", []
    RedeInternaDoArq(f"{entrada},192.0.2.1", rotas, arquivo, avisos.append).gravar()
    assert arquivo.read_text() == "allow 192.0.2.1/32;\n"
    assert repr(entrada) in avisos[0]


@pytest.mark.spec("INFRA-ARQ-013")
@pytest.mark.parametrize("faixa", ["0.0.0.0/0", "128.0.0.0/7", "::/0", "2001::/31"])
def test_faixa_larga_demais_e_recusada(regra, faixa):
    with pytest.raises(FaixaRecusada, match="larga demais"):
        regra.conferir(faixa)


@pytest.mark.spec("INFRA-ARQ-014")
def test_redes_do_container_vem_da_tabela_de_rotas(rotas):
    assert rotas.ler() == [ipaddress.ip_network("172.18.0.0/16")]


@pytest.mark.spec("INFRA-ARQ-014")
@pytest.mark.parametrize("faixa", ["172.18.0.1", "172.18.0.0/24", "172.16.0.0/12"])
def test_faixa_que_cruza_a_rede_do_container_e_recusada(regra, faixa):
    with pytest.raises(FaixaRecusada, match="rede do próprio container"):
        regra.conferir(faixa)
    assert regra.conferir("172.19.0.0/16")


@pytest.mark.spec("INFRA-ARQ-015")
def test_falha_ao_montar_deixa_a_lista_vazia(tmp_path):
    arquivo = tmp_path / "faixas.conf"
    arquivo.write_text("allow 192.0.2.1/32;\n")
    rede = RedeInternaDoArq("192.0.2.1", RedesDoContainer(tmp_path / "nada"), arquivo)
    with pytest.raises(OSError):
        rede.gravar()
    assert arquivo.read_text() == ""


@pytest.mark.spec("INFRA-ARQ-015")
def test_falha_na_lista_nao_interrompe_o_start_sh(tmp_path):
    script = "cmj/core/services/s_arq_rede_interna.py"
    linhas = (RAIZ / "docker/start.sh").read_text().splitlines()
    chamada = linhas.index(f"python3 {script}")
    assert chamada < linhas.index('/usr/sbin/nginx -g "daemon off;"')
    assert not [linha for linha in linhas if re.match(r"set -\w*e", linha)]

    # sem permissão para gravar em /etc/nginx: termina com o aviso, sem traceback
    destino = tmp_path / script
    destino.parent.mkdir(parents=True)
    shutil.copy(RAIZ / script, destino)
    texto = destino.read_text().replace(ARQUIVO_DO_NGINX, str(tmp_path / "x/y.conf"))
    destino.write_text(texto)
    r = subprocess.run(
        [sys.executable, "-I", str(destino)],
        capture_output=True,
        text=True,
        env={**os.environ, "ARQ_REDE_INTERNA": "192.0.2.1"},
    )
    assert r.returncode == 1
    assert "fechados para todos" in r.stderr and "Traceback" not in r.stderr


@pytest.mark.spec("INFRA-ARQ-020")
def test_admin_do_django_nao_tem_models_do_arq():
    registrados = {model._meta.app_label for model in admin.site._registry}
    assert apps.get_app_config("arq").label == "arq"
    assert "arq" not in registrados


@pytest.mark.spec("INFRA-ARQ-021")
def test_exclusao_de_usuario_no_admin_so_conta_registros_do_arq(
    admin_client, django_user_model
):
    dono = django_user_model.objects.create_user(
        email="dono@exemplo.invalid", password="senha-de-teste-123"
    )
    for i in range(2):
        ArqClasse.objects.create(
            codigo=i + 1, titulo=f"Título reservado {i}", owner=dono, perfil=100
        )
    Draft.objects.create(descricao="Descrição reservada", owner=dono)

    telas = [
        admin_client.get(reverse("admin:core_user_delete", args=[dono.pk])),
        admin_client.post(
            reverse("admin:core_user_changelist"),
            {"action": "delete_selected", "_selected_action": [dono.pk]},
        ),
    ]
    for resposta in telas:
        html = resposta.content.decode()
        assert resposta.status_code == 200
        assert "ArqClasse: 2 registro(s)" in html
        assert "Draft: 1 registro(s)" in html
        assert "reservad" not in html


class TestAnalytics:
    """O que o ``base.html`` manda o navegador carregar do Google."""

    MARCA = "googletagmanager.com/gtag/js?id=G-"

    @pytest.fixture(autouse=True)
    def fora_do_debug(self, settings):
        settings.DEBUG = False

    @pytest.fixture
    def operador(self, django_user_model):
        user = django_user_model.objects.create_user(
            email="operador@exemplo.invalid", password="senha-de-teste-123"
        )
        user.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="arq")
        )
        return user

    @pytest.mark.portal
    @pytest.mark.spec("INFRA-ARQ-030")
    def test_so_o_visitante_anonimo_carrega(self, client, operador):
        assert self.MARCA in client.get("/message").content.decode()

        client.force_login(operador)
        assert self.MARCA not in client.get("/message").content.decode()
        resposta = client.get("/arqadmin/classe")
        assert resposta.status_code == 200
        assert "googletagmanager" not in resposta.content.decode()

    @pytest.mark.spec("INFRA-ARQ-031")
    def test_tela_de_login_nao_carrega(self, client):
        resposta = client.get("/arqadmin/pesquisa/", {"q": "termo"}, follow=True)
        assert resposta.redirect_chain[-1][0].startswith("/login/?next=")
        assert resposta.status_code == 200
        assert "googletagmanager" not in resposta.content.decode()

    @pytest.mark.portal
    @pytest.mark.spec("INFRA-ARQ-032")
    def test_pagina_anterior_do_portal_vai_sem_caminho(self, client):
        html = " ".join(client.get("/message").content.decode().split())
        assert (
            "gtag('config', 'G-0E9S41BRSL', { page_referrer: "
            "document.referrer.indexOf(location.origin + '/') === 0 "
            "? location.origin + '/' : document.referrer });"
        ) in html
