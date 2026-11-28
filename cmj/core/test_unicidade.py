"""Unicidade que conta o campo vazio como valor (docs/specs/core/unicidade.md)."""

import pytest
from django import forms
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import IntegrityError, transaction
from django.urls import get_resolver
from rest_framework.validators import UniqueTogetherValidator

from autoapi.autoapi import ApiViewSetConstrutor
from cmj.core.models import Bairro
from cmj.diarios.forms import VinculoDocDiarioOficialForm
from cmj.diarios.models import DiarioOficial, TipoDeDiario, VinculoDocDiarioOficial
from sapl.base.models import Metadata

pytestmark = pytest.mark.django_db


class Restricao:
    """A mesma regra nas três portas: validação do Django, validador da API e banco."""

    @staticmethod
    def validador_da_api(model):
        get_resolver().url_patterns  # as rotas montam os viewsets gerados
        serializer = ApiViewSetConstrutor.get_viewset_for_model(
            model
        ).serializer_class()
        return [
            validador
            for validador in serializer.validators
            if isinstance(validador, UniqueTogetherValidator)
        ]

    @staticmethod
    def banco_recusa(model, **campos):
        with pytest.raises(IntegrityError), transaction.atomic():
            model.objects.create(**campos)


@pytest.fixture
def diario():
    tipo = TipoDeDiario.objects.create(descricao="Diário Oficial")
    return DiarioOficial.objects.create(descricao="Edição 1", tipo=tipo, edicao=1)


@pytest.mark.spec("CORE-UNI-001")
def test_metadado_repetido_com_vazio_e_recusado():
    tipo = ContentType.objects.get_for_model(Bairro)
    Metadata.objects.create(content_type=tipo, object_id=None, metadata={})

    with pytest.raises(ValidationError):
        Metadata(content_type=tipo, object_id=None).validate_constraints()
    Metadata(content_type=tipo, object_id=1).validate_constraints()

    Restricao.banco_recusa(Metadata, content_type=tipo, object_id=None, metadata={})
    assert Metadata.objects.count() == 1

    (validador,) = Restricao.validador_da_api(Metadata)
    assert validador.nulls_distinct is False


@pytest.mark.spec("CORE-UNI-002")
def test_vinculo_repetido_com_vazio_e_recusado_com_a_mensagem_do_form(diario):
    tipo = ContentType.objects.get_for_model(Bairro)
    VinculoDocDiarioOficial.objects.create(
        diario=diario, content_type=tipo, object_id=None
    )

    with pytest.raises(ValidationError):
        VinculoDocDiarioOficial(
            diario=diario, content_type=tipo, object_id=None
        ).validate_constraints()

    # o form do legado traduz o código unique_together, que a restrição mantém
    class VinculoForm(forms.ModelForm):
        class Meta:
            model = VinculoDocDiarioOficial
            fields = ("content_type", "object_id", "diario", "pagina")
            error_messages = VinculoDocDiarioOficialForm._meta.error_messages

    form = VinculoForm(
        {"content_type": tipo.pk, "object_id": "", "diario": diario.pk, "pagina": 1}
    )
    assert not form.is_valid()
    assert form.errors[NON_FIELD_ERRORS] == ["Documento Já Registrado no Diário"]

    Restricao.banco_recusa(
        VinculoDocDiarioOficial, diario=diario, content_type=tipo, object_id=None
    )
    assert VinculoDocDiarioOficial.objects.count() == 1

    (validador,) = Restricao.validador_da_api(VinculoDocDiarioOficial)
    assert validador.nulls_distinct is False
