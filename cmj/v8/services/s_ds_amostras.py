"""Amostras do conteúdo do site para a vitrine do design system (docs/specs/v8/ds.md,
V8-DS-004, 024 e 025).

- ``AmostrasDaCapa`` (Object Mother): os dados dos blocos da capa.
- ``AmostrasDoConteudo`` (Object Mother): os dados das telas do cms.

Cada classe entrega os mesmos nomes que as parciais reais recebem dos serviços do cms, para a
vitrine desenhar as peças de verdade. Pessoas, títulos e números são inventados, as datas são
fixas, os links levam à própria seção e as imagens são dos assets do v8: a foto da fachada e os
logotipos das soluções da Câmara e de terceiros.
"""

from datetime import date, datetime

from cmj.v8.services.s_fontawesome import IconePronto
from cmj.v8.services.s_imagens import ImagensDoV8


class AmostrasDaCapa:
    ANCORA = "#ds-capa"
    # dez, como os parlamentares de hoje: três na Mesa e sete fora dela
    PESSOAS = (
        "Ana Lima",
        "Bruno Costa",
        "Carla Dias",
        "Davi Rocha",
        "Elisa Prado",
        "Fábio Nunes",
        "Gina Alves",
        "Hugo Melo",
        "Iara Campos",
        "Joel Pires",
    )
    CARGOS = ("Presidente", "Vice-Presidente", "Secretário")
    # um círculo: a amostra não lê os arquivos de ícones
    ICONE = IconePronto(16, 16, "M8 1a7 7 0 1 0 0 14A7 7 0 1 0 8 1z")

    def __init__(self, imagens=None):
        self.imagens = imagens or ImagensDoV8.from_settings()

    @property
    def imagem(self):
        return self.imagens.endereco("capa/fachada-640.webp")

    def montar(self):
        return {
            "municipio": "Exemplo",
            "acesso_rapido": self.acesso_rapido(),
            "ao_vivo": {
                "titulo": "TV Câmara",
                "cartoes": [self.video("Sessão de exemplo", "ao_vivo")],
            },
            "destaques": {
                "titulo": "Destaques",
                "cartoes": self.destaques(),
                "mais": self.ANCORA,
            },
            "sessoes": {"titulo": "Sessões em Destaque", "sessoes": self.sessoes()},
            "tv_camara": {
                "titulo": "TV Câmara",
                "cartoes": [
                    self.video("Sessão de exemplo", "publicado"),
                    self.video("Reunião de exemplo", "agendado"),
                    self.video("Entrevista de exemplo", "publicado"),
                    self.video("Audiência de exemplo", "publicado"),
                ],
                "mais": self.ANCORA,
            },
            "institucionais": {
                "titulo": "Notícias Institucionais",
                "cartoes": self.destaques()[:3],
            },
            "parlamentares": {
                "titulo": "Notícias Parlamentares",
                "mesa": [
                    self.noticia_do_parlamentar(pessoa, cargo)
                    for pessoa, cargo in zip(self.PESSOAS, self.CARGOS)
                ],
                "demais": [
                    self.noticia_do_parlamentar(pessoa)
                    for pessoa in self.PESSOAS[len(self.CARGOS) :]
                ],
            },
            "solucoes_da_camara": {
                "titulo": "Soluções da Câmara",
                "subtitulo": "Soluções próprias, de exemplo.",
                "solucoes": [
                    self.solucao("Aplicativo", "assinalegis.png", True, com_acao=True),
                    self.solucao("Tela do portal", "transferegov.png", True),
                ],
            },
            "solucoes_de_terceiros": {
                "titulo": "Soluções de Terceiros",
                "subtitulo": "Serviços de fora, de exemplo.",
                "solucoes": [
                    self.solucao("Serviço", "portal-do-cidadao.png", externo=True),
                    self.solucao("Outro", "spl.png", com_acao=True, externo=True),
                ],
            },
        }

    def solucao(self, marca, logo, no_papel=False, com_acao=False, externo=False):
        return {
            "marca": marca,
            "url": self.ANCORA,
            "externo": externo,
            "logo": {
                "arquivo": f"solucoes/{logo}",
                "largura": 80,
                "altura": 40,
                "texto": "",
                "no_papel": no_papel,
            },
            "descricao": ["Texto de apresentação de uma solução."],
            "nota": {"rotulo": "Importante:", "texto": "Uma nota sobre a solução."},
            "acao": com_acao
            and {
                "rotulo": "Baixe o aplicativo",
                "detalhe": "Disponível para os sistemas de exemplo.",
                "url": self.ANCORA,
                "externo": externo,
                "icones": [self.ICONE, self.ICONE],
            },
        }

    def acesso_rapido(self):
        def cartoes(rotulos):
            # o último de cada grupo não tem ícone e sai do portal
            return [
                {
                    "rotulo": rotulo,
                    "url": self.ANCORA,
                    "externo": rotulo == rotulos[-1],
                    "icone": self.ICONE if rotulo != rotulos[-1] else None,
                }
                for rotulo in rotulos
            ]

        grupos = [
            {
                "id": numero,
                "rotulo": rotulo,
                "cartoes": cartoes(tuple(f"Atalho {n}" for n in range(1, total + 1))),
            }
            for numero, rotulo, total in (
                (1, "Primeiro grupo", 18),
                (2, "Segundo grupo", 12),
                (3, "Terceiro grupo", 6),
            )
        ]
        return {
            "titulo": "Acesso Rápido",
            "grupos": grupos,
            "props": {
                "titulo": "Acesso Rápido",
                "grupos": [
                    {
                        **grupo,
                        "cartoes": [
                            {
                                "id": ordem,
                                "rotulo": cartao["rotulo"],
                                "url": cartao["url"],
                                "externo": cartao["externo"],
                                "icone": cartao["icone"] and cartao["icone"].dados(),
                            }
                            for ordem, cartao in enumerate(grupo["cartoes"])
                        ],
                    }
                    for grupo in grupos
                ],
            },
        }

    def destaques(self):
        return [
            {
                "titulo": titulo,
                "url": self.ANCORA,
                "publicada_em": datetime(2026, 11, 22, 8, 0),
                "descricao": "Uma linha que resume a notícia",
                "imagem": self.imagem,
                "credito": "Foto: Ana Lima",
            }
            for titulo in (
                "Notícia principal de exemplo",
                "Segunda notícia",
                "Terceira notícia",
                "Quarta notícia",
                "Quinta notícia",
            )
        ]

    def sessoes(self):
        return [
            {
                "nome": f"{numero}ª Sessão Ordinária",
                "url": self.ANCORA,
                "data": date(2026, 11, dia),
                "hora": "08:00",
                "momento": f"2026-11-{dia}T08:00",
                "tipo": "Ordinária",
                "legislatura": "1ª (2025 - 2028)",
                "sessao_legislativa": "2º (2026 - 2026)",
                "situacao": situacao,
            }
            for numero, dia, situacao in (
                (42, 24, ("Pauta em elaboração",)),
                (41, 23, ("Pauta publicada", "Sessão em andamento")),
                (40, 20, ("Pauta publicada", "Sessão realizada")),
            )
        ]

    def video(self, titulo, estado):
        return {
            "titulo": titulo,
            "url": self.ANCORA,
            "imagem": self.imagem,
            "publicada_em": datetime(2026, 11, 22, 8, 0),
            "dados": {
                "estado": estado,
                "estreia": datetime(2026, 11, 24, 8, 0),
                "duracao": "1:02:57",
                "visualizacoes": 120,
                "curtidas": 8,
            },
        }

    def noticia_do_parlamentar(self, pessoa, cargo=""):
        """Um em cada dois tem fotografia; os outros mostram as iniciais."""
        com_foto = self.PESSOAS.index(pessoa) % 2 == 0
        return {
            **self.noticia("Pedido de exemplo"),
            "parlamentares": [
                {
                    "nome": pessoa,
                    "url": self.ANCORA,
                    "foto": self.imagem if com_foto else "",
                }
            ],
            "iniciais": "".join(nome[0] for nome in pessoa.split()),
            "cargo": cargo,
            "presidente": cargo == "Presidente",
        }

    def noticia(self, titulo, parlamentares=(), imagem="", restrita=False):
        return {
            "titulo": titulo,
            "url": self.ANCORA,
            "descricao": "Uma linha que resume a notícia",
            "imagem": imagem,
            "publicada_em": datetime(2026, 11, 22, 8, 0),
            "restrita": restrita,
            "parlamentares": [
                {"nome": nome, "url": self.ANCORA} for nome in parlamentares
            ],
        }


