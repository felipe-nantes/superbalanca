"""Localização da pasta de dados.

Dados de pesquisa (vídeos, imagens, planilhas) nunca ficam dentro do repositório.
A pasta padrão é ``<pasta-do-repositório>/../dados``; ``SB_DATA_ROOT`` muda o local.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV_VAR = "SB_DATA_ROOT"


def repo_root() -> Path | None:
    """Raiz do repositório, procurada a partir deste arquivo e da pasta atual."""
    for base in (Path(__file__).resolve(), Path.cwd().resolve()):
        for candidate in (base, *base.parents):
            if (candidate / "pyproject.toml").is_file() and (candidate / "src" / "superbalanca").is_dir():
                return candidate
    return None


def ensure_outside_repo(path: Path) -> Path:
    """Recusa qualquer pasta de dados que fique dentro do repositório."""
    resolved = path.expanduser().resolve()
    repo = repo_root()
    if repo is not None and (resolved == repo or repo in resolved.parents):
        raise SystemExit(
            f"A pasta de dados não pode ficar dentro do repositório: {resolved}\n"
            f"Use outra pasta ou defina {ENV_VAR}."
        )
    return resolved


def data_root(explicit: str | os.PathLike[str] | None = None) -> Path:
    """Pasta de dados: argumento explícito, depois ``SB_DATA_ROOT``, depois o padrão."""
    raw = explicit or os.environ.get(ENV_VAR)
    if raw:
        return ensure_outside_repo(Path(raw))
    repo = repo_root()
    default = (repo.parent / "dados") if repo is not None else (Path.home() / "SuperBalanca" / "dados")
    return ensure_outside_repo(default)
