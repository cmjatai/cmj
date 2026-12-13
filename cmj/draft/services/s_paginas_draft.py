import logging
import os
import re
import zipfile
from contextlib import contextmanager
from pathlib import Path

import pymupdf
from django.core.files.base import ContentFile
from django.db.models import F

from cmj.draft.models import DraftMidia
from cmj.draft.services.s_conversao_documento import ERROS_DE_PDF
from cmj.draft.services.s_edicao_draft import (
    CamadaOculta,
    EdicaoRecusada,
    LimiteDoDraft,
    TrocaDeArquivo,
)

logger = logging.getLogger(__name__)


class PedidoInvalido(EdicaoRecusada):
    """O pedido tem um valor que não vale para o arquivo."""

    codigo = 400


class PdfDaMidia:
    """Abre o PDF de uma mídia, ou recusa a edição dizendo o porquê."""

    @classmethod
    def abrir(cls, midia):
        nome = cls.nome(midia)
        try:
            doc = pymupdf.open(midia.arquivo.path, filetype="pdf")
        except ERROS_DE_PDF as erro:
            logger.warning("Draft: a mídia %s não abre. %s", midia.pk, erro)
            raise EdicaoRecusada(
                f"{nome}: o arquivo não foi encontrado ou não abre."
            ) from erro
        if doc.needs_pass:
            motivo = "o PDF pede senha para abrir"
        elif not doc.is_pdf or not len(doc):
            motivo = "o arquivo não é um PDF válido"
        else:
            return doc
        doc.close()
        raise EdicaoRecusada(f"{nome}: {motivo}.")

    @staticmethod
    def nome(midia):
        enviado = (midia.metadata or {}).get("uploadedfile")
        nome = enviado.get("name") if isinstance(enviado, dict) else None
        return str(nome) if nome else f"{midia.pk:09}.pdf"

    @classmethod
    @contextmanager
    def erros_com_o_nome(cls, midia):
        try:
            yield
        except ERROS_DE_PDF as erro:
            logger.warning("Draft: a mídia %s tem erro. %s", midia.pk, erro)
            raise EdicaoRecusada(
                f"{cls.nome(midia)}: o PDF tem um erro que impede a operação. "
                "Faça antes a conversão básica dele."
            ) from erro

    @classmethod
    def levar_paginas(cls, midia, doc, destino, **intervalo):
        """Copia páginas para outro PDF. Com erro, tenta de novo com o PDF regravado."""
        antes = len(destino)
        try:
            destino.insert_pdf(doc, **intervalo)
        except ERROS_DE_PDF:
            if len(destino) > antes:
                destino.delete_pages(antes, len(destino) - 1)
            with cls.erros_com_o_nome(midia):
                regravado = doc.tobytes(garbage=3, clean=True)
                with pymupdf.open(stream=regravado, filetype="pdf") as limpo:
                    destino.insert_pdf(limpo, **intervalo)

    @classmethod
    def uma_pagina(cls, midia, doc, indice):
        """Um PDF só com a página. Com camada oculta, tira as outras páginas de uma cópia,
        porque copiar a página a mostraria."""
        if cls.tem_camada_oculta(doc):
            copia = pymupdf.open(stream=doc.tobytes(), filetype="pdf")
            copia.select([indice])
            copia.set_toc([])
            return copia
        novo = pymupdf.open()
        cls.levar_paginas(midia, doc, novo, from_page=indice, to_page=indice)
        return novo

    # procurar objetos repetidos custa o quadrado da quantidade: com 10 mil, minutos
    OBJETOS_PARA_COMPARAR = 3000

    @classmethod
    def limpeza(cls, doc):
        """O ``garbage`` da gravação: 3 junta objetos repetidos; 1 só tira os sem uso."""
        return 3 if doc.xref_length() <= cls.OBJETOS_PARA_COMPARAR else 1

    @staticmethod
    def tem_camada_oculta(doc):
        return any(not camada["on"] for camada in doc.get_ocgs().values())


class Sumario:
    """Leva os marcadores de um PDF para outro. Sumário malformado não impede a edição."""

    @staticmethod
    def levar(sumario, destino):
        try:
            destino.set_toc(sumario)
        except (TypeError, *ERROS_DE_PDF) as erro:
            logger.warning("Draft: o sumário do PDF não pôde ser mantido. %s", erro)


class GirarPagina:
    """Command: soma o ângulo à rotação de uma página."""

    def __init__(self, pagina, angulo):
        if angulo % 90:
            raise PedidoInvalido("O ângulo deve ser múltiplo de 90.")
        self.pagina, self.angulo = pagina, angulo

    def aplicar(self, doc):
        pagina = PaginaPedida(self.pagina).em(doc)
        pagina.set_rotation((pagina.rotation + self.angulo) % 360)
        return doc


