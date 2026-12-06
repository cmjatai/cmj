"""Conferência de uma parte do roteiro (docs/specs/cms/conferencia.md).

Compara, no ambiente de desenvolvimento, o portal atual com o v8 nos mesmos endereços:
sem o cookie da troca de portal responde o portal atual, e com ele, o v8.

- ``Amostrador`` (Strategy): os endereços a conferir, tirados do banco.
- ``ColetorDePagina`` (Gateway): pede um endereço ao servidor local, sem e com o cookie.
- ``ExtratorDeConteudo`` (Strategy): título, texto, links e imagens de uma resposta.
- ``ComparadorDeDados``: blocos de cada página no sigad e no cms.
- ``Conferencia`` (Facade): monta as peças e devolve o ``ResultadoDaConferencia``.

Não grava nada: nem no banco, nem no armazenamento de arquivos.
"""

import re
from dataclasses import dataclass, field

import requests
from bs4 import BeautifulSoup
from django.conf import settings
from django.contrib.auth import get_user_model

from cmj.cms.conferencia.acervo import ConferidorDeAcervo
from cmj.cms.conferencia.acesso_rapido import ConferidorDeAcessoRapido
from cmj.cms.conferencia.albuns import ConferidorDeAlbuns
from cmj.cms.conferencia.apelidos import ConferidorDeApelidos
from cmj.cms.conferencia.capa import ConferidorDaCapa
from cmj.cms.conferencia.listagem import ConferidorDeListagem
from cmj.cms.conferencia.mapa import ConferidorDeMapa
from cmj.cms.conferencia.midia import ConferidorDeMidia
from cmj.cms.conferencia.navegacao import ConferidorDeNavegacao
from cmj.cms.conferencia.pacote import ConferidorDePacotes
from cmj.cms.conferencia.parlamentar import ConferidorDeParlamentar
from cmj.cms.conferencia.transparencia import ConferidorDaTransparencia
from cmj.cms.conferencia.videos import ConferidorDeVideos
from cmj.cms.migrador.origem import LeitorDaOrigem
from cmj.cms.models import Caminho, Divergencia, Pagina
from cmj.sigad.models import Documento
from cmj.v8.services import s_portal


class ConferenciaRecusada(Exception):
    """A conferência só roda no ambiente de desenvolvimento (CMS-CNF-070)."""


@dataclass(frozen=True)
class Diferenca:
    camada: str
    endereco: str
    campo: str
    detalhe: str = ""


@dataclass(frozen=True)
class DiferencaEsperada:
    """Uma diferença aceita, ligada à regra que a decidiu (CMS-CNF-013)."""

    camada: str
    campo: str
    regra: str
    motivo: str


class DiferencasEsperadas:
    """Specification: as diferenças que não reprovam a conferência. Cada uma vale para
    uma camada e um campo, e só para os endereços que a origem aponta."""

    def __init__(self):
        self.por_endereco = {}

    def aceitar(self, endereco, esperada):
        self.por_endereco.setdefault(endereco, []).append(esperada)

    def regra_de(self, diferenca):
        for esperada in self.por_endereco.get(diferenca.endereco, ()):
            if (esperada.camada, esperada.campo) == (diferenca.camada, diferenca.campo):
                return esperada
        return None


@dataclass
class ResultadoDaConferencia:
    contagens: dict = field(default_factory=dict)
    diferencas: list = field(default_factory=list)
    esperadas: list = field(default_factory=list)
    aceitas: DiferencasEsperadas = field(default_factory=DiferencasEsperadas)

    def contar(self, chave, quantidade=1):
        self.contagens[chave] = self.contagens.get(chave, 0) + quantidade

    def diferir(self, camada, endereco, campo, detalhe=""):
        diferenca = Diferenca(camada, endereco, campo, detalhe)
        esperada = self.aceitas.regra_de(diferenca)
        if esperada is None:
            self.diferencas.append(diferenca)
        else:
            self.esperadas.append((diferenca, esperada))


@dataclass(frozen=True)
class Conteudo:
    titulo: str
    palavras: tuple
    links: frozenset
    imagens: frozenset


