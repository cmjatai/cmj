"""O nome e o e-mail da conta (docs/specs/core/contas.md)."""

from django.core.exceptions import ValidationError


class NomeDaConta:
    """O nome é texto puro. Quem define é a própria pessoa, ou o login social, e ele aparece
    em títulos, listas e detalhes de todos os módulos: os sinais de marcação não fazem parte
    dele, nem ao gravar, nem ao ler o que já estava gravado."""

    CAMPOS = ("first_name", "last_name")
    SEM_MARCACAO = str.maketrans("", "", "<>")

    def limpar(self, texto):
        return (texto or "").translate(self.SEM_MARCACAO)

    def limpar_conta(self, conta):
        # o campo que a consulta não trouxe continua sem ser lido nem gravado
        for campo in set(self.CAMPOS) - conta.get_deferred_fields():
            setattr(conta, campo, self.limpar(getattr(conta, campo)))
        return conta

    def conferir_email(self, email):
        """O e-mail é o login, e por isso é recusado, e não alterado. O padrão de endereço
        aceita esses sinais entre aspas."""
        if self.limpar(email) != (email or ""):
            raise ValidationError("O e-mail da conta não pode ter os sinais < e >.")

    def com_email(self, conta):
        return f"{conta.get_display_name()} - {self.limpar(conta.email)}"
