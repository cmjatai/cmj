"""O contrato da API: o OpenAPI de cada módulo (docs/specs/transferegov/coleta.md,
TGV-COL-021 e 024; docs/specs/transferegov/instrumento.md, TGV-INS-002).

A cópia versionada fica em ``cmj/transferegov/openapi/<módulo>.json``. O catálogo é
conferido contra ela nos testes, e contra a publicada pela opção ``--conferir-openapi``
do command.
"""

import json
from pathlib import Path


class ContratoOpenApi:
    """Repository: lê os documentos OpenAPI dos módulos e responde quais filtros e quais
    campos de resposta cada fonte tem."""

    PASTA = Path(__file__).resolve().parent.parent / "openapi"

    def __init__(self, documentos):
        self.documentos = dict(documentos)

    @classmethod
    def versionado(cls, modulos):
        return cls(
            {
                modulo: json.loads((cls.PASTA / f"{modulo}.json").read_text("utf-8"))
                for modulo in modulos
            }
        )

    def operacao(self, fonte):
        documento = self.documentos.get(fonte.modulo) or {}
        return ((documento.get("paths") or {}).get(f"/{fonte.caminho}") or {}).get(
            "get"
        ) or {}

    def filtros(self, fonte):
        return {
            parametro.get("name")
            for parametro in self.operacao(fonte).get("parameters") or ()
            if parametro.get("in", "query") == "query"
        }

    def tipos_do_filtro(self, fonte, filtro):
        """Os tipos que o OpenAPI dá ao filtro, sem o nulo."""
        for parametro in self.operacao(fonte).get("parameters") or ():
            if parametro.get("name") != filtro:
                continue
            esquema = parametro.get("schema") or {}
            opcoes = esquema.get("anyOf") or [esquema]
            return {
                opcao.get("type")
                for opcao in opcoes
                if opcao.get("type") and opcao.get("type") != "null"
            }
        return set()

    def aceita_lista(self, fonte, filtro):
        """Só o filtro de texto recebe vários valores separados por vírgula: o inteiro
        responde 422 (TGV-INS-002)."""
        return self.tipos_do_filtro(fonte, filtro) == {"string"}

    def campos(self, fonte):
        """Os campos de cada registro da lista ``data`` da resposta 200."""
        documento = self.documentos.get(fonte.modulo) or {}
        esquema = (
            ((self.operacao(fonte).get("responses") or {}).get("200") or {})
            .get("content", {})
            .get("application/json", {})
            .get("schema", {})
        )
        envelope = self.resolver(documento, esquema)
        dados = (envelope.get("properties") or {}).get("data") or {}
        item = self.resolver(documento, dados.get("items") or {})
        return set((item.get("properties") or {}).keys())

    @classmethod
    def resolver(cls, documento, esquema):
        referencia = esquema.get("$ref")
        if not referencia:
            return esquema
        nome = referencia.rsplit("/", 1)[-1]
        return ((documento.get("components") or {}).get("schemas") or {}).get(
            nome
        ) or {}

    def divergencias(self, catalogo):
        """Frases que dizem o que o catálogo usa e o contrato não tem."""
        frases = []
        for fonte in catalogo:
            if fonte.modulo not in self.documentos:
                frases.append(f"{fonte}: sem o OpenAPI do módulo")
                continue
            if not self.operacao(fonte):
                frases.append(f"{fonte}: o caminho não existe")
                continue
            filtros = self.filtros(fonte)
            campos = self.campos(fonte)
            for filtro in sorted(fonte.filtros - filtros):
                frases.append(f"{fonte}: o filtro {filtro} não existe")
            if fonte.em_lote:
                for filtro in sorted(fonte.filtros & filtros):
                    if not self.aceita_lista(fonte, filtro):
                        frases.append(f"{fonte}: o filtro {filtro} não aceita lista")
            usados = {
                *fonte.campos_da_chave,
                *fonte.descartados,
                *fonte.mascarados,
                *fonte.alcance.campos_conferidos(),
            }
            for campo in sorted(usados - campos):
                frases.append(f"{fonte}: o campo {campo} não existe")
        return frases

    def mudancas(self, outro, catalogo):
        """Frases que dizem, para as fontes do catálogo, os filtros e os campos que
        mudaram de ``self`` para ``outro``."""
        frases = []
        for fonte in catalogo:
            for rotulo, antes, depois in (
                ("filtro", self.filtros(fonte), outro.filtros(fonte)),
                ("campo", self.campos(fonte), outro.campos(fonte)),
            ):
                for nome in sorted(antes - depois):
                    frases.append(f"{fonte}: o {rotulo} {nome} sumiu")
                for nome in sorted(depois - antes):
                    frases.append(f"{fonte}: o {rotulo} {nome} apareceu")
        return frases


class ConferenciaDoOpenApi:
    """Baixa o OpenAPI publicado de cada módulo do catálogo e relata o que o catálogo
    usa e o publicado não tem, e o que mudou em relação à cópia versionada
    (TGV-COL-024)."""

    def __init__(self, catalogo, versionado, cliente):
        self.catalogo = catalogo
        self.versionado = versionado
        self.cliente = cliente

    def conferir(self):
        publicado = ContratoOpenApi(
            {modulo: self.cliente.openapi(modulo) for modulo in self.catalogo.modulos()}
        )
        return publicado.divergencias(self.catalogo), self.versionado.mudancas(
            publicado, self.catalogo
        )
