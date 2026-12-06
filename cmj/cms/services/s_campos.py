"""Campos do cms que a API não entrega a todos (docs/specs/cms/api-acesso.md,
CMS-API-040 a 044)."""

from django.db.models import FileField


class CamposReservados:
    """Registry: por model, os campos que só saem para superusuário, os que só saem
    para quem lista o model e os que não saem para ninguém. Os campos de origem são só
    de superusuário em todo model que os tem."""

    DE_ORIGEM = ("origem_papel", "origem_id", "origem_digital", "projecao_digital")
    # nomes que, num model do cms, precisam estar declarados
    VIGIADOS = ("arquivo", "envio")

    def __init__(self):
        self.de_ninguem = {}
        self.de_quem_lista = {}

    def declarar(self, chave, ninguem=(), quem_lista=()):
        self.de_ninguem[chave] = tuple(ninguem)
        self.de_quem_lista[chave] = tuple(quem_lista)
        return self

    def retirar(self, model, superusuario, lista):
        """Os campos do model que este usuário não recebe."""
        chave = model._meta.label
        fora = list(self.de_ninguem.get(chave, ()))
        if not superusuario:
            fora.extend(self.DE_ORIGEM)
        if not lista:
            fora.extend(self.de_quem_lista.get(chave, ()))
        return tuple(fora)

    def pendencias(self, models):
        faltas = []
        for model in models:
            chave = model._meta.label
            ninguem = self.de_ninguem.get(chave, ())
            declarados = ninguem + self.de_quem_lista.get(chave, ())
            for campo in model._meta.fields:
                if isinstance(campo, FileField) and campo.name not in ninguem:
                    faltas.append(f"{chave}.{campo.name}: campo de arquivo aberto")
                elif campo.name in self.VIGIADOS and campo.name not in declarados:
                    faltas.append(f"{chave}.{campo.name}: campo sem declaração")
        return faltas


# Registro do app: cada parte que cria um campo reservado o declara aqui.
CAMPOS_RESERVADOS = (
    CamposReservados()
    .declarar("cms.VersaoDeMidia", ninguem=("arquivo",))
    # docs/specs/cms/pacote-galeria.md, CMS-PAC-071
    .declarar("cms.Pacote", ninguem=("caminho",))
    .declarar("cms.Pagina", quem_lista=("envio",))
)
