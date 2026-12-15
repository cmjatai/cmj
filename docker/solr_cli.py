#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import zipfile
from base64 import b64decode, b64encode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urlsplit

import requests
from kazoo.client import KazooClient

#
# Este módulo deve ser executado na raiz do projeto
#
logging.basicConfig()


def solr_hash_password(password: str, salt: str = None):
    """
    Generates a password and salt to be used in Basic Auth Solr

    password: clean text password string
    salt (optional): base64 salt string
    returns: sha256 hash of password and salt (both base64 strings)
    """
    m = sha256()
    if salt is None:
        salt = secrets.token_bytes(32)
    else:
        salt = b64decode(salt)
    m.update(salt + password.encode("utf-8"))
    digest = m.digest()

    m = sha256()
    m.update(digest)
    digest = m.digest()

    cypher = b64encode(digest).decode("utf-8")
    salt = b64encode(salt).decode("utf-8")
    return cypher, salt


class EnderecoInvalido(ValueError):
    """A mensagem não repete o endereço nem parte dele: ele traz a senha."""


class EnderecoDoSolr:
    """Value Object do SOLR_URL: http(s)://[usuario:senha@]servidor[:porta].

    Usuário e senha são ASCII. O texto da URL não leva espaço, controle nem barra
    invertida, e os símbolos com papel nela (@ : / ? # [ ] %) vão codificados com %:
    assim o curl, o requests e o security.json ficam com a mesma senha.
    """

    FORMATO = (
        "SOLR_URL fora do formato http(s)://usuario:senha@servidor:porta. "
        "Usuário e senha são ASCII; codifique com % o espaço, a barra invertida e "
        "os símbolos @ : / ? # [ ] %."
    )

    def __init__(self, usuario, senha, host):
        self.usuario = usuario
        self.senha = senha
        self.host = host

    @classmethod
    def do_texto(cls, texto):
        # antes do urlsplit, que descarta tabulação e quebra de linha em silêncio
        # o % solto também: o requests deixa então de decodificar os demais
        if any(not "!" <= c <= "~" or c == "\\" for c in texto) or re.search(
            r"%(?![0-9A-Fa-f]{2})", texto
        ):
            raise EnderecoInvalido(cls.FORMATO)
        try:
            partes = urlsplit(texto)
            partes.port  # levanta ValueError se a porta não é um número
        except ValueError:
            raise EnderecoInvalido(cls.FORMATO) from None

        resto = partes.path + partes.query + partes.fragment
        usuario = unquote(partes.username or "")
        senha = unquote(partes.password or "")
        if (
            partes.scheme not in ("http", "https")
            or not partes.hostname
            or "@" in resto
            or partes.netloc.count("@") > 1
            or any(not " " <= c <= "~" for c in usuario + senha)
        ):
            raise EnderecoInvalido(cls.FORMATO)

        return cls(usuario, senha, partes.hostname)

    @property
    def tem_credencial(self):
        return bool(self.usuario and self.senha)

    def exigir_credencial(self):
        if not self.tem_credencial:
            raise EnderecoInvalido("SOLR_URL sem usuário ou sem senha.")


class BasicAuthDoZkEmbutido:
    """Grava o security.json no ZooKeeper embutido do Solr."""

    PORTA_DO_ZK = 9983

    def __init__(self, cliente_zk=KazooClient, arquivo="security.json"):
        self.cliente_zk = cliente_zk
        self.arquivo = Path(arquivo)

    def aplicar(self, endereco):
        endereco.exigir_credencial()
        self._criar_arquivo(endereco)
        self._enviar(endereco.host)

    def _criar_arquivo(self, endereco):
        print("Creating security.json file...")
        cypher, salt = solr_hash_password(endereco.senha)
        conteudo = {
            "authentication": {
                "blockUnknown": True,
                "class": "solr.BasicAuthPlugin",
                "credentials": {endereco.usuario: f"{cypher} {salt}"},
                "forwardCredentials": False,
                "realm": "Solr Login",
            },
            "authorization": {
                "class": "solr.RuleBasedAuthorizationPlugin",
                "permissions": [{"name": "security-edit", "role": "admin"}],
                "user-role": {endereco.usuario: "admin"},
            },
        }
        self.arquivo.write_text(json.dumps(conteudo, indent=4))
        print("file created!")

    def _enviar(self, host):
        print(
            f"Uploading security file to Solr, ZK server={host}:{self.PORTA_DO_ZK}..."
        )
        dados = self.arquivo.read_bytes()
        zk = self.cliente_zk(hosts=f"{host}:{self.PORTA_DO_ZK}")
        zk.start()
        print("Uploading security.json file...")
        if zk.exists("/security.json"):
            zk.set("/security.json", dados)
        else:
            zk.create("/security.json", dados)
        # Confere a gravação sem imprimir o conteúdo, que tem o hash da senha.
        if not zk.exists("/security.json"):
            raise RuntimeError("security.json não foi gravado no ZooKeeper")
        print("file uploaded!")
        zk.stop()


