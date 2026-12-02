"""Backup verificado da pasta de dados.

Cada execução copia para o destino o que é novo ou mudou desde a anterior,
confere cada cópia por SHA-256 e atualiza o manifesto do backup. Nada é apagado
no destino: quando um arquivo muda na origem, a cópia anterior vai para
``versoes/<data-hora>/``; quando some da origem, continua no backup.

Estrutura no destino::

    superbalanca-backup/
      atual/                   espelho da pasta de dados
      versoes/<data-hora>/     cópias substituídas por versões mais novas
      manifesto-backup.json    tamanho, data e SHA-256 de cada arquivo de atual/
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import stat
from dataclasses import dataclass, field
from pathlib import Path

from .card import sha256_file
from .config import ensure_outside_repo

FOLDER = "superbalanca-backup"
CURRENT = "atual"
VERSIONS = "versoes"
MANIFEST = "manifesto-backup.json"
FORMAT = "superbalanca-backup"
PARTIAL_SUFFIX = ".parcial"
IGNORED_NAMES = {"thumbs.db", "desktop.ini", ".ds_store"}


@dataclass
class BackupResult:
    """O que uma execução fez. Caminhos relativos à pasta de dados, com ``/``."""

    root: Path
    new: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    repaired: list[str] = field(default_factory=list)
    unchanged: int = 0
    only_in_backup: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    copied_bytes: int = 0
    versions_dir: Path | None = None
    same_disk: bool = False


def _ignored(name: str) -> bool:
    """Arquivos temporários do sistema e do Office, e cópias interrompidas."""
    lowered = name.lower()
    return lowered in IGNORED_NAMES or lowered.startswith("~$") or lowered.endswith(PARTIAL_SUFFIX)


def _inside(child: Path, parent: Path) -> bool:
    return child == parent or parent in child.parents


def _walk(root: Path) -> list[Path]:
    found: list[Path] = []
    for folder, dirs, names in os.walk(root):
        dirs.sort()
        found.extend(Path(folder) / name for name in sorted(names))
    return found


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _load_manifest(path: Path) -> dict:
    if not path.is_file():
        return {"formato": FORMAT, "versao": 1, "arquivos": {}, "execucoes": []}
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("formato") != FORMAT:
        raise SystemExit(f"{path} não é um manifesto de backup do SuperBalança.")
    return manifest


def _write_manifest(path: Path, manifest: dict) -> None:
    """Grava num arquivo parcial e só então troca: um corte no meio não estraga o manifesto anterior."""
    partial = path.with_name(path.name + PARTIAL_SUFFIX)
    partial.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(partial, path)


def _make_writable(path: Path) -> None:
    os.chmod(path, stat.S_IWRITE | stat.S_IREAD)


def _keep_previous(target: Path, versions_dir: Path, relative: str) -> None:
    """Move a cópia existente para ``versoes/<data-hora>/`` antes de gravar a nova."""
    keep = versions_dir / relative
    keep.parent.mkdir(parents=True, exist_ok=True)
    _make_writable(target)
    os.replace(target, keep)
    os.chmod(keep, stat.S_IREAD)


def _copy_verified(source: Path, target: Path, expected: str) -> None:
    """Copia para um arquivo parcial, confere o SHA-256 e só então dá o nome final."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + PARTIAL_SUFFIX)
    if partial.exists():
        _make_writable(partial)
        partial.unlink()
    shutil.copyfile(source, partial)
    info = source.stat()
    os.utime(partial, ns=(info.st_atime_ns, info.st_mtime_ns))
    if sha256_file(partial) != expected:
        partial.unlink()
        raise OSError("a cópia ficou diferente da origem; o arquivo pode ter mudado durante a cópia")
    os.replace(partial, target)
    os.chmod(target, stat.S_IREAD)


def _entry(info: os.stat_result, digest: str, copied_at: str) -> dict:
    return {
        "tamanho": info.st_size,
        "sha256": digest,
        "mtime_ns": info.st_mtime_ns,
        "modificado": dt.datetime.fromtimestamp(info.st_mtime).isoformat(timespec="seconds"),
        "copiado_em": copied_at,
    }


