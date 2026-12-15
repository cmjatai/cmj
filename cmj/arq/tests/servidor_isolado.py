"""O que a fumaça do perfil ``isolado`` põe em volta do portal: a estação de quem trabalha, a
fila do Celery em memória e um Solr de mentira (docs/specs/infra/perfis.md)."""

import json
import re
from collections import namedtuple
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

import pysolr
from django.test import Client


class Estacao(Client):
    """O navegador de uma estação: fala com o endereço do servidor por HTTPS, com o token do
    CSRF conferido, e cada pedido termina como em produção, com o que ele deixou para depois
    do commit."""

    SEM_GRAVAR = ("GET", "HEAD", "OPTIONS")

    def __init__(self, endereco, depois_do_commit):
        super().__init__(
            enforce_csrf_checks=True, SERVER_NAME=urlsplit(endereco).hostname
        )
        self.endereco = endereco
        self.depois_do_commit = depois_do_commit

    def generic(self, method, path, *args, **kwargs):
        kwargs["secure"] = True
        if method not in self.SEM_GRAVAR:
            token = self.cookies.get("csrftoken")
            kwargs["headers"] = {
                **(kwargs.get("headers") or {}),
                "origin": self.endereco,
                "x-csrftoken": token.value if token else "",
            }
        with self.depois_do_commit(execute=True):
            return super().generic(method, path, *args, **kwargs)

    def entrar(self, email, senha):
        self.get("/login/")
        return self.post("/login/", {"username": email, "password": senha}, follow=True)


Publicada = namedtuple("Publicada", "nome fila argumentos opcoes")


class FilaEmMemoria:
    """Test Spy: fica no lugar do broker. Anota as tarefas que o portal publica, com a fila de
    cada uma, e as executa quando o teste manda, como faria o worker."""

    def __init__(self, app, depois_do_commit):
        self.app = app
        self.depois_do_commit = depois_do_commit
        self.publicadas = []
        self._por_executar = []

    def instalar(self, monkeypatch):
        monkeypatch.setattr(self.app.conf, "task_always_eager", False)
        monkeypatch.setattr(self.app.amqp, "send_task_message", self._anotar)

    def _anotar(self, _producer, nome, mensagem, queue=None, **_opcoes):
        argumentos, opcoes, _ = mensagem.body
        fila = getattr(queue, "name", queue) or self.app.conf.task_default_queue
        publicada = Publicada(nome, fila, argumentos, opcoes)
        self.publicadas.append(publicada)
        self._por_executar.append(publicada)

    @property
    def filas(self):
        """Os pares (tarefa, fila) de tudo o que foi publicado."""
        return {(publicada.nome, publicada.fila) for publicada in self.publicadas}

    def executar(self):
        """Executa o que está na fila, e o que isso publicar, e devolve os nomes."""
        nomes = []
        while self._por_executar:
            tarefa = self._por_executar.pop(0)
            nomes.append(tarefa.nome)
            with self.depois_do_commit(execute=True):
                self.app.tasks[tarefa.nome].apply(
                    tarefa.argumentos, tarefa.opcoes, throw=True
                )
        return nomes


class SolrDeMentira:
    """Fake: guarda em memória o que o portal manda indexar e responde à pesquisa com isso. Fica
    no lugar do pedido HTTP do pysolr: nada chega ao Solr do desenvolvimento."""

    TEXTO_DO_ARQUIVO = "texto lido do arquivo"

    def __init__(self):
        self.documentos = {}
        self.colecoes = set()

    def instalar(self, monkeypatch):
        def pedido(conexao, _metodo, path="", body=None, headers=None, files=None):
            return self.responder(conexao.url, path, body)

        monkeypatch.setattr(pysolr.Solr, "_send_request", pedido)

    def responder(self, url, path, body):
        self.colecoes.add(url.rstrip("/").rsplit("/", 1)[-1])
        operacao, _, consulta = path.partition("?")
        resposta = {
            "update/extract": self._extrair,
            "update": self._atualizar,
            "select": self._pesquisar,
        }[operacao.strip("/")](consulta, body)
        return json.dumps(resposta)

    def _extrair(self, _consulta, _body):
        return {"file": self.TEXTO_DO_ARQUIVO, "file_metadata": []}

    def _atualizar(self, _consulta, body):
        pedido = ElementTree.fromstring(body)
        if pedido.tag == "delete":
            for identificador in pedido.iter("id"):
                self.documentos.pop(identificador.text, None)
        elif pedido.tag == "add":
            for doc in pedido.iter("doc"):
                campos = {campo.get("name"): campo.text for campo in doc}
                self.documentos[campos["id"]] = campos
        return {}

    def _pesquisar(self, consulta, body):
        termos = parse_qs(consulta or body)["q"][0]
        palavras = re.findall(r"\w+", termos.lower())
        achados = [
            {**campos, "score": 1.0}
            for campos in self.documentos.values()
            if all(palavra in campos["text"].lower() for palavra in palavras)
        ]
        return {
            "response": {"numFound": len(achados), "start": 0, "docs": achados},
            "highlighting": {
                doc["id"]: {"text": [doc["text"][:80]]} for doc in achados
            },
        }