class AmostrasDoConteudo:
    ANCORA = "#ds-conteudo"

    def __init__(self, capa=None):
        self.capa = capa or AmostrasDaCapa()

    def montar(self):
        imagem = self.capa.imagem
        return {
            "imagem": imagem,
            "ancora": self.ANCORA,
            "cartoes": [
                self.capa.noticia("Notícia com imagem", ("Ana Lima",), imagem),
                self.capa.noticia("Notícia restrita", restrita=True),
            ],
            "paginacao": {
                "tem_mais_de_uma": True,
                "anterior": 1,
                "proxima": 3,
                "atual": 2,
                "numeros": [1, 2, 3, None, 9],
            },
            "albuns": [
                {
                    "titulo": titulo,
                    "url": self.ANCORA,
                    "imagem": imagem,
                    "publicada_em": datetime(2026, 11, 22, 8, 0),
                    "fotos": fotos,
                }
                for titulo, fotos in (("Álbum de exemplo", 12), ("Outro álbum", 1))
            ],
            "noticia": {
                "materias": [
                    {
                        "rotulo": "Projeto de Lei nº 1/2026",
                        "url": self.ANCORA,
                        "apresentada_em": date(2026, 11, 3),
                        "autoria": "Ana Lima",
                        "ementa": "Ementa de exemplo, em uma linha.",
                    }
                ]
            },
            "vizinha": {
                "titulo": "Notícia vizinha",
                "url": self.ANCORA,
                "imagem": imagem,
                "publicada_em": datetime(2026, 11, 20, 8, 0),
            },
            "pagina": {"blocos": self.blocos(imagem)},
            "menu": [
                {
                    "rotulo": "Transparência",
                    "url": self.ANCORA,
                    "filhas": [
                        {"rotulo": "Contratos", "url": self.ANCORA, "atual": True},
                        {"rotulo": "Diárias", "url": self.ANCORA},
                    ],
                }
            ],
            "grupos": [
                {
                    "titulo": "Contratos",
                    "cartoes": [
                        {
                            "codigo": "2.1",
                            "rotulo": "Contratos vigentes",
                            "url": self.ANCORA,
                            "icone": self.capa.ICONE,
                            "categoria": "Contratos",
                            "subtitulo": "Subtítulo",
                            "descricao": "Uma linha de descrição",
                        },
                        {
                            "codigo": "2.2",
                            "rotulo": "Item sem endereço",
                            "icone": self.capa.ICONE,
                        },
                    ],
                }
            ],
            "mapa": [
                {"rotulo": "Subtítulo", "subtitulo": True},
                {
                    "rotulo": "Vereadores",
                    "url": self.ANCORA,
                    "filhos": [{"rotulo": "Mesa Diretora", "url": self.ANCORA}],
                },
            ],
            "ficha": {
                "nome_parlamentar": "Ana Lima",
                "ativo": True,
                "nome_completo": "Ana Lima de Exemplo",
                "email": "ana.lima@exemplo.invalid",
                "mesas": [
                    {
                        "cargo": "Presidente",
                        "inicio": date(2025, 1, 1),
                        "fim": date(2026, 12, 31),
                    }
                ],
                "comissoes": [
                    {
                        "sigla": "CEX",
                        "nome": "Comissão de Exemplo",
                        "url": self.ANCORA,
                        "cargo": "Membro",
                        "inicio": date(2025, 2, 1),
                    }
                ],
            },
            "subsites": [
                {"tema": "procuradoria-da-mulher", "titulo": "Procuradoria da Mulher"},
                {"tema": "egel", "titulo": "Escola Legislativa"},
            ],
        }

    def blocos(self, imagem):
        return [
            {"tipo": "texto", "titulo": "Bloco de texto", "texto": "<p>Texto.</p>"},
            {
                "tipo": "imagem",
                "alinhamento": "centro",
                "imagem": {
                    "original": self.ANCORA,
                    "src": imagem,
                    "srcset": f"{imagem} 640w",
                    "alt": "Fachada da Câmara",
                },
                "titulo": "Bloco de imagem",
                "credito": "Foto: Ana Lima",
            },
            {
                "tipo": "galeria",
                "titulo": "Bloco de galeria",
                "itens": [
                    {
                        "grande": self.ANCORA,
                        "miniatura": imagem,
                        "alt": f"Foto {numero}",
                        "legenda": f"Foto {numero}",
                    }
                    for numero in (1, 2, 3)
                ],
            },
            {
                "tipo": "arquivo",
                "endereco": self.ANCORA,
                "titulo": "Bloco de arquivo",
                "tipo_de_arquivo": "Planilha",
            },
        ]
