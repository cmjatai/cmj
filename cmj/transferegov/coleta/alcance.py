"""Como cada fonte chega a um município e como o registro é conferido
(docs/specs/transferegov/coleta.md, TGV-COL-015, 027, 030 e 031).

As estratégias montam as consultas de um município e conferem cada registro que volta: a
API filtra por "contém" em alguns campos de nome e ignora filtro desconhecido, então o
filtro sozinho não garante o município.
"""

import unicodedata
from dataclasses import dataclass


class TextoNormalizado:
    """Value Object: texto sem acento, em maiúsculas e com os espaços simples, para
    comparar nomes e siglas vindos da fonte."""

    @classmethod
    def de(cls, texto):
        decomposto = unicodedata.normalize("NFKD", str(texto or ""))
        sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
        return " ".join(sem_acento.upper().split())


@dataclass(frozen=True)
class MunicipioDaAbrangencia:
    """Value Object: o município monitorado, sem o ORM."""

    ibge: int
    nome: str
    uf: str
    unidades_ted: tuple = ()

    def __str__(self):
        return f"{self.nome}-{self.uf} ({self.ibge})"


@dataclass(frozen=True)
class Consulta:
    """Value Object: uma fonte com os filtros que chegam a um município."""

    fonte: object
    parametros: tuple

    @property
    def filtros(self):
        return dict(self.parametros)

    def __str__(self):
        filtros = ", ".join(f"{nome}={valor}" for nome, valor in self.parametros)
        return f"{self.fonte.identificador} ({filtros})"


class Alcance:
    """Strategy: monta as consultas de um município numa fonte e confere os registros
    que voltam. ``pais`` são os registros já conferidos da fonte-pai, na mesma
    unidade."""

    # a estratégia manda vários valores num filtro, separados por vírgula
    # (docs/specs/transferegov/instrumento.md, TGV-INS-002)
    em_lote = False

    def filtros(self):
        """Nomes dos filtros que a estratégia usa: os únicos que o cliente aceita para
        a fonte (TGV-COL-022)."""
        raise NotImplementedError

    def campos_conferidos(self):
        """Campos da resposta que a conferência lê."""
        raise NotImplementedError

    def consultas(self, fonte, municipio, pais=()):
        raise NotImplementedError

    def confere(self, registro, municipio, pais=()):
        raise NotImplementedError

    @classmethod
    def consulta(cls, fonte, **filtros):
        return Consulta(fonte, tuple(sorted((k, str(v)) for k, v in filtros.items())))


class AlcancePorCodigoIbge(Alcance):
    """O filtro é o código IBGE, e o registro traz o código: discricionárias e
    parcerias. O código vem como texto numa fonte e como número na outra."""

    def __init__(self, filtro, campo):
        self.filtro = filtro
        self.campo = campo

    def filtros(self):
        return frozenset({self.filtro})

    def campos_conferidos(self):
        return frozenset({self.campo})

    def consultas(self, fonte, municipio, pais=()):
        return (self.consulta(fonte, **{self.filtro: municipio.ibge}),)

    def confere(self, registro, municipio, pais=()):
        return str(registro.get(self.campo)).strip() == str(municipio.ibge)


class AlcancePorNomeConferidoPeloIbge(Alcance):
    """O filtro é o nome do município, que funciona como "contém", e o registro traz o
    código IBGE: fundo a fundo, cujo filtro pelo código responde 500 na origem. O nome
    "Mineiros" também traz Mineiros do Tietê (SP)."""

    def __init__(self, filtro, campo_ibge):
        self.filtro = filtro
        self.campo_ibge = campo_ibge

    def filtros(self):
        return frozenset({self.filtro})

    def campos_conferidos(self):
        return frozenset({self.campo_ibge})

    def consultas(self, fonte, municipio, pais=()):
        return (self.consulta(fonte, **{self.filtro: municipio.nome}),)

    def confere(self, registro, municipio, pais=()):
        return str(registro.get(self.campo_ibge)).strip() == str(municipio.ibge)


class AlcancePorBeneficiario(Alcance):
    """O beneficiário das especiais pela UF e pelo nome. O registro não traz o código
    IBGE: confere-se a UF e o nome inteiro, "MUNICIPIO DE" seguido do nome do
    município, sem acento."""

    PREFIXO = "MUNICIPIO DE"

    def __init__(self, filtro_uf, filtro_nome, campo_uf, campo_nome):
        self.filtro_uf = filtro_uf
        self.filtro_nome = filtro_nome
        self.campo_uf = campo_uf
        self.campo_nome = campo_nome

    def filtros(self):
        return frozenset({self.filtro_uf, self.filtro_nome})

    def campos_conferidos(self):
        return frozenset({self.campo_uf, self.campo_nome})

    def consultas(self, fonte, municipio, pais=()):
        return (
            self.consulta(
                fonte,
                **{
                    self.filtro_uf: municipio.uf,
                    self.filtro_nome: TextoNormalizado.de(municipio.nome),
                },
            ),
        )

    def confere(self, registro, municipio, pais=()):
        nome = f"{self.PREFIXO} {TextoNormalizado.de(municipio.nome)}"
        return (
            TextoNormalizado.de(registro.get(self.campo_uf)) == municipio.uf
            and TextoNormalizado.de(registro.get(self.campo_nome)) == nome
        )


