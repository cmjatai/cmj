# Zoneamento: mapa das zonas urbanas de Jataí

Specs do `zoneamento`, o app que mostra no mapa as zonas do Art. 5º da Lei 3.068/2010 (uso e
ocupação do solo urbano), com o texto vigente de cada uma. O propósito é dar ao cidadão, ao
vereador e ao servidor uma leitura visual de uma lei escrita por ruas, córregos e divisas de setor e
alterada muitas vezes.
Marcadores, IDs, ligação com testes e varredura de segurança seguem
[`docs/specs/README.md`](../README.md).

| Spec | Prefixo | Assunto |
| --- | --- | --- |
| [roteiro.md](./roteiro.md) | `ZON-ROT` | Decisões que valem para todo o app, regras comuns às partes e a lista das partes com o estado de cada uma |
| [dados.md](./dados.md) | `ZON-DAD` | Parte 1: o app sem tela; os models; a leitura do texto vigente na compilação; a importação do desenho em CAD; os ajustes das leis posteriores; a carga e a conferência |
| [tela.md](./tela.md) | `ZON-TEL` | Parte 2: a página do mapa no v8, o menu lateral, a ficha da zona, o mapa de fundo e o acesso |
| [atualizacao.md](./atualizacao.md) | `ZON-ATU` | Parte 3: o envio do arquivo da Prefeitura na Administração, a comparação com o anterior, a revisão, a publicação com volta e a conferência das zonas |

## Limites que valem para todas as specs

- O mapa é informativo: vale o texto da lei, e toda tela diz isso.
- A compilação (`sapl/compilacao`) é só lida. O app não altera texto, vigência nem dispositivo.
- Nada é interpretado na hora do acesso: as telas leem os desenhos já gravados.
- O arquivo em CAD e os mapas em PDF de origem não vão para o repositório; só os polígonos das zonas.
