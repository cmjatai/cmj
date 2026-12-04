"""Ligação das capturas de detalhe com a captura principal
(docs/specs/transferegov/instrumento.md, TGV-INS-006 e 007), em cadeia: o detalhe de um
detalhe se liga a ele, e o hash dos detalhes cobre os detalhes dos detalhes
(docs/specs/transferegov/metas.md, TGV-MET-003 e 004). O pai é achado pelo campo do pai, que
nem sempre é a chave dele (docs/specs/transferegov/emendas.md, TGV-EME-003).

Roda na transação da unidade, depois da aplicação de todas as fontes do módulo, e grava
por atualização em lote, sem os sinais globais (TGV-COL-054).
"""

import hashlib
import json
from collections import defaultdict

from cmj.transferegov.models import Captura


class HashDosDetalhes:
    """Value Object: o SHA-256 da lista ordenada de fonte, chave, hash e hash dos
    detalhes das capturas de detalhe presentes de uma captura. Sem detalhe, fica
    vazio."""

    @classmethod
    def de(cls, detalhes):
        detalhes = sorted(tuple(detalhe) for detalhe in detalhes)
        if not detalhes:
            return ""
        texto = json.dumps(detalhes, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()


class LigadorDeDetalhes:
    """Unit of Work: liga cada captura de detalhe do município à captura de que depende,
    a da fonte-pai cujo campo do pai tem o valor do campo dela (com mais de uma, a de
    menor id), e refaz o hash dos detalhes das
    fontes-pai de baixo para cima: a fonte-pai que vem depois no catálogo é a mais funda,
    e o hash dela entra no da fonte de cima."""

    TAMANHO_DO_LOTE = 500

    def __init__(self, catalogo):
        self.catalogo = catalogo

    def ligar(self, modulo, municipio):
        pais = []
        for fonte, fonte_pai in self.catalogo.com_pai(modulo):
            if fonte_pai.identificador not in pais:
                pais.append(fonte_pai.identificador)
            self.ligar_fonte(fonte, fonte_pai, municipio)
        ordem = [fonte.identificador for fonte in self.catalogo]
        for identificador in sorted(pais, key=ordem.index, reverse=True):
            self.refazer_hashes(identificador, municipio)

    def ligar_fonte(self, fonte, fonte_pai, municipio):
        pais = {}
        candidatos = (
            Captura.objects.filter(
                fonte=fonte_pai.identificador, municipio_id=municipio.ibge
            )
            .order_by("pk")
            .values_list(f"conteudo__{fonte.alcance.campo_no_pai}", "pk")
        )
        for valor, pk in candidatos:
            if valor is not None:
                pais.setdefault(str(valor).strip(), pk)
        trocadas = []
        detalhes = Captura.objects.filter(
            fonte=fonte.identificador, municipio_id=municipio.ibge
        ).values_list("pk", f"conteudo__{fonte.alcance.campo}", "pai_id")
        for pk, valor, pai_id in detalhes:
            novo = None if valor is None else pais.get(str(valor).strip())
            if novo != pai_id:
                trocadas.append(Captura(pk=pk, pai_id=novo))
        Captura.objects.bulk_update(trocadas, ["pai"], batch_size=self.TAMANHO_DO_LOTE)

    def refazer_hashes(self, identificador, municipio):
        principais = Captura.objects.filter(
            fonte=identificador, municipio_id=municipio.ibge
        )
        por_pai = defaultdict(list)
        presentes = Captura.objects.filter(
            pai__in=principais, ausente_desde__isnull=True
        ).values_list("pai_id", "fonte", "chave", "hash", "hash_dos_detalhes")
        for pai_id, *detalhe in presentes:
            por_pai[pai_id].append(tuple(detalhe))
        trocadas = []
        for pk, atual in principais.values_list("pk", "hash_dos_detalhes"):
            novo = HashDosDetalhes.de(por_pai.get(pk, ()))
            if novo != atual:
                trocadas.append(Captura(pk=pk, hash_dos_detalhes=novo))
        Captura.objects.bulk_update(
            trocadas, ["hash_dos_detalhes"], batch_size=self.TAMANHO_DO_LOTE
        )
