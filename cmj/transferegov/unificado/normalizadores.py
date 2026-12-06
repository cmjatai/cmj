"""Normalizadores das fontes de transferência
(docs/specs/transferegov/registro-unificado.md, TGV-UNI-010 a 013, 020 a 023, D6 e D7;
docs/specs/transferegov/instrumento.md, TGV-INS-020 a 023;
docs/specs/transferegov/emendas.md, TGV-EME-024 e 026; docs/specs/transferegov/programas.md,
TGV-PRO-020 a 023).

O mapeamento de cada fonte está na tabela "Fontes de transferência e campos" da spec, e o
do instrumento, na tabela "Campos do instrumento na transferência".
"""

from cmj.transferegov.coleta.catalogo import CatalogoDeFontes, Modulo
from cmj.transferegov.models import Captura, Transferencia
from cmj.transferegov.unificado.conversao import CamposNormalizados, ConversorDaFonte
from cmj.transferegov.unificado.emendas import (
    EmendasDasDiscricionarias,
    EmendasDasParcerias,
    EmendasNulas,
)
from cmj.transferegov.unificado.instrumento import (
    InstrumentoDasDiscricionarias,
    InstrumentoDasEspeciais,
    InstrumentoDasParcerias,
    InstrumentoDoFundoAFundo,
    InstrumentoDoTed,
    InstrumentoNulo,
)
from cmj.transferegov.unificado.programas import (
    ProgramaDasDiscricionarias,
    ProgramaDasEspeciais,
    ProgramaDasParcerias,
    ProgramaDoFundoAFundo,
    ProgramaDoTed,
    ProgramaNulo,
)
from cmj.transferegov.unificado.recebedor import (
    ClassificadoresDeRecebedor,
    ClassificadorFixo,
)
from cmj.transferegov.unificado.situacao import (
    MapaDeSituacao,
    MapaDeSituacaoDoInstrumento,
)


class ContextoDaNormalizacao:
    """Repository: o que um normalizador precisa além do conteúdo da captura: o nome do
    beneficiário das especiais, pelo ``id_beneficiario``, e os programas das fontes de
    referência, pelo ``id_programa``, numa consulta por fonte (TGV-PRO-023)."""

    FONTE_DE_BENEFICIARIOS = "especiais/beneficiarios-especiais"

    def __init__(self, beneficiarios, programas=None):
        self.beneficiarios = dict(beneficiarios)
        self.programas = {
            fonte: dict(registros) for fonte, registros in (programas or {}).items()
        }

    @classmethod
    def do_banco(cls):
        referencias = [
            fonte.identificador
            for fonte in CatalogoDeFontes.padrao()
            if fonte.referencia
        ]
        programas = {fonte: {} for fonte in referencias}
        capturas = Captura.objects.filter(fonte__in=referencias).values_list(
            "fonte", "chave", "conteudo"
        )
        for fonte, chave, conteudo in capturas:
            programas[fonte][chave] = conteudo
        return cls(
            Captura.objects.filter(fonte=cls.FONTE_DE_BENEFICIARIOS).values_list(
                "chave", "conteudo__nome_beneficiario"
            ),
            programas,
        )

    def beneficiario(self, id_beneficiario):
        return self.beneficiarios.get(str(id_beneficiario), "") or ""

    def programa(self, fonte, id_programa):
        if fonte is None or id_programa is None:
            return None
        return self.programas.get(fonte, {}).get(str(id_programa).strip())