class ExtratorDeConteudo:
    """Tira o conteúdo de uma página, sem a moldura. A comparação é do conteúdo, e não
    da marcação: espaços, entidades e a largura pedida da imagem não contam."""

    LARGURA_DA_IMAGEM = re.compile(r"\.\d+(\.[a-z]+)?$")

    def __init__(self, raiz, titulo, blocos, moldura=""):
        self.raiz, self.titulo, self.blocos = raiz, titulo, blocos
        self.moldura = moldura

    @classmethod
    def do_portal_atual(cls):
        """No portal atual o conteúdo é o miolo da página menos a moldura dela: título,
        descrição, datas, compartilhamento, parlamentares, quadro das matérias ligadas,
        anterior e próxima, endereço curto e rodapé."""
        return cls(
            ".container-path",
            "h1.path-title",
            None,
            moldura=(
                # o título de primeiro nível escrito no texto em markdown é conteúdo
                "h1:not(.container-markdown h1), .path-direction, .path-data-pub, "
                ".path-description, "
                ".path-parlamentares, table.bg-white, iframe, .container-file .data-pub, "
                ".container-gallery .show-texto, .container-gallery .show-contexto, "
                ".container-footer, .container.text-center, script, style, "
                # os dados do vídeo: no v8 ficam no cabeçalho da página
                ".statistics, "
                # no subsite, a trilha e a lista de notícias, conferida na camada dela
                ".breadcrumb, .path-item-list, .nav-pagination"
            ),
        )

    @classmethod
    def do_v8(cls):
        # o nome do tipo do arquivo é do v8, onde o portal atual mostra um ícone; a
        # legenda de cada imagem e o cabeçalho da galeria seguem outra regra, e no portal
        # atual só aparecem dentro do visualizador (CMS-GAL-030 e 032)
        return cls(
            "article[data-cms=pagina], section[data-cms=subsite]",
            "h1",
            # no subsite contam também a faixa de capa e o texto de apresentação
            "[data-cms-bloco], [data-cms=faixa], [data-cms=apresentacao]",
            moldura=(
                "[data-cms=tipo-de-arquivo], [data-cms=galeria] small, "
                "[data-cms=galeria-cabecalho], [data-cms=faixa] h1"
            ),
        )

    def extrair(self, html):
        sopa = BeautifulSoup(html, "html.parser")
        raiz = sopa.select_one(self.raiz)
        if raiz is None:
            return None
        titulo = raiz.select_one(self.titulo)
        titulo = " ".join(titulo.get_text(" ").split()) if titulo else ""
        for sobra in raiz.select(self.moldura) if self.moldura else ():
            sobra.decompose()
        blocos = raiz.select(self.blocos) if self.blocos else [raiz]
        texto = " ".join(bloco.get_text(" ") for bloco in blocos)
        imagens = frozenset(
            self.LARGURA_DA_IMAGEM.sub("", img["src"])
            for bloco in blocos
            for img in bloco.select("img[src]")
        )
        return Conteudo(
            titulo=titulo,
            palavras=tuple(texto.split()),
            # o link que só abre uma imagem da própria página não conta: a imagem já
            # é comparada, e cada portal a abre de um jeito
            links=frozenset(
                a["href"]
                for bloco in blocos
                for a in bloco.select("a[href]")
                if self.LARGURA_DA_IMAGEM.sub("", a["href"]) not in imagens
            ),
            imagens=imagens,
        )


class ColetorDePagina:
    """Pede o endereço ao servidor local. O cookie da troca de portal é gerado aqui,
    sem senha e sem login (CMS-CNF-071)."""

    HOSPEDEIROS_LOCAIS = ("localhost", "127.0.0.1")

    def __init__(self, base, cookie):
        if not any(f"//{h}" in base for h in self.HOSPEDEIROS_LOCAIS):
            raise ConferenciaRecusada("A conferência só pede ao servidor local.")
        self.base, self.cookie = base.rstrip("/"), cookie

    @classmethod
    def from_settings(cls, base):
        emissor = (
            get_user_model()
            .objects.filter(is_superuser=True, is_active=True)
            .order_by("pk")
            .first()
        )
        return cls(base, s_portal.cookie_ativar(emissor)["value"])

    def pedir(self, endereco, v8):
        cookies = {s_portal.COOKIE_PORTAL: self.cookie} if v8 else {}
        return requests.get(
            f"{self.base}/{endereco}",
            cookies=cookies,
            allow_redirects=False,
            timeout=60,
        )


class Amostrador:
    """Os endereços a conferir, por tipo de página. O tipo com até 50 páginas vai
    inteiro; dos maiores sai uma amostra de 30, espalhada pelo tipo
    (CMS-CNF-030 e 031)."""

    INTEIRO_ATE = 50
    POR_TIPO = 30

    def publicas(self):
        return self._enderecos(Pagina.service.visiveis(None, Pagina.objects.all()))

    def nao_publicas(self):
        lidas = Pagina.service.visiveis(None, Pagina.objects.all())
        return self._enderecos(Pagina.objects.exclude(pk__in=lidas))

    def _enderecos(self, paginas):
        enderecos = []
        for tipo in Pagina.Tipo.values:
            do_tipo = list(
                Caminho.objects.filter(
                    pagina__in=paginas.filter(tipo=tipo), canonico=True
                )
                .order_by("pagina_id")
                .values_list("endereco", flat=True)
            )
            if len(do_tipo) > self.INTEIRO_ATE:
                passo = len(do_tipo) / self.POR_TIPO
                do_tipo = [do_tipo[int(n * passo)] for n in range(self.POR_TIPO)]
            enderecos.extend(do_tipo)
        return sorted(enderecos)


