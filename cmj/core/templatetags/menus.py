import logging

import yaml
from django import template
from django.conf import settings
from django.core.cache import cache
from django.urls.base import reverse
from django.utils.translation import gettext_lazy as _

from cmj.sigad.models import Classe, Documento
from cmj.utils import get_breadcrumb_classes

logger = logging.getLogger(__name__)

register = template.Library()


def breadcrumb_function(context):

    rcontext = {"classes": [], "request": context["request"], "user": context["user"]}

    try:
        if "breadcrumb_classes" in context:
            breadcrumb_classes = context.get("breadcrumb_classes", [])
        else:
            get_breadcrumb_classes(context, request=context["request"])
            breadcrumb_classes = context.get("breadcrumb_classes", [])

        if breadcrumb_classes:
            # Remove o último item se for um Documento que é capa de alguma
            # Classe (reverse OneToOne). O hasattr retorna False quando a
            # relação não existe, pois Django levanta RelatedObjectDoesNotExist
            # (subclasse de AttributeError) ao acessar um reverse-OneToOne vazio.
            ult = breadcrumb_classes[-1]
            if isinstance(ult, Documento) and hasattr(ult, "capa"):
                breadcrumb_classes = breadcrumb_classes[:-1]

        # Classes com perfil CLASSE_REDIRECT_VIEWS são redirecionadores para
        # views Django — não têm página própria e não devem ocupar posições
        # intermediárias na trilha. O item final (página atual) é sempre mantido.
        if len(breadcrumb_classes) > 1:
            last = breadcrumb_classes[-1]
            breadcrumb_classes = [
                x
                for x in breadcrumb_classes[:-1]
                if not (
                    hasattr(x, "perfil") and x.perfil == Classe.CLASSE_REDIRECT_VIEWS
                )
            ]
            breadcrumb_classes.append(last)

        rcontext["classes"] = breadcrumb_classes
    except Exception as e:
        logger.error(f"Error in breadcrumb_function: {e}")

    filter_classes = [x for x in rcontext["classes"] if hasattr(x, "subtitle")]
    context.update(
        {"breadcrumb_subtitle": filter_classes[-1].subtitle if filter_classes else ""}
    )
    return rcontext


@register.inclusion_tag("base_breadcrumb.html", takes_context=True)
def breadcrumb(context):
    """Renderiza o breadcrumb do Sigad

    O breadcrumb é renderizado a partir da variável
    breadcrumb_classes no contexto.
    """
    rcontext = breadcrumb_function(context)
    return rcontext


@register.inclusion_tag("menus/sigad/menu.html", takes_context=True)
def sigad_menu(context, field=None, parent=None):
    return sigad_run(context, field, parent)


def sigad_run(context, field, parent=None):
    params = {
        str(field): True,
        "parent": parent,
    }
    classes_publicas = Classe.objects.qs_classes_publicas().filter(**params)
    return {"classes": classes_publicas, "field_name": field}


@register.inclusion_tag("menus/nav.html", takes_context=True)
def sigad_navbar(context, field=None):

    user = context["user"]

    def encapsule_menu_em_dropdown_portal(menu):
        if user.is_anonymous or user.is_only_socialuser():
            return menu
        else:
            return [{"title": _("Portal"), "url": "", "children": menu}]

    if not user.is_superuser:
        menu = cache.get(f"portalcmj_c_menu_publico_{field}")
        if menu:
            return {"menu": encapsule_menu_em_dropdown_portal(menu)}

    raizes = sigad_run(context, field)["classes"]
    params = {
        str(field): True,
    }

    def get_how_menu(classes):
        item_list = []
        for classe in classes:
            # if "Transparência" in classe.titulo:
            #    print(classe.titulo)
            item = {
                "title": classe.apelido or classe.titulo,
                "children": [],
                "url": f"/{classe.absolute_slug}",
                "active": "",
            }
            item_list.append(item)
            item["children"] = get_how_menu(
                classe.childs.qs_classes_publicas().filter(**params)
            )
            if item["title"].startswith("__"):
                item["title"] = ""
            if classe.url_redirect.startswith("__"):
                item["url"] = ""

        return item_list

    menu = get_how_menu(raizes)
    if not user.is_superuser:
        cache.set(
            f"portalcmj_c_menu_publico_{field}",
            menu,
            604800 if not settings.DEBUG else 10,
        )

    menu = encapsule_menu_em_dropdown_portal(menu)

    return {"menu": menu}