class SolrClient:
    LIST_CONFIGSETS = "{}/solr/admin/configs?action=LIST&omitHeader=true&wt=json"
    DELETE_CONFIGSET = "{}/solr/admin/configs?action=DELETE&name={}&wt=json"
    UPLOAD_CONFIGSET = "{}/solr/admin/configs?action=UPLOAD&name={}&wt=json"
    LIST_COLLECTIONS = "{}/solr/admin/collections?action=LIST&wt=json"
    STATUS_COLLECTION = (
        "{}/solr/admin/collections?action=CLUSTERSTATUS" "&collection={}&wt=json"
    )
    STATUS_CORE = "{}/admin/cores?action=STATUS&name={}"
    EXISTS_COLLECTION = "{}/solr/{}/admin/ping?wt=json"
    OPTIMIZE_COLLECTION = "{}/solr/{}/update?optimize=true&wt=json"
    CREATE_COLLECTION = (
        "{}/solr/admin/collections?action=CREATE&name={}"
        "&collection.configName={}&numShards={}"
        "&replicationFactor={}&maxShardsPerNode={}&wt=json"
    )
    DELETE_COLLECTION = "{}/solr/admin/collections?action=DELETE&name={}&wt=json"

    DELETE_DATA = "{}/solr/{}/update?commitWithin=1000&overwrite=true&wt=json"
    QUERY_DATA = "{}/solr/{}/select?q=*:*"

    COLLECTIONS = []

    def __init__(self, url, collections, recreate_collections):
        self.url = url

        collections = map(lambda x: x.strip(), collections.split(","))

        if recreate_collections:
            recreate_collections = list(
                map(lambda x: x.strip(), recreate_collections.split(","))
            )

            for c in recreate_collections:
                self.delete_collection(c)

        for c in collections:
            force = (
                True if recreate_collections and c in recreate_collections else False
            )
            c = c.split("_")
            cd = {
                "COLLECTION_NAME": f"{c[0]}_{c[1]}",
                "CONFIGSET_NAME": f"{c[1]}_configset",
                "CONFIGSET_PATH": f"./solr/{c[1]}_configset/conf",
                "FORCE": force,
            }
            self.COLLECTIONS.append(cd)

    def get_num_docs(self, collection_name):
        final_url = self.QUERY_DATA.format(self.url, collection_name)
        res = requests.get(final_url)
        if res.ok:
            try:
                dic = res.json()
                return dic["response"]["numFound"]
            except Exception as e:
                print(f"Erro no get_num_docs. Erro: {e}")
                print(res.content)

        return 0

    def list_collections(self):
        req_url = self.LIST_COLLECTIONS.format(self.url)
        res = requests.get(req_url)
        try:
            dic = res.json()
            return dic["collections"]
        except Exception as e:
            print(f"Erro no list_collections. Erro: {e}")
            print(res.content)
            return 0

    def exists_collection(self, collection_dict):
        collections = self.list_collections()
        return True if collection_dict["COLLECTION_NAME"] in collections else False

    def zip_configset(self, collection_dict):
        try:
            base_path = (
                Path(collection_dict["CONFIGSET_PATH"])
                .expanduser()
                .resolve(strict=True)
            )

            # zip files in memory
            _zipfile = BytesIO()
            with zipfile.ZipFile(_zipfile, "w", zipfile.ZIP_DEFLATED) as zipf:
                for file in base_path.rglob("*"):
                    zipf.write(file, file.relative_to(base_path))
            return _zipfile
        except Exception as e:
            print(e)
            raise e

    def maybe_upload_configset(self, collection_dict):
        force = collection_dict.get("FORCE", False)
        req_url = self.LIST_CONFIGSETS.format(self.url)
        res = requests.get(req_url)
        try:
            dic = res.json()
            configsets = dic["configSets"]
        except Exception as e:
            print(f"Erro ao configurar configsets. Erro: {e}")
            print(res.content)

        if collection_dict["CONFIGSET_NAME"] in configsets and force:
            req_url = self.DELETE_CONFIGSET.format(
                self.url, collection_dict["CONFIGSET_NAME"]
            )

            resp = requests.post(req_url)
            print(resp.content)

        # UPLOAD configset
        if not collection_dict["CONFIGSET_NAME"] in configsets or force:

            # GENERATE in memory configset
            configset_zip = self.zip_configset(collection_dict)
            data = configset_zip.getvalue()
            configset_zip.close()

            files = {
                "file": (
                    f"{collection_dict['CONFIGSET_NAME']}.zip",
                    data,
                    "application/octet-stream",
                    {"Expires": "0"},
                )
            }

            req_url = self.UPLOAD_CONFIGSET.format(
                self.url, collection_dict["CONFIGSET_NAME"]
            )

            resp = requests.post(req_url, files=files)
            print(resp.content)

        else:
            print(
                "O %s já presente no servidor, NÃO enviando."
                % collection_dict["CONFIGSET_NAME"]
            )

    def create_collection(
        self, collection_dict, shards=1, replication_factor=1, max_shards_per_node=1
    ):
        self.maybe_upload_configset(collection_dict)
        req_url = self.CREATE_COLLECTION.format(
            self.url,
            collection_dict["COLLECTION_NAME"],
            collection_dict["CONFIGSET_NAME"],
            shards,
            replication_factor,
            max_shards_per_node,
        )
        res = requests.post(req_url)
        if res.ok:
            print(
                "Collection '%s' created succesfully"
                % collection_dict["COLLECTION_NAME"]
            )
        else:
            print("Error creating collection '%s'" % collection_dict["COLLECTION_NAME"])
            try:
                as_json = res.json()
                print("Error %s: %s" % (res.status_code, as_json["error"]["msg"]))
            except Exception as e:
                print(f"Erro ao verificar erro na resposta. Erro: {e}")
                print(res.content)
            return False
        return True

    def delete_collection(self, collection_name):
        if collection_name == "*":
            collections = self.list_collections()
        else:
            collections = [collection_name]

        for c in collections:
            req_url = self.DELETE_COLLECTION.format(self.url, c)
            res = requests.post(req_url)
            if not res.ok:
                print("Error deleting collection '%s'", c)
                print("Code {}: {}".format(res.status_code, res.text))
            else:
                print("Collection '%s' deleted successfully!" % c)

    def delete_index_data(self, collection_name):
        req_url = self.DELETE_DATA.format(self.url, collection_name)
        res = requests.post(
            req_url,
            data="<delete><query>*:*</query></delete>",
            headers={"Content-Type": "application/xml"},
        )
        if not res.ok:
            print("Error deleting index for collection '%s'", collection_name)
            print("Code {}: {}".format(res.status_code, res.text))
        else:
            print("Collection '%s' data deleted successfully!" % collection_name)

            num_docs = self.get_num_docs(collection_name)
            print("Num docs: %s" % num_docs)


