import pytest
from django.contrib.contenttypes.models import ContentType
from django.http import Http404
from django.urls import reverse
from model_bakery import baker

from cmj.core.models import CertidaoPublicacao
from cmj.core.services.s_certidao import AlvosDeCertidao, GeradorDeCertidao


def _ct(model):
    return ContentType.objects.get_for_model(model).id


@pytest.mark.django_db
class TestAlvosDeCertidao:
    def test_model_fora_da_lista_e_404(self):
        from cmj.core.models import AreaTrabalho

        with pytest.raises(Http404):
            AlvosDeCertidao().model_de(_ct(AreaTrabalho))

    def test_content_type_inexistente_e_404(self):
        with pytest.raises(Http404):
            AlvosDeCertidao().model_de(99999999)

    def test_campo_que_nao_e_arquivo_e_404(self):
        from sapl.norma.models import NormaJuridica

        with pytest.raises(Http404):
            GeradorDeCertidao().objeto(_ct(NormaJuridica), 1, "ementa")

    def test_registro_inexistente_e_404(self):
        from sapl.norma.models import NormaJuridica

        with pytest.raises(Http404):
            GeradorDeCertidao().objeto(_ct(NormaJuridica), 999999, "texto_integral")


@pytest.mark.django_db
def test_get_com_campo_invalido_nao_cancela_certidao(client, admin_user):
    from sapl.norma.models import NormaJuridica

    norma = baker.make(NormaJuridica)
    cert = baker.make(
        CertidaoPublicacao, content_object=norma, field_name="texto_integral"
    )
    client.force_login(admin_user)
    url = reverse(
        "cmj.core:certidaopublicacao_create",
        kwargs={
            "content_type": _ct(NormaJuridica),
            "pk": norma.pk,
            "field_name": "ementa",
        },
    )
    assert client.get(url).status_code == 404
    cert.refresh_from_db()
    assert cert.cancelado is False


@pytest.mark.django_db
def test_falha_na_geracao_nao_cancela_a_anterior(admin_user, monkeypatch):
    from sapl.norma.models import NormaJuridica

    norma = baker.make(NormaJuridica, texto_integral="x.pdf")
    cert = baker.make(
        CertidaoPublicacao, content_object=norma, field_name="texto_integral"
    )

    def falha(*a, **k):
        raise RuntimeError

    monkeypatch.setattr(CertidaoPublicacao, "gerar_certidao", falha)
    ok, motivo = GeradorDeCertidao().gerar(admin_user, norma, "texto_integral")
    assert (ok, motivo) == (False, "erro")
    cert.refresh_from_db()
    assert cert.cancelado is False
