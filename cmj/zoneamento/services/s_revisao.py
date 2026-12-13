"""Os dados das telas do arquivo (docs/specs/zoneamento/atualizacao.md, ZON-ATU-001, 018, 025,
030 a 035 e 043). Só lê: as ações ficam nos serviços dos models."""

from collections import defaultdict
from operator import itemgetter

from django.urls import reverse

from cmj.zoneamento.models import (
    ArquivoDeZoneamento,
    DesenhoDaZona,
    MudancaDoArquivo,
    PublicacaoDoZoneamento,
    TipoDeZona,
    Zona,
)
from cmj.zoneamento.services.s_lei import LeitorDaLei


class EnderecosDosArquivos:
    """As rotas da revisão, que só existem no conjunto da troca de portal."""

    URLCONF = "cmj.v8.urls_raiz"
    ACOES = ("situacao", "escolhas", "decisao", "grupo", "zona", "publicar")

    def rota(self, nome, **argumentos):
        return reverse(nome, urlconf=self.URLCONF, kwargs=argumentos or None)

    @property
    def lista(self):
        return self.rota("zoneamento_arquivos")

    def pagina(self, arquivo_id):
        return self.rota("zoneamento_arquivo", pk=arquivo_id)

    def original(self, arquivo_id):
        return self.rota("zoneamento_arquivo_original", pk=arquivo_id)

    def da_revisao(self, arquivo):
        return {
            "pagina": self.pagina(arquivo.pk),
            "revisao": self.rota("zoneamento_json_arquivo", pk=arquivo.pk),
            "mapa": self.rota("zoneamento_json_desenhos"),
            **{
                acao: self.rota(f"zoneamento_json_{acao}", pk=arquivo.pk)
                for acao in self.ACOES
            },
        }


class BalancoDaPublicacao:
    """O que a publicação vai fazer, contado pelos hectares de cada mudança, sem carregar a
    biblioteca de geometria (ZON-ATU-043)."""

    RESTO = 0.1

    def montar(self, mudancas, zonas, hectares, por_cima=frozenset()):
        """``zonas``: nome por chave; ``hectares``: a área publicada por chave;
        ``por_cima``: as zonas que, como destino, não tiram área das que repartem a
        cidade."""
        aceitas = [m for m in mudancas if m.decisao == MudancaDoArquivo.Decisao.ACEITA]
        perdas, ganham = defaultdict(float), set()
        for mudanca in aceitas:
            if mudanca.destino_id is not None:
                ganham.add(mudanca.destino_id)
            for atingida in mudanca.atingidas:
                zona = atingida["zona"]
                if zona == mudanca.destino_id:
                    continue
                if mudanca.destino_id in por_cima and zona not in por_cima:
                    # fica por baixo do destino, inteira
                    continue
                perdas[zona] += atingida["hectares"]
        saem = {
            zona
            for zona, perdidos in perdas.items()
            if zona not in ganham and hectares.get(zona, 0) - perdidos <= self.RESTO
        }
        mudam = (ganham | set(perdas)) - saem
        return {
            "aceitas": len(aceitas),
            "sem_decisao": sum(
                1 for m in mudancas if m.decisao == MudancaDoArquivo.Decisao.PENDENTE
            ),
            "sem_lei": sum(1 for m in aceitas if m.para and not m.lei),
            "saem_do_mapa": round(
                sum(float(m.hectares) for m in aceitas if not m.para), 2
            ),
            "mudam": sorted(zonas[zona] for zona in mudam if zona in zonas),
            "saem": sorted(zonas[zona] for zona in saem if zona in zonas),
        }


