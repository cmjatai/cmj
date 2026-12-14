"""Quem altera um texto articulado e os dispositivos dele fora das telas
(docs/specs/api/acesso.md).

- ``EdicaoDoTexto`` (Policy): se um usuário edita um texto. É a regra de
  ``TextoArticulado.has_edit_permission``, que as telas usam com a requisição e as mensagens.
- ``AcaoDoEditor`` (Specification): em que dispositivos o editor das telas age, com um texto
  aberto.
- ``ServicoDoTextoArticulado`` e ``ServicoDoDispositivo`` (serviços do model, contrato de
  docs/specs/servico/contrato.md): a API gerada os aplica em toda gravação.

Este módulo é importado pelo ``models.py`` do app: os models são alcançados por
``self.model`` e pelas relações, nunca por import direto.
"""

from django.core.exceptions import ValidationError

from cmj.core.services.s_model import CmjServicoDoModel
from sapl.compilacao.estados import (
    STATUS_TA_EDITION,
    STATUS_TA_PRIVATE,
    STATUS_TA_PUBLIC,
)


class EdicaoDoTexto:
    """O texto privado é editado pelo dono; o público e o que está em edição, por quem tem a
    permissão de edição, com o texto desbloqueado. O texto imutável não é editado."""

    EDITAR = "compilacao.change_dispositivo_edicao_dinamica"
    DESBLOQUEAR = "compilacao.unlock_textoarticulado"

    def permite(self, usuario, texto):
        if usuario is None or not usuario.is_authenticated:
            return False
        if texto.privacidade == STATUS_TA_PRIVATE:
            return self._dono(usuario, texto) and texto.can_use_dynamic_editing(usuario)
        return (
            texto.privacidade in (STATUS_TA_PUBLIC, STATUS_TA_EDITION)
            and (not texto.editing_locked or usuario.has_perm(self.DESBLOQUEAR))
            and usuario.has_perm(self.EDITAR)
            and (not texto.editable_only_by_owners or self._dono(usuario, texto))
        )

    @staticmethod
    def _dono(usuario, texto):
        return texto.owners.filter(pk=usuario.pk).exists()


class AcaoDoEditor:
    """Uma ação do editor das telas sobre um dispositivo, com o texto que está aberto.

    O editor age no texto aberto. No dispositivo de outro texto que o aberto altera, só faz o
    que a tela oferece nele, e nada que mexa no resto daquele texto. Alcançar os demais faz
    parte só do registro de compilação, que tem permissão própria."""

    COMPILAR = "compilacao.change_dispositivo_registros_compilacao"
    VIGENCIA_GLOBAL = "compilacao.change_dispositivo_de_vigencia_global"
    FORMS_DE_REGISTRO = (
        "get_form_alteracao",
        "get_form_revogacao",
        "get_form_inclusao",
    )
    NO_DISPOSITIVO_ALTERADO = (
        "get_actions",
        "get_form_base",
        "json_delete_item_dispositivo",
        "json_drag_move_dpt_alterado",
    )

    def __init__(self, nome):
        self.nome = nome

    @property
    def registra(self):
        """As ações de registro levam isso no nome: ``json_add_next_registra_inclusao``."""
        return self.nome in self.FORMS_DE_REGISTRO or "_registr" in self.nome

    def permite(self, usuario, texto_id, dispositivo):
        do_texto = dispositivo.ta_id == texto_id
        if self.nome in self.FORMS_DE_REGISTRO:
            # o dispositivo é o bloco de alteração; os alterados vão no formulário
            return do_texto and usuario.has_perm(self.COMPILAR)
        if self.registra:
            return usuario.has_perm(self.COMPILAR)
        if self.nome == "json_set_dvt":
            return do_texto and usuario.has_perm(self.VIGENCIA_GLOBAL)
        return do_texto or (
            dispositivo.ta_publicado_id == texto_id
            and self.nome in self.NO_DISPOSITIVO_ALTERADO
        )


class ServicoDoTextoArticulado(CmjServicoDoModel):

    def pode(self, usuario, acao, obj=None):
        """Excluir um texto leva todos os dispositivos dele: só superusuário, como na tela."""
        return acao != "delete" or usuario.is_superuser

    def validar(self, usuario, obj, relacoes, criando):
        """Desbloquear tem permissão própria, como no editor."""
        if criando or obj.editing_locked:
            return
        bloqueado = self.model._base_manager.filter(pk=obj.pk, editing_locked=True)
        if bloqueado.exists() and not usuario.has_perm(EdicaoDoTexto.DESBLOQUEAR):
            raise ValidationError(
                {"editing_locked": "Você não tem permissão para desbloquear o texto."}
            )


class ServicoDoDispositivo(CmjServicoDoModel):
    """O dispositivo é gravado e excluído por quem edita o texto a que pertence, e só se
    liga a textos que a pessoa também edita."""

    ACOES_DE_ESCRITA = ("update", "delete")
    # relação do dispositivo: caminho dela até o texto
    LIGACOES = {
        "ta": None,
        "ta_publicado": None,
        "publicacao": "ta",
        "dispositivo_pai": "ta",
        "dispositivo_raiz": "ta",
        "dispositivo_vigencia": "ta",
        "dispositivo_atualizador": "ta",
        "dispositivo_subsequente": "ta",
        "dispositivo_substituido": "ta",
    }
    RECUSA = "Você não edita o texto articulado deste registro."
    OUTRO_TEXTO = (
        "O dispositivo e o superior dele precisam ser do mesmo texto articulado."
    )

    def __init__(self, edicao=EdicaoDoTexto()):
        self.edicao = edicao

    def pode(self, usuario, acao, obj=None):
        if acao not in self.ACOES_DE_ESCRITA or obj is None:
            return True
        return self.edicao.permite(usuario, obj.ta)

    def validar(self, usuario, obj, relacoes, criando):
        gravado = None if criando else self.model._base_manager.get(pk=obj.pk)
        if gravado and not self.edicao.permite(usuario, gravado.ta):
            raise ValidationError({"ta": self.RECUSA})

        erros = {
            campo: self.RECUSA
            for campo, texto in self._textos_ligados(obj, gravado)
            if not self.edicao.permite(usuario, texto)
        }
        if erros:
            raise ValidationError(erros)
        self._validar_estrutura(obj, gravado)

    def _validar_estrutura(self, obj, gravado):
        """A exclusão leva os dispositivos inferiores, e por isso a estrutura não passa de um
        texto a outro."""
        mudou = (
            gravado is None
            or gravado.ta_id != obj.ta_id
            or gravado.dispositivo_pai_id != obj.dispositivo_pai_id
        )
        if mudou and obj.dispositivo_pai and obj.dispositivo_pai.ta_id != obj.ta_id:
            raise ValidationError({"dispositivo_pai": self.OUTRO_TEXTO})
        if (
            gravado
            and gravado.ta_id != obj.ta_id
            and gravado.dispositivos_filhos_set.exists()
        ):
            raise ValidationError({"ta": self.OUTRO_TEXTO})

    def _textos_ligados(self, obj, gravado):
        """Os textos das relações que a gravação cria ou troca. As que já estavam no
        registro não são conferidas de novo."""
        for campo, caminho in self.LIGACOES.items():
            coluna = f"{campo}_id"
            valor = getattr(obj, coluna)
            if valor is None or gravado and getattr(gravado, coluna) == valor:
                continue
            ligado = getattr(obj, campo)
            yield campo, getattr(ligado, caminho) if caminho else ligado