@register.inclusion_tag("menus/menu.html", takes_context=True)
def menu(context, path=None, pk=None):
    return nav_run(context, path, pk)


@register.inclusion_tag("menus/subnav.html", takes_context=True)
def subnav(context, path=None, pk=None):
    return nav_run(context, path, pk)


@register.inclusion_tag("menus/nav.html", takes_context=True)
def navbar(context, path=None, pk=None):
    return nav_run(context, path, pk)


def nav_run(context, path=None, pk=None):
    """Renderiza sub navegação para objetos no padrão Mestre Detalhe

    Existem três possíveis fontes de busca do yaml
    com precedência enumerada abaixo:
        1) Se a variável path não é nula;
        2) Se existe no contexto a chave subnav_template_name;
        3) o path default: <app_name>/subnav.yaml

    Os campos esperados nos arquivos yaml são:
        title
        url
        check_permission - opcional. quando usado
            será realizado o teste de permissão para renderizá-lo.
    """
    menu = None

    if not pk:
        root_pk = context.get("root_pk", None)
        if not root_pk:
            obj = context.get("object", None)
            if obj:
                root_pk = obj.pk
    else:
        root_pk = pk

    if root_pk or "subnav_template_name" in context or path:
        request = context["request"]

        """
        As implementações das Views de Modelos que são dados auxiliares e
        de diversas app's estão concentradas em urls com prefixo 'sistema'.
        Essas Views não possuem submenu de navegação e são incompativeis com a
        execução deste subnav. Inicialmente, a maneira mais prática encontrada
        de isolar foi com o teste abaixo.
        """

        # sem rota: a página 404 de quem pede um endereço que não existe
        rm = request.resolver_match
        app_name = rm.app_name if rm else ""
        app_template = app_name.rsplit(".", 1)[-1]

        if path:
            yaml_path = path
        elif "subnav_template_name" in context:
            yaml_path = context["subnav_template_name"]
        else:
            yaml_path = "%s/%s" % (app_template, "subnav.yaml")

        if not yaml_path:
            return

            """
            Por padrão, são carragados dois Loaders,
            filesystem.Loader - busca em TEMPLATE_DIRS do projeto atual
            app_directories.Loader - busca em todas apps instaladas
            A função nativa abaixo busca em todos os Loaders Configurados.
            """
        try:
            yaml_template = template.loader.get_template(yaml_path)
        except:
            return

        try:
            # print(timezone.now())
            rendered = yaml_template.template.render(context)
            menu = yaml.full_load(rendered)
            resolve_urls_inplace(menu, root_pk, rm, context)
            # print(timezone.now())
        except Exception as e:
            logger.error(
                _("Erro na conversão do yaml %s. App: %s. Erro: %s")
                % (yaml_path, app_name, str(e))
            )

    return {"menu": menu}


def resolve_urls_inplace(menu, pk, rm, context, activate_defined=False):

    if isinstance(menu, list):
        list_active = ""
        for item in menu:
            # print(item)
            menuactive, activate_defined = resolve_urls_inplace(
                item, pk, rm, context, activate_defined=activate_defined
            )
            list_active = menuactive if menuactive else list_active
            if not isinstance(item, list):
                if not activate_defined:
                    item["active"] = menuactive
                    if menuactive:
                        activate_defined = True

        return list_active, activate_defined
    else:
        if "url" in menu:

            url_name = menu["url"]

            if "check_permission" in menu and not context["request"].user.has_perm(
                menu["check_permission"]
            ):
                menu["url"] = ""
                menu["active"] = ""
            else:
                if ":" in url_name:
                    try:
                        menu["url"] = reverse("%s" % menu["url"], kwargs={"pk": pk})
                    except:
                        try:
                            menu["url"] = reverse("%s" % menu["url"])
                        except:
                            pass
                else:
                    try:
                        menu["url"] = reverse(
                            "%s:%s" % (rm.app_name, menu["url"]), kwargs={"pk": pk}
                        )
                    except:
                        try:
                            menu["url"] = reverse("%s:%s" % (rm.app_name, menu["url"]))
                        except:
                            pass

                menu["active"] = (
                    "active"
                    if not activate_defined and context["request"].path == menu["url"]
                    else ""
                )

                if menu["active"]:
                    activate_defined = True
                else:
                    """
                    Se não encontrada diretamente,
                    procura a url acionada dentro do crud, caso seja um.
                    Serve para manter o active no subnav correto ao acionar
                    as funcionalidades diretas do MasterDetailCrud, como:
                    - visualização de detalhes, adição, edição, remoção.
                    """
                    try:
                        if "view" in context:
                            view = context["view"]
                            if hasattr(view, "crud"):
                                urls = view.crud.get_urls()
                                for u in urls:
                                    if (
                                        u.name == url_name
                                        or "urls_extras" in menu
                                        and u.name in menu["urls_extras"]
                                    ):
                                        if not activate_defined:
                                            menu["active"] = "active"
                                            activate_defined = True
                                        break
                    except:
                        url_active = menu.get("url", "")
                        logger.warning(
                            f"Não foi possível definir se url {url_active} é a url ativa."
                        )
        elif "check_permission" in menu and not context["request"].user.has_perm(
            menu["check_permission"]
        ):
            menu["active"] = ""
            del menu["children"]

        if "children" in menu:
            menu["active"], activate_defined = resolve_urls_inplace(
                menu["children"], pk, rm, context, activate_defined=activate_defined
            )
        return menu["active"], activate_defined


