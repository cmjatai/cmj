"""As planilhas do XLSX da prestação de contas da LOA.

Regras LOA-PCT-074 a LOA-PCT-077 (``docs/specs/loa/prestacao-contas-tela.md``):
o XLSX tem sempre quatro abas, "Emendas", "Ofícios de Ajuste", "Registros de
Ajuste" e "Empenhos", montadas a partir do que o
``PrestacaoContaService.relatorio`` devolve (``loas``, ``emendas`` e
``ajustes``), sem consulta por item.
"""

from decimal import Decimal

from django.conf import settings
from django.db.models import prefetch_related_objects
from django.urls import reverse

from cmj.core.services.s_exportacao import Cabecalho, Celula, Planilha, Relatorio

ZERO = Decimal("0.00")


class ColetorDeEmpenhos:
    """Registry / Collecting Parameter: junta os empenhos distintos vistos a
    partir das emendas e dos registros das abas, com os rótulos de quem se
    liga a cada um (sem repetição, na ordem em que chegam)."""

    def __init__(self):
        self.empenhos = {}
        self.emendas = {}
        self.registros = {}

    def adicionar(self, vinculos, emenda=None, registro=None):
        """Registra os vínculos de uma emenda e/ou de um registro."""
        for vinculo in vinculos:
            empenho = vinculo.empenho
            self.empenhos.setdefault(empenho.pk, empenho)
            if emenda is not None:
                self._incluir(self.emendas, empenho.pk, emenda)
            if registro is not None:
                self._incluir(self.registros, empenho.pk, registro)

    @staticmethod
    def _incluir(destino, chave, rotulo):
        rotulos = destino.setdefault(chave, [])
        if rotulo not in rotulos:
            rotulos.append(rotulo)

    @staticmethod
    def distintos(vinculos):
        """Os empenhos dos vínculos, cada um uma vez, pelo código."""
        vistos = {}
        for vinculo in vinculos:
            vistos.setdefault(vinculo.empenho_id, vinculo.empenho)
        return sorted(vistos.values(), key=lambda e: (e.codigo or 0, e.pk))

    def ordenados(self):
        return sorted(self.empenhos.values(), key=lambda e: (e.codigo or 0, e.pk))

    def emendas_de(self, empenho):
        return list(self.emendas.get(empenho.pk, []))

    def registros_de(self, empenho):
        return list(self.registros.get(empenho.pk, []))


