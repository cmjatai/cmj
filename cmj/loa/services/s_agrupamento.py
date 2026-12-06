import logging

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

logger = logging.getLogger(__name__)


class AgrupamentoService:
    """Regras da tela de edição do agrupamento (docs/specs/loa/edicao-agrupamento.md)."""

    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(AgrupamentoService, cls).__new__(cls)
        return cls._instance

    # ------------------------------------------------- prévia

    CAMPOS_DE_FINALIDADE_DA_PREVIA = ("finalidade_customizada", "finalidade_automatica")

    def finalidades_da_previa(self, agrupamento, coletiva):
        """Finalidades de uma coletiva da prévia com as chaves ``{marcador}`` trocadas
        (LOA-AGR-097).

        ``coletiva`` é um item de ``Agrupamento.preparar_dados_para_coletiva``. A troca é a
        mesma da emenda (``EmendaLoaService.substituir_marcadores``), feita sobre uma emenda
        não gravada com a LOA, a unidade, a entidade e o bairro da coletiva, como a
        coletiva gerada terá. Devolve as duas finalidades e se elas citam a entidade e o
        bairro por chave.
        """
        from cmj.loa.models import EmendaLoa

        emenda = EmendaLoa(
            loa=agrupamento.loa,
            unidade=coletiva.get("unidade"),
            entidade=coletiva.get("entidade"),
            bairro=coletiva.get("bairro"),
        )
        resultado = {}
        chaves = []
        for campo in self.CAMPOS_DE_FINALIDADE_DA_PREVIA:
            texto, achadas = EmendaLoa.service.substituir_marcadores(
                emenda, coletiva.get(campo) or ""
            )
            resultado[campo] = texto
            chaves.extend(achadas)
        resultado["finalidade_cita_entidade"] = any(
            c.startswith("entidade") for c in chaves
        )
        resultado["finalidade_cita_bairro"] = any(
            c.startswith("bairro") for c in chaves
        )
        return resultado

    # ------------------------------------------------- finalidade global nas emendas

    @staticmethod
    def fases_que_recebem_a_finalidade_global():
        """Fases em que a emenda recebe a finalidade global (LOA-AGR-098)."""
        from cmj.loa.models import EmendaLoa

        return (EmendaLoa.EDICAO_CONTABIL,)

    def forcar_finalidade_nas_emendas(self, user, agrupamento):
        """Copia a finalidade global do agrupamento para a finalidade de cada emenda dele
        em edição contábil e limpa o prefixo da finalidade (LOA-AGR-098 e 099).

        A finalidade vai como está gravada, com as chaves ``{marcador}``, que cada emenda
        troca pelos próprios valores. Devolve quantas emendas receberam a finalidade e
        quantas ficaram de fora por estarem em outra fase. Levanta ``PermissionDenied``
        ou ``ValidationError``.
        """
        from cmj.loa.models import EmendaLoa

        if (
            not user
            or user.is_anonymous
            or not user.has_perm("loa.emendaloa_full_editor")
        ):
            raise PermissionDenied(
                "Você não tem permissão para alterar a finalidade das Emendas."
            )

        finalidade = (agrupamento.finalidade or "").strip()
        if not finalidade:
            raise ValidationError(
                "O agrupamento não tem finalidade global para aplicar às Emendas."
            )

        emendas = list(
            EmendaLoa._base_manager.filter(
                agrupamentoemendaloa__agrupamento=agrupamento
            ).order_by("id")
        )
        if not emendas:
            raise ValidationError("O agrupamento não tem Emendas.")

        fases = self.fases_que_recebem_a_finalidade_global()
        alteradas = [e for e in emendas if e.fase in fases]
        fora = len(emendas) - len(alteradas)

        # o prefixo da finalidade é limpo: a finalidade global já é o texto inteiro
        dados = {"finalidade": finalidade, "prefixo_finalidade": ""}
        with transaction.atomic():
            for emenda in alteradas:
                # mesma regra da edição da emenda (LOA-EMD-070)
                EmendaLoa.service.validar_alteracao(user, emenda, dados)
                if any(
                    getattr(emenda, campo) != valor for campo, valor in dados.items()
                ):
                    for campo, valor in dados.items():
                        setattr(emenda, campo, valor)
                    emenda.save()

        return len(alteradas), fora

    # ------------------------------------------------- devolução para correção

    @staticmethod
    def fases_devolviveis():
        """Fases em que a emenda é devolvida pela tela do agrupamento (LOA-AGR-091, D8)."""
        from cmj.loa.models import EmendaLoa

        return (
            EmendaLoa.PROPOSTA_LIBERADA,
            EmendaLoa.EDICAO_CONTABIL,
            EmendaLoa.LIBERACAO_CONTABIL,
        )

    def validar_devolucao(self, user, agrupamento, emenda):
        """Confere se ``user`` pode devolver ``emenda`` pela tela de ``agrupamento``.

        Devolve o vínculo da emenda com ``agrupamento``, ou None quando ela não está
        em agrupamento. Levanta ``PermissionDenied`` ou ``ValidationError``
        (LOA-AGR-091, 092 e 095).
        """
        from cmj.loa.models import AgrupamentoEmendaLoa, EmendaLoa

        if (
            not user
            or user.is_anonymous
            or not user.has_perm("loa.emendaloa_full_editor")
        ):
            raise PermissionDenied(
                "Você não tem permissão para devolver Emendas para correção."
            )

        if emenda.loa_id != agrupamento.loa_id:
            raise ValidationError("A Emenda não é da LOA deste agrupamento.")

        # LOA-FASE-072: a coletiva não volta para a fase 10
        EmendaLoa.service.validar_fase_da_coletiva(emenda, EmendaLoa.PROPOSTA)

        if emenda.fase not in self.fases_devolviveis():
            fases = dict(EmendaLoa.FASE_CHOICE)
            nomes = ", ".join(f'"{fases[f]}"' for f in self.fases_devolviveis())
            raise ValidationError(
                f"Só é possível devolver para correção Emendas nas fases {nomes}."
            )

        vinculo = (
            AgrupamentoEmendaLoa.objects.filter(emendaloa=emenda)
            .select_related("agrupamento")
            .first()
        )
        if vinculo and vinculo.agrupamento_id != agrupamento.pk:
            raise ValidationError(
                f'A Emenda está no agrupamento "{vinculo.agrupamento.nome}". '
                "Devolva-a por lá."
            )
        return vinculo

    def devolver_emenda(self, user, agrupamento, emenda):
        """Devolve ``emenda`` para a fase 10 pela tela de ``agrupamento`` (LOA-AGR-091).

        Se a emenda está neste agrupamento, sai dele como na lixeira (LOA-AGR-043 e
        092), com os registros contábeis sincronizados. Devolve True quando ela saiu
        do agrupamento: quem chama gera de novo a finalidade dele.
        """
        from cmj.loa.models import EmendaLoa

        vinculo = self.validar_devolucao(user, agrupamento, emenda)

        with transaction.atomic():
            if vinculo:
                # mesmos passos da lixeira: os registros ficam com a emenda (LOA-AGR-046)
                try:
                    agrupamento.sync()
                    emenda.sync()
                except Exception as e:
                    logger.error("Erro ao sincronizar agrupamento e emenda: %s", e)
                vinculo.delete()

            emenda.refresh_from_db()
            emenda.fase = EmendaLoa.PROPOSTA
            emenda._usuario_fase = user  # LOA-FASE-067
            emenda.save()

        return vinculo is not None
