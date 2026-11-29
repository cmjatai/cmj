# Prova de conceito: transcrição com falantes dos vídeos

Gera, para um vídeo de `cmj.videos.Video`, o relatório literal `[hh:mm:ss] Nome: texto` com o
link `https://youtu.be/<vid>?t=<s>` de cada fala. A transcrição usa o **arquivo original** da
gravação, e os tempos seguem o **YouTube**. Os falantes saem como "Pessoa N" e ganham nome real
pela identificação manual e pelas sugestões por voz.

O concentrador temático (assunto → pessoa → falas, pelo Gemini) fica para a segunda etapa. As
rodadas reais e os próximos passos estão em `RESULTADOS.md`.

Tudo roda **offline**, nesta máquina. O CLI liga o modo offline do Hugging Face e uma guarda que
recusa conexões para fora da rede local. Os downloads (pesos e áudio do YouTube) ficam com você.

## Arquivos

| Caminho | O quê |
| --- | --- |
| `transcricao/emulacao.py` | `EmuladorDeOriginal`: original emulado a partir do áudio do YouTube |
| `transcricao/sincronizacao.py` | `SincronizadorDeAudio`: correlação por FFT do envelope de energia, tabela de trechos com cortes |
| `transcricao/asr.py` | `TranscritorWhisperX` e `TranscritorFasterWhisper` (Strategy), cache em disco (Decorator) |
| `transcricao/diarizacao.py` | `DiarizadorPyannote` (pyannote 3.x ou 4.x), numeração "Pessoa N" |
| `transcricao/montagem.py` | `AtribuidorDePalavras` e `MontadorDeFalas`: palavras × turnos → falas |
| `transcricao/vozes.py` | `BaseDeVozes` (Repository): pessoas e amostras de embedding |
| `transcricao/sugestoes.py` | `SugeridorPorVoz`, `SugeridorPorMencao` ("com a palavra o vereador X") e `SugeridorComposto` |
| `transcricao/identificacao.py` | `IdentificacaoInterativa` (CLI), `MapaDeIdentificacao`, `AvaliadorDeSugestoes` |
| `transcricao/relatorio.py` | `RelatorioLiteral` (Builder): Markdown e JSON |
| `transcricao/processamento.py` | `ProcessadorDeVideo` (Facade): as etapas em ordem, cada uma gravada em disco |
| `transcricao/configuracao.py` | `ConfiguracaoPoc.from_settings()` (variáveis `POC_*`) e `FabricaDaPoc` |
| `exportar_contexto.py` | Roda no virtualenv **do portal**: parlamentares, presença e pauta da sessão do vídeo |

## 1. Espaço em disco

São cerca de **10 GB**: ~6 GB do virtualenv (torch e as bibliotecas CUDA), ~3 GB de pesos no cache
do Hugging Face (`~/.cache/huggingface`) e ~100 MB por hora de áudio em FLAC. Deixe uns 15 GB
livres, por causa dos arquivos temporários do `pip`.

## 2. Virtualenv da prova de conceito

```bash
python3.12 -m venv ~/desenvolvimento/envs/.virtualenvs/poc_transcricao
source ~/desenvolvimento/envs/.virtualenvs/poc_transcricao/bin/activate
cd ~/desenvolvimento/envs/cmj.worktrees/transcricao/poc_transcricao
pip install --no-cache-dir -r requirements.txt

python -c "import torch; print(torch.__version__, torch.cuda.is_available())"   # deve dizer True
python -m pytest                                                                  # 57 testes, sem GPU
```

Se o faster-whisper reclamar de `libcudnn` ou `libcublas`, aponte o carregador para as bibliotecas
que o pip instalou:

```bash
export LD_LIBRARY_PATH=$(python -c 'import os, nvidia.cublas.lib, nvidia.cudnn.lib; print(os.path.dirname(nvidia.cublas.lib.__file__) + ":" + os.path.dirname(nvidia.cudnn.lib.__file__))')
```

## 3. Pesos dos modelos

1. Aceite os termos de <https://huggingface.co/pyannote/speaker-diarization-community-1> e crie um
   token de leitura em <https://huggingface.co/settings/tokens>.
2. Baixe os pesos (com o virtualenv ativo):

```bash
export HF_TOKEN=hf_...            # só para estes downloads
hf download mobiuslabsgmbh/faster-whisper-large-v3-turbo
hf download jonatasgrosman/wav2vec2-large-xlsr-53-portuguese
hf download pyannote/speaker-diarization-community-1
unset HF_TOKEN
```

