---
paths:
  - "cmj/api/**"
  - "sapl/api/**"
  - "autoapi/**"
---

# API

- **API** (`docs/specs/api/`):
  - `ApiViewSetConstrutor.build_class` gera `/api/<app_label>/<model>/` para os apps ou models
    informados. Personalize com `@customize(Model)` em `cmj/api/views_<app>.py`,
    `cmj/api/loa/views/` ou `sapl/api/views_<app>.py`. Módulo novo entra em `import_modules` de
    `cmj/api/views.py` ou de `sapl/api/views.py`.
  - Os módulos de serializers e de filtersets não importam `sapl.api.views`. Interrompem a
    inicialização: módulo configurado que não importa ou que é lido pela metade, e classe achada
    pelo nome com `Meta.model` de outro app.
  - Serializers herdam `CmjSerializerMixin`. Campo que não pode sair para todos é retirado na
    classe do serializer (`get_fields`), não no viewset: `expand` e as actions usam a classe, e
    filtro e ordenação gerados só valem para campo que o serializer entrega ao usuário.
  - O `CmjSerializerMixin` já aplica a todas as rotas: num model com o par `ip` e `user` (quem fez
    o registro), os dois só saem para superusuário, assim como as chaves de armazenamento dentro
    de `metadata` (`s3_aws`, `s3_cmj`, `locaweb`); as demais relações com o model de usuário só
    saem para quem tem `list_` do model; `owner` e `modifier` são preenchidos pelo servidor nas
    gravações, sem aceitar valor do cliente.
  - A visibilidade dos registros de um model fica no `get_queryset` do viewset, com a regra numa
    classe de serviço do app (exemplo: `sapl/compilacao/services/s_visibilidade.py`); o `expand`
    e as actions de arquivo consultam esse ponto, e o canal de sincronização por WebSocket manda
    o aviso desses models sem o conteúdo do registro.
  - `get_all=true` só devolve a lista inteira até `API_GET_ALL_MAX_ITEMS` (2.000) para quem não
    tem `list_` do model: tela pública que use `get_all` precisa filtrar por um registro pai.
    `expand` aceita até 8 caminhos por requisição; acima disso a resposta é 400.
  - O model de usuário e o registro de auditoria não têm rota (`core/user`, `core/auditlog`):
    contas, senhas, grupos e permissões ficam nas telas de usuário, e a auditoria, na tela de
    pesquisa. A auditoria não guarda o campo `password` (`AuditoriaService`).
