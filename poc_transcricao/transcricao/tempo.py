"""Formatação de tempos."""


class FormatadorDeTempo:
    def hms(self, segundos: float) -> str:
        total = int(max(0.0, segundos))
        return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"

    def duracao(self, segundos: float) -> str:
        total = int(round(max(0.0, segundos)))
        horas, resto = divmod(total, 3600)
        minutos, segundos = divmod(resto, 60)
        if horas:
            return f"{horas} h {minutos:02d} min"
        if minutos:
            return f"{minutos} min {segundos:02d} s"
        return f"{segundos} s"