O alinhamento do WhisperX divide as frases com o `punkt_tab` do NLTK, que também se baixa antes.
O NLTK 3.10 recusa uma pasta `~/nltk_data` com escrita para o grupo ou para outros (`Refused,
writable by other accounts`). Tire essa permissão e baixe de novo, por cima:

```bash
chmod -R go-w ~/nltk_data
python -m nltk.downloader --force -d ~/nltk_data punkt_tab
```

Se uma etapa terminar com `Conexão a ... bloqueada pela prova de conceito`, é porque alguma
biblioteca quis baixar algo que não está no cache (por exemplo, o VAD do WhisperX numa versão que não
o traz no pacote). Você decide: rode aquela etapa uma vez com `POC_PERMITIR_REDE=1` na frente do
comando, ou troque o motor com `POC_MOTOR_ASR=faster-whisper`, que usa o VAD que vem no pacote.

## 4. Entradas de um vídeo

Escolha uma sessão de 30 a 60 min. Para cada vídeo, a pasta é
`~/desenvolvimento/poc_transcricao_dados/videos/<vid>/`, com:

- `original.*`: o arquivo original. Basta o áudio, que ocupa bem menos que o vídeo;
- `youtube.*`: o áudio do YouTube, que serve só para calcular a defasagem.

```bash
VID=<id do vídeo>
D=~/desenvolvimento/poc_transcricao_dados/videos/$VID
mkdir -p $D
ffmpeg -i /caminho/da/gravacao_original.mp4 -vn -ac 1 -ar 16000 -c:a flac $D/original.flac
yt-dlp -x --audio-format m4a -o "$D/youtube.%(ext)s" https://youtu.be/$VID
```

### Sem o arquivo original

Enquanto o original não chega, há dois caminhos, ambos só com o `youtube.*` na pasta:

1. **Só o YouTube.** Sem `original.*`, o áudio do YouTube é transcrito e a tabela de
   sincronização tem um trecho só, com deslocamento zero. Testa a transcrição, a diarização, a
   identificação e o relatório. Os links do relatório ficam exatos por construção.
2. **Original emulado.** Testa também a sincronização com fala de verdade:

   ```bash
   python -m transcricao emular-original $VID --atraso 37 --fora 900:120 --fora 1700:45 --ganho 1.5
   python -m transcricao processar $VID
   ```

   O comando grava `original.flac` com 37 s antes do início do vídeo e, aos 15:00 e aos 28:20 do
   YouTube, 120 s e 45 s que "não foram ao ar". O enchimento é um pedaço do próprio áudio tocado
   ao contrário: tem energia de fala sem correlacionar com o vídeo. A transcrição dele sai como
   ruído ou texto sem sentido, e o relatório o marca como "fora do vídeo". Os deslocamentos que a
   sincronização deve achar ficam em `emulacao.json`, e `sincronizar` e `processar` mostram os
   dois lado a lado. Refazer a emulação (`--refazer`) apaga a sincronização, a transcrição e a
   diarização, e é recusado se o vídeo já tiver identificação. Um `original.*` que não veio da
   emulação nunca é trocado.

   O teste é mais fácil que a sessão real: o original emulado traz a mesma compressão do YouTube,
   e a correlação sai perto de 1,00. Com o original de verdade, espere valores menores. A
   precisão do limite entre os trechos é a mesma: cerca de 20 s.

Quando o original chegar, as falas mudam: guarde só o `youtube.*`, apague o resto da pasta e
ponha o original.

```bash
find $D -maxdepth 1 -type f ! -name 'youtube.*' -delete
```

### Contexto do portal (opcional, recomendado)

Os nomes dos parlamentares orientam o Whisper (`initial_prompt` e `hotwords`), alimentam a busca
na identificação e a sugestão por menção. A presença da sessão limita o número de falantes. O
exportador roda no virtualenv **do portal**, a partir da raiz do worktree, com o banco de dev só
para leitura. Antes, copie o `cmj/.env` do checkout principal e crie a pasta `logs/`:

```bash
cd ~/desenvolvimento/envs/cmj.worktrees/transcricao
cp ../../cmj/cmj/.env cmj/.env && mkdir -p logs
PGOPTIONS="-c default_transaction_read_only=on" \
  ~/desenvolvimento/envs/.virtualenvs/cmj/bin/python poc_transcricao/exportar_contexto.py $VID
```

