"""Identificação manual dos falantes de um vídeo (seção 6.2 e 6.3)."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .contexto import CatalogoDeParlamentares, NormalizadorDeTexto
from .modelos import Fala, VideoProcessado
from .persistencia import ArquivoJson
from .sincronizacao import TabelaDeSincronizacao
from .sugestoes import Sugestao
from .tempo import FormatadorDeTempo
from .vozes import BaseDeVozes, Pessoa


@dataclass(frozen=True)
class NomeConfirmado:
    pessoa_id: str
    nome: str


@dataclass
class MapaDeIdentificacao:
    """Decisões do usuário sobre os falantes de um vídeo (Entity).

    - ``juncoes``: falante → falante em que ele foi juntado;
    - ``correcoes``: índice da fala → falante correto ("separar" um trecho);
    - ``nomes``: falante → pessoa confirmada;
    - ``sem_nome``: falantes revistos e deixados sem nome.
    """

    vid: str
    juncoes: dict[str, str] = field(default_factory=dict)
    correcoes: dict[int, str] = field(default_factory=dict)
    nomes: dict[str, NomeConfirmado] = field(default_factory=dict)
    sem_nome: set[str] = field(default_factory=set)

    def resolver(self, falante: str) -> str:
        vistos = set()
        while falante in self.juncoes and falante not in vistos:
            vistos.add(falante)
            falante = self.juncoes[falante]
        return falante

    def falante_da_fala(self, fala: Fala) -> str:
        return self.resolver(self.correcoes.get(fala.indice, fala.falante))

    def juntados_em(self, falante: str) -> list[str]:
        return [f for f in self.juncoes if self.resolver(f) == falante]

    def nome_de(self, falante: str) -> NomeConfirmado | None:
        return self.nomes.get(self.resolver(falante))

    def aplicar(self, video: VideoProcessado) -> VideoProcessado:
        """Falas com o falante corrigido (junções e trechos movidos)."""
        falas = tuple(f.com_falante(self.falante_da_fala(f)) for f in video.falas)
        return VideoProcessado(video.vid, falas, video.diarizacao)

    def para_dict(self) -> dict:
        return {
            "vid": self.vid,
            "juncoes": self.juncoes,
            "correcoes": {str(k): v for k, v in self.correcoes.items()},
            "nomes": {
                k: {"pessoa_id": v.pessoa_id, "nome": v.nome}
                for k, v in self.nomes.items()
            },
            "sem_nome": sorted(self.sem_nome),
        }

    @classmethod
    def de_dict(cls, dados: dict) -> "MapaDeIdentificacao":
        return cls(
            vid=dados["vid"],
            juncoes=dict(dados.get("juncoes", {})),
            correcoes={int(k): v for k, v in dados.get("correcoes", {}).items()},
            nomes={k: NomeConfirmado(**v) for k, v in dados.get("nomes", {}).items()},
            sem_nome=set(dados.get("sem_nome", [])),
        )


class RepositorioDeIdentificacao:
    def __init__(self, caminho: Path, arquivo: ArquivoJson):
        self.caminho = caminho
        self.arquivo = arquivo

    def obter(self, vid: str) -> MapaDeIdentificacao:
        if self.caminho.exists():
            return MapaDeIdentificacao.de_dict(self.arquivo.ler(self.caminho))
        return MapaDeIdentificacao(vid)

    def gravar(self, mapa: MapaDeIdentificacao) -> None:
        self.arquivo.gravar(self.caminho, mapa.para_dict())


class RegistradorDeIdentificacao:
    """Aplica as decisões no mapa e alimenta a base de vozes (aprendizado).

    Com ``gravar_biometria`` falso, nenhum embedding é gravado: a identificação
    fica só no mapa do vídeo.
    """

    def __init__(
        self,
        base: BaseDeVozes,
        repositorio: RepositorioDeIdentificacao,
        gravar_biometria: bool = True,
    ):
        self.base = base
        self.repositorio = repositorio
        self.gravar_biometria = gravar_biometria

    def confirmar(
        self,
        mapa: MapaDeIdentificacao,
        video: VideoProcessado,
        falante: str,
        pessoa: Pessoa,
    ) -> None:
        mapa.nomes[falante] = NomeConfirmado(pessoa.id, pessoa.nome)
        mapa.sem_nome.discard(falante)
        for origem in [falante, *mapa.juntados_em(falante)]:
            self._gravar_amostra(video, origem, pessoa.id)
        self.repositorio.gravar(mapa)

    def deixar_sem_nome(
        self, mapa: MapaDeIdentificacao, video: VideoProcessado, falante: str
    ) -> None:
        mapa.nomes.pop(falante, None)
        mapa.sem_nome.add(falante)
        for origem in [falante, *mapa.juntados_em(falante)]:
            self.base.remover_amostras(video.vid, origem)
        self.repositorio.gravar(mapa)

    def juntar(
        self, mapa: MapaDeIdentificacao, video: VideoProcessado, falante: str, alvo: str
    ) -> None:
        alvo = mapa.resolver(alvo)
        if alvo == mapa.resolver(falante):
            raise ValueError("Um falante não pode ser juntado nele mesmo.")
        movidos = [falante, *mapa.juntados_em(falante)]
        mapa.juncoes[falante] = alvo
        mapa.nomes.pop(falante, None)
        mapa.sem_nome.discard(falante)
        nome = mapa.nomes.get(alvo)
        for origem in movidos:
            if nome:
                self._gravar_amostra(video, origem, nome.pessoa_id)
            else:
                self.base.remover_amostras(video.vid, origem)
        self.repositorio.gravar(mapa)

    def mover_fala(self, mapa: MapaDeIdentificacao, indice: int, falante: str) -> None:
        mapa.correcoes[indice] = falante
        self.repositorio.gravar(mapa)

    def _gravar_amostra(
        self, video: VideoProcessado, falante: str, pessoa_id: str
    ) -> None:
        vetor = video.diarizacao.embeddings.get(falante)
        if not self.gravar_biometria or vetor is None:
            return
        self.base.gravar_amostra(
            pessoa_id, video.vid, falante, video.diarizacao.modelo, np.asarray(vetor)
        )


class SeletorDeTrechos:
    """Escolhe trechos representativos: as falas mais longas, em ordem de tempo."""

    def __init__(self, quantidade: int = 4):
        self.quantidade = quantidade

    def selecionar(self, falas: list[Fala], pagina: int = 0) -> list[Fala]:
        longas = sorted(falas, key=lambda f: -f.duracao)
        inicio = pagina * self.quantidade
        return sorted(longas[inicio : inicio + self.quantidade], key=lambda f: f.inicio)


class IdentificacaoInterativa:
    """CLI que percorre cada "Pessoa N" com trechos e sugestões.

    ``entrada`` e ``saida`` são injetadas (``input`` e ``print`` no terminal),
    para que a conversa possa ser testada com um roteiro.
    """

    AJUDA = (
        "  <número>        escolhe a sugestão ou o resultado da busca\n"
        "  Enter           aceita a sugestão marcada, se houver\n"
        "  p <termo>       busca parlamentar ou pessoa já cadastrada\n"
        "  n <nome>        cadastra pessoa avulsa (convidado, servidor...)\n"
        "  j <N>           junta este falante na Pessoa N\n"
        "  t <fala> <N>    move a fala de índice <fala> para a Pessoa N ('novo' cria um falante)\n"
        "  m               mostra mais trechos\n"
        "  s               deixa sem nome\n"
        "  pular           passa para o próximo sem decidir\n"
        "  q               grava e sai"
    )

    def __init__(
        self,
        registrador: RegistradorDeIdentificacao,
        catalogo: CatalogoDeParlamentares,
        normalizador: NormalizadorDeTexto,
        seletor: SeletorDeTrechos,
        formatador: FormatadorDeTempo,
        entrada: Callable[[str], str],
        saida: Callable[[str], None],
    ):
        self.registrador = registrador
        self.base = registrador.base
        self.catalogo = catalogo
        self.normalizador = normalizador
        self.seletor = seletor
        self.formatador = formatador
        self.entrada = entrada
        self.saida = saida

    def executar(
        self,
        video: VideoProcessado,
        mapa: MapaDeIdentificacao,
        tabela: TabelaDeSincronizacao,
        sugestoes: dict[str, list[Sugestao]],
        revisar: bool = False,
    ) -> MapaDeIdentificacao:
        self.saida(self.AJUDA)
        pendentes = [
            f
            for f in mapa.aplicar(video).falantes
            if revisar or (f not in mapa.nomes and f not in mapa.sem_nome)
        ]
        for falante in pendentes:
            if mapa.resolver(falante) != falante:
                continue  # já juntado em outro durante esta rodada
            if not self._identificar(
                video, mapa, tabela, falante, sugestoes.get(falante, [])
            ):
                break
        return mapa

    # ------------------------------------------------------------------

    def _identificar(self, video, mapa, tabela, falante, sugestoes) -> bool:
        """Conversa sobre um falante. Devolve False quando o usuário sai."""
        pagina = 0
        opcoes: list = list(sugestoes)
        self._mostrar(video, mapa, tabela, falante, sugestoes, pagina)
        while True:
            resposta = self.entrada(f"{falante}> ").strip()
            comando, _, argumento = resposta.partition(" ")
            argumento = argumento.strip()
            try:
                if resposta == "":
                    marcada = next((s for s in sugestoes if s.marcada), None)
                    if marcada:
                        return self._confirmar_sugestao(video, mapa, falante, marcada)
                    self.saida("Nenhuma sugestão marcada. Digite um comando.")
                elif resposta.isdigit():
                    escolha = int(resposta) - 1
                    if 0 <= escolha < len(opcoes):
                        return self._confirmar_opcao(
                            video, mapa, falante, opcoes[escolha]
                        )
                    self.saida("Número fora da lista.")
                elif comando == "p" and argumento:
                    opcoes = self._buscar(argumento)
                elif comando == "n" and argumento:
                    pessoa = self.base.criar_avulsa(argumento)
                    self.registrador.confirmar(mapa, video, falante, pessoa)
                    self.saida(f"{falante} = {pessoa.nome} (nova pessoa)")
                    return True
                elif comando == "j" and argumento:
                    alvo = self._rotulo(argumento)
                    self.registrador.juntar(mapa, video, falante, alvo)
                    self.saida(f"{falante} juntado em {mapa.resolver(alvo)}")
                    return True
                elif comando == "t" and argumento:
                    self._mover(video, mapa, argumento)
                elif comando == "m":
                    pagina += 1
                    self._mostrar(video, mapa, tabela, falante, sugestoes, pagina)
                elif comando == "s":
                    self.registrador.deixar_sem_nome(mapa, video, falante)
                    return True
                elif comando == "pular":
                    return True
                elif comando == "q":
                    return False
                else:
                    self.saida(self.AJUDA)
            except ValueError as erro:
                self.saida(f"Erro: {erro}")

    def _mostrar(self, video, mapa, tabela, falante, sugestoes, pagina) -> None:
        corrigido = mapa.aplicar(video)
        falas = corrigido.falas_de(falante)
        total = self.formatador.duracao(corrigido.tempo_de_fala(falante))
        juntados = mapa.juntados_em(falante)
        extra = f" (inclui {', '.join(juntados)})" if juntados else ""
        self.saida(f"\n=== {falante}{extra}: {len(falas)} falas, {total} ===")
        trechos = self.seletor.selecionar(falas, pagina)
        if not trechos:
            self.saida("  (sem mais trechos)")
        for fala in trechos:
            tempo = tabela.para_youtube(fala.inicio)
            quando = (
                self.formatador.hms(tempo) if tempo is not None else "fora do vídeo"
            )
            link = (
                f"  https://youtu.be/{video.vid}?t={int(tempo)}"
                if tempo is not None
                else ""
            )
            texto = fala.texto if len(fala.texto) <= 220 else fala.texto[:217] + "..."
            self.saida(f"  [{quando}] (fala {fala.indice}) {texto}{link}")
        if sugestoes:
            self.saida("Sugestões:")
            for i, sugestao in enumerate(sugestoes, 1):
                marca = "  [marcada]" if sugestao.marcada else ""
                self.saida(f"  {i}) {sugestao.nome}: {sugestao.detalhe}{marca}")
        else:
            self.saida("Sem sugestões.")

    def _buscar(self, termo: str) -> list:
        opcoes: list = []
        ja = set()
        for pessoa in self.base.buscar(termo):
            opcoes.append(pessoa)
            if pessoa.parlamentar_id is not None:
                ja.add(pessoa.parlamentar_id)
        for parlamentar in self.catalogo.buscar(termo, self.normalizador):
            if parlamentar.id not in ja:
                opcoes.append(parlamentar)
        if not opcoes:
            self.saida("Nada encontrado.")
        for i, opcao in enumerate(opcoes, 1):
            if isinstance(opcao, Pessoa):
                self.saida(f"  {i}) {opcao.nome} ({opcao.tipo}, já na base)")
            else:
                ativo = "ativo" if opcao.ativo else "inativo"
                self.saida(f"  {i}) {opcao.nome_parlamentar} (parlamentar {ativo})")
        return opcoes

    def _confirmar_sugestao(self, video, mapa, falante, sugestao: Sugestao) -> bool:
        pessoa = self.base.pessoa(sugestao.pessoa_id)
        if pessoa is None and sugestao.parlamentar_id is not None:
            pessoa = self.base.garantir_parlamentar(
                sugestao.parlamentar_id, sugestao.nome
            )
        if pessoa is None:
            raise ValueError(f"Pessoa {sugestao.pessoa_id} não está na base.")
        self.registrador.confirmar(mapa, video, falante, pessoa)
        self.saida(f"{falante} = {pessoa.nome}")
        return True

    def _confirmar_opcao(self, video, mapa, falante, opcao) -> bool:
        if isinstance(opcao, Sugestao):
            return self._confirmar_sugestao(video, mapa, falante, opcao)
        if isinstance(opcao, Pessoa):
            pessoa = opcao
        else:
            pessoa = self.base.garantir_parlamentar(opcao.id, opcao.nome_parlamentar)
        self.registrador.confirmar(mapa, video, falante, pessoa)
        self.saida(f"{falante} = {pessoa.nome}")
        return True

    def _mover(self, video, mapa, argumento: str) -> None:
        partes = argumento.split()
        if len(partes) != 2 or not partes[0].isdigit():
            raise ValueError("use: t <índice da fala> <N|novo>")
        indice = int(partes[0])
        if not any(f.indice == indice for f in video.falas):
            raise ValueError(f"fala {indice} não existe")
        destino = (
            self._novo_rotulo(video, mapa)
            if partes[1] == "novo"
            else self._rotulo(partes[1])
        )
        self.registrador.mover_fala(mapa, indice, destino)
        self.saida(f"fala {indice} agora é de {destino}")

    def _rotulo(self, texto: str) -> str:
        numero = texto.strip().split()[-1]
        if not numero.isdigit():
            raise ValueError(f"falante inválido: {texto}")
        return f"Pessoa {int(numero)}"

    def _novo_rotulo(self, video, mapa) -> str:
        existentes = {f.falante for f in video.falas} | set(mapa.correcoes.values())
        numeros = [int(r.split()[-1]) for r in existentes if r.split()[-1].isdigit()]
        return f"Pessoa {max(numeros, default=0) + 1}"


class AvaliadorDeSugestoes:
    """Compara as sugestões gravadas antes da identificação com os nomes confirmados."""

    def avaliar(
        self, sugestoes: dict[str, list[Sugestao]], mapa: MapaDeIdentificacao
    ) -> dict:
        confirmados = {f: n for f, n in mapa.nomes.items()}
        for juntado in mapa.juncoes:
            nome = mapa.nome_de(juntado)
            if nome:
                confirmados[juntado] = nome
        resultado = {
            "falantes_confirmados": len(confirmados),
            "com_sugestao_de_voz": 0,
            "voz_primeira_certa": 0,
            "voz_entre_as_tres": 0,
            "marcadas_certas": 0,
            "marcadas_erradas": 0,
            "qualquer_primeira_certa": 0,
            "detalhes": [],
        }
        for falante, nome in sorted(confirmados.items()):
            lista = sugestoes.get(falante, [])
            voz = [s for s in lista if "voz" in s.origem.split("+")]
            primeira_voz = voz[0].pessoa_id if voz else None
            if voz:
                resultado["com_sugestao_de_voz"] += 1
            if primeira_voz == nome.pessoa_id:
                resultado["voz_primeira_certa"] += 1
            if nome.pessoa_id in [s.pessoa_id for s in voz[:3]]:
                resultado["voz_entre_as_tres"] += 1
            if lista and lista[0].pessoa_id == nome.pessoa_id:
                resultado["qualquer_primeira_certa"] += 1
            for s in lista:
                if s.marcada:
                    chave = (
                        "marcadas_certas"
                        if s.pessoa_id == nome.pessoa_id
                        else "marcadas_erradas"
                    )
                    resultado[chave] += 1
            resultado["detalhes"].append(
                {
                    "falante": falante,
                    "confirmado": nome.nome,
                    "primeira_sugestao": lista[0].nome if lista else None,
                    "pontuacao": lista[0].pontuacao if lista else None,
                }
            )
        return resultado
