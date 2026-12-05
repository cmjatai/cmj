"""Conferência dos apelidos, dos redirecionamentos e das páginas de erro
(docs/specs/cms/apelidos-erros.md, CMS-APE-040 a 042).

- ``ConferidorDeApelidos``: para o anônimo, confere que uma amostra de apelidos de página
  leva ao canônico com 301; que cada caminho de redirecionamento leva, no v8, ao mesmo
  destino do portal atual, com o mesmo código; e que a página restrita e o endereço que
  não existe dão o mesmo 404 do v8.

Não grava nada.
"""

import re

from django.contrib.auth.models import AnonymousUser

from cmj.cms.models import Caminho, Pagina
from cmj.cms.services.s_navegacao import AlvosDeAtalho


class ConferidorDeApelidos:
    CAMADA = "apelidos"
    # o portal atual tem rota própria para os endereços sob a página do parlamentar
    ROTA_DO_PARLAMENTAR = "parlamentar"
    AMOSTRA = 30
    INEXISTENTES = (
        "conferencia-endereco-que-nao-existe",
        "conferencia/endereco/que/nao/existe",
    )
    # sem o handler do v8, com DEBUG, o Django mostra a página técnica dele
    MARCA_DO_V8 = 'data-v8-erro="404"'

    def __init__(self, coletor, alvos=None):
        self.coletor = coletor
        self.alvos = alvos or AlvosDeAtalho.from_settings()

    def comparar(self, resultado):
        self._apelidos(resultado)
        self._redirecionamentos(resultado)
        self._erros(resultado)

    def _amostra(self, enderecos):
        enderecos = list(enderecos)
        if len(enderecos) <= self.AMOSTRA:
            return enderecos
        passo = len(enderecos) / self.AMOSTRA
        return [enderecos[int(n * passo)] for n in range(self.AMOSTRA)]

    def _apelidos(self, resultado):
        publicas = Pagina.service.visiveis(AnonymousUser(), Pagina.objects.all())
        apelidos = (
            Caminho.objects.filter(canonico=False, pagina__in=publicas)
            .order_by("id")
            .values_list("endereco", "pagina_id")
        )
        canonicos = dict(
            Caminho.objects.filter(canonico=True, pagina__in=publicas).values_list(
                "pagina_id", "endereco"
            )
        )
        for endereco, pagina_id in self._amostra(apelidos):
            v8 = self.coletor.pedir(endereco, v8=True)
            resultado.contar("apelidos_conferidos")
            esperado = f"/{canonicos.get(pagina_id, '')}"
            if v8.status_code != 301 or v8.headers.get("Location") != esperado:
                resultado.diferir(
                    self.CAMADA,
                    endereco,
                    "apelido",
                    f"{v8.status_code} {v8.headers.get('Location', '')}",
                )

    def _redirecionamentos(self, resultado):
        caminhos = (
            Caminho.objects.filter(canonico=True)
            .exclude(destino="")
            .order_by("endereco")
            .values_list("endereco", flat=True)
        )
        for endereco in caminhos:
            atual, v8 = (
                self.coletor.pedir(endereco, v8=modo) for modo in (False, True)
            )
            resultado.contar("apelidos_redirecionamentos")
            if (
                atual.status_code == 200
                and endereco.split("/")[0] == self.ROTA_DO_PARLAMENTAR
            ):
                resultado.aceitas.aceitar(endereco, self._sob_o_parlamentar())
            destinos = [
                self.alvos.classificar(resposta.headers.get("Location"))
                for resposta in (atual, v8)
            ]
            if atual.status_code != v8.status_code or destinos[0] != destinos[1]:
                resultado.diferir(
                    self.CAMADA,
                    endereco,
                    "redirecionamento",
                    f"{atual.status_code} e {v8.status_code}",
                )

    def _sob_o_parlamentar(self):
        from cmj.cms.conferencia.conferencia import DiferencaEsperada

        return DiferencaEsperada(
            self.CAMADA,
            "redirecionamento",
            "CMS-APE-004",
            "a rota de parlamentar do portal atual mostra a página do parlamentar no "
            "lugar do destino da classe; o cms leva ao destino",
        )

    def _erros(self, resultado):
        restritas = (
            Caminho.objects.filter(canonico=True, pagina__isnull=False)
            .exclude(
                pagina__in=Pagina.service.visiveis(
                    AnonymousUser(), Pagina.objects.all()
                )
            )
            .order_by("id")
            .values_list("endereco", flat=True)
        )
        paginas = [
            (endereco, self.coletor.pedir(endereco, v8=True))
            for endereco in (*self._amostra(restritas)[:5], *self.INEXISTENTES)
        ]
        do_v8 = []
        for endereco, resposta in paginas:
            resultado.contar("apelidos_404_conferidos")
            if resposta.status_code != 404:
                resultado.diferir(
                    self.CAMADA, endereco, "erro", str(resposta.status_code)
                )
            elif self.MARCA_DO_V8 not in resposta.text:
                resultado.contar("apelidos_404_em_debug")
            else:
                do_v8.append((endereco, self._feicao(resposta.text)))
        if len({feicao for _endereco, feicao in do_v8}) > 1:
            resultado.diferir(
                self.CAMADA,
                do_v8[-1][0],
                "erro",
                "páginas de erro diferentes para restrito e inexistente",
            )

    def _feicao(self, html):
        """O título e o layout da página de erro."""
        titulo = re.search(r"<title>(.*?)</title>", html, re.S)
        layout = re.search(r'data-v8-layout="([^"]+)"', html)
        return (
            titulo.group(1).strip() if titulo else "",
            layout.group(1) if layout else "",
        )
