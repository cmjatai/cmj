"""Programas federais abertos a que o município monitorado poderia concorrer
(docs/specs/transferegov/programas-abertos.md, TGV-PAB-001 a 008 e 060 a 063).

As capturas das fontes de programa são o registro: uma por programa e UF nas
discricionárias, uma por programa no fundo a fundo e uma por beneficiário específico. O
serviço lê as janelas delas, decide quais estão abertas, ou abrem em breve, para o
município e a data, e devolve a lista pronta para a tela.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.parse import urlencode

from django.db.models import Count, Max
from django.utils import timezone

from cmj.transferegov.coleta.configuracao import ConfiguracaoDaColeta
from cmj.transferegov.models import Captura, Transferencia
from cmj.transferegov.services.s_abrangencia import ServicoDeAbrangencia
from cmj.transferegov.services.s_telas import EnderecosDasTelas, FrescorDaFonte


class TipoDeJanela:
    """Registry das janelas de proposta (TGV-PAB-001)."""

    VOLUNTARIA = "voluntaria"
    EMENDA = "emenda"
    ESPECIFICO = "especifico"
    ROTULOS = {
        VOLUNTARIA: "Proposta voluntária",
        EMENDA: "Emenda parlamentar",
        ESPECIFICO: "Beneficiário específico",
    }

    @classmethod
    def opcoes(cls):
        return [
            {"valor": valor, "rotulo": rotulo} for valor, rotulo in cls.ROTULOS.items()
        ]


@dataclass(frozen=True)
class JanelaDoPrograma:
    """Value Object: uma janela de proposta, com o início e o fim."""

    tipo: str
    inicio: date = None
    fim: date = None

    @property
    def rotulo(self):
        return TipoDeJanela.ROTULOS[self.tipo]


@dataclass(frozen=True)
class ProgramaFederal:
    """Value Object: o programa como a tela o mostra, com as janelas em que o município
    se enquadra."""

    modulo: str
    id_programa: str
    codigo: str
    nome: str
    orgao: str
    modalidade: str
    ano: str
    chamamento: str
    descricao: str
    criterios: str
    observacao: str
    janelas: tuple = field(default_factory=tuple)


class DataDaFonte:
    """Converte o texto da fonte (``AAAA-MM-DD``, com ou sem hora) em data; o resto vira
    ``None``."""

    @classmethod
    def de(cls, valor):
        texto = str(valor or "")[:10]
        try:
            return date.fromisoformat(texto)
        except ValueError:
            return None


class LeitorDeProgramaDiscricionario:
    """Strategy: o programa das discricionárias, com as janelas de proposta voluntária e
    de emenda. O específico fica de fora: a fonte não diz quem é o nomeado (D1)."""

    MODULO = "discricionarias"
    JANELAS = (
        (TipoDeJanela.VOLUNTARIA, "dt_prog_ini_receb_prop", "dt_prog_fim_receb_prop"),
        (TipoDeJanela.EMENDA, "dt_prog_ini_emenda_par", "dt_prog_fim_emenda_par"),
    )

    def ler(self, conteudo, especificos=()):
        return ProgramaFederal(
            modulo=self.MODULO,
            id_programa=str(conteudo.get("id_programa") or ""),
            codigo=str(conteudo.get("cod_programa") or ""),
            nome=str(conteudo.get("nome_programa") or ""),
            orgao=str(conteudo.get("desc_orgao_sup_programa") or ""),
            modalidade=str(conteudo.get("modalidade_programa") or ""),
            ano=str(conteudo.get("ano_programa") or ""),
            chamamento=str(conteudo.get("chamamento_projeto") or ""),
            descricao=str(conteudo.get("descricao") or ""),
            criterios=str(conteudo.get("criterios_de_selecao") or ""),
            observacao=str(conteudo.get("observacao") or ""),
            janelas=tuple(
                JanelaDoPrograma(
                    tipo,
                    DataDaFonte.de(conteudo.get(ini)),
                    DataDaFonte.de(conteudo.get(fim)),
                )
                for tipo, ini, fim in self.JANELAS
            ),
        )


class LeitorDeProgramaDoFundo:
    """Strategy: o programa do fundo a fundo, com as janelas voluntária e de emenda e, só
    quando o município está entre os beneficiários específicos, a janela específica
    (TGV-PAB-002)."""

    MODULO = "fundoafundo"
    PREFIXO_INICIO = "data_inicio_recebimento_planos_acao_beneficiarios_"
    PREFIXO_FIM = "data_fim_recebimento_planos_acao_beneficiarios_"
    JANELAS = (
        (TipoDeJanela.VOLUNTARIA, "voluntarios"),
        (TipoDeJanela.EMENDA, "emendas"),
        (TipoDeJanela.ESPECIFICO, "especificos"),
    )

    def ler(self, conteudo, especificos=()):
        id_programa = str(conteudo.get("id_programa") or "")
        janelas = []
        for tipo, sufixo in self.JANELAS:
            if tipo == TipoDeJanela.ESPECIFICO and id_programa not in especificos:
                continue
            janelas.append(
                JanelaDoPrograma(
                    tipo,
                    DataDaFonte.de(conteudo.get(self.PREFIXO_INICIO + sufixo)),
                    DataDaFonte.de(conteudo.get(self.PREFIXO_FIM + sufixo)),
                )
            )
        return ProgramaFederal(
            modulo=self.MODULO,
            id_programa=id_programa,
            codigo=str(conteudo.get("codigo_programa") or ""),
            nome=str(conteudo.get("nome_programa") or ""),
            orgao=str(conteudo.get("nome_orgao_superior_programa") or ""),
            modalidade=str(conteudo.get("modalidade_programa") or ""),
            ano=str(conteudo.get("ano_programa") or ""),
            chamamento="",
            descricao=str(conteudo.get("descricao_programa") or ""),
            criterios="",
            observacao=str(conteudo.get("objetivo_programa") or ""),
            janelas=tuple(janelas),
        )


class RepositorioDeProgramasAbertos:
    """Repository: as capturas presentes das fontes de programa de um município, num
    número fixo de consultas (TGV-PAB-063)."""

    DISCRICIONARIAS = "discricionarias/todos-programas"
    FUNDO = "fundoafundo/programas-abertos"
    BENEFICIARIOS = "fundoafundo/programas-beneficiarios"

    def __init__(self, leitor_discricionario=None, leitor_do_fundo=None):
        self.leitor_discricionario = (
            leitor_discricionario or LeitorDeProgramaDiscricionario()
        )
        self.leitor_do_fundo = leitor_do_fundo or LeitorDeProgramaDoFundo()

    @classmethod
    def presentes(cls, fonte):
        return Captura.objects.filter(fonte=fonte, ausente_desde__isnull=True)

    def especificos(self, municipio):
        return {
            str(conteudo.get("id_programa"))
            for conteudo in self.presentes(self.BENEFICIARIOS)
            .filter(municipio_id=municipio.ibge)
            .values_list("conteudo", flat=True)
        }

    def programas(self, municipio):
        especificos = self.especificos(municipio)
        discricionarios = (
            self.presentes(self.DISCRICIONARIAS)
            .filter(conteudo__uf_programa=municipio.uf)
            .values_list("conteudo", flat=True)
        )
        do_fundo = self.presentes(self.FUNDO).values_list("conteudo", flat=True)
        return [
            *(self.leitor_discricionario.ler(c) for c in discricionarios),
            *(self.leitor_do_fundo.ler(c, especificos) for c in do_fundo),
        ]

    def ultima_leitura(self):
        return Captura.objects.filter(
            fonte__in=(self.DISCRICIONARIAS, self.FUNDO, self.BENEFICIARIOS)
        ).aggregate(ultima=Max("vista_por_ultimo_em"))["ultima"]


class ClassificadorDaJanela:
    """Strategy: a situação de uma janela numa data, aberta ou abre em breve, e o tom
    do prazo: perigo até 7 dias, aviso até 30 (TGV-PAB-001, 006 e 008; D2 e D7)."""

    ABERTA = "aberta"
    ABRE_EM = "abre_em"
    PERIGO = 7
    AVISO = 30
    ANTECEDENCIA = 30

    def situacao(self, janela, hoje):
        if janela.inicio is None or janela.fim is None or janela.fim < janela.inicio:
            return None
        if janela.inicio <= hoje <= janela.fim:
            return self.ABERTA
        if hoje < janela.inicio <= hoje + timedelta(days=self.ANTECEDENCIA):
            return self.ABRE_EM
        return None

    def prazo(self, janela, hoje):
        """O texto e o tom do prazo, calculados."""
        if self.situacao(janela, hoje) == self.ABRE_EM:
            return {
                "rotulo": f"abre em {janela.inicio:%d/%m/%Y}",
                "tom": "info",
                "dias": (janela.inicio - hoje).days,
            }
        dias = (janela.fim - hoje).days
        if dias <= self.PERIGO:
            tom = "perigo"
        elif dias <= self.AVISO:
            tom = "aviso"
        else:
            tom = "neutra"
        rotulo = "encerra hoje" if dias == 0 else f"encerra em {dias} dias"
        return {"rotulo": rotulo, "tom": tom, "dias": dias}


@dataclass(frozen=True)
class FiltrosDosProgramas:
    """Value Object: o município entre os monitorados e a janela entre as três; valor
    desconhecido é ignorado (TGV-PAB-062)."""

    municipio: object
    janela: str = ""

    @classmethod
    def do_get(cls, get, municipios):
        por_ibge = {str(m.ibge): m for m in municipios}
        municipio = por_ibge.get(str(get.get("municipio") or "").strip())
        if municipio is None and municipios:
            municipio = municipios[0]
        janela = str(get.get("janela") or "").strip()
        return cls(municipio, janela if janela in TipoDeJanela.ROTULOS else "")


class ServicoDeProgramasAbertos:
    """Facade da tela dos programas abertos. Recebe as colaboradoras no construtor;
    ``from_settings()`` monta a configuração padrão."""

    def __init__(
        self,
        repositorio,
        classificador,
        abrangencia,
        enderecos,
        frescor,
        hoje=timezone.localdate,
    ):
        self.repositorio = repositorio
        self.classificador = classificador
        self.abrangencia = abrangencia
        self.enderecos = enderecos
        self.frescor = frescor
        self.hoje = hoje

    @classmethod
    def from_settings(cls):
        return cls(
            RepositorioDeProgramasAbertos(),
            ClassificadorDaJanela(),
            ServicoDeAbrangencia(ConfiguracaoDaColeta.from_settings()),
            EnderecosDasTelas.from_rotas(),
            FrescorDaFonte(),
        )

    def municipios(self):
        return self.abrangencia.ativos()

    def filtros(self, get):
        return FiltrosDosProgramas.do_get(get, self.municipios())

    def listar(self, usuario, filtros):
        municipios = self.municipios()
        hoje = self.hoje()
        resposta = {
            "municipios": [
                {"valor": str(m.ibge), "rotulo": f"{m.nome}-{m.uf}"} for m in municipios
            ],
            "janelas": TipoDeJanela.opcoes(),
            "filtros": {
                "municipio": str(filtros.municipio.ibge) if filtros.municipio else "",
                "janela": filtros.janela,
            },
            "hoje": hoje,
            "linhas": [],
            "por_janela": {tipo: 0 for tipo in TipoDeJanela.ROTULOS},
            "ultima_leitura": self.repositorio.ultima_leitura(),
            "fonte": self.frescor.ler(),
        }
        if filtros.municipio is None:
            return resposta
        linhas = self.linhas(self.repositorio.programas(filtros.municipio), hoje)
        for linha in linhas:
            resposta["por_janela"][linha["janela"]] += 1
        resposta["janelas"] = [
            {**opcao, "quantidade": resposta["por_janela"][opcao["valor"]]}
            for opcao in TipoDeJanela.opcoes()
        ]
        transferencias = self.transferencias(usuario, filtros.municipio, linhas)
        resposta["linhas"] = [
            {
                **linha,
                "transferencias": transferencias.get(linha["programa"].codigo, 0),
                "explorador": self.endereco_no_explorador(
                    filtros.municipio, linha["programa"].codigo
                ),
            }
            for linha in linhas
            if not filtros.janela or linha["janela"] == filtros.janela
        ]
        return resposta

    def linhas(self, programas, hoje):
        """Uma linha por programa e janela aberta, ou que abre em breve, do prazo mais
        próximo ao mais distante (TGV-PAB-006)."""
        linhas = []
        for programa in programas:
            for janela in programa.janelas:
                situacao = self.classificador.situacao(janela, hoje)
                if situacao is None:
                    continue
                linhas.append(
                    {
                        "programa": programa,
                        "janela": janela.tipo,
                        "rotulo_da_janela": janela.rotulo,
                        "situacao": situacao,
                        "inicio": janela.inicio,
                        "fim": janela.fim,
                        "prazo": self.classificador.prazo(janela, hoje),
                    }
                )
        linhas.sort(key=self.ordem)
        return linhas

    @classmethod
    def ordem(cls, linha):
        """As abertas primeiro, pelo fim; depois as que abrem em breve, pelo início."""
        aberta = linha["situacao"] == ClassificadorDaJanela.ABERTA
        return (
            not aberta,
            linha["fim"] if aberta else linha["inicio"],
            linha["programa"].nome,
        )

    def transferencias(self, usuario, municipio, linhas):
        """Quantas transferências o município já tem em cada programa, pelo código
        (TGV-PAB-007), com a leitura pelo serviço do model (TGV-TEL-003)."""
        codigos = {
            linha["programa"].codigo for linha in linhas if linha["programa"].codigo
        }
        if not codigos:
            return {}
        visiveis = Transferencia.service.visiveis(usuario, Transferencia.objects.all())
        return dict(
            visiveis.filter(municipio_id=municipio.ibge, codigo_do_programa__in=codigos)
            .values("codigo_do_programa")
            .annotate(quantidade=Count("pk"))
            .values_list("codigo_do_programa", "quantidade")
        )

    def endereco_no_explorador(self, municipio, codigo):
        """O explorador com o município e a busca pelo código do programa (TGV-PAB-007)."""
        if not codigo:
            return ""
        consulta = urlencode({"municipio": municipio.ibge, "busca": codigo})
        return f"{self.enderecos.explorador}?{consulta}"
