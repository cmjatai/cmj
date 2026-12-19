# Genia: conexão e controle de cotas

Status: implementado
Última verificação: 2026-11-19 (branch `refactor/genia`, sobre o commit `d6741e498`)
Código principal: `cmj/utils/genia/base.py`, `cmj/core/models.py` (`IAQuota`, `IAQuotasLog`)
Testes: `cmj/utils/tests/test_genia.py`
Quando ler: Antes de criar ou alterar serviço de IA, ou de mexer na conexão com a Gemini e no
controle de cotas.

As regras `[implementado]` foram pedidas na refatoração de 2026-11-19 e têm teste. As `[observado]`
descrevem comportamento herdado, obtido por leitura do código, sem chamar a API Gemini.

## Escopo

`IAGenaiBase`: cliente da API Gemini, escolha da cota e do modelo, registro de consumo, montagem da
configuração de geração e contagem de tokens. É a classe-base de todos os serviços do pacote.

## Regras

### Responsabilidade

- GENIA-BASE-002 [implementado] A classe-base não conhece nenhuma funcionalidade: a configuração
  padrão não tem system instruction nem tools, e responde em `application/json` com temperatura 0.1,
  `top_k` 40 e `top_p` 0.95. Evidência: `cmj/utils/genia/base.py::IAGenaiBase`.
- GENIA-BASE-014 [implementado] Cada serviço declara a própria cota: `quota_service_name` com uma
  chave de `IAQuota.ServicosAutorizados`, ou `quota_exempt = True`. O nome da classe não participa da
  autorização. Evidência: `cmj/utils/genia/chat.py::IAChatService`,
  `cmj/utils/genia/classificacao.py::IAClassificacaoMateriaService`,
  `cmj/utils/genia/similaridade.py::IAAnaliseSimilaridadeService`,
  `cmj/utils/genia/embeddings.py::IAEmbeddingService`,
  `cmj/utils/genia/loa_agrupamento.py::IAEmentaEmendaColetivaError.__init__`.

### Conexão

- GENIA-BASE-001 [implementado] Instanciar qualquer serviço sem `settings.GEMINI_API_KEY` levanta
  `ValueError`. Com a chave, cada instância cria o próprio `genai.Client`. Evidência:
  `cmj/utils/genia/base.py::IAGenaiBase.__init__`.

### Seleção da cota

- GENIA-BASE-003 [implementado] Serviço sem `quota_service_name` não obtém cota:
  `retrieve_quota_if_available` levanta `IAQuotaUnavailableError`. Evidência:
  `cmj/utils/genia/base.py::IAGenaiBase.retrieve_quota_if_available`.
- GENIA-BASE-004 [implementado] Só serve a cota que está ativa, tem a chave do serviço em
  `servicos_autorizados` e cuja soma de `peso` dos logs da data local de hoje é menor que
  `quota_diaria`. Sem nenhuma, levanta `IAQuotaUnavailableError`. Evidência:
  `cmj/utils/genia/base.py::IAGenaiBase.retrieve_quota_if_available`,
  `cmj/core/models.py:1081-1101`.
- GENIA-BASE-005 [implementado] Entre as cotas que servem, `ascending=True` escolhe a de menor
  `quota_diaria` e `ascending=False`, a de maior. A escolhida define `self.ia_model_name`. Evidência:
  `cmj/core/models.py::IAQuotaManager.quotas_with_margin`,
  `cmj/utils/genia/base.py::IAGenaiBase.retrieve_quota_if_available`.
- GENIA-BASE-006 [implementado] Com `ia_model_name` informado, só a cota desse modelo serve. Se ela
  não existir ou não tiver margem, levanta `IAQuotaUnavailableError`, sem recorrer a outro modelo.
  Evidência: `cmj/utils/genia/base.py::IAGenaiBase.retrieve_quota_if_available`.

### Geração e consumo

- GENIA-BASE-007 [implementado] `generate_content` chama a API com o modelo da cota selecionada e,
  depois da resposta, registra um `IAQuotasLog` de peso 1. Evidência:
  `cmj/utils/genia/base.py::IAGenaiBase.generate_content`.
- GENIA-BASE-008 [implementado] Se a chamada à API falhar, a exceção sobe e nenhum consumo é
  registrado. Evidência: `cmj/utils/genia/base.py::IAGenaiBase.generate_content`.
- GENIA-BASE-009 [implementado] Sem cota disponível, a API não é chamada. Evidência:
  `cmj/utils/genia/base.py::IAGenaiBase.generate_content`.
- GENIA-BASE-010 [implementado] Serviço `quota_exempt` chama o modelo de `ia_model_name` sem
  consultar nem registrar `IAQuota`. Evidência:
  `cmj/utils/genia/base.py::IAGenaiBase.generate_content`.
- GENIA-BASE-015 [acordado] Com `quota=`, `generate_content` usa o modelo dessa cota sem consultar a
  margem de novo e registra o consumo nela. Permite que um laço obtenha a cota uma vez e não pare
  quando ela se esgota no meio (GENIA-SIM-009). Sem teste. Evidência:
  `cmj/utils/genia/base.py::IAGenaiBase.generate_content`.
- GENIA-BASE-011 [implementado] Com `tools`, a configuração ativa o function calling automático,
  limitado a `max_remote_calls` (10) chamadas. Parâmetro de geração com valor `None` não é enviado.
  Evidência: `cmj/utils/genia/base.py::IAGenaiBase`.

### Utilidades

- GENIA-BASE-012 [implementado] `update_or_create_llm_models_in_quotamodel` cria uma `IAQuota` para
  cada modelo listado pela API (inativa, `quota_diaria` 0, sem serviços) e atualiza só a `descricao`
  das existentes. Percorre todas as páginas da listagem. Evidência:
  `cmj/utils/genia/base.py::IAGenaiBase`.
- GENIA-BASE-013 [implementado] `count_tokens_in_text` devolve 0 quando a API falha, e registra o
  erro em log. Não consome cota. Evidência:
  `cmj/utils/genia/base.py::IAGenaiBase.count_tokens_in_text`.

## Decisões

- Margem verificada antes e consumo gravado depois, sem lock: chamadas simultâneas podem ultrapassar
  `quota_diaria`. Aceito.
- O consumo é por chamada, com peso 1, e não por tokens. Aceito.

## Fora do escopo

Tela de administração de `IAQuota` (`cmj/core/admin.py`) e as regras de cada serviço, descritas nas
demais specs desta pasta.
