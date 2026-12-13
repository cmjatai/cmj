"""A conferência das zonas com o texto da lei (docs/specs/zoneamento/atualizacao.md,
ZON-ATU-050 a 057). Só lê: quem grava é o serviço do desenho."""

from dataclasses import dataclass
from urllib.parse import urlencode

from django.urls import reverse

from cmj.zoneamento.models import DesenhoDaZona, Zona
from cmj.zoneamento.services.s_lei import LeitorDaLei, TextoDaZona
from cmj.zoneamento.services.s_telas import ServicoDoMapa

Conferencia = DesenhoDaZona.Conferencia


@dataclass(frozen=True)
class ZonaAConferir:
    """Uma zona com o desenho que está no mapa, se houver, e o texto vigente
    (Value Object)."""

    zona: Zona
    desenho: DesenhoDaZona | None
    texto: TextoDaZona

    @property
    def sem_desenho(self):
        return self.desenho is None

    @property
    def desatualizada(self):
        return self.desenho is not None and DesenhoDaZona.service.desatualizado(
            self.desenho, self.texto
        )

    @property
    def a_conferir(self):
        """Falta uma pessoa dizer o que acha do desenho diante do texto de hoje."""
        return self.na_situacao(Conferencia.EM_CONFERENCIA) or self.desatualizada

    @property
    def divergente(self):
        return self.na_situacao(Conferencia.DIVERGENTE)

    @property
    def conferida(self):
        return self.na_situacao(Conferencia.CONFERIDA)

    @property
    def sem_memorial(self):
        """Nenhum memorial vigente a descreve, com ou sem parágrafo."""
        return not self.texto.memorial

    @property
    def qualquer(self):
        return True

    def na_situacao(self, conferencia):
        return self.desenho is not None and self.desenho.conferencia == conferencia


class FiltrosDaConferencia:
    """Os grupos da lista. O primeiro é o trabalho a fazer, e os outros, consulta."""

    PADRAO = "a-conferir"
    FILTROS = {
        PADRAO: ("A conferir", "a_conferir"),
        "desatualizadas": ("A lei mudou", "desatualizada"),
        "divergentes": ("Divergentes", "divergente"),
        "sem-memorial": ("Sem memorial vigente", "sem_memorial"),
        "conferidas": ("Conferidas", "conferida"),
        "sem-desenho": ("Sem desenho no mapa", "sem_desenho"),
        "todas": ("Todas", "qualquer"),
    }

    # nestes, depois da última vem a primeira que ainda falta
    DE_TRABALHO = (PADRAO, "desatualizadas")

    def fim(self, filtro):
        """O que dizer a quem chegou ao fim do filtro (ZON-ATU-055)."""
        if self.valido(filtro) in self.DE_TRABALHO:
            return "Não há outra zona neste filtro."
        return "Esta era a última zona deste filtro."

    def valido(self, filtro):
        return filtro if filtro in self.FILTROS else self.PADRAO

    def aplicar(self, filtro, zonas):
        atributo = self.FILTROS[self.valido(filtro)][1]
        return [zona for zona in zonas if getattr(zona, atributo)]


class EnderecosDaConferencia:
    """As rotas da conferência, que só existem no conjunto da troca de portal."""

    URLCONF = "cmj.v8.urls_raiz"

    def rota(self, nome, filtro="", **argumentos):
        endereco = reverse(nome, urlconf=self.URLCONF, kwargs=argumentos or None)
        if filtro and filtro != FiltrosDaConferencia.PADRAO:
            endereco = f"{endereco}?{urlencode({'filtro': filtro})}"
        return endereco

    def lista(self, filtro=""):
        return self.rota("zoneamento_conferencias", filtro)

    def zona(self, slug, filtro=""):
        return self.rota("zoneamento_conferencia", filtro, slug=slug)

    def cadastro(self, zona):
        return self.rota("autocrud:zoneamento:zona_detail", pk=zona.pk)

    @property
    def arquivos(self):
        return self.rota("zoneamento_arquivos")


