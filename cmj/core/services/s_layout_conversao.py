"""Conversão dos layouts do legado (versões 1 e 2) para a version 3 do CRUD gerado.

O CRUD do legado lê os campos de cada tela de ``_templates/v2018/<app_label>/layouts.yaml``
(``sapl/crispy_layout_mixin.py``); o CRUD gerado do v8 lê a version 3, um arquivo por model,
em ``_templates/v8/yamls/<app_label>/<model_name>_layout.yaml`` (docs/specs/crud/layout.md).
Este módulo gera o rascunho da version 3, para revisão humana.

Cada peça tem um papel, nomeado pelo padrão de projeto que ela segue:

- ``LeitorDeLayoutLegado`` (Repository): as chaves do ``layouts.yaml`` de um app, com o corpo
  e a versão de cada uma.
- ``ConversorDeLayout`` (Adapter): o corpo de uma chave das versões 1 e 2 vira o diagrama da
  version 3, conferido pelo ``LayoutParser`` do ``autocrud``.
- ``EscritorDeLayout`` (Builder): o texto do arquivo da version 3 de um model, view a view.
- ``RelatorioDeConversao`` (Value Object): os avisos da conversão e o que pede revisão
  humana, por ``Categoria``.
- ``LugarNoYaml``, ``ChaveDeMapa`` e ``ItemDeLista`` (Template Method): a conferência de que
  o YAML lê de volta, no lugar em que foi escrito, o texto que o escritor escreveu.
- ``RenderizacaoDeTemplate`` (Adapter): o texto de um template do Django renderizado, com que
  o escritor confere a legenda no ``{% trans %}``.

A leitura do CRUD do legado de um model fica em ``s_layout_conversao_crud.py``; a conversão
do model inteiro (as telas, a tabela, a busca e o que sai do rascunho), em
``s_layout_conversao_model.py``; e a gravação dos rascunhos de um app, em
``s_layout_conversao_lote.py``.
"""

import re
from dataclasses import dataclass, replace
from enum import Enum

import yaml
from django.template import TemplateSyntaxError, engines

from autocrud.layouts import GRID, Cell, LayoutParser, LayoutPath, Row
from sapl.crispy_layout_mixin import read_yaml_from_file


class Categoria(Enum):
    """Enumeração: as categorias do relatório, na ordem em que ele as mostra. O valor é o
    título da categoria na saída em texto."""

    CONVERSAO = "conversão do diagrama"
    CRUD = "CRUD do legado"
    CHAVE_AUSENTE = "chave que o layouts.yaml não tem"
    SEM_LAYOUT = "view com layout_key vazio (form com layout crispy no __init__)"
    DINAMICO = "atributo calculado na requisição"
    RECUSADO = "campo tirado do rascunho"
    EXIBICAO = "função de exibição"
    TABELA = "coluna da tabela"
    BUSCA = "busca"
    HOOK = "métodos hook_* das views do legado"
    TEMPLATE = "template próprio"
    FILTERSET = "filterset_class"
    FORM = "form próprio com campos fora do layout"
    CHAVE_SEM_USO = (
        "chave do layouts.yaml que nenhuma view das rotas declara (pode ser lida em "
        "tempo de execução ou por outro código)"
    )