class ExcluirPagina:
    """Command: tira uma página do PDF."""

    def __init__(self, pagina):
        self.pagina = pagina

    def aplicar(self, doc):
        pagina = PaginaPedida(self.pagina).em(doc)
        if len(doc) == 1:
            raise PedidoInvalido("O arquivo só tem uma página. Apague o arquivo.")
        indice = pagina.number
        try:
            doc.delete_page(indice)
        except IndexError:
            # sumário em ciclo: sem ele, a página sai
            doc.xref_set_key(doc.pdf_catalog(), "Outlines", "null")
            doc = pymupdf.open(stream=doc.tobytes(), filetype="pdf")
            doc.delete_page(indice)
        return doc


class PaginaPedida:
    """Value Object: o número de uma página, a partir de 1."""

    def __init__(self, numero):
        self.numero = numero

    def em(self, doc):
        if not 1 <= self.numero <= len(doc):
            raise PedidoInvalido(f"A página deve estar entre 1 e {len(doc)}.")
        return doc[self.numero - 1]


class Encaixe:
    """Value Object: a matriz que leva um ponto da página original para a folha nova, nas
    coordenadas do PDF (origem embaixo, à esquerda)."""

    # recorte (x0, y0, x1, y1) para a página como aparece, conforme a rotação dela
    _GIROS = {
        0: lambda x0, y0, x1, y1: (1, 0, 0, 1, -x0, -y0),
        90: lambda x0, y0, x1, y1: (0, -1, 1, 0, -y0, x1),
        180: lambda x0, y0, x1, y1: (-1, 0, 0, -1, x1, y1),
        270: lambda x0, y0, x1, y1: (0, 1, -1, 0, y1, -x0),
    }

    def __init__(self, recorte, rotacao, escala, x, y):
        giro = self._GIROS[rotacao % 360](*recorte)
        a, b, c, d, e, f = (valor * escala for valor in giro)
        self.matriz = (a, b, c, d, e + x, f + y)

    def ponto(self, x, y):
        a, b, c, d, e, f = self.matriz
        return a * x + c * y + e, b * x + d * y + f

    def retangulo(self, x0, y0, x1, y1):
        (xa, ya), (xb, yb) = self.ponto(x0, y0), self.ponto(x1, y1)
        return min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)

    @staticmethod
    def texto(valores):
        return " ".join(f"{valor:.5f}".rstrip("0").rstrip(".") for valor in valores)


