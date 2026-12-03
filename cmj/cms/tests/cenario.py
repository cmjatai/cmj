"""Dados do sigad montados no banco de teste, para os testes do migrador e da tela."""

from django.contrib.auth import get_user_model
from django.utils import timezone

from cmj.sigad.models import Classe, Documento, Midia, VersaoDeMidia


class CenarioDoSigad:
    """Monta classes e documentos como o editor do portal atual os grava: raiz,
    contêiner e partes."""

    TIPO_DESCONHECIDO = 999

    def __init__(self):
        self.dono = get_user_model().objects.create_user(
            email="redacao@cms.teste", password="x"
        )
        self.publicacao = timezone.now() - timezone.timedelta(days=30)

    def classe(self, titulo, pai=None, visibilidade=Classe.STATUS_PUBLIC, **campos):
        campos.setdefault("perfil", Classe.CLASSE_MISTA)
        return Classe.objects.create(
            titulo=titulo,
            owner=self.dono,
            parent=pai,
            visibilidade=visibilidade,
            **campos,
        )

    def pagina(self, classe, titulo, visibilidade=Documento.STATUS_PUBLIC, **campos):
        campos.setdefault("tipo", Documento.TD_DOC)
        campos.setdefault("template_doc", 1)
        campos.setdefault(
            "public_date",
            self.publicacao if visibilidade == Documento.STATUS_PUBLIC else None,
        )
        return Documento.objects.create(
            titulo=titulo,
            owner=self.dono,
            classe=classe,
            visibilidade=visibilidade,
            **campos,
        )

    def conteiner(self, raiz, ordem=1, titulo="", tipo=Documento.TPD_CONTAINER_SIMPLES):
        return Documento.objects.create(
            titulo=titulo,
            owner=self.dono,
            classe=raiz.classe,
            raiz=raiz,
            parent=raiz,
            tipo=tipo,
            ordem=ordem,
            visibilidade=raiz.visibilidade,
        )

    def parte(self, conteiner, tipo, ordem=1, **campos):
        campos.setdefault("titulo", "")
        return Documento.objects.create(
            owner=self.dono,
            classe=conteiner.classe,
            raiz=conteiner.raiz,
            parent=conteiner,
            tipo=tipo,
            ordem=ordem,
            visibilidade=conteiner.visibilidade,
            **campos,
        )

    def parte_desconhecida(self, raiz, ordem=90):
        """Parte de um tipo que o cms não tem: a página dela fica para depois."""
        conteiner = Documento.objects.filter(
            raiz=raiz, tipo=Documento.TPD_CONTAINER_SIMPLES
        ).first() or self.conteiner(raiz, ordem=ordem)
        return self.parte(conteiner, self.TIPO_DESCONHECIDO, ordem=ordem)

    def texto(self, conteiner, texto, ordem=1, **campos):
        return self.parte(conteiner, Documento.TPD_TEXTO, ordem, texto=texto, **campos)

    def imagem(self, conteiner, ordem=1, arquivo="sigad/2026/midia.jpg", **campos):
        parte = self.parte(conteiner, Documento.TPD_IMAGE, ordem, **campos)
        midia = Midia.objects.create(documento=parte)
        # em lote: o sinal de leitura de assinaturas abriria o arquivo, que não existe
        VersaoDeMidia.objects.bulk_create(
            [
                VersaoDeMidia(
                    midia=midia,
                    owner=self.dono,
                    content_type="image/jpeg",
                    file=arquivo,
                    created=timezone.now(),
                )
            ]
        )
        return parte

    def pagina_simples(self, classe, titulo="Sobre", **campos):
        """Página com um contêiner, um texto e uma imagem."""
        raiz = self.pagina(classe, titulo, **campos)
        conteiner = self.conteiner(raiz)
        self.texto(conteiner, "<p>Primeiro <strong>parágrafo</strong>.</p>", ordem=1)
        self.imagem(
            conteiner,
            ordem=2,
            titulo="Fachada",
            descricao="Fachada da casa",
            alinhamento=Documento.ALINHAMENTO_CENTER,
        )
        return raiz

    def apagar(self, raiz):
        """Apaga a página inteira na origem, das folhas para a raiz, direto no banco."""
        partes = Documento.objects.filter(raiz=raiz)
        midias = Midia.objects.filter(documento__in=partes)
        for conjunto in (
            VersaoDeMidia.objects.filter(midia__in=midias),
            midias,
            partes.exclude(parent=raiz),
            partes,
            Documento.objects.filter(pk=raiz.pk),
        ):
            conjunto._raw_delete(conjunto.db)
