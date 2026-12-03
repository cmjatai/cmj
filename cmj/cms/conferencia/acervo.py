"""Conferência do acervo (docs/specs/cms/acervo.md).

``ConferidorDeAcervo`` põe lado a lado, pelo banco, os álbuns do Banco de Imagens e os
do cms, com o número de imagens de cada um, e pede ao v8, como anônimo, os endereços
das seções de acervo e de uma amostra de álbuns: todos têm de responder como
inexistentes. A tela em si é interna e não tem par público para comparar.

Não grava nada.
"""

from django.db.models import Count, Exists, OuterRef

from cmj.cms.models import Album, Caminho, Divergencia, Midia, Secao
from cmj.sigad.models import Documento, VersaoDeMidia


class ConferidorDeAcervo:
    CAMADA = "acervo"
    PAPEL = "sigad.documento"
    AMOSTRA_DE_ALBUNS = 20

    def __init__(self, coletor=None):
        self.coletor = coletor

    def comparar(self, resultado):
        self.dados(resultado)
        if self.coletor is not None:
            self.acesso(resultado)

    def dados(self, resultado):
        """Todo álbum que não é privado está no cms, com as imagens que têm arquivo."""
        albuns = Documento.objects.filter(
            parent__isnull=True, tipo=Documento.TD_BI
        ).exclude(visibilidade=Documento.STATUS_PRIVATE)
        com_arquivo = Exists(
            VersaoDeMidia.objects.filter(midia__documento_id=OuterRef("pk")).exclude(
                file=""
            )
        )
        na_origem = dict(
            Documento.objects.filter(raiz__in=albuns, tipo=Documento.TPD_IMAGE)
            .filter(com_arquivo)
            .values("raiz_id")
            .annotate(imagens=Count("pk"))
            .values_list("raiz_id", "imagens")
        )
        no_destino = dict(
            Album.objects.filter(origem_papel=self.PAPEL).values_list("origem_id", "pk")
        )
        midias = dict(
            Midia.objects.filter(album__origem_papel=self.PAPEL)
            .values("album__origem_id")
            .annotate(imagens=Count("pk"))
            .values_list("album__origem_id", "imagens")
        )
        com_caminho = set(
            Caminho.objects.filter(album__isnull=False, canonico=True).values_list(
                "album__origem_id", flat=True
            )
        )
        # o álbum sem endereço na origem já é divergência do migrador
        sem_endereco = set(
            Divergencia.objects.filter(tipo="endereco_recusado").values_list(
                "origem_id", flat=True
            )
        )
        resultado.contar("acervo_albuns_na_origem", albuns.count())
        resultado.contar("acervo_albuns_no_destino", len(no_destino))
        resultado.contar("acervo_imagens_na_origem", sum(na_origem.values()))
        resultado.contar("acervo_imagens_no_destino", sum(midias.values()))
        for origem_id, slug in albuns.values_list("id", "slug"):
            if origem_id not in no_destino:
                resultado.diferir(self.CAMADA, slug, "album", "falta no cms")
                continue
            if origem_id in sem_endereco:
                resultado.contar("acervo_albuns_sem_endereco")
            elif origem_id not in com_caminho:
                resultado.diferir(self.CAMADA, slug, "caminho", "álbum sem endereço")
            esperadas, copiadas = na_origem.get(origem_id, 0), midias.get(origem_id, 0)
            if esperadas != copiadas:
                resultado.diferir(
                    self.CAMADA, slug, "imagens", f"{esperadas} e {copiadas}"
                )
        sobram = set(no_destino) - set(albuns.values_list("id", flat=True))
        for origem_id in sorted(sobram):
            resultado.diferir(self.CAMADA, str(origem_id), "album", "só no cms")

    def acesso(self, resultado):
        """O anônimo não abre seção de acervo nem álbum no v8."""
        secoes = Caminho.objects.filter(
            canonico=True, secao__apresentacao=Secao.Apresentacao.ACERVO
        ).values_list("endereco", flat=True)
        albuns = list(
            Caminho.objects.filter(canonico=True, album__isnull=False)
            .order_by("album_id")
            .values_list("endereco", flat=True)
        )
        passo = max(1, len(albuns) // self.AMOSTRA_DE_ALBUNS)
        for endereco in [*secoes, *albuns[::passo][: self.AMOSTRA_DE_ALBUNS]]:
            resposta = self.coletor.pedir(endereco, v8=True)
            resultado.contar("acervo_enderecos_fechados")
            if resposta.status_code != 404:
                resultado.diferir(
                    self.CAMADA, endereco, "v8", str(resposta.status_code)
                )