class PadronizarEmA4:
    """Command: põe cada página numa folha A4, em pé ou deitada como a original.

    A página maior é reduzida inteira, sem corte; a menor fica centralizada, sem
    ampliar. O conteúdo da página vira um objeto desenhado na folha nova, dentro do mesmo
    PDF: as imagens continuam com todos os pixels, e camadas, sumário e destinos ficam.
    """

    LARGURA, ALTURA = 595, 842
    FOLGA = 3  # pontos: A4 de origens diferentes varia nessa ordem
    # até 1,5 A4 (carta, ofício) não é página grande a ponto de perguntar
    AREA_GRANDE = 1.5 * LARGURA * ALTURA

    _NUMERO = r"-?\d*\.?\d+"
    _DESTINO = re.compile(
        rf"\[\s*(\d+) 0 R\s*/XYZ\s+({_NUMERO})\s+({_NUMERO})(\s+[^\]]*)?\]"
    )

    def aplicar(self, doc):
        if all(self._e_a4(pagina) for pagina in doc):
            return None
        # anotações e campos passam a ser conteúdo; os links continuam links
        doc.bake()
        # as marcas de acessibilidade apontam para o conteúdo que muda de lugar
        for chave in ("StructTreeRoot", "MarkInfo"):
            doc.xref_set_key(doc.pdf_catalog(), chave, "null")
        encaixes = {}
        for pagina in doc:
            if not self._e_a4(pagina):
                encaixes[pagina.xref] = self._encaixar(doc, pagina)
        self._levar_destinos(doc, encaixes)
        return doc

    @classmethod
    def tem_pagina_grande(cls, doc):
        return any(p.rect.width * p.rect.height > cls.AREA_GRANDE for p in doc)

    def _e_a4(self, pagina):
        menor, maior = sorted((pagina.rect.width, pagina.rect.height))
        return (
            abs(menor - self.LARGURA) <= self.FOLGA
            and abs(maior - self.ALTURA) <= self.FOLGA
        )

    def _encaixar(self, doc, pagina):
        w, h = pagina.rect.width, pagina.rect.height
        lados = (self.LARGURA, self.ALTURA)
        largura, altura = lados if w <= h else lados[::-1]
        escala = min(1, largura / w, altura / h)
        x, y = (largura - w * escala) / 2, (altura - h * escala) / 2

        recorte, unidade = self._recorte(doc, pagina), self._unidade(doc, pagina)
        encaixe = Encaixe(recorte, pagina.rotation, escala * unidade, x, y)
        objeto = self._pagina_em_objeto(doc, pagina, recorte)
        folha = f"[0 0 {largura} {altura}]"
        desenho = f"q {encaixe.texto(encaixe.matriz)} cm /Pagina Do Q"
        conteudo = doc.get_new_xref()
        doc.update_object(conteudo, "<<>>")
        doc.update_stream(conteudo, desenho.encode(), new=True)
        for chave, valor in (
            ("Contents", f"{conteudo} 0 R"),
            ("Resources", f"<</XObject<</Pagina {objeto} 0 R>>>>"),
            ("MediaBox", folha),
            ("CropBox", folha),
            ("Rotate", "0"),
            *((c, "null") for c in ("TrimBox", "BleedBox", "ArtBox", "UserUnit")),
            *((c, "null") for c in ("Group", "StructParents", "Thumb")),
        ):
            doc.xref_set_key(pagina.xref, chave, valor)
        for link in pagina.get_links():
            self._levar_area(doc, link["xref"], encaixe)
        return encaixe

    @staticmethod
    def _recorte(doc, pagina):
        """A parte visível, nas coordenadas do PDF."""
        media, corte = (
            pymupdf.Rect(pagina.mediabox),
            PadronizarEmA4._herdado(doc, pagina.xref, "CropBox"),
        )
        numeros = re.findall(PadronizarEmA4._NUMERO, corte or "")
        if len(numeros) != 4:
            return tuple(media)
        visivel = pymupdf.Rect(*map(float, numeros)).normalize() & media
        return tuple(media if visivel.is_empty else visivel)

    @staticmethod
    def _unidade(doc, pagina):
        tipo, valor = doc.xref_get_key(pagina.xref, "UserUnit")
        return float(valor) if tipo in ("int", "real", "float") else 1

    @staticmethod
    def _herdado(doc, xref, chave):
        """O valor da chave na página ou em quem a contém."""
        for _ in range(50):
            tipo, valor = doc.xref_get_key(xref, chave)
            if tipo == "xref" and chave != "Resources":
                return doc.xref_object(int(valor.split()[0]), compressed=True)
            if tipo != "null":
                return valor
            tipo, pai = doc.xref_get_key(xref, "Parent")
            if tipo != "xref":
                return None
            xref = int(pai.split()[0])
        return None

    def _pagina_em_objeto(self, doc, pagina, recorte):
        recursos = self._herdado(doc, pagina.xref, "Resources") or "<<>>"
        tipo, grupo = doc.xref_get_key(pagina.xref, "Group")
        grupo = f"/Group {grupo}" if tipo != "null" else ""
        objeto = doc.get_new_xref()
        doc.update_object(
            objeto,
            f"<</Type/XObject/Subtype/Form/BBox[{Encaixe.texto(recorte)}]"
            f"/Resources {recursos}{grupo}>>",
        )
        doc.update_stream(objeto, pagina.read_contents(), new=True)
        return objeto

    def _levar_area(self, doc, xref, encaixe):
        tipo, area = doc.xref_get_key(xref, "Rect")
        numeros = re.findall(self._NUMERO, area) if tipo == "array" else ()
        if len(numeros) == 4:
            nova = encaixe.retangulo(*map(float, numeros))
            doc.xref_set_key(xref, "Rect", f"[{encaixe.texto(nova)}]")
            doc.xref_set_key(xref, "QuadPoints", "null")

    def _levar_destinos(self, doc, encaixes):
        """Os links internos e o sumário apontam para um ponto da página."""
        origens = [link["xref"] for pagina in doc for link in pagina.get_links()]
        origens += [item[3]["xref"] for item in doc.get_toc(simple=False)]

        def novo(achado):
            encaixe = encaixes.get(int(achado[1]))
            if encaixe is None:
                return achado[0]
            ponto = encaixe.texto(encaixe.ponto(float(achado[2]), float(achado[3])))
            return f"[{achado[1]} 0 R/XYZ {ponto}{achado[4] or ' 0'}]"

        for xref in filter(None, origens):
            for chave in ("Dest", "A/D"):
                tipo, valor = doc.xref_get_key(xref, chave)
                if tipo == "array":
                    doc.xref_set_key(xref, chave, self._DESTINO.sub(novo, valor))