if __name__ == "__main__":

    parser = argparse.ArgumentParser(description="Cria uma collection no Solr")

    # required arguments
    parser.add_argument(
        "-u",
        type=str,
        metavar="URL",
        nargs=1,
        dest="url",
        help="Endereço do servidor Solr na forma http(s)://<address>[:port]. "
        "Sem a opção, vale a variável SOLR_URL, que não aparece na lista de processos",
    )

    parser.add_argument(
        "-c",
        type=str,
        metavar="COLLECTIONS",
        dest="collections",
        nargs=1,
        help="Collections Solr a serem criadas",
    )

    # optional arguments
    parser.add_argument(
        "-rc",
        type=str,
        metavar="RECREATE COLLECTIONS",
        dest="recreate_collections",
        nargs=1,
        help="Collections Solr a serem recriadas",
    )

    parser.add_argument(
        "-s",
        type=int,
        dest="shards",
        nargs="?",
        help="Number of shards (default=1)",
        default=1,
    )
    parser.add_argument(
        "-rf",
        type=int,
        dest="replication_factor",
        nargs="?",
        help="Replication factor (default=1)",
        default=1,
    )
    parser.add_argument(
        "-ms",
        type=int,
        dest="max_shards_per_node",
        nargs="?",
        help="Max shards per node (default=1)",
        default=1,
    )

    parser.add_argument(
        "--embedded_zk", default=False, action="store_true", help="Embedded ZooKeeper"
    )

    parser.add_argument(
        "--conferir",
        default=False,
        action="store_true",
        help="Só confere o endereço, sem falar com o Solr",
    )

    try:
        args = parser.parse_args()
    except IOError as msg:
        parser.error(str(msg))
        sys.exit(-1)

    if not args.conferir and not args.collections:
        parser.error("the following arguments are required: -c")

    url = args.url.pop() if args.url else os.environ.get("SOLR_URL", "")

    # Códigos de saída, lidos pelo start.sh: 1, endereço ou BasicAuth; 3, coleções.
    try:
        endereco = EnderecoDoSolr.do_texto(url)
        if args.embedded_zk:
            endereco.exigir_credencial()
        if args.conferir:
            sys.exit(0)
        if args.embedded_zk:
            print("Setup embedded ZooKeeper...")
            BasicAuthDoZkEmbutido().aplicar(endereco)
    except Exception as e:
        print(e)
        sys.exit(1)

    recreate_collections = args.recreate_collections
    if recreate_collections:
        recreate_collections = recreate_collections.pop()

    try:
        client = SolrClient(
            url=url,
            collections=args.collections.pop(),
            recreate_collections=recreate_collections,
        )
        for collection in client.COLLECTIONS:

            if not client.exists_collection(collection):
                print(
                    "Collection '%s' doesn't exists. Creating a new one..."
                    % collection["COLLECTION_NAME"]
                )
                client.create_collection(
                    collection,
                    shards=args.shards,
                    replication_factor=args.replication_factor,
                    max_shards_per_node=args.max_shards_per_node,
                )
            else:
                print("Collection '%s' exists." % collection)
    except Exception as e:
        # só o tipo: a mensagem do requests pode trazer a URL
        print(f"Erro ao criar as coleções: {type(e).__name__}")
        sys.exit(3)
