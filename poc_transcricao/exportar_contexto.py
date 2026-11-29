"""Exporta do portal o contexto que a prova de conceito usa, num JSON.

Roda no virtualenv do projeto (não no da prova de conceito), a partir da raiz
do worktree, com o banco em somente leitura:

    PGOPTIONS="-c default_transaction_read_only=on" \\
        python poc_transcricao/exportar_contexto.py <vid> [<vid> ...]

Grava ``$POC_DADOS/contexto/contexto.json`` (padrão
``~/desenvolvimento/poc_transcricao_dados``) com todos os parlamentares e, por
vídeo, o título e a sessão ligada pelo ``VideoParte``: presentes e pauta.
"""

import json
import os
import sys
from pathlib import Path

RAIZ_DO_PROJETO = Path(__file__).resolve().parents[1]
PASTA_PADRAO = Path.home() / "desenvolvimento" / "poc_transcricao_dados"


class AmbienteDjango:
    def preparar(self) -> None:
        sys.path.insert(0, str(RAIZ_DO_PROJETO))
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cmj.settings")
        import django

        django.setup()


class ExportadorDeContexto:
    """Lê parlamentares, vídeos e sessões; não grava nada no banco."""

    def __init__(self, destino: Path):
        self.destino = destino

    def exportar(self, vids: list[str]) -> dict:
        from django.db import connection

        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            somente_leitura = cursor.fetchone()[0]
        if somente_leitura != "on":
            print(
                "Aviso: a sessão do banco não está em somente leitura "
                "(use PGOPTIONS, como no cabeçalho do script).",
                file=sys.stderr,
            )

        dados = self._anterior()
        dados["parlamentares"] = self._parlamentares()
        videos = dados.setdefault("videos", {})
        for vid in vids:
            videos[vid] = self._video(vid)
        self.destino.parent.mkdir(parents=True, exist_ok=True)
        self.destino.write_text(
            json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return dados

    def _anterior(self) -> dict:
        if self.destino.exists():
            return json.loads(self.destino.read_text(encoding="utf-8"))
        return {}

    def _parlamentares(self) -> list[dict]:
        from sapl.parlamentares.models import Parlamentar

        return [
            {
                "id": p.id,
                "nome_parlamentar": p.nome_parlamentar,
                "nome_completo": p.nome_completo,
                "ativo": p.ativo,
            }
            for p in Parlamentar.objects.order_by("nome_parlamentar")
        ]

    def _video(self, vid: str) -> dict:
        from django.contrib.contenttypes.models import ContentType

        from cmj.videos.models import Video
        from sapl.sessao.models import SessaoPlenaria

        video = Video.objects.filter(vid=vid).first()
        if video is None:
            print(f"Aviso: vídeo {vid} não está em cmj.videos.Video.", file=sys.stderr)
            return {"titulo": "", "sessao": None}

        tipo_sessao = ContentType.objects.get_for_model(SessaoPlenaria)
        parte = (
            video.videoparte_set.filter(content_type=tipo_sessao)
            .order_by("time_start")
            .first()
        )
        sessao = (
            SessaoPlenaria.objects.filter(pk=parte.object_id).first() if parte else None
        )
        return {"titulo": video.titulo or "", "sessao": self._sessao(sessao)}

    def _sessao(self, sessao) -> dict | None:
        if sessao is None:
            return None
        from sapl.sessao.models import (
            ExpedienteMateria,
            OrdemDia,
            SessaoPlenariaPresenca,
        )

        presentes = list(
            SessaoPlenariaPresenca.objects.filter(sessao_plenaria=sessao).values_list(
                "parlamentar_id", flat=True
            )
        )
        pauta = []
        for modelo in (ExpedienteMateria, OrdemDia):
            itens = (
                modelo.objects.filter(sessao_plenaria=sessao)
                .select_related("materia")
                .order_by("numero_ordem")
            )
            for item in itens:
                ementa = " ".join((item.materia.ementa or "").split())[:300]
                pauta.append(f"{item.materia} - {ementa}")
        return {
            "id": sessao.id,
            "titulo": str(sessao),
            "presentes": presentes,
            "pauta": pauta,
        }


class ProgramaDeExportacao:
    def executar(self, argumentos: list[str]) -> int:
        if not argumentos:
            print(__doc__)
            return 2
        AmbienteDjango().preparar()
        dados = Path(os.environ.get("POC_DADOS", str(PASTA_PADRAO))).expanduser()
        destino = dados / "contexto" / "contexto.json"
        resultado = ExportadorDeContexto(destino).exportar(argumentos)
        for vid in argumentos:
            video = resultado["videos"][vid]
            sessao = video["sessao"]
            resumo = (
                f"sessão {sessao['id']}, {len(sessao['presentes'])} presentes, "
                f"{len(sessao['pauta'])} itens de pauta"
                if sessao
                else "sem sessão ligada"
            )
            print(f"{vid}: {video['titulo'] or '(sem título)'} — {resumo}")
        print(f"{len(resultado['parlamentares'])} parlamentares em {destino}")
        return 0


if __name__ == "__main__":
    sys.exit(ProgramaDeExportacao().executar(sys.argv[1:]))
