"""As tarefas do arquivo de zoneamento (docs/specs/zoneamento/atualizacao.md, ZON-ATU-010, 068,
082, 086 e 088).

Recebem só a chave do registro, quando há um. A leitura do desenho é importada ao rodar: quem enfileira é o
processo do site, que não carrega a biblioteca de geometria.
"""

from cmj.celery import app


class TarefaDoMapa:
    """O que as que mudam o mapa têm em comum: a fila, os limites e a espera pela trava. O resultado não
    vai para o banco do Celery: o registro é o próprio arquivo."""

    LIMITE = 300
    ESPERA = 15
    TENTATIVAS = 40
    OPCOES = {
        "bind": True,
        "queue": "cq_core",
        "ignore_result": True,
        "soft_time_limit": LIMITE,
        "time_limit": LIMITE + 60,
        "max_retries": TENTATIVAS,
    }

    @classmethod
    def executar(cls, tarefa, modulo, executor, *chaves):
        from importlib import import_module

        from cmj.zoneamento.importacao.execucao import TravaOcupada

        classe = getattr(import_module(f"cmj.zoneamento.importacao.{modulo}"), executor)
        try:
            classe.from_settings().executar(*(int(chave) for chave in chaves))
        except TravaOcupada as erro:
            raise tarefa.retry(countdown=cls.ESPERA, exc=erro) from None


@app.task(name="cmj.zoneamento.tasks.task_zoneamento_ler", **TarefaDoMapa.OPCOES)
def task_zoneamento_ler(self, arquivo_id):
    TarefaDoMapa.executar(self, "execucao", "ExecutorDaLeitura", arquivo_id)


@app.task(name="cmj.zoneamento.tasks.task_zoneamento_publicar", **TarefaDoMapa.OPCOES)
def task_zoneamento_publicar(self, arquivo_id):
    TarefaDoMapa.executar(self, "publicacao", "ExecutorDaPublicacao", arquivo_id)


@app.task(name="cmj.zoneamento.tasks.task_zoneamento_desfazer", **TarefaDoMapa.OPCOES)
def task_zoneamento_desfazer(self, publicacao_id):
    TarefaDoMapa.executar(self, "publicacao", "ExecutorDaVolta", publicacao_id)


@app.task(name="cmj.zoneamento.tasks.task_zoneamento_pintar", **TarefaDoMapa.OPCOES)
def task_zoneamento_pintar(self):
    TarefaDoMapa.executar(self, "repintura", "ExecutorDaPintura")


@app.task(
    name="cmj.zoneamento.tasks.task_zoneamento_interrompida",
    queue="cq_core",
    ignore_result=True,
    soft_time_limit=30,
    time_limit=60,
)
def task_zoneamento_interrompida(arquivo_id):
    """Chamada pelo Celery quando uma das três morre sem responder. Nas falhas tratadas, o
    arquivo já mudou de situação, e ela não faz nada."""
    from cmj.zoneamento.models import ArquivoDeZoneamento

    ArquivoDeZoneamento.service.interromper(int(arquivo_id))