class PaginasDoDraft:
    """Grava o resultado das edições de página (docs/specs/draft/draft.md).

    Recebe mídias já conferidas e com o draft travado (``EdicaoDoDraft.abrir``). O PDF
    novo é gravado ao lado e só então toma o lugar do anterior.
    """

    def editar(self, midia, comando):
        with PdfDaMidia.abrir(midia) as doc:
            with PdfDaMidia.erros_com_o_nome(midia):
                resultado = comando.aplicar(doc)
            # None: nada a mudar, como num PDF que já é todo A4
            if resultado is not None:
                self._substituir(midia, resultado)
        return midia

    def unir(self, draft, midias, confirma=False):
        """Junta tudo na primeira mídia e apaga as demais."""
        primeira, *demais = midias
        unido, sumario = pymupdf.open(), []
        for midia in midias:
            with PdfDaMidia.abrir(midia) as doc:
                LimiteDoDraft.conferir_paginas(len(unido) + len(doc))
                if not confirma and PdfDaMidia.tem_camada_oculta(doc):
                    raise CamadaOculta(
                        f"{PdfDaMidia.nome(midia)} tem camada oculta, que ficará visível."
                    )
                sumario += [
                    [nivel, titulo, pagina + len(unido) if pagina > 0 else pagina]
                    for nivel, titulo, pagina in doc.get_toc()
                ]
                PdfDaMidia.levar_paginas(midia, doc, unido)
        Sumario.levar(sumario, unido)
        titulo = (draft.descricao or "").strip()
        unido.set_metadata({"title": titulo, "producer": "PortalCMJ"})
        primeira.sequencia = 1
        for midia in demais:
            midia.delete()
        # a troca do arquivo é o último passo: antes dela, tudo ainda pode ser desfeito
        self._substituir(primeira, unido, nome=self._nome_do_unido(titulo))

    @staticmethod
    def _nome_do_unido(titulo):
        # o título do draft, sem o que não pode haver em nome de arquivo
        nome = re.sub(r'[\\/:*?"<>|\s]+', " ", titulo).strip()[:120]
        return f"{nome or 'Draft'}.pdf"

    def decompor(self, midia):
        """Troca a mídia por uma para cada página. Devolve as novas."""
        with PdfDaMidia.abrir(midia) as doc:
            paginas = len(doc)
            if paginas == 1:
                return [midia]
            LimiteDoDraft.conferir_midias(midia.draft, paginas - 1)
            midia.draft.draftmidia_set.filter(sequencia__gt=midia.sequencia).update(
                sequencia=F("sequencia") + paginas - 1
            )
            novas = [self._pagina(midia, doc, i) for i in range(paginas)]
        midia.delete()
        return novas

    def _pagina(self, midia, doc, indice):
        base, _ = os.path.splitext(PdfDaMidia.nome(midia))
        nome = f"{base}-p{indice + 1:0>3}.pdf"
        with PdfDaMidia.uma_pagina(midia, doc, indice) as pagina:
            pagina.set_metadata({"title": nome, "producer": "PortalCMJ"})
            conteudo = pagina.tobytes(garbage=3, deflate=True)
        nova = DraftMidia(
            draft=midia.draft,
            sequencia=midia.sequencia + indice,
            arquivo=ContentFile(conteudo, name="pagina.pdf"),
            metadata=self._metadata(nome, 1),
        )
        nova.save()
        return nova

    def _substituir(self, midia, doc, nome=None):
        with TrocaDeArquivo(midia) as troca:
            with PdfDaMidia.erros_com_o_nome(midia):
                doc.save(troca.novo, garbage=PdfDaMidia.limpeza(doc), deflate=True)
            midia.metadata = self._metadata(nome or PdfDaMidia.nome(midia), len(doc))
            midia.save(update_fields=["metadata", "sequencia"])
            troca.aplicar()

    @staticmethod
    def _metadata(nome, paginas):
        return {
            "uploadedfile": {"name": nome, "paginas": paginas},
            "ocrmypdf": {"pdfa": DraftMidia.METADATA_PDFA_NONE},
        }


class ZipDoDraft:
    """Os arquivos do draft num zip, com nomes que não se repetem.

    O que não está em disco fica de fora e é relacionado num texto dentro do zip.
    """

    AUSENTES = "arquivos que faltaram.txt"

    def gravar(self, draft, destino):
        usados, ausentes = set(), []
        with zipfile.ZipFile(destino, "w") as arquivo:
            for midia in draft.draftmidia_set.all():
                nome = os.path.basename(PdfDaMidia.nome(midia))
                try:
                    caminho = Path(midia.arquivo.path)
                    if not caminho.is_file():
                        raise FileNotFoundError(caminho)
                except (OSError, ValueError):
                    ausentes.append(nome)
                    continue
                arquivo.write(caminho, self._sem_repetir(nome, usados))
            if ausentes:
                arquivo.writestr(self.AUSENTES, "\n".join(ausentes) + "\n")

    @staticmethod
    def _sem_repetir(nome, usados):
        base, extensao = os.path.splitext(nome)
        candidato, vez = nome, 1
        # sem diferenciar maiúsculas, como o Windows ao extrair
        while candidato.lower() in usados:
            vez += 1
            candidato = f"{base} ({vez}){extensao}"
        usados.add(candidato.lower())
        return candidato
