"""Quem lê cada registro do cms (docs/specs/cms/servicos.md e pagina-institucional.md).

Os serviços daqui são ligados aos models em ``Model.service`` e por isso não importam os
models: chegam a eles por ``self.model`` e pelas relações.

- ``VisibilidadeEfetiva`` (Value Object): a visibilidade que vale dentro da árvore.
- ``Publicacao`` (Specification): quando uma página está publicada, sobre o registro e
  como filtro de consulta, numa definição só.
- ``LeituraDePaginas`` (Specification): as páginas que um usuário lê.
- ``ServicoDaSecao``, ``ServicoDaPagina``, ``ServicoDoBloco``, ``ServicoDaMidia``,
  ``ServicoDaVersaoDeMidia``, ``ServicoDoCaminho``, ``ServicoDoDestaque`` e
  ``ServicoDoItemDeDestaque``: o contrato do serviço de cada model.
"""

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from cmj.cms.services.s_acesso import RepositorioDeAcesso
from cmj.cms.services.s_base import ServicoDoCms

PUBLICA, RESTRITA, PRIVADA = 0, 1, 99


class VisibilidadeEfetiva:
    """A visibilidade que vale para um registro, contada a árvore acima dele: a mais
    restritiva da cadeia (CMS-SRV-021 e 022)."""

    ORDEM = {PUBLICA: 0, RESTRITA: 1, PRIVADA: 2}

    def mais_restrita(self, *visibilidades):
        return max(visibilidades, key=self.ORDEM.__getitem__)

    def da_secao(self, visibilidade, efetiva_do_pai=PUBLICA):
        return self.mais_restrita(visibilidade, efetiva_do_pai)


class Publicacao:
    """Uma página está publicada quando é pública, a data de início existe e já passou,
    e a data de fim não existe ou ainda não chegou (CMS-SRV-010 e 011)."""

    def filtro(self, agora, prefixo=""):
        return (
            Q(**{f"{prefixo}visibilidade": PUBLICA})
            & Q(**{f"{prefixo}inicio__lte": agora})
            & (Q(**{f"{prefixo}fim__isnull": True}) | Q(**{f"{prefixo}fim__gt": agora}))
        )

    def vale(self, pagina, agora):
        return (
            pagina.visibilidade == PUBLICA
            and pagina.inicio is not None
            and pagina.inicio <= agora
            and (pagina.fim is None or pagina.fim > agora)
        )


class LeituraDePaginas:
    """As páginas e as seções que um usuário lê (CMS-SRV-030 a 034;
    docs/specs/cms/api-acesso.md, CMS-API-010 a 015).

    Qualquer pessoa lê a publicada de visibilidade efetiva pública. O dono lê a privada
    dele. O leitor de restritos lê a restrita e a publicada sob seção restrita; quem tem
    regra de acesso lê o mesmo, só onde a regra alcança. O superusuário lê tudo.
    """

    def __init__(self, publicacao=None, relogio=timezone.now, acesso=None):
        self.publicacao = publicacao or Publicacao()
        self.relogio = relogio
        self.acesso = acesso or RepositorioDeAcesso()

    def le_tudo(self, usuario):
        return self.acesso.leitor(usuario).superusuario

    def filtro(self, usuario, prefixo=""):
        leitor = self.acesso.leitor(usuario)
        if leitor.superusuario:
            return Q()
        publicada = self.publicacao.filtro(self.relogio(), prefixo)
        filtro = publicada & Q(**{f"{prefixo}secao__visibilidade_efetiva": PUBLICA})
        if not leitor.autenticado:
            return filtro
        filtro |= Q(
            **{f"{prefixo}visibilidade": PRIVADA, f"{prefixo}owner": leitor.usuario}
        )
        # o conteúdo restrito: a página restrita, com qualquer data, e a publicada que
        # uma seção restrita esconde
        restrito = Q(**{f"{prefixo}visibilidade": RESTRITA}) | publicada
        if leitor.de_restritos:
            return filtro | restrito
        mapa = self.acesso.mapa(leitor)
        if mapa.vazio:
            return filtro
        return filtro | (
            restrito
            & (
                Q(**{f"{prefixo}secao_id__in": mapa.secoes})
                | Q(**{f"{prefixo}pk__in": mapa.paginas})
            )
        )

    def filtro_de_secoes(self, usuario):
        leitor = self.acesso.leitor(usuario)
        if leitor.de_restritos:
            return Q()
        filtro = Q(visibilidade_efetiva=PUBLICA)
        if leitor.autenticado:
            mapa = self.acesso.mapa(leitor)
            if mapa.secoes:
                filtro |= Q(pk__in=mapa.secoes)
        return filtro


class ServicoDeLeitura(ServicoDoCms):
    """Base dos serviços que decidem a leitura pelas páginas."""

    def __init__(self, estado=None, leitura=None):
        super().__init__(estado)
        self.leitura = leitura or LeituraDePaginas()

    def relacionado(self, campo):
        return self.model._meta.get_field(campo).related_model