Ele grava `~/desenvolvimento/poc_transcricao_dados/contexto/contexto.json`. Cada nova execução
acrescenta os vídeos informados.

## 5. Rodar

Com o virtualenv da prova de conceito ativo, a partir de `poc_transcricao/`:

```bash
python -m transcricao processar $VID      # sincroniza, transcreve, diariza, monta, sugere e gera o relatório
python -m transcricao identificar $VID    # nomeia os falantes no terminal
```

As etapas também rodam separadas, e cada uma reaproveita o que já está gravado (`--refazer` refaz):

| Comando | Saída na pasta do vídeo |
| --- | --- |
| `emular-original [--atraso S] [--fora P:D]... [--ganho G]` | `original.flac` e `emulacao.json` |
| `sincronizar [--deslocamento S]` | `sincronizacao.json` |
| `transcrever` | `segmentos_asr.json` (antes do alinhamento) e `transcricao.json` |
| `diarizar [--min-falantes N] [--max-falantes N]` | `diarizacao.json` (turnos e embeddings) |
| `montar` | `falas.json` e `sugestoes.json` |
| `identificar [--sem-biometria] [--revisar]` | `identificacao.json`, base de vozes e relatório |
| `relatorio` | `relatorio.md` e `relatorio.json` |
| `avaliar` | acertos das sugestões, no terminal |

O tempo e o pico de memória da GPU de cada etapa ficam em `recursos.json`.

Variáveis de ambiente: `POC_DADOS` (pasta de dados), `POC_MOTOR_ASR` (`whisperx` ou
`faster-whisper`), `POC_MODELO_ASR` (`large-v3-turbo` ou `large-v3`), `POC_COMPUTE_TYPE`
(`int8_float16`), `POC_BATCH_SIZE` (8), `POC_MODELO_DIARIZACAO`
(`pyannote/speaker-diarization-community-1`, ou `pyannote/speaker-diarization-3.1` no pyannote 3),
`POC_LIMIAR_MARCAR` (0,75) e `POC_LIMIAR_SUGERIR` (0,45).

### Identificação

Para cada "Pessoa N", da que mais fala para a que menos fala, o CLI mostra os trechos mais longos
(tempo do YouTube, link e texto) e as sugestões. Os comandos:

| Comando | Efeito |
| --- | --- |
| `<número>` | escolhe a sugestão ou o resultado da busca |
| Enter | aceita a sugestão marcada (voz acima do limiar alto) |
| `p <termo>` | busca parlamentar ou pessoa já cadastrada |
| `n <nome>` | cadastra pessoa avulsa (convidado, servidor, locutor) |
| `j <N>` | junta este falante na Pessoa N (a diarização separou a mesma pessoa) |
| `t <fala> <N>` | move uma fala para a Pessoa N, ou para um falante novo com `novo` |
| `m` | mostra mais trechos |
| `s` | deixa sem nome |
| `pular` | passa para o próximo sem decidir |
| `q` | grava e sai |

Cada decisão já fica gravada. Rodar `identificar` de novo retoma os pendentes, e `--revisar` passa
por todos. Um falante criado com `t ... novo` aparece na rodada seguinte.

## 6. Verificação

- **Sincronização**: abra o YouTube em 3 ou 4 tempos do `relatorio.md` e confira se a fala começa
  ali, com até cerca de 1 s de diferença. Se houver cortes na transmissão, a tabela do relatório
  mostra um trecho para cada deslocamento. O limite entre dois trechos tem precisão de cerca de
  20 s. Uma fala do original que não foi ao ar aparece como "fora do vídeo".
- **Literal**: compare trechos com o vídeo, conferindo o texto e as trocas de falante conhecidas
  (presidente ↔ orador).
- **Nomes**: identifique os falantes da sessão A. Depois rode `processar` na sessão B (as
  sugestões são gravadas antes de você identificar), identifique e rode `avaliar B`.
- **Recursos**: confira o `recursos.json` (segundos por hora de áudio e pico da GPU em MiB). Se a
  GPU estourar, baixe `POC_BATCH_SIZE` para 4.

## LGPD

O embedding de voz é dado biométrico, um dado pessoal sensível. A base (`vozes/`) fica só na pasta
de dados desta máquina, fora do repositório, assim como os áudios e as transcrições. Com
`identificar --sem-biometria`, o nome fica só no `identificacao.json` do vídeo, e nenhum embedding
é gravado. Para apagar a base, apague a pasta `vozes/`.
