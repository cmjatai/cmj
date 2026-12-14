from django.conf import settings


def areatrabalho(request):
    if request.user.is_anonymous:
        return {}
    result = {"areatrabalho": []}
    for at in request.user.areatrabalho_set.all():
        result["areatrabalho"].append({"pk": at.pk, "nome": at.nome})
    return result


def debug(request):
    return {"DEBUG": settings.DEBUG}


def base_url(request):
    return {"base_url": settings.BASE_URL}


def modulos(request):
    """``modulos.<nome>`` só existe com o módulo opcional neste servidor: a permissão não
    basta, porque o superusuário tem toda permissão (docs/specs/infra/perfis.md)."""
    return {"modulos": {modulo.nome: True for modulo in settings.MODULOS_ATIVOS}}


def nome_do_perfil(request):
    """O perfil de implantação, que o v6 lê na página (docs/specs/infra/perfis.md)."""
    return {"nome_do_perfil": settings.NOME_DO_PERFIL}
