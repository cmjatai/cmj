# Resultados e próximos passos da prova de conceito

Registro das rodadas reais, para quem retomar o trabalho. Como usar está no `README.md`.

## Rodada 1: vídeo KooKoVqNhQE, só o áudio do YouTube (2026-11-29)

2ª sessão ordinária da primeira quinzena de outubro de 2026 (08/10/2026), com 1 h 29 min. O
arquivo original ainda não chegou: depende do departamento de som. A sessão foi transcrita sem
`original.*`, com deslocamento zero.

| Etapa | Tempo | Por hora de áudio | Pico de memória da GPU |
| --- | --- | --- | --- |
| Transcrição (WhisperX large-v3-turbo, int8_float16, com o alinhamento) | 3,6 a 4,2 min | 2,5 a 2,8 min | 3,0 GB |
| Diarização (pyannote community-1) | 5,4 min | 3,7 min | 2,2 GB |

- **Volume:** cerca de 12.700 palavras, 12 falantes e 153 linhas no relatório.
- **Texto e falantes:** o texto literal ficou bom, e as trocas de falante que conferi estão certas.
- **Contexto:** o `exportar_contexto.py` não achou sessão plenária ligada a este vídeo no portal
  (nenhuma `VideoParte` dele aponta para uma sessão). Sem presença e sem pauta, o Whisper recebe
  como pista os nomes dos 10 vereadores em exercício.

### Com contexto × sem contexto (nomes dos vereadores)

Para comparar, a transcrição foi refeita com os nomes como pista.

| | Sem contexto | Com contexto |
| --- | --- | --- |
| Grafia certa | 30 | 47 |
| Grafia errada | 25 | 8 |

- **Corrigido:** Abimael, Lazinho, Canzi, Carlone, Adilson e Durval Júnior. Quase todas as
  grafias erradas sumiram.
- **Ainda errado:** "Cátia" (3 vezes) e "Duval" (2 vezes).
- **Problema novo:** "Carlinhos Assis", 3 vezes (00:17:09, 00:47:09 e 01:20:56), mistura
  Carlinhos Canzi com Carlone Assis. Parece um nome válido e engana o leitor, o que o torna pior
  que os erros grosseiros de antes. Causa provável: `hotwords` emenda os nomes sem separador.
- **Mais colado à fala:** "tá", "pra", "né". O Whisper passou a abreviar, com "Sr.", "Dr." e
  "R$ 30 mil".
- **Jataí:** 3 grafias erradas em 52 ("Getaí", "Jataim", "jotaiense"), embora Jataí já esteja no
  prompt.
- **Trechos que somem:** cada execução do Whisper pula ou inventa trechos curtos, em lugares
  diferentes. A primeira trocou uma fala em 00:47:59 por "Obrigado. Obrigado. Obrigado.". A
  segunda perdeu a votação de 01:16:04 a 01:16:14. Isso não depende do contexto.
- **Sugestão por menção:** funcionou, com 6 sugestões fracas (0,08 a 0,30). A base de vozes
  ainda está vazia.

## Próximos passos

1. **Contra a mistura de nomes:** separar os nomes de `hotwords` por vírgula e criar uma
   variável para desligar `hotwords`, mantendo só o `initial_prompt`. Depois, rodar as duas
   versões e comparar.
2. **Trechos sem transcrição à vista:** quando a diarização tem fala e não há palavras por mais
   de cerca de 5 s, o relatório mostra
   `[trecho sem transcrição · hh:mm:ss–hh:mm:ss]` com o link.
3. **Identificar os falantes:** rodar `identificar` no KooKoVqNhQE. Depois, processar uma
   segunda sessão e rodar `avaliar`, para medir a sugestão por voz.
4. **Com o original:** quando o arquivo original chegar, testar a sincronização de verdade (até
   lá, há o `emular-original`).
5. **Segunda etapa:** o concentrador temático, pelo Gemini.

A comparação palavra a palavra entre dois relatórios foi feita com um script avulso (difflib
sobre o texto, sem tempos nem falantes). Se ela entrar na rotina, vale virar o comando
`comparar`.
