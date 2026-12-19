# Core: administração das contas de usuário

Status: implementado
Última verificação: 2026-12-14 (branch `arq-perfil-isolado`, sobre o commit `3e5cf9940`)
Código principal: `cmj/core/services/s_alcance_conta.py`, `cmj/core/services/s_nome_conta.py`,
`cmj/core/models.py`, `cmj/core/views_auth.py`, `cmj/core/views.py`, `cmj/core/forms_auth.py`, `cmj/core/admin.py`
Testes: `cmj/core/tests/test_contas.py`, `cmj/core/tests/test_senha_do_perfil.py`
Quando ler: Antes de criar outro ponto que altere conta ou de mexer em superusuário, nome da conta,
recuperação de senha ou login.

Quem administra contas alcança todas, menos as de superusuário, que só outro superusuário altera ou
exclui. A regra fica num lugar só, o `AlcanceDaConta`, que as telas de usuário, o admin do Django e o
token da API consultam. O nome da conta é texto puro em todo o portal.

## Escopo

- Editar e excluir conta em `/sistema/usuario` (`UserCrud`) e no admin do Django (`UserAdmin`).
- Os campos que dão acesso à administração, `is_staff` e `is_superuser`, e o vínculo de login social.
- O nome da conta, e como as telas o mostram.
- Ligar a conta, recuperar a senha e conferi-la nas telas de login.

As permissões sobre o model de usuário (`core.change_user`, `core.delete_user`) continuam exigidas em
cada ponto, antes desta regra.

## Regras

- CORE-CTA-001 [implementado] Em `/sistema/usuario`, abrir ou gravar a edição e a exclusão de uma
  conta de superusuário responde 403 a quem não é superusuário, e a conta fica como estava. Vale
  para todos os campos, entre eles a senha e o e-mail. Evidência:
  `cmj/core/services/s_alcance_conta.py::AlcanceDaConta`,
  `cmj/core/views_auth.py::ContaAlcancadaMixin`.
- CORE-CTA-002 [implementado] A página de detalhe da conta continua aberta a quem tem a permissão de
  detalhe, sem os botões de editar e excluir quando a conta é de superusuário e quem vê não é.
  Evidência: `cmj/core/views_auth.py::UserCrud.BaseMixin.update_url`,
  `cmj/core/views_auth.py::UserCrud.BaseMixin.delete_url`,
  `cmj/core/views_auth.py::UserCrud.BaseMixin.alcanca_conta`.
- CORE-CTA-003 [implementado] No admin do Django, a conta de superusuário abre só para leitura a
  quem não é superusuário. Gravar a edição, e abrir ou gravar a troca de senha e a exclusão,
  respondem 403. A exclusão em lote que inclui uma conta dessas não exclui nenhuma. Evidência:
  `cmj/core/admin.py::UserAdmin.has_change_permission`,
  `cmj/core/admin.py::UserAdmin.has_delete_permission`.
- CORE-CTA-004 [implementado] No admin do Django, `is_staff` e `is_superuser` são só leitura para
  quem não é superusuário, também na própria conta. A tela `/sistema/usuario` não tem esses campos.
  Evidência: `cmj/core/admin.py::UserAdmin.get_readonly_fields`,
  `cmj/core/services/s_alcance_conta.py::AlcanceDaConta.campos_somente_leitura`.
- CORE-CTA-005 [implementado] No admin do Django, o vínculo entre uma identidade de login social e
  uma conta só é visto e alterado por superusuário, mesmo que outra conta receba a permissão do
  model. Evidência: `cmj/core/admin.py::SoDeSuperusuario`,
  `cmj/core/admin.py::LoginSocialSoDeSuperusuarioAdmin`.
- CORE-CTA-006 [implementado] O nome da conta (`first_name` e `last_name`) é texto puro: os sinais
  `<` e `>` são retirados ao gravar e ao carregar o registro, venha o nome da própria pessoa, de
  quem administra contas ou do login social. A gravação parcial que não carrega o nome não o altera.
  Evidência: `cmj/core/models.py::User.from_db`, `cmj/core/models.py::User`,
  `cmj/core/services/s_nome_conta.py::NomeDaConta`.
- CORE-CTA-007 [implementado] As telas que montam HTML com o nome e o e-mail da conta, ou com o nome
  da área de trabalho e do grupo dela, mostram esses textos escapados: a lista de usuários, "Meu
  perfil", a lista de áreas de trabalho e a de operadores. O detalhe do CRUD escapa todo campo de
  e-mail. Evidência: `cmj/core/views_auth.py::CmjUserChangeView.get_context_data`,
  `cmj/core/views_auth.py::UserCrud.ListView.hook_usuario`,
  `cmj/core/views_auth.py::UserCrud.ListView.hook_areatrabalho_set`,
  `cmj/core/views.py::AreaTrabalhoCrud.ListView.hook_operadores`,
  `cmj/core/views.py::OperadorAreaTrabalhoCrud.ListView.hook_user`,
  `sapl/crispy_layout_mixin.py::get_field_display`.
- CORE-CTA-011 [implementado] O detalhe do CRUD troca o texto que parece endereço por áudio, vídeo,
  YouTube, Facebook ou link, e a lista do CRUD, por link. Nos dois o texto entra escapado no elemento:
  as aspas do nome de uma conta, ou de qualquer outro campo, não criam atributo. Evidência:
  `_templates/v2018/crud/detail_column_widget.html:7-39`, `_templates/v2018/crud/list.html:75-76`.
- CORE-CTA-010 [implementado] O e-mail da conta, que é o login, não aceita os sinais `<` e `>`: a
  tela de usuários e o admin do Django recusam a gravação com uma mensagem. Evidência:
  `cmj/core/models.py::User`, `cmj/core/services/s_nome_conta.py::NomeDaConta.conferir_email`.
- CORE-CTA-008 [implementado] Só quem administra contas liga e desliga uma conta. O portal não tem
  endereço de confirmação por e-mail. Evidência: `cmj/core/forms_auth.py::CmjUserAdminForm`.
- CORE-CTA-009 [implementado] O e-mail de recuperação de senha leva ao endereço do portal
  (`BASE_URL`), qualquer que seja o `Host` da requisição que o pediu, no assunto, no texto e no
  link. Evidência: `cmj/core/forms_auth.py::RecuperarSenhaForm.save`,
  `_templates/v2018/core/user/recuperar_senha_email.html:15`.
- CORE-CTA-012 [implementado] A senha vale como foi digitada: nenhuma tela que a define ou confere limita o
  tamanho dela nem retira os espaços das pontas. São `/login/`, a da ouvidoria, o login do v6, "Meu
  perfil" e a de usuários. Evidência: `cmj/core/forms_auth.py::LoginForm`,
  `cmj/core/forms_auth.py::CmjUserChangeForm`, `cmj/core/forms_auth.py::CmjUserAdminForm`,
  `_frontend/v6/src/components/PortalCmjConnect.vue:35`.

O token da API segue a mesma regra: API-AUTH-012 a 015, em [login.md](../api/login.md).

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7, no recorte desta spec, em 2026-12-14.

## Dúvidas

Nenhuma.

## Fora do escopo

- Os grupos e as permissões que quem administra contas concede.
- As contas do servidor isolado, criadas e habilitadas por comando:
  [perfis.md](../infra/perfis.md) (INFRA-PRF-063 a 070).
- A exclusão de usuário com registros ligados a ele: [arq-rede-interna.md](../infra/arq-rede-interna.md)
  (INFRA-ARQ-022 a 024).