class ComparadorDeDados:
    """Para cada página copiada, põe lado a lado as partes do documento no sigad, pela
    travessia que as telas do portal atual usam, e os blocos no cms."""

    TIPOS = {
        Documento.TPD_TEXTO: "texto",
        Documento.TPD_IMAGE: "imagem",
        Documento.TPD_VIDEO: "incorporacao",
        Documento.TPD_AUDIO: "incorporacao",
        Documento.TPD_FILE: "arquivo",
        Documento.TPD_GALLERY: "galeria",
    }
    # a parte que não virou bloco, e por quê, está nas divergências do migrador
    SEM_BLOCO = (
        "incorporacao_sem_endereco",
        "imagem_sem_midia",
        "arquivo_sem_midia",
        "galeria_vazia",
    )

    def comparar(self, resultado):
        ids, _ = LeitorDaOrigem().ids_de_pagina()
        resultado.contar("dados_paginas_na_origem", len(ids))
        resultado.contar(
            "dados_paginas_no_destino",
            Pagina.objects.filter(origem_papel="sigad.documento").count(),
        )
        sem_bloco = set(
            Divergencia.objects.filter(tipo__in=self.SEM_BLOCO).values_list(
                "origem_id", flat=True
            )
        )
        sem_secao = set(
            Divergencia.objects.filter(tipo="pagina_sem_secao").values_list(
                "origem_id", flat=True
            )
        )
        ordem_indefinida = set(
            Divergencia.objects.filter(tipo="ordem_repetida").values_list(
                "raiz_id", flat=True
            )
        )
        for raiz in Documento.objects.filter(id__in=ids):
            pagina = Pagina.objects.filter(
                origem_papel="sigad.documento", origem_id=raiz.id
            ).first()
            if pagina is None and raiz.id in sem_secao:
                # a classe da página não virou seção: já é divergência do migrador
                resultado.contar("dados_paginas_sem_secao")
                continue
            if pagina is None:
                resultado.diferir("dados", raiz.slug, "pagina", "falta no cms")
                continue
            for campo, origem, destino in (
                ("visibilidade", raiz.visibilidade, pagina.visibilidade),
                ("listar", bool(raiz.listar), pagina.listar),
                ("inicio", raiz.public_date, pagina.inicio),
            ):
                if origem != destino:
                    resultado.diferir("dados", raiz.slug, campo)
            partes = [
                self.TIPOS[parte.tipo]
                for parte in raiz.treechilds2list()
                if parte.tipo in self.TIPOS
                and parte.id not in sem_bloco
                and (
                    parte.tipo != Documento.TPD_TEXTO
                    or (parte.texto or "").strip()
                    or (parte.titulo or "").strip()
                )
            ]
            blocos = list(
                pagina.blocos.exclude(
                    origem_papel__in=("sigad.documento.texto", "sigad.documento.titulo")
                )
                .order_by("ordem")
                .values_list("tipo", flat=True)
            )
            if (
                partes != blocos
                and raiz.id in ordem_indefinida
                and sorted(partes) == sorted(blocos)
            ):
                # partes de mesma ordem: o portal atual não define a sequência
                resultado.contar("dados_paginas_com_ordem_repetida")
            elif partes != blocos:
                resultado.diferir(
                    "dados",
                    raiz.slug,
                    "blocos",
                    f"{len(partes)} partes, {len(blocos)} blocos",
                )
            resultado.contar("dados_paginas_conferidas")