@dataclass(frozen=True)
class RelatorioDeConversao:
    """Value Object: o que a conversão deixa para a revisão humana.

    ``avisos`` são os da conversão do diagrama: cada um diz onde, no layout do legado, o
    ``ConversorDeLayout`` decidiu algo que a revisão precisa conferir. ``revisoes`` são os
    pares ``(categoria, texto)`` do que a conversão do model inteiro achou fora do diagrama:
    cada ``Categoria`` é um tipo de pendência.
    """

    avisos: tuple = ()
    revisoes: tuple = ()

    RECUO = "  "
    SEM_PENDENCIA = "nada a revisar"

    def com(self, categoria, texto):
        """O relatório com mais uma pendência da categoria."""
        return replace(self, revisoes=(*self.revisoes, (categoria, texto)))

    def da_categoria(self, categoria):
        """Os textos de uma categoria, na ordem em que foram anotados."""
        if categoria is Categoria.CONVERSAO:
            return self.avisos
        return tuple(texto for anotada, texto in self.revisoes if anotada is categoria)

    def por_categoria(self):
        """``{categoria: textos}`` das categorias que têm algo, na ordem do relatório."""
        todas = ((categoria, self.da_categoria(categoria)) for categoria in Categoria)
        return {categoria: textos for categoria, textos in todas if textos}

    def contagem(self):
        """``{categoria: quantidade}`` das categorias que têm algo."""
        return {
            categoria: len(textos) for categoria, textos in self.por_categoria().items()
        }

    def texto(self, recuo=""):
        """A saída legível: cada categoria com a quantidade e os seus textos."""
        linhas = []
        for categoria, textos in self.por_categoria().items():
            linhas.append(f"{recuo}{categoria.value} ({len(textos)}):")
            linhas.extend(f"{recuo}{self.RECUO}- {texto}" for texto in textos)
        return "\n".join(linhas) if linhas else f"{recuo}{self.SEM_PENDENCIA}"


class LeitorDeLayoutLegado:
    """Repository: as chaves do ``layouts.yaml`` de um app do legado
    (``_templates/v2018/<app_label>/layouts.yaml``), lido uma vez por app.

    A ``leitura`` recebe o nome do arquivo e devolve o conteúdo dele. A padrão é a do legado
    (``read_yaml_from_file``): acha o arquivo pelo carregador de templates, o renderiza e o
    lê como YAML. Ao contrário do ``read_layout_from_yaml``, o erro de leitura não vira layout
    vazio: chega a quem pediu.
    """

    MODELO_DO_NOME = "{app_label}/layouts.yaml"
    VERSAO_PADRAO = 1

    def __init__(self, leitura=read_yaml_from_file):
        self.leitura = leitura
        self.conteudos = {}

    def nome(self, app_label):
        """O nome do arquivo do app, como o carregador de templates o acha."""
        return self.MODELO_DO_NOME.format(app_label=app_label)

    def chaves(self, app_label):
        """As chaves do arquivo do app, na ordem em que estão escritas."""
        return tuple(self.conteudo(app_label))

    def ler(self, app_label, chave):
        """``(corpo, versão)`` da chave: o corpo sem a ``version``, e a versão 1 quando a
        chave não a escreve."""
        conteudo = self.conteudo(app_label)
        if chave not in conteudo:
            raise KeyError(f"{self.nome(app_label)} não tem a chave {chave}")
        corpo = conteudo[chave]
        if not isinstance(corpo, dict):
            raise ValueError(
                f"{self.nome(app_label)}, {chave}: esperava um mapa, "
                f"achou {type(corpo).__name__}"
            )
        corpo = dict(corpo)
        versao = corpo.pop("version", self.VERSAO_PADRAO)
        return corpo, versao

    def conteudo(self, app_label):
        if app_label not in self.conteudos:
            self.conteudos[app_label] = self.carregar(app_label)
        return self.conteudos[app_label]

    def carregar(self, app_label):
        conteudo = self.leitura(self.nome(app_label))
        if conteudo is None:
            return {}
        if not isinstance(conteudo, dict):
            raise ValueError(
                f"{self.nome(app_label)}: esperava um mapa de chaves, "
                f"achou {type(conteudo).__name__}"
            )
        return conteudo