class Normalizador:
    """Template Method: ``extrair`` tira os campos do conteúdo; a base acrescenta os do
    instrumento, lidos entre os detalhes da captura, a situação normalizada, o tipo de
    recebedor, a marca de vigência inconsistente e os campos que não se converteram.
    O instrumento não sobrescreve o que a fonte principal trouxe, e a situação dele,
    quando está no mapa, decide a situação normalizada (TGV-INS-020 a 023)."""

    fonte = None
    modulo = None

    def __init__(
        self,
        mapa_de_situacao,
        classificador,
        instrumento=None,
        mapa_do_instrumento=None,
        emendas=None,
        programa=None,
    ):
        self.mapa_de_situacao = mapa_de_situacao
        self.classificador = classificador
        self.instrumento = instrumento or InstrumentoNulo()
        self.emendas = emendas or EmendasNulas()
        self.programa = programa or ProgramaNulo()
        self.mapa_do_instrumento = (
            mapa_do_instrumento or MapaDeSituacaoDoInstrumento.vazio()
        )

    def normalizar(self, conteudo, contexto, detalhes=()):
        """``detalhes``: as capturas de detalhe presentes, em tuplas ``(fonte, chave,
        conteúdo)``."""
        conversor = ConversorDaFonte(conteudo)
        dados = self.extrair(conversor, contexto)
        do_instrumento, nao_convertidos = self.instrumento.ler(detalhes)
        for campo, valor in do_instrumento.items():
            if not dados.get(campo):
                dados[campo] = valor
        self.completar_com_a_maior_emenda(dados, conteudo, detalhes)
        self.completar_com_o_programa(dados, conteudo, detalhes, contexto)
        inicio = dados.get("vigencia_inicio")
        fim = dados.get("vigencia_fim")
        return CamposNormalizados(
            **dados,
            situacao=self.situacao_final(conversor, dados),
            tipo_de_recebedor=self.classificador.classificar(
                dados.get("recebedor", ""), self.natureza(conversor)
            ),
            vigencia_inconsistente=bool(inicio and fim and inicio > fim),
            nao_convertidos=(*conversor.nao_convertidos, *nao_convertidos),
        )

    def completar_com_a_maior_emenda(self, dados, conteudo, detalhes):
        """O parlamentar e a emenda da transferência, quando a fonte principal não os
        traz, são os da maior emenda (TGV-EME-024)."""
        if dados.get("parlamentar") or dados.get("emenda"):
            return
        emendas = self.emendas.emendas(conteudo, detalhes)
        if emendas:
            dados["parlamentar"] = emendas[0].parlamentar
            dados["emenda"] = emendas[0].numero

    def completar_com_o_programa(self, dados, conteudo, detalhes, contexto):
        """O programa da fonte de programa substitui o do registro principal; sem nome
        nela, fica o do registro principal (TGV-PRO-020)."""
        lido = self.programa.ler(conteudo, detalhes, contexto)
        if lido.nome:
            dados["programa"] = lido.nome
        if lido.codigo:
            dados["codigo_do_programa"] = lido.codigo

    def fontes_de_detalhe(self):
        """As fontes de detalhe que mudam os campos da transferência: o instrumento e as
        emendas (TGV-EME-026)."""
        return ({self.instrumento.fonte} | set(self.emendas.fontes)) - {None}

    def situacao_final(self, c, dados):
        pelo_instrumento = self.mapa_do_instrumento.normalizar(
            self.modulo, dados.get("situacao_do_instrumento", "")
        )
        return pelo_instrumento or self.situacao(c, dados)

    def extrair(self, c, contexto):
        raise NotImplementedError

    def natureza(self, c):
        return ""

    def situacao(self, c, dados):
        return self.mapa_de_situacao.normalizar(self.modulo, dados["situacao_na_fonte"])


class NormalizadorDeProposta(Normalizador):
    fonte = "discricionarias/propostas"
    modulo = Modulo.DISCRICIONARIAS

    def extrair(self, c, contexto):
        return {
            "numero": c.texto("nr_proposta", 120),
            "recebedor": c.texto("nm_proponente", 300),
            "orgao": c.texto("desc_orgao_sup", 300),
            "modalidade": c.texto("modalidade", 120),
            "situacao_na_fonte": c.texto("sit_proposta", 200),
            "ano": c.ano("ano_prop"),
            "objeto": c.texto("objeto_proposta", 20000),
            "valor_global": c.decimal("vl_global_prop"),
            "valor_repasse": c.decimal("vl_repasse_prop"),
            "valor_contrapartida": c.decimal("vl_contrapartida_prop"),
            "data_envio": c.data("dia_proposta"),
            "data_resultado": c.data("data_analise_pb"),
            # a celebração, não a assinatura: esta vem do instrumento (D6)
            "data_celebracao": c.data("data_event_celebracao"),
            "vigencia_inicio": c.data("dia_inic_vigencia_proposta"),
            "vigencia_fim": c.data("dia_fim_vigencia_proposta"),
        }

    def natureza(self, c):
        return c.texto("natureza_juridica", 200)

    def situacao(self, c, dados):
        # o grupo que a própria fonte dá à situação (D1)
        return self.mapa_de_situacao.normalizar(
            self.modulo, c.texto("sit_proposta_grupo", 200)
        )


