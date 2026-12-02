"""Configuração da plataforma (banco, objetos e API), lida de variáveis de ambiente.

Os padrões servem ao uso local: o PostgreSQL do ``infra/docker-compose.yml`` e os
objetos em ``<dados>/plataforma/objetos``, sempre fora do repositório.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import config

DEFAULT_DATABASE_URL = "postgresql+psycopg://superbalanca:superbalanca-local@127.0.0.1:5433/superbalanca"
DEFAULT_API_URL = "http://127.0.0.1:8350"


@dataclass(frozen=True)
class Settings:
    database_url: str
    objects_root: Path
    api_url: str


def load() -> Settings:
    objects = os.environ.get("SB_OBJECTS_ROOT")
    return Settings(
        database_url=os.environ.get("SB_DATABASE_URL", DEFAULT_DATABASE_URL),
        objects_root=(
            config.ensure_outside_repo(Path(objects)) if objects else config.data_root() / "plataforma" / "objetos"
        ),
        api_url=os.environ.get("SB_API_URL", DEFAULT_API_URL).rstrip("/"),
    )