class ConversorDeLayout:
    """Adapter: converte o corpo de uma chave do legado, das versões 1 e 2, no diagrama da
    version 3 (CRUD-LAY-008).

    Monta a estrutura crua da version 3, a mesma que o YAML do arquivo daria, e a entrega ao
    ``LayoutParser`` do ``autocrud``: o diagrama que sai é o que o CRUD gerado leria, e um
    rascunho fora do formato interrompe a conversão com o erro do parser.

    - Version 1 (legenda → linhas): um grupo de largura 12, um fieldset por legenda e, em
      cada fieldset, uma coluna de largura 12 com as linhas.
    - Version 2 (grupo → legenda → coluna → linhas): grupo e coluna são classes CSS. A
      largura sai da classe ``col-N``, ``col-sm-N``, ``col-md-N``, ``col-lg-N`` ou
      ``col-xl-N``, e as outras palavras da chave, como o número que diferencia chaves
      repetidas (``col-12 1``), ficam depois dela (``12 1``).

    As células passam como estão. As decisões que a revisão confere viram avisos no
    relatório:

    - classe sem largura reconhecível (fica 12);
    - classe com mais de uma largura, como ``col-12 col-md-6`` (fica a primeira, e as outras
      ficam na chave, sem efeito);
    - palavra da classe que não é largura nem o número que diferencia chaves repetidas, como
      ``offset-md-3`` (fica na chave, e a version 3 não a desenha);
    - chave que repetiria outra do mesmo nível depois de convertida (ganha um número);
    - largura de célula fora de 1 a 12, como ``materia:0`` ou ``modalidade:col`` (a célula
      fica sem largura, e o aviso diz a largura que a linha dá a ela);
    - linha que soma mais de 12: a version 3 dá no mínimo 1 a cada célula sem largura
      (``Row.spans``), e o legado dava só o que sobrava da linha, que podia ser 0.

    Os avisos se acumulam numa lista passada de método a método (Collecting Parameter).
    """

    CLASSE_COM_LARGURA = re.compile(r"col-(?:(?:sm|md|lg|xl)-)?(\d+)")

    def __init__(self, parser=None):
        """``parser`` é o Interpreter da version 3; o padrão é o ``LayoutParser`` do
        ``autocrud``. O conversor usa cinco métodos dele, e o parser substituto precisa dos
        cinco: ``diagram`` (o diagrama da estrutura crua), ``mapping``, ``sequence`` e
        ``words`` (a conferência de que o trecho é mapa, lista ou linha, com o erro que cita
        o caminho) e ``is_width`` (se o texto é uma largura de 1 a 12). São a gramática e as
        mensagens de quem vai ler o rascunho; por isso o erro de um ``layouts.yaml`` do
        legado fora do formato sai com o prefixo do ``autocrud``."""
        self.parser = parser or LayoutParser()

    def converter(self, corpo, versao, chave, origem="layouts.yaml"):
        """``(diagrama, relatório)`` do corpo de uma chave, já sem a ``version``. A chave e
        a origem (o arquivo do legado) situam os avisos e os erros."""
        caminho = LayoutPath(origem).child(chave)
        avisos = []
        if versao == 1:
            cru = self.cru_da_versao_1(corpo, caminho, avisos)
        elif versao == 2:
            cru = self.cru_da_versao_2(corpo, caminho, avisos)
        else:
            raise caminho.error(f"version {versao!r}; o conversor lê as versões 1 e 2")
        return self.parser.diagram(cru, caminho), RelatorioDeConversao(tuple(avisos))

    def cru_da_versao_1(self, corpo, caminho, avisos):
        largura = str(GRID)
        fieldsets = {
            legenda: {largura: self.linhas(linhas, caminho.child(legenda), avisos)}
            for legenda, linhas in self.parser.mapping(corpo, caminho).items()
        }
        return {largura: fieldsets} if fieldsets else {}

    def cru_da_versao_2(self, corpo, caminho, avisos):
        grupos = {}
        for classe, fieldsets in self.parser.mapping(corpo, caminho).items():
            no_grupo = caminho.child(classe)
            chave = self.chave_da_classe(classe, grupos, no_grupo, avisos)
            grupos[chave] = {
                legenda: self.colunas(colunas, no_grupo.child(legenda), avisos)
                for legenda, colunas in self.parser.mapping(fieldsets, no_grupo).items()
            }
        return grupos

    def colunas(self, corpo, caminho, avisos):
        colunas = {}
        for classe, linhas in self.parser.mapping(corpo, caminho).items():
            na_coluna = caminho.child(classe)
            chave = self.chave_da_classe(classe, colunas, na_coluna, avisos)
            colunas[chave] = self.linhas(linhas, na_coluna, avisos)
        return colunas

    def linhas(self, linhas, caminho, avisos):
        return [
            self.linha(linha, caminho, avisos)
            for linha in self.parser.sequence(linhas, caminho)
        ]

    def linha(self, linha, caminho, avisos):
        """A linha da version 3: as células como estão, menos a largura que a version 3 não
        aceita. A largura que cada célula recebe é a que o ``Row`` do ``autocrud`` dá.
        """
        escritas = self.parser.words(linha, caminho)
        larguras = [self.largura_da_celula(texto) for texto in escritas]
        recebidas = Row(
            children=tuple(
                Cell(name=texto, width=largura)
                for texto, largura in zip(escritas, larguras)
            )
        ).spans()
        celulas, sem_largura = [], []
        for texto, largura, recebida in zip(escritas, larguras, recebidas):
            nome, _, escrita = texto.partition(":")
            if largura is None:
                sem_largura.append(nome)
            if largura is None and escrita:
                avisos.append(
                    f"{self.lugar(caminho)}: a largura da célula {texto!r} não é um "
                    f"número de 1 a {GRID}; a célula fica sem largura e, na linha "
                    f"{str(linha)!r}, recebe {recebida}"
                )
                texto = nome
            celulas.append(texto)
        if sum(recebidas) > GRID:
            avisos.append(
                self.aviso_de_linha_cheia(linha, recebidas, sem_largura, caminho)
            )
        return " ".join(celulas)

    def largura_da_celula(self, texto):
        """A largura escrita na célula (``nome:N``), ou ``None`` quando a célula não a tem
        ou a version 3 não a aceita."""
        escrita = texto.partition(":")[2]
        return int(escrita) if self.parser.is_width(escrita) else None

    def aviso_de_linha_cheia(self, linha, recebidas, sem_largura, caminho):
        aviso = (
            f"{self.lugar(caminho)}: a linha {str(linha)!r} soma {sum(recebidas)}, mais "
            f"que {GRID}"
        )
        if sem_largura:
            aviso += (
                f"; cada célula sem largura ({', '.join(sem_largura)}) fica com 1, o "
                "mínimo da version 3"
            )
        return aviso

    def chave_da_classe(self, classe, existentes, caminho, avisos):
        """A chave da version 3 para a classe CSS de um grupo ou de uma coluna: a largura,
        seguida das outras palavras da classe."""
        palavras = str(classe).split()
        com_largura = [palavra for palavra in palavras if self.largura(palavra)]
        if com_largura:
            largura = self.largura(com_largura[0])
            resto = list(palavras)
            resto.remove(com_largura[0])
            self.avisos_do_resto(classe, com_largura, resto, caminho, avisos)
        else:
            largura, resto = str(GRID), palavras
            avisos.append(
                f"{self.lugar(caminho)}: a classe {str(classe)!r} não tem largura "
                f"reconhecível; a largura fica {GRID}"
            )
        return self.chave_unica(
            " ".join((largura, *resto)), existentes, caminho, avisos
        )

    def avisos_do_resto(self, classe, com_largura, resto, caminho, avisos):
        """O que sobra na chave depois da largura e muda o desenho no legado: outra classe
        de largura, ou palavra que não é o número que diferencia chaves repetidas."""
        if len(com_largura) > 1:
            avisos.append(
                f"{self.lugar(caminho)}: a classe {str(classe)!r} tem mais de uma largura "
                f"({', '.join(com_largura)}); a largura fica {self.largura(com_largura[0])}"
                ", a da primeira, e as outras ficam na chave, sem efeito"
            )
        outras = [
            palavra
            for palavra in resto
            if not palavra.isdigit() and not self.largura(palavra)
        ]
        if outras:
            avisos.append(
                f"{self.lugar(caminho)}: a classe {str(classe)!r} tem palavras que não "
                f"são largura nem número ({', '.join(outras)}); ficam na chave, e a "
                "version 3 não as desenha"
            )

    def largura(self, palavra):
        """A largura escrita na classe ``col-N`` ou ``col-<tamanho>-N``, ou ``None``."""
        achada = self.CLASSE_COM_LARGURA.fullmatch(palavra)
        if achada and self.parser.is_width(achada.group(1)):
            return str(int(achada.group(1)))
        return None

    def chave_unica(self, chave, existentes, caminho, avisos):
        """A chave convertida, com um número no fim se ela repetiria outra do mesmo nível:
        o mapa guardaria só a última, e a outra coluna sumiria."""
        if chave not in existentes:
            return chave
        numero = 2
        while f"{chave} {numero}" in existentes:
            numero += 1
        unica = f"{chave} {numero}"
        avisos.append(
            f"{self.lugar(caminho)}: a chave convertida {chave!r} repetiria outra do mesmo "
            f"nível; ficou {unica!r}"
        )
        return unica

    @staticmethod
    def lugar(caminho):
        return ", ".join((caminho.file, " > ".join(caminho.keys)))


