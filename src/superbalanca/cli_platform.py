"""Comandos da plataforma: banco (Docker), API, painel e envio das sessões do cartão."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import config, report

COMPOSE_FILE = Path("infra") / "docker-compose.yml"
DB_SERVICE = "banco"
DUMP_FILE = Path("plataforma") / "banco" / "superbalanca.sql"
_RESTRICT_LINE = re.compile(rb"^\\(?:un)?restrict [^\r\n]*\r?\n", re.MULTILINE)


def _repo() -> Path:
    root = config.repo_root()
    if root is None:
        raise SystemExit("Rode o comando de dentro do repositório superbalanca.")
    return root


def _compose(*args: str) -> list[str]:
    if shutil.which("docker") is None:
        raise SystemExit("Docker não encontrado. Instale e abra o Docker Desktop.")
    return ["docker", "compose", "-f", str(_repo() / COMPOSE_FILE), *args]


def cmd_up(args: argparse.Namespace) -> int:
    from alembic import command
    from alembic.config import Config

    subprocess.run(_compose("up", "-d", "--wait"), check=True)
    command.upgrade(Config(str(_repo() / "alembic.ini")), "head")
    print("Banco no ar em 127.0.0.1:5433, com o esquema em dia.")
    return 0


def cmd_down(args: argparse.Namespace) -> int:
    subprocess.run(_compose("stop"), check=True)
    print("Banco parado. Os dados continuam no volume do Docker.")
    return 0


def cmd_api(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("superbalanca.api.app:create_app", factory=True, host="127.0.0.1", port=args.porta)
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    from . import settings

    script = Path(__file__).with_name("dashboard.py")
    env = {**os.environ, "SB_API_URL": args.api or settings.load().api_url}
    # Sempre sem a pergunta de e-mail do Streamlit e sem estatísticas de uso; o navegador abre por aqui.
    command = [
        sys.executable, "-m", "streamlit", "run", str(script),
        "--server.address", "127.0.0.1", "--server.port", str(args.porta),
        "--server.headless", "true", "--browser.gatherUsageStats", "false", "--client.toolbarMode", "viewer",
    ]
    process = subprocess.Popen(command, env=env)
    url = f"http://127.0.0.1:{args.porta}"
    print(f"Painel em {url} (Ctrl+C para fechar)")
    if not args.sem_navegador:
        import threading
        import webbrowser

        threading.Timer(3.0, webbrowser.open, args=(url,)).start()
    try:
        return process.wait()
    except KeyboardInterrupt:
        process.terminate()
        return 0


def database_running() -> bool:
    """O contêiner do banco está no ar?"""
    if shutil.which("docker") is None:
        return False
    found = subprocess.run(_compose("ps", "--status", "running", "--services"), capture_output=True, text=True)
    return found.returncode == 0 and DB_SERVICE in found.stdout.split()


def dump_content(data: bytes) -> bytes:
    """Cópia do banco sem as linhas ``\\restrict``/``\\unrestrict``, cuja chave o pg_dump sorteia a cada execução."""
    return _RESTRICT_LINE.sub(b"", data)


def dump_database(data_root: Path) -> tuple[Path, bool]:
    """Grava ``<dados>/plataforma/banco/superbalanca.sql`` com o pg_dump, sem deixar arquivo pela metade.

    O nome é fixo: a cada execução do backup da pasta de dados, a cópia anterior
    vai para ``versoes/`` no destino, e o histórico do banco fica lá. Se o banco
    não mudou, a cópia anterior fica onde está. Devolve (caminho, se mudou).
    """
    target = data_root / DUMP_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".parcial")
    try:
        with open(partial, "wb") as handle:
            subprocess.run(
                _compose("exec", "-T", DB_SERVICE, "pg_dump", "-U", "superbalanca", "--no-owner", "superbalanca"),
                check=True,
                stdout=handle,
            )
        if target.is_file() and dump_content(partial.read_bytes()) == dump_content(target.read_bytes()):
            return target, False
        os.replace(partial, target)
        return target, True
    finally:
        partial.unlink(missing_ok=True)


def cmd_dump(args: argparse.Namespace) -> int:
    if not database_running():
        raise SystemExit("O banco não está no ar. Suba com 'sb plataforma subir'.")
    target, changed = dump_database(config.data_root(args.dados))
    state = "atualizada" if changed else "sem mudanças desde a anterior"
    print(f"Cópia do banco {state}: {target} ({report.human_bytes(target.stat().st_size)})")
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    from . import card, edge, settings

    root = config.data_root(args.dados)
    session_dir = root / "sessoes" / card.session_name(args.sessao)
    if not session_dir.is_dir():
        raise SystemExit(f"Sessão não encontrada: {session_dir}. Importe o cartão com 'sb cartao importar'.")
    result = edge.send_session(
        session_dir,
        root / "quadros" / session_dir.name,
        args.api or settings.load().api_url,
        every=args.a_cada,
        forced_format=args.formato,
        camera_id=args.camera,
        scale_id=args.balanca,
        operator_code=args.operador,
    )
    print(f"Sessão {session_dir.name} (id {result.session_id}) na plataforma.")
    print(f"Quadros enviados: {result.sent} · já estavam lá: {result.duplicates} · com cartão lido: {result.with_card}")
    if result.pairing:
        print(
            f"Pareamento: {result.pairing['refeicoes']} refeições · "
            f"{result.pairing['medicoes_sem_horario']} medições sem horário"
        )
    for failure in result.failures:
        print(f"FALHOU {failure}")
    return 1 if result.failures else 0


def register(groups) -> None:
    from .video import FORCED_FORMATS

    plat = groups.add_parser("plataforma", help="banco de dados, API e painel").add_subparsers(
        dest="acao", required=True
    )
    plat.add_parser("subir", help="sobe o banco no Docker e aplica as migrações").set_defaults(run=cmd_up)
    plat.add_parser("parar", help="para o banco; os dados ficam no volume").set_defaults(run=cmd_down)
    api = plat.add_parser("api", help="inicia a API em http://127.0.0.1:8350")
    api.add_argument("--porta", type=int, default=8350)
    api.set_defaults(run=cmd_api)
    dashboard = plat.add_parser("painel", help="abre o painel no navegador")
    dashboard.add_argument("--porta", type=int, default=8351)
    dashboard.add_argument("--api", help="endereço da API (padrão: SB_API_URL)")
    dashboard.add_argument("--sem-navegador", action="store_true", help="não abre o navegador")
    dashboard.set_defaults(run=cmd_dashboard)
    dump = plat.add_parser("copiar-banco", help="grava a cópia do banco (pg_dump) em <dados>/plataforma/banco")
    dump.add_argument("--dados", help="pasta de dados")
    dump.set_defaults(run=cmd_dump)

    send = groups.add_parser("enviar", help="envia à plataforma uma sessão importada do cartão")
    send.add_argument("sessao", help="nome da sessão usada em 'sb cartao importar'")
    send.add_argument("--a-cada", type=float, help="um quadro a cada N segundos, em vez dos quadros-chave")
    send.add_argument("--formato", choices=FORCED_FORMATS, help="força o formato do vídeo")
    send.add_argument("--camera", help="identificação da câmera")
    send.add_argument("--balanca", help="identificação da balança")
    send.add_argument("--operador", help="código do operador, sem nome")
    send.add_argument("--api", help="endereço da API (padrão: SB_API_URL)")
    send.add_argument("--dados", help="pasta de dados")
    send.set_defaults(run=cmd_send)
