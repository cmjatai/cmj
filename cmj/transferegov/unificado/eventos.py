"""Eventos da linha do tempo (docs/specs/transferegov/registro-unificado.md, TGV-UNI-030 a
032, D3; docs/specs/transferegov/instrumento.md, TGV-INS-024)."""

from datetime import timedelta

from cmj.transferegov.models import EventoDaTransferencia


class MontadorDeEventos:
    """Builder: os eventos de uma transferência a partir dos campos dela. Envio,
    resultado, celebração, assinatura e prazo da prestação de contas são marcos; a
    vigência é um período; sem fim de vigência, um fim projetado sai do resultado ou do
    envio mais 180 dias, com origem estimada."""

    Tipo = EventoDaTransferencia.Tipo
    Origem = EventoDaTransferencia.Origem
    PROJECAO_EM_DIAS = 180

    MARCOS = (
        (Tipo.ENVIO, "data_envio"),
        (Tipo.RESULTADO, "data_resultado"),
        (Tipo.CELEBRACAO, "data_celebracao"),
        (Tipo.ASSINATURA, "data_assinatura"),
        (Tipo.PRAZO_CONTAS, "prazo_prestacao_contas"),
    )

    def eventos(self, transferencia, campos):
        eventos = [
            EventoDaTransferencia(
                transferencia=transferencia,
                tipo=tipo,
                inicio=getattr(campos, campo),
                origem=self.Origem.FONTE,
            )
            for tipo, campo in self.MARCOS
            if getattr(campos, campo)
        ]
        if campos.vigencia_inicio or campos.vigencia_fim:
            eventos.append(
                EventoDaTransferencia(
                    transferencia=transferencia,
                    tipo=self.Tipo.VIGENCIA,
                    inicio=campos.vigencia_inicio,
                    fim=campos.vigencia_fim,
                    origem=self.Origem.FONTE,
                    inconsistente=campos.vigencia_inconsistente,
                )
            )
        projetado = self.fim_projetado(campos)
        if projetado:
            eventos.append(
                EventoDaTransferencia(
                    transferencia=transferencia,
                    tipo=self.Tipo.FIM_PROJETADO,
                    inicio=projetado,
                    origem=self.Origem.ESTIMADA,
                )
            )
        return eventos

    def fim_projetado(self, campos):
        if campos.vigencia_fim:
            return None
        if campos.data_resultado:
            return campos.data_resultado
        if campos.data_envio:
            return campos.data_envio + timedelta(days=self.PROJECAO_EM_DIAS)
        return None
