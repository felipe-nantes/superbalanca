"""Armazenamento das imagens como objetos endereçados pelo SHA-256.

A interface (``put``, ``get``, ``exists``) é a de um armazenamento de objetos. Hoje
os objetos ficam numa pasta fora do repositório, coberta pelo backup da pasta de
dados; um servidor S3 pode entrar no lugar sem mudar a API.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
from typing import Protocol


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...


def _parts(key: str) -> tuple[str, ...]:
    path = PurePosixPath(key)
    if not path.parts or path.is_absolute() or ".." in path.parts or "\\" in key or ":" in key:
        raise ValueError(f"chave de objeto inválida: {key!r}")
    return path.parts


class LocalStore:
    """Objetos numa pasta local. Grava num arquivo temporário e renomeia: nunca fica objeto pela metade."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root.joinpath(*_parts(key))

    def put(self, key: str, data: bytes) -> None:
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".parcial")
        partial.write_bytes(data)
        os.replace(partial, target)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()
