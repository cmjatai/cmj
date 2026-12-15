from cmj.arq.models import ArqDoc


class BiDoArq:
    """Strategy: a contagem do arq no comando ``bi``, usada só onde o módulo existe
    (docs/specs/infra/perfis.md)."""

    model = ArqDoc

    def contar(self, mt):
        arqdocs = self.model.objects.order_by("id")

        ano_cadastro = 2023
        r = {ano_cadastro: []}

        for d in arqdocs:
            if d.data.year <= ano_cadastro:
                r[ano_cadastro].append(d)
                continue
            ano_cadastro = d.data.year
            r[ano_cadastro] = [
                d,
            ]

        total = 0
        results = mt["results"]
        for k, v in r.items():  # ano, lista de diarios cadastrados no ano
            if k not in results:
                results[k] = {}

            for d in v:
                # print(n)
                ano = d.data.year
                u = 0
                if u not in results[k]:
                    results[k][u] = {}
                    results[k][u]["ArqDocumentos"] = {}

                ru = results[k][u]

                if d.data.year not in ru["ArqDocumentos"]:
                    ru["ArqDocumentos"][ano] = {"total": 0, "paginas": 0, "ep": []}

                ru["ArqDocumentos"][ano]["total"] += 1

                try:
                    ru["ArqDocumentos"][ano]["paginas"] += d.paginas
                except:
                    ru["ArqDocumentos"][ano]["ep"].append(d.id)
