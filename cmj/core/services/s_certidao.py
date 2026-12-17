from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.http import Http404

from cmj.core.models import CertidaoPublicacao


class AlvosDeCertidao:
    """Registry do que pode receber certidão de publicação: model e campo de arquivo.

    A rota de criação recebe o model e o campo na URL; só o que está aqui vale.
    """

    ALVOS = {
        "materia.materialegislativa": ("texto_original",),
        "norma.normajuridica": ("texto_integral",),
        "protocoloadm.documentoadministrativo": ("texto_integral",),
        "sessao.sessaoplenaria": ("upload_pauta", "upload_ata"),
    }

    def __init__(self, alvos=None):
        self.alvos = self.ALVOS if alvos is None else alvos

    def model_de(self, content_type_id):
        """Model do ``ContentType`` da URL, ou 404 se não aceita certidão."""
        try:
            ct = ContentType.objects.get_for_id(content_type_id)
        except ContentType.DoesNotExist:
            raise Http404
        if f"{ct.app_label}.{ct.model}" not in self.alvos:
            raise Http404
        model = apps.get_model(ct.app_label, ct.model)
        if model is None:
            raise Http404
        return model

    def campo_valido(self, model, field_name):
        return field_name in self.alvos.get(
            f"{model._meta.app_label}.{model._meta.model_name}", ()
        )


class GeradorDeCertidao:
    """Gera a certidão de publicação de um registro (Template Method simples:
    valida alvo e campo, depois cancela a anterior e gera a nova, tudo ou nada)."""

    def __init__(self, alvos=None):
        self.alvos = alvos or AlvosDeCertidao()

    def objeto(self, content_type_id, pk, field_name):
        """O registro e o campo, ou 404 para model, campo ou registro fora do alvo."""
        model = self.alvos.model_de(content_type_id)
        if not self.alvos.campo_valido(model, field_name):
            raise Http404
        try:
            return model.objects.get(pk=pk)
        except model.DoesNotExist:
            raise Http404

    def gerar(self, usuario, obj, field_name):
        """Gera a certidão; devolve ``(ok, motivo)``. Quem não é superusuário não
        substitui certidão existente. A anterior só é cancelada se a nova sai."""
        certidao = obj.certidao
        if certidao and not usuario.is_superuser:
            return True, ""
        if not getattr(obj, field_name):
            return False, "sem_arquivo"
        try:
            with transaction.atomic():
                if certidao:
                    certidao.cancelado = True
                    certidao.certificado = None
                    certidao.save()
                CertidaoPublicacao.gerar_certidao(usuario, obj, field_name)
        except Exception:
            return False, "erro"
        return True, ""