class PlanilhasDaPrestacaoConta:
    """Builder: monta as quatro planilhas do XLSX da prestação de contas
    (LOA-PCT-074 a 077). Aba sem itens sai só com o cabeçalho; toda coluna de
    valor é ``Decimal`` com ``FORMATO_VALOR``."""

    FORMATO_VALOR = "#,##0.00"

    MOTIVOS_DO_VALOR_ZERADO = {
        "ajuste": "Valor remanejado para os registros de ajuste",
        "impedimento": "Impedimento técnico",
    }

    TOTAIS_DE_EMPENHO = (
        ("valor_empenhado", "Empenhado (R$)"),
        ("valor_liquidado", "Liquidado (R$)"),
        ("valor_pago_bruto", "Pago Bruto (R$)"),
        ("valor_anulado", "Anulado (R$)"),
    )

    COLUNAS_DA_EMENDA = (
        (
            ("id", "ID"),
            ("loa", "LOA"),
            ("materia_tipo", "Tipo da Matéria"),
            ("materia_numero", "Número da Matéria"),
            ("materia_ano", "Ano da Matéria"),
            ("tipo", "Área de Aplicação"),
            ("fase", "Fase"),
            ("valor", "Valor Original (R$)"),
            ("valor_final", "Valor Final (R$)"),
            ("zerada_por", "Motivo do Valor Final Zerado"),
            ("registros", "Registros de Ajuste"),
            ("unidade", "Unidade Orçamentária"),
            ("parlamentares", "Parlamentares"),
            ("entidade", "Entidade"),
            ("entidade_documento", "CNES ou CPF/CNPJ da Entidade"),
            ("finalidade", "Finalidade"),
            ("empenhos", "Empenhos"),
        )
        + TOTAIS_DE_EMPENHO
        + (("url", "URL"),)
    )

    COLUNAS_DO_OFICIO = (
        ("id", "ID"),
        ("loa", "LOA"),
        ("epigrafe", "Epígrafe"),
        ("parlamentares", "Parlamentares"),
        ("registros", "Registros de Ajuste"),
        ("url", "URL"),
    )

    COLUNAS_DO_REGISTRO = (
        (
            ("id", "ID"),
            ("numero", "Número do Registro"),
            ("ano", "Ano do Registro"),
            ("oficio", "Ofício"),
            ("loa", "LOA"),
            ("tipo", "Área de Aplicação"),
            ("fase", "Fase"),
            ("unidade", "Unidade Orçamentária"),
            ("entidade", "Entidade"),
            ("entidade_documento", "CNES ou CPF/CNPJ da Entidade"),
            ("descricao", "Descrição"),
            ("emendas", "Emendas Relacionadas"),
            ("valor", "Valor (R$)"),
            ("valor_final", "Valor Final (R$)"),
            ("empenhos", "Empenhos"),
        )
        + TOTAIS_DE_EMPENHO
        + (("url", "URL"),)
    )

    COLUNAS_DO_EMPENHO = (
        (
            ("codigo", "Código"),
            ("data", "Data"),
            ("emendas", "Emendas Vinculadas"),
            ("registros", "Registros de Ajuste Vinculados"),
            ("dotacao", "Dotação"),
        )
        + TOTAIS_DE_EMPENHO
        + (
            ("nome", "Fornecedor"),
            ("cpfcnpj", "CPF/CNPJ do Fornecedor"),
            ("tipo", "Tipo"),
            ("modalidade", "Modalidade"),
            ("numero_licitacao", "Número da Licitação"),
            ("processo", "Processo"),
            ("historico", "Histórico"),
            ("url", "URL"),
        )
    )

    CAMPOS_DE_VALOR_DA_EMENDA = ("valor", "valor_final") + tuple(
        c for c, _ in TOTAIS_DE_EMPENHO
    )
    CAMPOS_DE_VALOR_DO_REGISTRO = CAMPOS_DE_VALOR_DA_EMENDA
    CAMPOS_DE_VALOR_DO_EMPENHO = tuple(c for c, _ in TOTAIS_DE_EMPENHO)

    def __init__(self, endereco_do_portal, coletor_de_empenhos=ColetorDeEmpenhos):
        self.endereco_do_portal = endereco_do_portal.rstrip("/")
        self.coletor_de_empenhos = coletor_de_empenhos

    @classmethod
    def from_settings(cls):
        return cls(settings.BASE_URL, ColetorDeEmpenhos)

    def montar(self, relatorio):
        emendas = list(relatorio["emendas"])
        registros = self._registros_das_abas(emendas, relatorio["ajustes"])
        self._carregar(emendas, registros)
        # só depois de carregar: a ordem consulta o ofício e a LOA de cada um
        registros = self._ordenar(registros)
        oficios = self._oficios_dos(registros)
        coletor = self.coletor_de_empenhos()
        for e in emendas:
            coletor.adicionar(
                e.empenhoemendaajuste_set.all(), emenda=self._rotulo_da_emenda(e)
            )
        for r in registros:
            coletor.adicionar(
                r.empenhoemendaajuste_set.all(), registro=r.epigrafe_short
            )
        return [
            self._planilha(
                "Emendas",
                self.COLUNAS_DA_EMENDA,
                [self._linha_da_emenda(e) for e in emendas],
                self.CAMPOS_DE_VALOR_DA_EMENDA,
            ),
            self._planilha(
                "Ofícios de Ajuste",
                self.COLUNAS_DO_OFICIO,
                [self._linha_do_oficio(o, registros) for o in oficios],
                (),
            ),
            self._planilha(
                "Registros de Ajuste",
                self.COLUNAS_DO_REGISTRO,
                [self._linha_do_registro(r) for r in registros],
                self.CAMPOS_DE_VALOR_DO_REGISTRO,
            ),
            self._planilha(
                "Empenhos",
                self.COLUNAS_DO_EMPENHO,
                [self._linha_do_empenho(e, coletor) for e in coletor.ordenados()],
                self.CAMPOS_DE_VALOR_DO_EMPENHO,
            ),
        ]

    # ------------------------------------------------------------ planilhas

    def _planilha(self, nome, colunas, linhas, campos_de_valor):
        cabecalhos = tuple(Cabecalho(c, r) for c, r in colunas)
        celulas = tuple(
            tuple(Celula.do_gancho(linha[c]) for c, _ in colunas) for linha in linhas
        )
        return Planilha(
            nome,
            Relatorio(cabecalhos, celulas),
            {campo: self.FORMATO_VALOR for campo in campos_de_valor},
            # a URL vai como hiperlink na própria célula (CORE-MFO-037)
            hiperlinks=frozenset({"url"}),
        )

    # ---------------------------------------------------------------- linhas

    def _linha_da_emenda(self, e):
        totais = e.empenhoemendaajuste_set.aggregate_sum_dos_empenhos()
        linha = {
            "id": e.id,
            "loa": e.loa.ano,
            # a matéria em três colunas, sigla, número e ano (como LOA-LST-093)
            "materia_tipo": e.materia.tipo.sigla if e.materia else "",
            "materia_numero": e.materia.numero if e.materia else None,
            "materia_ano": e.materia.ano if e.materia else None,
            "tipo": e.get_tipo_display(),
            "fase": e.get_fase_display(),
            "parlamentares": [p.nome_parlamentar for p in e.parlamentares.all()],
            "unidade": str(e.unidade) if e.unidade else "",
            "entidade": e.entidade.nome_fantasia if e.entidade else "",
            "entidade_documento": self._documento(e.entidade),
            "finalidade": self._texto(e.finalidade_format),
            "valor": e.valor or ZERO,
            "valor_final": getattr(e, "valor_final", None) or ZERO,
            "zerada_por": self._motivo(getattr(e, "zerada_por", None)),
            "registros": [r.epigrafe_short for r in e.registroajusteloa_set.all()],
            "empenhos": self._codigos(e.empenhoemendaajuste_set.all()),
            "url": self._url("cmj.loa:emendaloa_detail", e.pk),
        }
        linha.update(self._totais(totais))
        return linha

    def _linha_do_registro(self, r):
        totais = r.empenhoemendaajuste_set.aggregate_sum_dos_empenhos()
        linha = {
            "id": r.id,
            "numero": r.numero,
            "ano": r.ano,
            "oficio": r.oficio_ajuste_loa.epigrafe,
            "loa": r.oficio_ajuste_loa.loa.ano,
            "tipo": r.get_tipo_display(),
            "fase": r.get_fase_display(),
            "unidade": str(r.unidade) if r.unidade else "",
            "entidade": r.entidade.nome_fantasia if r.entidade else "",
            "entidade_documento": self._documento(r.entidade),
            "descricao": self._texto(r.descricao),
            "emendas": [self._rotulo_da_emenda(e) for e in r.emendaloa.all()],
            "valor": r.soma_valor or ZERO,
            "valor_final": r.valor_computado or ZERO,
            "empenhos": self._codigos(r.empenhoemendaajuste_set.all()),
            "url": self._url("cmj.loa:registroajusteloa_detail", r.pk),
        }
        linha.update(self._totais(totais))
        return linha

    def _linha_do_oficio(self, oficio, registros):
        return {
            "id": oficio.id,
            "loa": oficio.loa.ano,
            "epigrafe": self._texto(oficio.epigrafe),
            "parlamentares": [p.nome_parlamentar for p in oficio.parlamentares.all()],
            "registros": [
                r.epigrafe_short
                for r in registros
                if r.oficio_ajuste_loa_id == oficio.pk
            ],
            "url": self._url("cmj.loa:oficioajusteloa_detail", oficio.pk),
        }

    def _linha_do_empenho(self, empenho, coletor):
        linha = {
            "codigo": empenho.codigo,
            "data": empenho.data,
            "nome": self._texto(empenho.nome),
            "cpfcnpj": self._texto(empenho.cpfcnpj),
            "tipo": self._texto(empenho.tipo),
            "modalidade": self._texto(empenho.modalidade),
            "numero_licitacao": self._texto(empenho.numero_licitacao),
            "processo": self._texto(empenho.processo),
            "historico": self._texto(empenho.historico),
            "dotacao": self._texto(empenho.dotacao),
            "emendas": coletor.emendas_de(empenho),
            "registros": coletor.registros_de(empenho),
            "url": self._url("cmj.loa:empenho_detail", empenho.pk),
        }
        linha.update(
            {
                campo: getattr(empenho, campo) or ZERO
                for campo, _ in self.TOTAIS_DE_EMPENHO
            }
        )
        return linha

    # ------------------------------------------------------------- auxiliares

    def _totais(self, origem):
        return {campo: origem.get(campo) or ZERO for campo, _ in self.TOTAIS_DE_EMPENHO}

    def _url(self, rota, pk):
        """O endereço completo da página de detalhe do item no portal, como
        texto e como link da célula (CORE-MFO-037)."""
        url = self.endereco_do_portal + reverse(rota, kwargs={"pk": pk})
        return (url, url)

    def _codigos(self, vinculos):
        return [str(e.codigo) for e in ColetorDeEmpenhos.distintos(vinculos)]

    @staticmethod
    def _rotulo_da_emenda(emenda):
        return (
            emenda.materia.epigrafe_short if emenda.materia else f"Emenda {emenda.id}"
        )

    @staticmethod
    def _texto(texto):
        return " ".join(str(texto).split()) if texto else ""

    @staticmethod
    def _documento(entidade):
        if not entidade:
            return ""
        return str(entidade.cnes or entidade.cpfcnpj or "")

    def _motivo(self, zerada_por):
        return self.MOTIVOS_DO_VALOR_ZERADO.get(zerada_por, "")

    # ------------------------------------------------------------- consultas

    @staticmethod
    def _registros_das_abas(emendas, ajustes):
        """A união, sem repetição, dos registros do relatório e dos ligados às
        emendas (a ordem vem em ``_ordenar``)."""
        vistos = {}
        for r in ajustes:
            vistos.setdefault(r.pk, r)
        for e in emendas:
            for r in e.registroajusteloa_set.all():
                vistos.setdefault(r.pk, r)
        return list(vistos.values())

    @staticmethod
    def _ordenar(registros):
        return sorted(
            registros,
            key=lambda r: (
                -(r.oficio_ajuste_loa.loa.ano or 0),
                r.ano or 0,
                r.numero or 0,
                r.pk,
            ),
        )

    @staticmethod
    def _oficios_dos(registros):
        vistos = {}
        for r in registros:
            vistos.setdefault(r.oficio_ajuste_loa_id, r.oficio_ajuste_loa)
        return sorted(vistos.values(), key=lambda o: (-(o.loa.ano or 0), o.pk))

    @staticmethod
    def _carregar(emendas, registros):
        """As relações que faltam, numa consulta por relação, em lote."""
        prefetch_related_objects(
            registros,
            "oficio_ajuste_loa__loa",
            "oficio_ajuste_loa__parlamentares",
            "registroajusteloaparlamentar_set",
            "emendaloa__materia__tipo",
            "empenhoemendaajuste_set__empenho",
            "unidade__loa",
            "entidade",
        )
        prefetch_related_objects(
            emendas,
            "loa",
            "materia__tipo",
            "entidade",
            "unidade__loa",
            "parlamentares",
            "registroajusteloa_set",
            "empenhoemendaajuste_set__empenho",
        )