class ServicoDaSecao(ServicoDeLeitura):
    def visiveis(self, usuario, queryset):
        return queryset.filter(self.leitura.filtro_de_secoes(usuario))


class ServicoDaPagina(ServicoDeLeitura):
    def visiveis(self, usuario, queryset):
        return queryset.filter(self.leitura.filtro(usuario))


class ServicoDoBloco(ServicoDeLeitura):
    """O bloco não tem visibilidade própria: segue a página (CMS-SRV-023)."""

    def visiveis(self, usuario, queryset):
        return queryset.filter(self.leitura.filtro(usuario, "pagina__"))


class ServicoDaMidia(ServicoDeLeitura):
    """A mídia é lida por quem lê alguma página que a cita, num bloco ou num item de
    galeria. A de álbum é lida também por quem consulta o acervo (CMS-SRV-036)."""

    def visiveis(self, usuario, queryset):
        if self.leitura.le_tudo(usuario):
            return queryset
        blocos = self.relacionado("blocos")._base_manager.filter(
            self.leitura.filtro(usuario, "pagina__"), midia=OuterRef("pk")
        )
        itens = self.relacionado("itens_de_galeria")._base_manager.filter(
            self.leitura.filtro(usuario, "bloco__pagina__"), midia=OuterRef("pk")
        )
        citada = Exists(blocos) | Exists(itens)
        album = self.relacionado("album")
        if self.leitura.acesso.le_estrutura(usuario, album):
            return queryset.filter(citada | Q(album__isnull=False))
        return queryset.filter(citada)


class ServicoDoItemDeGaleria(ServicoDeLeitura):
    """O item de galeria não tem visibilidade própria: segue a página do bloco dele
    (CMS-SRV-023)."""

    def visiveis(self, usuario, queryset):
        return queryset.filter(self.leitura.filtro(usuario, "bloco__pagina__"))


class ServicoDoAlbum(ServicoDeLeitura):
    """O álbum é interno: é lido pelo superusuário e por quem tem a permissão de listar
    álbuns, que é a de consultar o acervo (CMS-SRV-037)."""

    def visiveis(self, usuario, queryset):
        if self.leitura.acesso.le_estrutura(usuario, self.model):
            return queryset
        return queryset.none()

    def pode_no_model(self, usuario, acao, obj=None):
        return self.leitura.acesso.le_estrutura(usuario, self.model)


class ServicoDaVersaoDeMidia(ServicoDeLeitura):
    def visiveis(self, usuario, queryset):
        midia = self.relacionado("midia")
        return queryset.filter(
            midia__in=midia.service.visiveis(usuario, midia._base_manager.all())
        )


class ServicoDoPacote(ServicoDeLeitura):
    """O pacote segue o alvo: a página que o usuário lê ou o álbum do acervo que ele
    consulta (docs/specs/cms/pacote-galeria.md, CMS-PAC-070)."""

    def visiveis(self, usuario, queryset):
        if self.leitura.le_tudo(usuario):
            return queryset
        pagina, album = (self.relacionado(campo) for campo in ("pagina", "album"))
        return queryset.filter(
            Q(pagina__in=pagina.service.visiveis(usuario, pagina._base_manager.all()))
            | Q(album__in=album.service.visiveis(usuario, album._base_manager.all()))
        )


class ServicoDoCaminho(ServicoDeLeitura):
    """Um endereço só existe para quem lê o alvo dele (CMS-SRV-040)."""

    def visiveis(self, usuario, queryset):
        if self.leitura.le_tudo(usuario):
            return queryset
        secao, pagina, midia, album = (
            self.relacionado(campo) for campo in ("secao", "pagina", "midia", "album")
        )
        return queryset.filter(
            Q(secao__in=secao.service.visiveis(usuario, secao._base_manager.all()))
            | Q(pagina__in=pagina.service.visiveis(usuario, pagina._base_manager.all()))
            | Q(midia__in=midia.service.visiveis(usuario, midia._base_manager.all()))
            | Q(album__in=album.service.visiveis(usuario, album._base_manager.all()))
            | ~Q(destino="")
        )


class ServicoDoDestaque(ServicoDeLeitura):
    """O destaque é lido por qualquer pessoa: o que restringe são os itens
    (docs/specs/cms/servicos.md, tabela de leitura; capa-destaques.md, CMS-CAP-041)."""

    def visiveis(self, usuario, queryset):
        return queryset


class ServicoDoItemDeDestaque(ServicoDeLeitura):
    """O item de destaque segue a página dele (CMS-SRV-039; capa-destaques.md,
    CMS-CAP-020 e 040)."""

    def visiveis(self, usuario, queryset):
        return queryset.filter(self.leitura.filtro(usuario, "pagina__"))