@register.filter
def get_item(dictionary, key):
    if not isinstance(dictionary, dict):
        return None
    result = dictionary.get(key)
    if result is None:
        try:
            result = dictionary.get(int(key))
        except (ValueError, TypeError):
            pass
    return result


@register.filter
def app_pntp_content(classe_atual, categoria):

    if not classe_atual:
        return ""

    pntp_servico_atual = {}
    if not isinstance(classe_atual, Classe):
        classe_atual = Classe.objects.filter(slug=classe_atual).first()
    else:
        pntp_servico_atual = {"pntp_servico": classe_atual.pntp_servico}

    if not classe_atual:
        return ""

    if not classe_atual.pntp:
        return ""

    active_item = None
    if not categoria:
        categoria = classe_atual.id

    items = {}

    def recursive_classes(classe, parent):
        # if classe.url_redirect.startswith("__") or classe.titulo.startswith("__"):
        #    return None

        docs = list(
            classe.documento_set.public_all_docs()
            .filter(pntp=True)
            .values("id", "titulo", "slug", "icon_doc", "texto", "descricao")
        )

        """if classe.url_redirect and classe.url_redirect.startswith("/"):
            classe_url = classe.url_redirect
            classe_redirect = Classe.objects.filter(
                slug=classe.url_redirect.strip("/"),
                pntp=True,
            ).first()
            if classe_redirect:
                docs.extend(
                    list(
                        classe_redirect.documento_set.public_all_docs().filter(pntp=True).values(
                            "id", "titulo", "slug", "icon_doc", "texto", "descricao"
                        )
                    )
                )"""

        item = {
            "parent": parent.id if parent else None,
            "titulo": classe.apelido or classe.titulo,
            "subtitle": classe.subtitle,
            "descricao": classe.descricao,
            "slug": classe.absolute_slug,
            "atricon": classe.atricon,
            "active": "active" if classe.id == categoria else "",
            "id": classe.id,
            "icon_classe": classe.icon_classe,
            "childs": [],
            "documentos": docs,
        }
        items[classe.id] = item
        if classe.id == categoria:
            nonlocal active_item
            active_item = item

        for classe_referenciada in (
            classe.classes_referenciadas.qs_classes_publicas()
            .filter(**pntp_servico_atual)
            .order_by("referente_set__ordem")
        ):
            item_child = recursive_classes(classe_referenciada, classe)
            if item_child:
                item["childs"].append(classe_referenciada.id)

        order = "codigo"  # "titulo" if classe == classe_atual else "codigo"
        for child in (
            classe.childs.qs_pntp().filter(**pntp_servico_atual).order_by(order)
        ):
            item_child = recursive_classes(child, classe)
            if item_child:
                item["childs"].append(child.id)
        return item

    _items = recursive_classes(classe_atual, None)

    parent_slug = classe_atual.parent.absolute_slug if classe_atual.parent else None
    parent_title = (
        (classe_atual.parent.apelido or classe_atual.parent.titulo)
        if classe_atual.parent
        else None
    )

    return {
        "items": items,
        "root": _items,
        "active_item": active_item,
        "parent_slug": parent_slug,
        "parent_title": parent_title,
    }