class LugarNoYaml:
    """Template Method: um lugar do arquivo da version 3 em que um texto é escrito numa
    linha só. Confere se o YAML, lendo o que foi escrito nesse lugar, devolve o texto: é o
    que acha a quebra de linha (também as do Unicode), o caractere que o YAML recusa e a
    chave longa demais, que a leitura do texto sozinho não acha. As subclasses dizem o
    documento que põe o escrito no lugar e o que a leitura dele tem de dar."""

    RAIZ = "raiz"

    def le_igual(self, escrito, texto):
        """Se o YAML lê ``escrito``, neste lugar, como ``texto``: um texto, ou um número
        que o ``LayoutParser`` transforma de volta no mesmo texto."""
        try:
            lido = yaml.safe_load(self.documento(escrito))
        except yaml.YAMLError:
            return False
        if not isinstance(lido, dict) or list(lido) != [self.RAIZ]:
            return False
        achados = self.achados(lido[self.RAIZ])
        if achados is None or len(achados) != 1:
            return False
        achado = achados[0]
        return (
            isinstance(achado, (str, int))
            and not isinstance(achado, bool)
            and str(achado) == texto
        )

    def documento(self, escrito):
        raise NotImplementedError

    def achados(self, lido):
        """Os escalares lidos no lugar, ou ``None`` se a leitura deu outra estrutura."""
        raise NotImplementedError