class EsperadasDaPaginaInstitucional:
    """Monta, dos dados, as diferenças aceitas desta parte, cada uma com a regra dela."""

    PAGINA_DE_CLASSE_QUE_REDIRECIONA = DiferencaEsperada(
        "conteudo",
        "codigo",
        "CMS-MIG-052",
        "página de classe de redirecionamento, exibida no endereço dela",
    )
    CAPA_QUE_NAO_E_LIDA = DiferencaEsperada(
        "acesso",
        "portal_atual",
        "CMS-PIN-051",
        "o portal atual redireciona para a seção; o v8 não entrega o endereço",
    )

    PUBLICA_SOB_SECAO_RESTRITA = DiferencaEsperada(
        "acesso",
        "portal_atual",
        "CMS-MIG-061",
        "página pública sob seção restrita: o portal atual a entrega, o cms não",
    )

    TITULO_DO_SUBSITE = DiferencaEsperada(
        "conteudo",
        "titulo",
        "CMS-SUB-010",
        "o portal atual não mostra o título do subsite; o v8 o tem na faixa de capa",
    )

    def montar(self):
        aceitas = DiferencasEsperadas()
        for endereco in Caminho.objects.filter(
            canonico=True, secao__apresentacao="subsite"
        ).values_list("endereco", flat=True):
            aceitas.aceitar(endereco, self.TITULO_DO_SUBSITE)
        sob_restrita = set(
            Divergencia.objects.filter(
                tipo="pagina_publica_sob_secao_restrita"
            ).values_list("origem_id", flat=True)
        )
        paginas = {
            pagina.origem_id: pagina
            for pagina in Pagina.objects.filter(origem_papel="sigad.documento")
        }
        enderecos = dict(
            Caminho.objects.filter(
                pagina__in=paginas.values(), canonico=True
            ).values_list("pagina_id", "endereco")
        )
        exibicao = dict(
            Caminho.objects.filter(secao__capa__in=paginas.values()).values_list(
                "secao__capa_id", "endereco"
            )
        )
        for raiz in Documento.objects.filter(id__in=paginas).select_related("classe"):
            pagina = paginas[raiz.id]
            endereco = enderecos.get(pagina.pk)
            if raiz.classe.perfil in LeitorDaOrigem.PERFIS_DE_REDIRECIONAMENTO:
                aceitas.aceitar(endereco, self.PAGINA_DE_CLASSE_QUE_REDIRECIONA)
            if raiz.classe.capa_id == raiz.id:
                aceitas.aceitar(endereco, self.CAPA_QUE_NAO_E_LIDA)
            if raiz.id in sob_restrita:
                aceitas.aceitar(endereco, self.PUBLICA_SOB_SECAO_RESTRITA)
        return aceitas


