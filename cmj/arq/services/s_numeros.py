from cmj.arq.models import ArqDoc
from cmj.core.views_estatisticas import get_size_models


class NumerosDoArq:
    """Strategy: a seção do arq na página de números, montada só onde o módulo existe
    (docs/specs/infra/perfis.md)."""

    def colunas(self):
        size_models = get_size_models(
            models=[
                (ArqDoc, ""),
            ]
        )
        mark = f"""
# Documentos digitalizados do Arquivo Administrativo
- **ArqDocs**
    - **{ size_models[ArqDoc]['count'] }** itens.
    - **{ int(size_models[ArqDoc]['size']/1024/1024/1024) } GB**.
    - **{ size_models[ArqDoc]['paginas']}** páginas.

O PortalCMJ possui o **Módulo ARQ**, desenvolvido integralmente pela CMJ, responsável por tratar e indexar os documentos que estão sendo digitalizados do arquivo físico.
Este módulo possui alta capacidade de processamento em paralelo de OCR e conversão de PDFs para o formato de arquivamento PDF/A-2b.

Contando com uma estratégia de agendamento (gerenciado pelas ferramentas _redis_ e _celery_), centenas de arquivos pode ser
digitalizados e adicionados diretamente na agenda de processamento. Este mecanismo transfere
o processamento para o servidor do PortalCMJ e libera a máquina do usuário para dar continuidade em outras tarefas, ou mesmo
ser desligada.

Após catalogados e arquivados numa estrutura de classificação digital que espelha o arquivo físico, os arquivos digitais são
mapeados em uma ferramenta de indexação (_Solr_). Esta ferramenta é uma poderosa solução de busca, que leva em consideração
a semântica do texto na lingua portuguesa, vetoriza os termos em tokens e está a um passo de integração,
em um futuro breve, com alguma I.A. generativa.
"""
        return (mark,)