class ServicoDaRevisao:
    """Monta a lista dos arquivos e a página de um."""

    def __init__(self, leitor, enderecos, balanco):
        self.leitor = leitor
        self.enderecos = enderecos
        self.balanco = balanco

    @classmethod
    def from_settings(cls):
        return cls(
            LeitorDaLei.from_settings(), EnderecosDosArquivos(), BalancoDaPublicacao()
        )

    # --- lista

    def arquivos(self, usuario):
        """Os arquivos que o usuário lê, sem o desenho, com as mudanças sem decisão."""
        servico = ArquivoDeZoneamento.service
        return (
            servico.visiveis(usuario, ArquivoDeZoneamento.objects.all())
            .defer("desenho", "leitura")
            .select_related("enviado_por")
            .order_by("-pk")
        )

    def linhas(self, arquivos):
        arquivos = list(arquivos)
        contagem = defaultdict(int)
        pendentes = MudancaDoArquivo.objects.filter(
            arquivo__in=arquivos,
            publicacao=None,
            decisao=MudancaDoArquivo.Decisao.PENDENTE,
        )
        for arquivo_id in pendentes.values_list("arquivo", flat=True):
            contagem[arquivo_id] += 1
        return [
            {
                "arquivo": arquivo,
                "endereco": self.enderecos.pagina(arquivo.pk),
                "sem_decisao": contagem[arquivo.pk],
                "parado": ArquivoDeZoneamento.service.parado(arquivo),
            }
            for arquivo in arquivos
        ]

    def primeiro(self):
        """Ainda não há desenho completo: o próximo é o ponto de partida."""
        return not ArquivoDeZoneamento.service.completos_lidos().exists()

    # --- um arquivo

    def arquivo(self, usuario, pk):
        return self.arquivos(usuario).filter(pk=pk).first()

    def pagina(self, usuario, arquivo):
        """O que a página mostra sem JavaScript e o que a ilha precisa para começar."""
        servico = ArquivoDeZoneamento.service
        publicacoes = list(
            arquivo.publicacoes.select_related("publicada_por").order_by("-pk")
        )
        ultima = PublicacaoDoZoneamento.service.ultima()
        novo = servico.mais_novo(arquivo)
        mudado = arquivo.situacao in (
            arquivo.Situacao.EM_REVISAO,
            arquivo.Situacao.PUBLICADO,
        )
        desfazivel = ultima if mudado and ultima in publicacoes else None
        return {
            "arquivo": arquivo,
            "leitura": self.leitura(arquivo),
            "mudancas": self.linhas_das_mudancas(arquivo),
            "publicacoes": publicacoes,
            "desfazivel": desfazivel,
            "a_reler": (
                PublicacaoDoZoneamento.service.comparados_depois(desfazivel)
                if desfazivel
                else []
            ),
            "mais_novo": novo,
            "endereco_do_mais_novo": self.enderecos.pagina(novo.pk) if novo else "",
            "original": self.enderecos.original(arquivo.pk),
            "pode_ler_de_novo": servico.autorizado(usuario, "change")
            and (
                servico.pode_ler_de_novo(arquivo)
                or (
                    arquivo.situacao == arquivo.Situacao.PUBLICANDO
                    and servico.parado(arquivo)
                )
            ),
            "pode_descartar": servico.autorizado(usuario, "change")
            and servico.pode_descartar(arquivo),
            "pode_corrigir": servico.autorizado(usuario, "change")
            and servico.pode_corrigir(arquivo),
            "interrompida": arquivo.situacao == arquivo.Situacao.PUBLICANDO
            and servico.parado(arquivo),
        }

    @classmethod
    def leitura(cls, arquivo):
        """O resumo da leitura, sem os contornos."""
        resumo = dict(arquivo.leitura or {})
        resumo["combinacoes"] = [
            {c: v for c, v in combinacao.items() if c != "geometria"}
            for combinacao in resumo.get("combinacoes", [])
        ]
        resumo["outras"] = [
            camada["nome"] for camada in cls.camadas(arquivo) if not camada["usada"]
        ]
        return resumo

    @classmethod
    def linhas_das_mudancas(cls, arquivo):
        return arquivo.mudancas.defer("geometria").select_related("destino")

    def para_a_ilha(self, usuario, arquivo):
        """Só a situação, os endereços e se dá para refazer as escolhas: o resto vem do
        JSON."""
        servico = ArquivoDeZoneamento.service
        return {
            "situacao": arquivo.situacao,
            "refaz": bool(
                servico.autorizado(usuario, "change")
                and arquivo.completo
                and (arquivo.leitura or {}).get("camadas")
                and servico.pode_ler_de_novo(arquivo)
            ),
            "enderecos": self.enderecos.da_revisao(arquivo),
        }

    def situacao(self, arquivo):
        return {
            "situacao": arquivo.situacao,
            "mensagem": arquivo.mensagem,
            "parado": ArquivoDeZoneamento.service.parado(arquivo),
        }

    def revisao(self, arquivo):
        """Tudo o que a ilha mostra de um arquivo lido."""
        mudancas = list(arquivo.mudancas.all())
        em_edicao = ArquivoDeZoneamento.service.aceita_decisao(arquivo)
        return {
            **self.situacao(arquivo),
            "edita": em_edicao,
            "camadas": self.camadas(arquivo),
            "combinacoes": (arquivo.leitura or {}).get("combinacoes", []),
            "tipos": [
                {"sigla": tipo.sigla, "nome": tipo.nome, "cor": f"--cor-{tipo.cor}"}
                for tipo in TipoDeZona.objects.all()
            ],
            "mudancas": [self.mudanca(mudanca) for mudanca in mudancas],
            "textos": self.textos(mudancas),
            "dispositivos": (
                MudancaDoArquivo.service.dispositivos() if em_edicao else []
            ),
            **self.andamento(arquivo, mudancas),
        }

    @classmethod
    def camadas(cls, arquivo):
        """As do desenho, a de mais áreas primeiro: o banco não guarda a ordem."""
        leitura = arquivo.leitura or {}
        usadas = leitura.get("usadas", [])
        camadas = [
            {"nome": nome, "areas": areas, "usada": nome in usadas}
            for nome, areas in leitura.get("camadas", {}).items()
        ]
        camadas.sort(key=itemgetter("nome"))
        camadas.sort(key=itemgetter("areas"), reverse=True)
        return camadas

    @classmethod
    def mudanca(cls, mudanca):
        return {
            "chave": mudanca.pk,
            "ordem": mudanca.ordem,
            "de": mudanca.de,
            "para": mudanca.para,
            "hectares": float(mudanca.hectares),
            "diverge": mudanca.diverge,
            "geometria": mudanca.geometria,
            "atingidas": mudanca.atingidas,
            "sobrepostas": mudanca.sobrepostas,
            "indicada": mudanca.indicada_id,
            "sugestoes": mudanca.sugestoes,
        }

    def andamento(self, arquivo, mudancas=None):
        """O que muda a cada decisão: as decisões, as zonas e o que será publicado."""
        if mudancas is None:
            mudancas = list(arquivo.mudancas.defer("geometria"))
        zonas = list(Zona.objects.select_related("tipo"))
        publicados = dict(
            DesenhoDaZona.objects.filter(
                situacao=DesenhoDaZona.Situacao.PUBLICADO
            ).values_list("zona", "hectares")
        )
        hectares = {zona: float(area) for zona, area in publicados.items()}
        nomes = {zona.pk: zona.nome for zona in zonas}
        abertas = [m for m in mudancas if m.publicacao_id is None]
        return {
            "decisoes": {
                m.pk: {
                    "decisao": m.decisao,
                    "destino": m.destino_id,
                    "lei": m.lei,
                    "publicada": m.publicacao_id is not None,
                }
                for m in mudancas
            },
            "zonas": [
                {
                    "chave": zona.pk,
                    "slug": zona.slug,
                    "nome": zona.nome,
                    "tipo": zona.tipo.sigla,
                    "por_cima": not zona.recortavel,
                    "hectares": hectares.get(zona.pk),
                }
                for zona in zonas
            ],
            "balanco": self.balanco.montar(
                abertas,
                nomes,
                hectares,
                {zona.pk for zona in zonas if not zona.recortavel},
            ),
            "retrato": PublicacaoDoZoneamento.service.retrato(arquivo),
        }

    def textos(self, mudancas):
        """O texto vigente das zonas que perdem área e das que podem recebê-la
        (ZON-ATU-025), por chave de zona."""
        chaves = set()
        for mudanca in mudancas:
            chaves |= {atingida["zona"] for atingida in mudanca.atingidas}
            chaves |= set(mudanca.sugestoes) | {mudanca.destino_id}
        zonas = list(
            Zona.objects.filter(pk__in=chaves - {None}).select_related(
                "tipo", "dispositivo"
            )
        )
        textos = self.leitor.das_zonas(zonas)
        return {zona.pk: self.texto(textos[zona.pk]) for zona in zonas}

    @classmethod
    def texto(cls, texto):
        if texto.trechos:
            return list(texto.trechos)
        return [item.texto for item in texto.memorial] or list(texto.avisos)
