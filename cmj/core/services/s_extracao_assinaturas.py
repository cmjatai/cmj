"""Quando um save marca e enfileira a extração das assinaturas dos arquivos
(docs/specs/core/extracao-assinaturas.md).

Os signals globais de ``pre_save`` e ``post_save`` (``cmj/core/signals.py``) consultam
esta regra antes de marcar a extração no ``metadata`` e de enfileirar a task.
"""


class GravacaoComArquivos:
    """Value Object: um save visto pela extração de assinaturas (CORE-EXT-001 a 003).

    Só o model que declara ``FIELDFILE_NAME`` e tem ``metadata`` tem extração. O save
    completo pede a extração. O save com ``update_fields`` só a pede quando grava um dos
    campos de arquivo ou o ``metadata``: nos demais, a marca posta no ``metadata`` não
    chega ao banco, e a task não teria o que extrair.
    """

    CAMPO_DA_MARCA = "metadata"

    def __init__(self, instance, update_fields=None):
        self.instance = instance
        self.update_fields = update_fields

    @property
    def tem_arquivos(self):
        return hasattr(self.instance, "FIELDFILE_NAME") and hasattr(
            self.instance, self.CAMPO_DA_MARCA
        )

    @property
    def campos_que_pedem_extracao(self):
        return set(self.instance.FIELDFILE_NAME) | {self.CAMPO_DA_MARCA}

    @property
    def pede_extracao(self):
        if not self.tem_arquivos:
            return False
        if self.update_fields is None:
            return True
        return bool(set(self.update_fields) & self.campos_que_pedem_extracao)
