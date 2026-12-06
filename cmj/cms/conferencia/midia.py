"""Conferência da entrega de mídia (docs/specs/cms/midia.md).

``ConferidorDeMidia`` pede uma amostra pequena de imagens ao portal atual e ao v8, como
anônimo: as que ele lê têm de sair com o mesmo código, o mesmo tipo e o mesmo tamanho
nos dois; as do acervo que nenhuma página cita têm de sair, no v8, como a imagem
substituta. O conteúdo não é guardado.

Não grava nada.
"""

from cmj.cms.models import Bloco, Caminho, ItemDeGaleria, Midia
from cmj.cms.services.s_midia import ImagemSubstituta, LargurasDeMiniatura


class ConferidorDeMidia:
    CAMADA = "midia"
    AMOSTRA = 10
    IMAGENS = ("image/jpeg", "image/png")

    def __init__(self, coletor, larguras=None):
        self.coletor = coletor
        self.larguras = larguras or LargurasDeMiniatura()

    def comparar(self, resultado):
        from cmj.cms.conferencia.conferencia import DiferencaEsperada

        lidas = self._amostra(self._lidas_pelo_anonimo())
        # a imagem de álbum citada por página pública abre no v8 também no endereço
        # canônico dela; o portal atual só a entrega no endereço da citação
        de_album = set(
            Caminho.objects.filter(
                endereco__in=lidas, midia__album__isnull=False
            ).values_list("endereco", flat=True)
        )
        for endereco in lidas:
            if endereco in de_album:
                resultado.aceitas.aceitar(
                    endereco,
                    DiferencaEsperada(
                        self.CAMADA,
                        "original",
                        "CMS-MID-004",
                        "imagem de álbum citada: o v8 a entrega também no canônico",
                    ),
                )
            self._lida(endereco, resultado)
        for endereco in self._amostra(self._sem_citacao()):
            self._fechada(endereco, resultado)

    def _de_imagem(self, midias):
        return (
            Caminho.objects.filter(
                canonico=True,
                midia__in=midias,
                midia__versoes__tipo_conteudo__in=self.IMAGENS,
            )
            .order_by("midia_id")
            .values_list("endereco", flat=True)
            .distinct()
        )

    def _lidas_pelo_anonimo(self):
        return self._de_imagem(Midia.service.visiveis(None, Midia.objects.all()))

    def _sem_citacao(self):
        citadas = set(
            Bloco.objects.filter(midia__isnull=False).values_list("midia_id", flat=True)
        ) | set(ItemDeGaleria.objects.values_list("midia_id", flat=True))
        return self._de_imagem(
            Midia.objects.filter(album__isnull=False).exclude(pk__in=citadas)
        )

    def _amostra(self, enderecos):
        enderecos = list(enderecos)
        passo = max(1, len(enderecos) // self.AMOSTRA)
        return enderecos[::passo][: self.AMOSTRA]

    def _lida(self, endereco, resultado):
        atual, v8 = (self.coletor.pedir(endereco, v8=modo) for modo in (False, True))
        resultado.contar("midia_originais_comparados")
        do_atual = (
            atual.status_code,
            atual.headers.get("Content-Type"),
            len(atual.content),
        )
        do_v8 = (v8.status_code, v8.headers.get("Content-Type"), len(v8.content))
        if do_atual != do_v8:
            resultado.diferir(
                self.CAMADA, endereco, "original", f"{do_atual} e {do_v8}"
            )
        largura = self.larguras.LISTA[0]
        miniatura = self.coletor.pedir(f"{endereco}.{largura}", v8=True)
        resultado.contar("midia_miniaturas_pedidas")
        if (miniatura.status_code, miniatura.headers.get("Content-Type")) != do_v8[:2]:
            resultado.diferir(
                self.CAMADA, f"{endereco}.{largura}", "v8", str(miniatura.status_code)
            )

    def _fechada(self, endereco, resultado):
        v8 = self.coletor.pedir(endereco, v8=True)
        resultado.contar("midia_fechadas_ao_anonimo")
        if v8.status_code != 200 or v8.content != ImagemSubstituta.CONTEUDO:
            resultado.diferir(self.CAMADA, endereco, "v8", str(v8.status_code))