class NormalizadorDeCancelada(NormalizadorDeProposta):
    fonte = "discricionarias/propostas-canceladas"

    def situacao(self, c, dados):
        return Transferencia.Situacao.CANCELADA


class NormalizadorDeParceria(Normalizador):
    fonte = "parcerias/proposta"
    modulo = Modulo.PARCERIAS

    def extrair(self, c, contexto):
        valor = c.decimal("vl_total_planejamento_gastos")
        return {
            "recebedor": c.texto("nm_ente_recebedor", 300),
            "situacao_na_fonte": c.texto("situacao_proposta", 200),
            "ano": c.ano("ano_proposta"),
            "objeto": c.texto("ds_objeto", 20000),
            "valor_global": valor,
            "valor_repasse": valor,
            "data_envio": c.data("dt_proposta"),
        }

    def natureza(self, c):
        return c.texto("nm_natureza_juridica", 200)


class NormalizadorDeFundoAFundo(Normalizador):
    fonte = "fundoafundo/planos-acao"
    modulo = Modulo.FUNDO_A_FUNDO

    def extrair(self, c, contexto):
        inicio = c.data("data_inicio_vigencia_plano_acao")
        return {
            "numero": c.texto("codigo_plano_acao", 120),
            "recebedor": c.texto("nome_fundo_vinculado_plano_acao", 300)
            or c.texto("nome_ente_recebedor_plano_acao", 300),
            "orgao": c.texto("nome_orgao_repassador_plano_acao", 300),
            "programa": c.texto("nome_fundo_repassador_plano_acao", 500),
            "situacao_na_fonte": c.texto("situacao_plano_acao", 200),
            "ano": inicio.year if inicio else None,
            "objeto": c.texto("objetivos_plano_acao", 20000),
            "valor_global": c.decimal("valor_total_plano_acao"),
            "valor_repasse": c.decimal("valor_total_repasse_plano_acao"),
            "valor_contrapartida": c.decimal("valor_recursos_proprios_plano_acao"),
            # a fonte não traz a data de envio (D7)
            "vigencia_inicio": inicio,
            "vigencia_fim": c.data("data_fim_vigencia_plano_acao"),
        }


class NormalizadorDeEspecial(Normalizador):
    fonte = "especiais/planos-acao-especiais"
    modulo = Modulo.ESPECIAIS

    def extrair(self, c, contexto):
        programacao = c.texto("descricao_programacao_orcamentaria_plano_acao", 500)
        valor = c.decimal("valor_custeio_plano_acao", "valor_investimento_plano_acao")
        return {
            "numero": c.texto("codigo_plano_acao", 120),
            "recebedor": contexto.beneficiario(c.conteudo.get("id_beneficiario"))[:300],
            "programa": programacao,
            "modalidade": c.texto("modalidade_plano_acao", 120),
            "situacao_na_fonte": c.texto("situacao_plano_acao", 200),
            "parlamentar": c.texto("nome_parlamentar_emenda_plano_acao", 200),
            "emenda": c.texto("numero_emenda_parlamentar_plano_acao", 60),
            "ano": c.ano("ano_plano_acao"),
            "objeto": programacao,
            "valor_global": valor,
            "valor_repasse": valor,
            "data_celebracao": c.data("data_aceite_plano_acao"),
        }


class NormalizadorDeTed(Normalizador):
    fonte = "ted/planos-acao"
    modulo = Modulo.TED

    def extrair(self, c, contexto):
        valor = c.decimal("vl_total_plano_acao")
        return {
            "numero": c.texto("codigo_plano_acao", 120),
            "recebedor": c.texto("unidade_descentralizada", 300),
            "orgao": c.texto("descentralizada_sup", 300),
            "situacao_na_fonte": c.texto("tx_situacao_plano_acao", 200),
            "ano": c.ano("aa_ano_plano_acao"),
            "objeto": c.texto("tx_objeto_plano_acao", 20000),
            "valor_global": valor,
            "valor_repasse": valor,
            "vigencia_inicio": c.data("dt_inicio_vigencia"),
            "vigencia_fim": c.data("dt_fim_vigencia"),
        }