class ChaveDeMapa(LugarNoYaml):
    """A chave de um mapa: a do model, a de grupo, a legenda e a de coluna."""

    VALOR = 0

    def documento(self, escrito):
        return f"{self.RAIZ}:\n  {escrito}: {self.VALOR}\n"

    def achados(self, lido):
        if not isinstance(lido, dict) or list(lido.values()) != [self.VALOR]:
            return None
        return list(lido)


class ItemDeLista(LugarNoYaml):
    """O item de uma lista: a linha de células de uma coluna."""

    def documento(self, escrito):
        return f"{self.RAIZ}:\n- {escrito}\n"

    def achados(self, lido):
        return lido if isinstance(lido, list) else None


class RenderizacaoDeTemplate:
    """Adapter: o texto de um template do Django renderizado sem contexto, no idioma ativo,
    como o ``LayoutFile`` do ``autocrud`` renderiza o arquivo de layout."""

    def __init__(self, engine=None):
        self.engine = engine

    def __call__(self, texto):
        engine = self.engine or engines["django"]
        return str(engine.from_string(texto).render())


class EscritorDeLayout:
    """Builder: monta, view a view, o texto do arquivo da version 3 de um model, no estilo de
    ``_templates/v8/yamls/core/trecho_layout.yaml``: o ``{% load i18n %}``, o comentário, a
    chave do model, ``version: 3`` e as chaves das views, na ordem do ``LayoutParser``.

    O texto, renderizado como template do Django e lido como YAML, volta ao mesmo diagrama
    pelo ``LayoutParser``. As legendas saem no ``{% trans %}``; as chaves de grupo e de coluna
    e as linhas saem como escalares do YAML, com aspas só quando o YAML leria outra coisa.
    A listagem (``ListView``) tem formato próprio: a ``busca``, que é um diagrama, e a
    ``tabela``, a lista das colunas, cada uma com os nomes das suas células; ela só é
    escrita com a parte que o escritor recebeu.

    O que não voltaria igual é recusado com ``ValueError``, e nada é escrito: delimitador de
    template em qualquer texto; legenda que o ``{% trans %}`` devolve diferente (a que tem
    tradução no idioma ativo, e a que tem barra invertida seguida de outra barra ou de
    apóstrofo, que o Django desfaz duas vezes); texto que o YAML não lê igual no lugar em
    que é escrito (quebra de linha, caractere de controle, chave longa demais); e chave
    repetida no mesmo nível, que o leitor do ``autocrud`` recusa.

    As colaboradoras vêm no construtor: a ``renderizacao`` (o texto de um template
    renderizado) e os lugares do YAML em que os textos são escritos, ``chave`` e ``item``.
    """

    VIEWS_DE_DIAGRAMA = ("DetailView", "CreateView", "UpdateView")
    VIEW_DA_LISTAGEM = "ListView"
    BUSCA, TABELA = LayoutParser.LIST_PARTS
    RECUO = "  "
    DELIMITADORES_DE_TEMPLATE = ("{%", "%}", "{{", "}}", "{#", "#}")
    CARGA_DO_TRANS = "{% load i18n %}"

    def __init__(
        self, app_label, nome_do_model, renderizacao=None, chave=None, item=None
    ):
        self.app_label = app_label
        self.nome_do_model = nome_do_model
        self.renderizacao = renderizacao or RenderizacaoDeTemplate()
        self.chave = chave or ChaveDeMapa()
        self.item = item or ItemDeLista()
        self.views = {}
        self.busca = None
        self.tabela = None

    def com_diagrama(self, view, diagrama):
        """Acrescenta o diagrama de uma view; devolve o próprio escritor."""
        if view not in self.VIEWS_DE_DIAGRAMA:
            raise ValueError(
                f"{view} não é view de diagrama; aceitas: "
                f"{', '.join(self.VIEWS_DE_DIAGRAMA)}"
            )
        self.views[view] = diagrama
        return self

    def com_busca(self, diagrama):
        """Acrescenta a busca da listagem, o diagrama do form de filtros; devolve o próprio
        escritor."""
        self.busca = diagrama
        return self

    def com_tabela(self, tabela):
        """Acrescenta a tabela da listagem (``Table`` do ``autocrud``); devolve o próprio
        escritor."""
        self.tabela = tabela
        return self

    def escrever(self):
        """O texto do arquivo, com as views na ordem do ``LayoutParser``."""
        self.sem_delimitador(self.app_label)
        linhas = [
            self.CARGA_DO_TRANS,
            "{% comment %}",
            f"  Layout version 3 do CRUD gerado (autocrud) do model "
            f"{self.app_label}.{self.nome_do_model}; um arquivo por model.",
            "  Formato em docs/specs/crud/layout.md.",
            "{% endcomment %}",
            f"{self.escalar(self.nome_do_model, self.chave)}:",
            f"{self.RECUO}version: {LayoutParser.VERSION}",
        ]
        for view in LayoutParser.VIEWS:
            if view == self.VIEW_DA_LISTAGEM:
                linhas.extend(self.linhas_da_listagem())
            elif view in self.views:
                linhas.extend(self.linhas_do_diagrama(view, self.views[view]))
        return "\n".join(linhas) + "\n"

    def linhas_da_listagem(self):
        """A ``ListView``, só com as partes recebidas: a ``busca`` e a ``tabela``."""
        if self.busca is None and self.tabela is None:
            return
        view = self.VIEW_DA_LISTAGEM
        yield f"{self.RECUO}{view}:"
        if self.busca is not None:
            yield from self.linhas_do_diagrama(
                self.BUSCA, self.busca, nivel=2, onde=f"{view} > {self.BUSCA}"
            )
        if self.tabela is not None:
            yield self.abertura(2, self.TABELA, self.tabela.children, vazio="[]")
            for coluna in self.tabela.children:
                yield self.linha_de_celulas(coluna, 2)

    def linhas_do_diagrama(self, nome, diagrama, nivel=1, onde=None):
        """As linhas de um diagrama sob a chave ``nome``, escrita no ``nivel`` de recuo;
        ``onde`` situa o erro de chave repetida."""
        onde = onde or nome
        self.sem_repeticao(
            (grupo.key for grupo in diagrama.children), f"chave de grupo em {onde}"
        )
        yield self.abertura(nivel, nome, diagrama.children)
        for grupo in diagrama.children:
            self.sem_repeticao(
                (fieldset.legend for fieldset in grupo.children),
                f"legenda no grupo {grupo.key!r} de {onde}",
            )
            chave = self.escalar(grupo.key, self.chave)
            yield self.abertura(nivel + 1, chave, grupo.children)
            for fieldset in grupo.children:
                self.sem_repeticao(
                    (coluna.key for coluna in fieldset.children),
                    f"chave de coluna no fieldset {fieldset.legend!r} de {onde}",
                )
                legenda = self.legenda(fieldset.legend)
                yield self.abertura(nivel + 2, legenda, fieldset.children)
                for coluna in fieldset.children:
                    chave = self.escalar(coluna.key, self.chave)
                    yield self.abertura(nivel + 3, chave, coluna.children, vazio="[]")
                    for linha in coluna.children:
                        yield self.linha_de_celulas(linha, nivel + 3)

    def linha_de_celulas(self, no, nivel):
        """O item da lista com as células de uma linha do diagrama ou de uma coluna da
        tabela, no recuo da chave da lista."""
        texto = " ".join(self.celula(celula) for celula in no.children)
        return f"{self.RECUO * nivel}- {self.escalar(texto, self.item)}"

    def abertura(self, nivel, chave, filhos, vazio="{}"):
        """A linha da chave; sem filhos, o valor vazio explícito, para que a leitura dê o
        nó vazio e não a parte do layout padrão."""
        return f"{self.RECUO * nivel}{chave}:" + ("" if filhos else f" {vazio}")

    @staticmethod
    def celula(celula):
        texto = celula.name
        if celula.display:
            texto += f"|{celula.display}"
        if celula.width:
            texto += f":{celula.width}"
        return texto

    def legenda(self, texto):
        """A legenda no ``{% trans %}``, com o apóstrofo e a barra escapados no literal do
        Django. Entre aspas duplas do YAML quando o texto puro não seria lido igual; a que
        nem assim é lida igual (tem aspas duplas, barra invertida ou quebra de linha) é
        recusada."""
        if not texto:
            return "''"
        self.sem_delimitador(texto)
        literal = texto.replace("\\", "\\\\").replace("'", "\\'")
        tag = f"{{% trans '{literal}' %}}"
        self.volta_pelo_trans(tag, texto)
        if self.chave.le_igual(texto, texto):
            return tag
        if self.chave.le_igual(f'"{texto}"', texto):
            return f'"{tag}"'
        raise ValueError(f"legenda que o escritor não sabe escrever: {texto!r}")

    def volta_pelo_trans(self, tag, texto):
        """O ``{% trans %}`` devolve outro texto quando a legenda tem tradução no idioma
        ativo e quando tem barra invertida seguida de outra barra ou de apóstrofo: o Django
        desfaz o escape do literal duas vezes."""
        try:
            renderizada = self.renderizacao(self.CARGA_DO_TRANS + tag)
        except TemplateSyntaxError as erro:
            raise ValueError(
                f"legenda que o {{% trans %}} não aceita: {texto!r} ({erro})"
            ) from erro
        if renderizada != texto:
            raise ValueError(
                f"legenda que o {{% trans %}} não devolve igual: {texto!r} voltaria "
                f"{renderizada!r}"
            )

    def escalar(self, texto, lugar):
        """O texto como escalar do YAML no lugar em que é escrito: puro quando o YAML o lê
        igual; senão, entre aspas simples."""
        self.sem_delimitador(texto)
        for escrito in (texto, "'" + texto.replace("'", "''") + "'"):
            if lugar.le_igual(escrito, texto):
                return escrito
        raise ValueError(f"texto que o escritor não sabe escrever: {texto!r}")

    def sem_delimitador(self, texto):
        """O arquivo é renderizado como template: um delimitador do Django no texto o
        quebraria."""
        if any(d in texto for d in self.DELIMITADORES_DE_TEMPLATE):
            raise ValueError(f"texto com delimitador de template do Django: {texto!r}")

    @staticmethod
    def sem_repeticao(chaves, onde):
        """O leitor do ``autocrud`` recusa a mesma chave duas vezes no mesmo mapa."""
        vistas = set()
        for chave in chaves:
            if chave in vistas:
                raise ValueError(f"{onde} repetida: {chave!r}")
            vistas.add(chave)