class AlcancePorPai(Alcance):
    """Uma consulta por registro conferido da fonte-pai, pelo valor de um campo dele:
    os planos das especiais, pelo ``id_beneficiario`` (TGV-COL-027). O campo no pai é a
    chave dele, e só valores com dígitos entram (docs/specs/transferegov/instrumento.md,
    TGV-INS-062)."""

    def __init__(self, filtro, campo_no_pai, campo):
        self.filtro = filtro
        self.campo_no_pai = campo_no_pai
        self.campo = campo

    def filtros(self):
        return frozenset({self.filtro})

    def campos_conferidos(self):
        return frozenset({self.campo})

    def valores(self, pais):
        valores = {str(pai.get(self.campo_no_pai)).strip() for pai in pais}
        # em ordem numérica, sem converter: o tamanho e depois o texto
        return [
            valor
            for _, valor in sorted(
                (len(valor), valor)
                for valor in valores
                if valor.isascii() and valor.isdigit()
            )
        ]

    def consultas(self, fonte, municipio, pais=()):
        return tuple(
            self.consulta(fonte, **{self.filtro: valor}) for valor in self.valores(pais)
        )

    def confere(self, registro, municipio, pais=()):
        return str(registro.get(self.campo)) in set(self.valores(pais))


class AlcancePorPaiEmLote(AlcancePorPai):
    """As chaves dos pais em lotes, separadas por vírgula, numa consulta por lote: as
    fontes de detalhe cujo filtro é texto no OpenAPI
    (docs/specs/transferegov/instrumento.md, TGV-INS-002). Na sondagem de 2026-12-03, 100
    chaves voltaram em cerca de 1 s, 200 em 11 s, e 269 deram erro 500."""

    em_lote = True
    TAMANHO_DO_LOTE = 100

    def __init__(self, filtro, campo_no_pai, campo, tamanho_do_lote=TAMANHO_DO_LOTE):
        super().__init__(filtro, campo_no_pai, campo)
        self.tamanho_do_lote = max(1, int(tamanho_do_lote))

    def lotes(self, valores):
        for inicio in range(0, len(valores), self.tamanho_do_lote):
            yield valores[inicio : inicio + self.tamanho_do_lote]

    def consultas(self, fonte, municipio, pais=()):
        return tuple(
            self.consulta(fonte, **{self.filtro: ",".join(lote)})
            for lote in self.lotes(self.valores(pais))
        )


class AlcancePorUnidades(Alcance):
    """Uma consulta por unidade do TED com sede no município, pela sigla. O filtro
    funciona como "contém": "UFJ" também traz a UFJF, de Juiz de Fora. Confere-se a
    sigla exata."""

    def __init__(self, filtro, campo):
        self.filtro = filtro
        self.campo = campo

    def filtros(self):
        return frozenset({self.filtro})

    def campos_conferidos(self):
        return frozenset({self.campo})

    def consultas(self, fonte, municipio, pais=()):
        return tuple(
            self.consulta(fonte, **{self.filtro: sigla})
            for sigla in municipio.unidades_ted
        )

    def confere(self, registro, municipio, pais=()):
        return TextoNormalizado.de(registro.get(self.campo)) in set(
            municipio.unidades_ted
        )


class AlcancePorUf(Alcance):
    """Os programas habilitados na UF do município, com filtros fixos e uma consulta por
    ano, a partir do ano de hoje (docs/specs/transferegov/programas-abertos.md,
    TGV-PAB-003). A consulta é a mesma para os municípios da mesma UF. Confere-se a UF e
    os campos de ``conferidos``, que a API não filtra linha a linha: na sondagem de
    2026-12-04, o filtro de natureza jurídica devolveu linhas de outras naturezas."""

    def __init__(
        self, filtro_uf, campo_uf, fixos, filtro_ano, anos, hoje, conferidos=None
    ):
        self.filtro_uf = filtro_uf
        self.campo_uf = campo_uf
        self.fixos = dict(fixos)
        self.filtro_ano = filtro_ano
        self.anos = tuple(anos)
        self.hoje = hoje
        self.conferidos = dict(conferidos or {})

    def filtros(self):
        return frozenset({self.filtro_uf, self.filtro_ano, *self.fixos})

    def campos_conferidos(self):
        return frozenset({self.campo_uf, *self.conferidos})

    def consultas(self, fonte, municipio, pais=()):
        ano = self.hoje().year
        return tuple(
            self.consulta(
                fonte,
                **self.fixos,
                **{self.filtro_uf: municipio.uf, self.filtro_ano: ano + deslocamento},
            )
            for deslocamento in self.anos
        )

    def confere(self, registro, municipio, pais=()):
        if str(registro.get(self.campo_uf) or "").strip().upper() != municipio.uf:
            return False
        return all(
            str(registro.get(campo) or "").strip() == valor
            for campo, valor in self.conferidos.items()
        )


class AlcanceFixo(Alcance):
    """Uma consulta com filtros fixos, a mesma para todo município: uma lista que não
    é de ninguém, como os programas disponibilizados do fundo a fundo
    (docs/specs/transferegov/programas-abertos.md, TGV-PAB-003)."""

    def __init__(self, fixos):
        self.fixos = dict(fixos)

    def filtros(self):
        return frozenset(self.fixos)

    def campos_conferidos(self):
        return frozenset()

    def consultas(self, fonte, municipio, pais=()):
        return (self.consulta(fonte, **self.fixos),)

    def confere(self, registro, municipio, pais=()):
        return True