def _backup_one(path: Path, relative: str, root: Path, known: dict, result: BackupResult, check_all: bool, stamp: str) -> None:
    info = path.stat()
    target = root / CURRENT / relative
    entry = known.get(relative)
    same_stat = entry is not None and entry["tamanho"] == info.st_size and entry["mtime_ns"] == info.st_mtime_ns
    if same_stat and target.is_file() and not check_all:
        result.unchanged += 1
        return

    digest = sha256_file(path)
    target_digest = sha256_file(target) if target.is_file() else None
    if target_digest == digest:
        known[relative] = _entry(info, digest, entry["copiado_em"] if entry else _now())
        result.unchanged += 1
        return

    if target_digest is not None:
        result.versions_dir = root / VERSIONS / stamp
        _keep_previous(target, result.versions_dir, relative)
    _copy_verified(path, target, digest)
    known[relative] = _entry(info, digest, _now())
    result.copied_bytes += info.st_size
    if entry is None:
        result.new.append(relative)
    elif entry["sha256"] != digest:
        result.changed.append(relative)
    else:
        result.repaired.append(relative)


def make_backup(source: Path, destination: Path, check_all: bool = False) -> BackupResult:
    """Copia a pasta de dados para ``<destino>/superbalanca-backup`` e confere cada cópia.

    Com ``check_all``, recalcula o SHA-256 de todos os arquivos, e não só dos novos ou
    com tamanho ou data diferentes; cópias estragadas no backup são refeitas.
    """
    source = source.resolve()
    destination = ensure_outside_repo(destination)
    if not source.is_dir():
        raise SystemExit(f"Pasta de dados não encontrada: {source}")
    if not destination.is_dir():
        raise SystemExit(f"Destino não encontrado: {destination}. Conecte o disco ou crie a pasta antes.")
    root = destination / FOLDER
    if _inside(root, source) or _inside(source, root):
        raise SystemExit("O backup não pode ficar dentro da pasta de dados, nem a pasta de dados dentro do backup.")

    root.mkdir(exist_ok=True)
    manifest_path = root / MANIFEST
    manifest = _load_manifest(manifest_path)
    known: dict = manifest["arquivos"]
    result = BackupResult(root=root, same_disk=os.stat(source).st_dev == os.stat(root).st_dev)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    seen: set[str] = set()
    try:
        for path in _walk(source):
            relative = path.relative_to(source).as_posix()
            if _ignored(path.name):
                result.ignored.append(relative)
                continue
            seen.add(relative)
            try:
                _backup_one(path, relative, root, known, result, check_all, stamp)
            except OSError as error:
                result.errors.append(f"{relative}: {error.strerror or error}")
    finally:
        result.only_in_backup = sorted(set(known) - seen)
        manifest["origem"] = str(source)
        manifest["atualizado_em"] = _now()
        manifest["execucoes"].append(
            {
                "em": manifest["atualizado_em"],
                "novos": len(result.new),
                "alterados": len(result.changed),
                "refeitos": len(result.repaired),
                "iguais": result.unchanged,
                "so_no_backup": len(result.only_in_backup),
                "erros": len(result.errors),
                "bytes_copiados": result.copied_bytes,
                "conferencia_completa": check_all,
            }
        )
        _write_manifest(manifest_path, manifest)
    return result


def verify_backup(destination: Path) -> tuple[int, list[str]]:
    """Confere ``atual/`` contra o manifesto. Devolve (arquivos no manifesto, divergências).

    Aceita o destino usado em ``make_backup`` ou a própria pasta ``superbalanca-backup``.
    """
    destination = destination.resolve()
    root = destination if (destination / MANIFEST).is_file() else destination / FOLDER
    manifest_path = root / MANIFEST
    if not manifest_path.is_file():
        return 0, [f"manifesto de backup não encontrado em {root}"]
    known = _load_manifest(manifest_path)["arquivos"]
    current = root / CURRENT
    found: list[str] = []
    for relative, entry in sorted(known.items()):
        target = current / relative
        if not target.is_file():
            found.append(f"faltando: {relative}")
        elif sha256_file(target) != entry["sha256"]:
            found.append(f"alterado: {relative}")
    for path in _walk(current) if current.is_dir() else []:
        relative = path.relative_to(current).as_posix()
        if path.name.endswith(PARTIAL_SUFFIX):
            found.append(f"cópia interrompida: {relative}")
        elif relative not in known:
            found.append(f"fora do manifesto: {relative}")
    return len(known), found
