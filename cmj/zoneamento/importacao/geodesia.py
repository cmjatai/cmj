"""Conversão entre UTM e coordenadas geográficas (docs/specs/zoneamento/dados.md,
ZON-DAD-033)."""

import math


class ConversorUtm:
    """UTM sobre o elipsoide GRS80 (SIRGAS 2000), pelas séries de Krüger até a quarta ordem.

    O fuso 22 tem meridiano central em 51 graus oeste; no hemisfério sul o falso norte é de
    10.000 km. Recebe e devolve tuplas ``(leste, norte)`` e ``(longitude, latitude)``.
    """

    SEMIEIXO = 6378137.0
    ACHATAMENTO = 1 / 298.257222101
    ESCALA = 0.9996
    FALSO_LESTE = 500000.0

    def __init__(self, meridiano_central=-51.0, falso_norte=10000000.0):
        self.meridiano_central = meridiano_central
        self.falso_norte = falso_norte
        n = self.ACHATAMENTO / (2 - self.ACHATAMENTO)
        self.raio = self.ESCALA * self.SEMIEIXO / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
        self.excentricidade = 2 * math.sqrt(n) / (1 + n)
        self.direta = (
            n / 2 - 2 * n**2 / 3 + 5 * n**3 / 16 + 41 * n**4 / 180,
            13 * n**2 / 48 - 3 * n**3 / 5 + 557 * n**4 / 1440,
            61 * n**3 / 240 - 103 * n**4 / 140,
            49561 * n**4 / 161280,
        )
        self.inversa = (
            n / 2 - 2 * n**2 / 3 + 37 * n**3 / 96 - n**4 / 360,
            n**2 / 48 + n**3 / 15 - 437 * n**4 / 1440,
            17 * n**3 / 480 - 37 * n**4 / 840,
            4397 * n**4 / 161280,
        )
        self.latitude = (
            2 * n - 2 * n**2 / 3 - 2 * n**3 + 116 * n**4 / 45,
            7 * n**2 / 3 - 8 * n**3 / 5 - 227 * n**4 / 45,
            56 * n**3 / 15 - 136 * n**4 / 35,
            4279 * n**4 / 630,
        )

    def para_geografica(self, leste, norte):
        xi = (norte - self.falso_norte) / self.raio
        eta = (leste - self.FALSO_LESTE) / self.raio
        x, e = xi, eta
        for k, b in enumerate(self.inversa, 1):
            x -= b * math.sin(2 * k * xi) * math.cosh(2 * k * eta)
            e -= b * math.cos(2 * k * xi) * math.sinh(2 * k * eta)
        conforme = math.asin(math.sin(x) / math.cosh(e))
        latitude = conforme + sum(
            d * math.sin(2 * k * conforme) for k, d in enumerate(self.latitude, 1)
        )
        longitude = math.atan2(math.sinh(e), math.cos(x))
        return (
            self.meridiano_central + math.degrees(longitude),
            math.degrees(latitude),
        )

    def para_utm(self, longitude, latitude):
        seno = math.sin(math.radians(latitude))
        delta = math.radians(longitude - self.meridiano_central)
        ex = self.excentricidade
        t = math.sinh(math.atanh(seno) - ex * math.atanh(ex * seno))
        xi = math.atan2(t, math.cos(delta))
        eta = math.atanh(math.sin(delta) / math.sqrt(1 + t * t))
        x, e = xi, eta
        for k, a in enumerate(self.direta, 1):
            x += a * math.sin(2 * k * xi) * math.cosh(2 * k * eta)
            e += a * math.cos(2 * k * xi) * math.sinh(2 * k * eta)
        return (
            self.FALSO_LESTE + self.raio * e,
            self.falso_norte + self.raio * x,
        )