class ServicoDaConferencia:
    """Monta a lista e a página de uma zona."""

    def __init__(self, leitor, mapa, enderecos, filtros):
        self.leitor = leitor
        self.mapa = mapa
        self.enderecos = enderecos
        self.filtros = filtros

    @classmethod
    def from_settings(cls):
        return cls(
            LeitorDaLei.from_settings(),
            ServicoDoMapa.from_settings(),
            EnderecosDaConferencia(),
            FiltrosDaConferencia(),
        )

    def zonas(self, usuario):
        """Todas, com ou sem desenho no mapa, na ordem do mapa."""
        zonas = list(
            Zona.service.visiveis(usuario, Zona.objects.all())
            .select_related("tipo", "dispositivo")
            .order_by("tipo__ordem", "ordem", "pk")
        )
        desenhos = {
            desenho.zona_id: desenho
            for desenho in self.mapa.publicados(usuario)
            .defer("geometria", "pintura", "prevalece")
            .select_related("conferido_por")
        }
        textos = self.leitor.das_zonas(zonas)
        return [
            ZonaAConferir(zona, desenhos.get(zona.pk), textos[zona.pk])
            for zona in zonas
        ]

    def lista(self, usuario, filtro):
        filtro, zonas = self.filtros.valido(filtro), self.zonas(usuario)
        return {
            "filtro": filtro,
            "filtros": [
                {
                    "rotulo": rotulo,
                    "quantas": len(self.filtros.aplicar(chave, zonas)),
                    "endereco": self.enderecos.lista(chave),
                    "ativo": chave == filtro,
                }
                for chave, (rotulo, _) in self.filtros.FILTROS.items()
            ],
            "linhas": [
                {
                    "dados": zona,
                    "endereco": self.enderecos.zona(zona.zona.slug, filtro),
                }
                for zona in self.filtros.aplicar(filtro, zonas)
            ],
            "total": len(zonas),
            "conferidas": len(self.filtros.aplicar("conferidas", zonas)),
        }

    def zona(self, usuario, slug):
        zonas = Zona.service.visiveis(usuario, Zona.objects.all())
        return zonas.filter(slug=slug).select_related("tipo", "dispositivo").first()

    def pagina(self, usuario, slug, filtro):
        """Uma zona, com o que a página mostra e o que a ilha do mapa precisa; nada quando
        ela não existe."""
        zonas = self.zonas(usuario)
        atual = next((z for z in zonas if z.zona.slug == slug), None)
        if atual is None:
            return None
        filtro = self.filtros.valido(filtro)
        return {
            "atual": atual,
            "itens": [self.mapa.item(item) for item in atual.texto.itens],
            "retrato": (
                ""
                if atual.sem_desenho
                else DesenhoDaZona.service.retrato(atual.desenho, atual.texto)
            ),
            "filtro": filtro,
            "rotulo_do_filtro": self.filtros.FILTROS[filtro][0],
            "faltam": len(self.filtros.aplicar(filtro, zonas)),
            "lista": self.enderecos.lista(filtro),
            "cadastro": self.enderecos.cadastro(atual.zona),
            "arquivos": self.enderecos.arquivos,
            "no_mapa": f"{self.mapa.enderecos.pagina}?{urlencode({'zona': slug})}",
            "para_o_mapa": self.para_o_mapa(zonas, atual),
        }

    def para_o_mapa(self, zonas, atual):
        """As zonas que estão no mapa, com a cor e a precedência, e a que fica em
        destaque."""
        publicadas = [
            {
                "slug": z.zona.slug,
                "nome": z.zona.nome,
                "cor": f"--cor-{z.zona.tipo.cor}",
                "desde": self.mapa.data(z.texto.redacao_mais_recente),
                "faixa": z.zona.faixa,
                "hectares": float(z.desenho.hectares),
            }
            for z in zonas
            if not z.sem_desenho
        ]
        self.mapa.ordenar(publicadas)
        return {
            "zonas": publicadas,
            "zona": atual.zona.slug,
            "desenhos": self.mapa.enderecos.desenhos,
        }

    def proxima(self, usuario, slug, filtro):
        """O endereço da próxima do filtro, na ordem da lista. No trabalho a fazer, depois da
        última vem a primeira que ainda falta; na consulta, a última encerra
        (ZON-ATU-055)."""
        filtro, zonas = self.filtros.valido(filtro), self.zonas(usuario)
        slugs = [zona.zona.slug for zona in zonas]
        aqui = slugs.index(slug) if slug in slugs else -1
        no_filtro = {z.zona.slug for z in self.filtros.aplicar(filtro, zonas)} - {slug}
        ordem = slugs[aqui + 1 :]
        if filtro in self.filtros.DE_TRABALHO:
            ordem += slugs[: max(aqui, 0)]
        seguinte = next((outro for outro in ordem if outro in no_filtro), None)
        return self.enderecos.zona(seguinte, filtro) if seguinte else ""
