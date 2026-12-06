"""O instrumento entre os detalhes de uma captura principal
(docs/specs/transferegov/instrumento.md, TGV-INS-020, 021 e 023).

O mapeamento de cada fonte está na tabela "Campos do instrumento na transferência" da spec.
Os detalhes chegam como tuplas ``(fonte, chave, conteúdo)``.
"""

from cmj.transferegov.unificado.conversao import ConversorDaFonte


class Instrumento:
    """Template Method: escolhe o registro do instrumento entre os detalhes e tira dele
    os campos da transferência; ``extrair`` é de cada fonte. Com mais de um registro da
    fonte, vale o de maior chave, o mais recente na fonte (D6)."""

    fonte = None

    @classmethod
    def ordem(cls, chave):
        """A chave em ordem numérica, sem converter: o tamanho e depois o texto."""
        texto = str(chave)
        return (len(texto), texto)

    def escolher(self, detalhes):
        melhor = None
        for fonte, chave, conteudo in detalhes:
            if fonte != self.fonte:
                continue
            ordem = self.ordem(chave)
            if melhor is None or ordem > melhor[0]:
                melhor = (ordem, conteudo)
        return None if melhor is None else melhor[1]

    def ler(self, detalhes):
        """Os campos do instrumento e os que não se converteram, com a fonte."""
        conteudo = self.escolher(detalhes)
        if conteudo is None:
            return {}, ()
        conversor = ConversorDaFonte(conteudo)
        dados = self.extrair(conversor)
        nao_convertidos = tuple(
            f"{self.fonte}:{campo}" for campo in conversor.nao_convertidos
        )
        return dados, nao_convertidos

    def extrair(self, c):
        raise NotImplementedError


class InstrumentoNulo(Instrumento):
    """Null Object: o módulo sem instrumento, ou a fonte de canceladas."""

    def ler(self, detalhes):
        return {}, ()


class InstrumentoDasDiscricionarias(Instrumento):
    """O convênio. O prazo da prestação de contas só vale com a assinatura: a fonte
    também o calcula para o convênio que não foi assinado."""

    fonte = "discricionarias/instrumento"

    def extrair(self, c):
        assinatura = c.data("dia_assin_conv")
        return {
            "numero_do_instrumento": c.texto("nr_convenio", 120),
            "situacao_do_instrumento": c.texto("sit_convenio", 200),
            "data_assinatura": assinatura,
            "data_publicacao": c.data("dia_publ_conv"),
            "prazo_prestacao_contas": (
                c.data("dia_limite_prest_contas") if assinatura else None
            ),
        }


class InstrumentoDasParcerias(Instrumento):
    """A parceria. A publicação é a mais recente da lista de publicações."""

    fonte = "parcerias/parceria"

    def publicacao(self, c):
        publicacoes = c.conteudo.get("publicacoes_parceria")
        if not isinstance(publicacoes, list):
            return None
        datas = []
        for publicacao in publicacoes:
            if not isinstance(publicacao, dict):
                continue
            conversor = ConversorDaFonte(publicacao)
            data = conversor.data("dt_publicacao")
            if conversor.nao_convertidos:
                c.anotar("publicacoes_parceria.dt_publicacao")
            if data:
                datas.append(data)
        return max(datas) if datas else None

    def extrair(self, c):
        return {
            "numero_do_instrumento": c.texto("cd_parceria", 120),
            "situacao_do_instrumento": c.texto("in_situacao_parceria", 200),
            "data_assinatura": c.data("dh_assinatura"),
            "data_publicacao": self.publicacao(c),
        }


class InstrumentoDoFundoAFundo(Instrumento):
    """O termo de adesão. A data de publicação dele não é usada: em parte dos termos,
    ela é anterior à assinatura."""

    fonte = "fundoafundo/termos-adesao"

    def extrair(self, c):
        return {
            "situacao_do_instrumento": c.texto("situacao_termo_adesao", 200),
            "data_assinatura": c.data("data_assinatura_termo_adesao"),
        }


class InstrumentoDasEspeciais(Instrumento):
    """O plano de trabalho, que dá a vigência: o período de execução (D9)."""

    fonte = "especiais/planos-trabalho-especiais"

    def extrair(self, c):
        return {
            "situacao_do_instrumento": c.texto("situacao_plano_trabalho", 200),
            "vigencia_inicio": c.data("data_inicio_execucao_plano_trabalho"),
            "vigencia_fim": c.data("data_fim_execucao_plano_trabalho"),
        }


class InstrumentoDoTed(Instrumento):
    """O termo de execução descentralizada."""

    fonte = "ted/termos-execucao"

    def extrair(self, c):
        return {
            "situacao_do_instrumento": c.texto("tx_situacao_termo", 200),
            "data_assinatura": c.data("dt_assinatura_termo"),
            "data_publicacao": c.data("dt_divulgacao_termo"),
        }