class RegistroDeNormalizadores:
    """Registry: o normalizador de cada fonte de transferência (TGV-UNI-010). A versão
    sobe quando o mapeamento muda, e a execução seguinte refaz o registro unificado
    (TGV-UNI-052)."""

    # 2: a transferência ganhou o texto de busca (docs/specs/transferegov/telas.md, D4)
    # 3: o instrumento (docs/specs/transferegov/instrumento.md, TGV-INS-028)
    # 4: metas e etapas (docs/specs/transferegov/metas.md, TGV-MET-025)
    # 5: emendas (docs/specs/transferegov/emendas.md, TGV-EME-027)
    # 6: justificativas e pareceres (docs/specs/transferegov/justificativas.md, TGV-JUS-024)
    # 7: programas (docs/specs/transferegov/programas.md, TGV-PRO-025)
    # 8: execução financeira (docs/specs/transferegov/execucao-financeira.md, TGV-FIN-024)
    # 9: o código do programa na busca (docs/specs/transferegov/programas-abertos.md,
    #    TGV-PAB-007)
    VERSAO = 9

    def __init__(self, normalizadores, versao=VERSAO):
        self.normalizadores = {n.fonte: n for n in normalizadores}
        self.versao = versao

    @classmethod
    def padrao(cls):
        mapa = MapaDeSituacao.padrao()
        do_instrumento = MapaDeSituacaoDoInstrumento.padrao()
        Tipo = Transferencia.TipoDeRecebedor
        return cls(
            (
                NormalizadorDeProposta(
                    mapa,
                    ClassificadoresDeRecebedor.discricionarias(),
                    InstrumentoDasDiscricionarias(),
                    do_instrumento,
                    EmendasDasDiscricionarias(),
                    ProgramaDasDiscricionarias(),
                ),
                NormalizadorDeCancelada(
                    mapa, ClassificadoresDeRecebedor.discricionarias()
                ),
                NormalizadorDeParceria(
                    mapa,
                    ClassificadoresDeRecebedor.parcerias(),
                    InstrumentoDasParcerias(),
                    do_instrumento,
                    EmendasDasParcerias(),
                    ProgramaDasParcerias(),
                ),
                NormalizadorDeFundoAFundo(
                    mapa,
                    ClassificadorFixo(Tipo.FUNDO_MUNICIPAL),
                    InstrumentoDoFundoAFundo(),
                    do_instrumento,
                    programa=ProgramaDoFundoAFundo(),
                ),
                NormalizadorDeEspecial(
                    mapa,
                    ClassificadorFixo(Tipo.MUNICIPIO),
                    InstrumentoDasEspeciais(),
                    do_instrumento,
                    programa=ProgramaDasEspeciais(),
                ),
                NormalizadorDeTed(
                    mapa,
                    ClassificadorFixo(Tipo.ORGAO_FEDERAL),
                    InstrumentoDoTed(),
                    do_instrumento,
                    programa=ProgramaDoTed(),
                ),
            )
        )

    def fontes(self):
        return tuple(self.normalizadores)

    def programas_de_referencia(self):
        """Para cada fonte principal com programa de referência: a fonte do programa e o
        campo do id dele no registro principal (TGV-PRO-024)."""
        return [
            (
                fonte,
                normalizador.programa.fonte,
                normalizador.programa.CAMPO_NA_PRINCIPAL,
            )
            for fonte, normalizador in sorted(self.normalizadores.items())
            if normalizador.programa.fonte
        ]

    def fontes_do_historico(self):
        """As fontes de detalhe cujas versões o histórico percorre (TGV-MET-024)."""
        return sorted(
            fonte
            for normalizador in self.normalizadores.values()
            for fonte in normalizador.fontes_de_detalhe()
        )

    def do(self, fonte):
        return self.normalizadores.get(fonte)