class Conferencia:
    """Facade: roda as camadas de dados, de conteúdo e de acesso da página
    institucional."""

    CAMADAS = (
        "dados",
        "navegacao",
        "conteudo",
        "acesso",
        "listagem",
        "mapa",
        "albuns",
        "videos",
        "acervo",
        "midia",
        "parlamentar",
        "transparencia",
        "acesso-rapido",
        "apelidos",
        "pacote",
        "capa",
    )

    def __init__(
        self, coletor, amostrador=None, dados=None, navegacoes=None, listagens=None
    ):
        self.coletor = coletor
        self.amostrador = amostrador or Amostrador()
        self.dados = dados or ComparadorDeDados()
        self.navegacoes = navegacoes or ConferidorDeNavegacao()
        self.listagens = listagens or ConferidorDeListagem(coletor)
        self.mapas = ConferidorDeMapa(coletor)
        self.albuns = ConferidorDeAlbuns(coletor)
        self.videos = ConferidorDeVideos(coletor)
        self.acervo = ConferidorDeAcervo(coletor)
        self.midias = ConferidorDeMidia(coletor)
        self.parlamentares = ConferidorDeParlamentar(coletor)
        self.transparencias = ConferidorDaTransparencia(coletor)
        self.acessos_rapidos = ConferidorDeAcessoRapido(coletor)
        self.apelidos = ConferidorDeApelidos(coletor)
        self.pacotes = ConferidorDePacotes(coletor)
        self.capa = ConferidorDaCapa(coletor)
        self.atual = ExtratorDeConteudo.do_portal_atual()
        self.v8 = ExtratorDeConteudo.do_v8()

    @classmethod
    def from_settings(cls, base):
        if not settings.DEBUG:
            raise ConferenciaRecusada(
                "A conferência só roda no ambiente de desenvolvimento."
            )
        return cls(ColetorDePagina.from_settings(base))

    def executar(self, camadas=None):
        """Roda as camadas pedidas; sem pedido, todas. As de dados e de navegação
        leem só o banco; as de conteúdo, de acesso, de listagem, de mapa, de álbuns
        e de vídeos pedem ao
        servidor local."""
        camadas = camadas or self.CAMADAS
        resultado = ResultadoDaConferencia(
            aceitas=EsperadasDaPaginaInstitucional().montar()
        )
        if "dados" in camadas:
            self.dados.comparar(resultado)
        if "navegacao" in camadas:
            self.navegacoes.comparar(resultado)
        if "conteudo" in camadas:
            for endereco in self.amostrador.publicas():
                self._conteudo(endereco, resultado)
        if "acesso" in camadas:
            for endereco in self.amostrador.nao_publicas():
                self._acesso(endereco, resultado)
        if "listagem" in camadas:
            self.listagens.comparar(resultado)
        if "mapa" in camadas:
            self.mapas.comparar(resultado)
        if "albuns" in camadas:
            self.albuns.comparar(resultado)
        if "videos" in camadas:
            self.videos.comparar(resultado)
        if "acervo" in camadas:
            self.acervo.comparar(resultado)
        if "midia" in camadas:
            self.midias.comparar(resultado)
        if "parlamentar" in camadas:
            self.parlamentares.comparar(resultado)
        if "transparencia" in camadas:
            self.transparencias.comparar(resultado)
        if "acesso-rapido" in camadas:
            self.acessos_rapidos.comparar(resultado)
        if "apelidos" in camadas:
            self.apelidos.comparar(resultado)
        if "pacote" in camadas:
            self.pacotes.comparar(resultado)
        if "capa" in camadas:
            self.capa.comparar(resultado)
        return resultado

    REDIRECIONAMENTO_PERMANENTE = DiferencaEsperada(
        "conteudo",
        "codigo",
        "CMS-APE-001",
        "o v8 leva ao endereço canônico com 301; o portal atual, com 302",
    )

    def _conteudo(self, endereco, resultado):
        atual, v8 = (self.coletor.pedir(endereco, v8=modo) for modo in (False, True))
        resultado.contar("conteudo_enderecos")
        redirecionamentos = (301, 302)
        if (
            atual.status_code != v8.status_code
            and atual.status_code in redirecionamentos
            and v8.status_code in redirecionamentos
        ):
            # o v8 leva ao endereço canônico com 301 (docs/specs/cms/apelidos-erros.md,
            # CMS-APE-001); o destino continua conferido abaixo
            resultado.aceitas.aceitar(endereco, self.REDIRECIONAMENTO_PERMANENTE)
            resultado.diferir(
                "conteudo",
                endereco,
                "codigo",
                f"{atual.status_code} e {v8.status_code}",
            )
        elif atual.status_code != v8.status_code:
            resultado.diferir(
                "conteudo",
                endereco,
                "codigo",
                f"{atual.status_code} e {v8.status_code}",
            )
            return
        if atual.status_code in (301, 302):
            destinos = (atual.headers.get("Location"), v8.headers.get("Location"))
            if destinos[0] != destinos[1]:
                resultado.diferir("conteudo", endereco, "redirecionamento")
            resultado.contar("conteudo_redirecionamentos")
            # a página é exibida no endereço de destino: é lá que o conteúdo é conferido
            if destinos[0] == destinos[1] and destinos[0]:
                self._conteudo(destinos[0].lstrip("/"), resultado)
            return
        do_atual, do_v8 = self.atual.extrair(atual.text), self.v8.extrair(v8.text)
        if do_atual is None or do_v8 is None:
            resultado.diferir(
                "conteudo",
                endereco,
                "pagina",
                "portal atual" if do_atual is None else "v8 não atendeu",
            )
            return
        if do_atual.titulo != do_v8.titulo:
            resultado.diferir("conteudo", endereco, "titulo")
        faltam = [p for p in do_atual.palavras if p not in set(do_v8.palavras)]
        sobram = [p for p in do_v8.palavras if p not in set(do_atual.palavras)]
        if faltam or sobram:
            resultado.diferir(
                "conteudo",
                endereco,
                "texto",
                f"{len(faltam)} palavras só no portal atual, {len(sobram)} só no v8",
            )
        if do_atual.imagens != do_v8.imagens:
            resultado.diferir(
                "conteudo",
                endereco,
                "imagens",
                f"{len(do_atual.imagens)} e {len(do_v8.imagens)}",
            )
        if do_atual.links != do_v8.links:
            resultado.diferir(
                "conteudo",
                endereco,
                "links",
                f"{len(do_atual.links - do_v8.links)} só no portal atual, "
                f"{len(do_v8.links - do_atual.links)} só no v8",
            )
        resultado.contar("conteudo_paginas_comparadas")

    def _acesso(self, endereco, resultado):
        atual, v8 = (self.coletor.pedir(endereco, v8=modo) for modo in (False, True))
        resultado.contar("acesso_enderecos")
        if v8.status_code != 404:
            resultado.diferir("acesso", endereco, "v8", str(v8.status_code))
        if atual.status_code != 404:
            resultado.diferir(
                "acesso", endereco, "portal_atual", str(atual.status_code)
            )
