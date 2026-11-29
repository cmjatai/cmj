import re

from django import template

from cmj.sigad.models import CaixaPublicacao, Classe, Documento
from cmj.utils import time_of_period

register = template.Library()

# Identificador de vídeo do YouTube: letras, dígitos, hífen e sublinhado.
YOUTUBE_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{6,20}")


@register.simple_tag
def verbose_name(instance, field_name):
    return instance._meta.get_field(field_name).verbose_name.title()


@register.filter
def organize_avatars(pos, total):
    map_arranjo = {
        "0": 1,
        "1": 1,
        "2": 1,
        "3": 2,
        "4": 2,
        "5": 2,
        "6": 2,
        "7": 2,
        "8": 2,
        "9": 2,
    }
    return pos % map_arranjo[str(total if total <= 9 else 9)] == 0


@register.filter
def organize_direction_avatars(pos, total):
    map_arranjo = {
        "0": 1,
        "1": 1,
        "2": 2,
        "3": 2,
        "4": 2,
        "5": 3,
        "6": 3,
        "7": 4,
        "8": 4,
        "9": 4,
    }
    return pos % map_arranjo[str(total if total <= 9 else 9)] == 0


@register.filter
def organize_direction_horizontal_avatars(pos, total):
    map_arranjo = {
        "0": 1,
        "1": 1,
        "2": 2,
        "3": 3,
        "4": 2,
        "5": 3,
        "6": 3,
        "7": 4,
        "8": 4,
        "9": 5,
    }
    return pos % map_arranjo[str(total if total <= 9 else 9)] == 0


@register.filter
def inspect(obj):

    return obj.__dict__


@register.filter
def caixa_publicacao(key, classe):
    try:
        cp = CaixaPublicacao.objects.get(key=key, classe=classe)
        docs = cp.caixapublicacaorelationship_set.all()
        result = {
            "url_edit": "cmj.sigad:caixapublicacao%s_update"
            % ("classe" if classe else ""),
            "cp": cp,
            "docs": list(
                map(
                    lambda x: (
                        x.documento,
                        x.documento.nodes.filter(tipo=Documento.TPD_IMAGE)
                        .order_by("parent__ordem", "ordem")
                        .first(),
                    ),
                    docs,
                )
            ),
        }

        return result
    except:
        return None


@register.filter
def caixa_publicacao_popup(key, request):
    try:
        cks = request.COOKIES
        gets = request.GET

        if "popup_closed" in cks or "popup" in gets:
            return False

        excludes = []
        for k, pk in cks.items():
            if "popup_viewed_" in k:
                excludes.append(pk)

        # classe = Classe.objects.get(slug='popup')
        cp = CaixaPublicacao.objects.filter(key=key, classe__slug="popup").first()

        result = {
            "url_edit": "cmj.sigad:caixapublicacao%s_update"
            % ("classe" if cp.classe_id else ""),
            "cp": cp,
            "docs": [],
        }
        if not cp:
            return result

        docs = cp.caixapublicacaorelationship_set.exclude(id__in=excludes).order_by(
            "pk"
        )

        if not docs.exists():
            return result

        docs = docs.select_related("documento")

        result.update(
            {
                "docs": list(
                    map(
                        lambda x: (
                            x.documento,
                            x.documento.nodes.filter(tipo=Documento.TPD_IMAGE)
                            .order_by("ordem")[:1]
                            .first(),
                            x.id,
                        ),
                        docs,
                    )
                )
            }
        )
        return result
    except:
        return None


@register.filter
def sigad_url_video(parte, raiz=None):
    """Endereço no YouTube do vídeo de uma parte, lido do ``extra_data``.

    Serve à parte de vídeo que ficou sem o código do player em ``texto``. O
    ``extra_data`` é o da própria parte ou, sem ele, o do documento raiz. O
    identificador sai de ``id`` (consulta de vídeo) ou de ``id.videoId``
    (busca do canal). Sem identificador válido, devolve texto vazio.
    """
    for documento in (parte, raiz):
        dados = getattr(documento, "extra_data", None)
        if not isinstance(dados, dict):
            continue
        vid = dados.get("id")
        if isinstance(vid, dict):
            vid = vid.get("videoId")
        if isinstance(vid, str) and YOUTUBE_VIDEO_ID.fullmatch(vid):
            return "https://youtu.be/{}".format(vid)
    return ""


@register.filter
def video_duration(jdata):

    j = jdata

    if not j or "contentDetails" not in j or "duration" not in j["contentDetails"]:
        return ""

    d = j["contentDetails"]["duration"]

    return time_of_period(d)[0]


@register.filter
def list_in_informacao(node):
    classes = Classe.objects.filter(list_in_inf=True)

    if not classes.exists():
        return []

    if node:
        classes = classes.filter(parent=node)
    else:
        classe_first = (
            classes.filter(list_in_inf=True, parent__isnull=True)
            .order_by("codigo")
            .first()
        )

        classes = Classe.objects.filter(list_in_inf=True, parent=classe_first).order_by(
            "col_in_inf"
        )

        if not classes.exists():
            return []

        items = [[] for m in range(10)]

        try:
            for i in classes:
                if not i.col_in_inf:
                    i.col_in_inf = 1
                items[(i.col_in_inf % 10) - 1].append(i)

            items = list(filter(lambda x: len(x) > 0, items))
        except:
            pass
        classes = items

    return classes
