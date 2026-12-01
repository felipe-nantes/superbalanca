"""Inspeção e importação do cartão de memória da câmera.

``inspect_card`` só lê: lista os arquivos, identifica o formato pelo conteúdo e
pergunta ao ffprobe o que cada um contém. Serve para descobrir, no cartão real,
o que a câmera grava.

``import_card`` copia o cartão para a pasta de dados sem alterar nada, confere a
cópia por SHA-256 e grava um manifesto. Os originais copiados ficam somente
para leitura.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

SNIFF_BYTES = 2 * 1024 * 1024
PROBE_TIMEOUT_S = 120

# Extensões que valem uma consulta ao ffprobe mesmo quando o conteúdo não é reconhecido.
MEDIA_EXTS = {
    ".h264", ".h265", ".264", ".265", ".hevc", ".avc", ".mp4", ".m4v", ".mov",
    ".avi", ".mkv", ".ts", ".ps", ".dav", ".jpg", ".jpeg", ".png", ".bmp",
}
PROBE_KINDS = {"mp4", "avi", "matroska", "mpeg-ts", "jpeg", "png", "fluxo-anexo-b"}

# Bytes que, depois de 00 00 01, não são NAL de H.264/HEVC e que ferramentas de
# código aberto relatam em gravações da linha XM/iCSee. Aqui servem só de diagnóstico.
PRIVATE_CODES = ("f9", "fa", "fc", "fd")


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(chunk):
            digest.update(block)
    return digest.hexdigest()


def count_start_codes(data: bytes) -> Counter[str]:
    """Conta, por byte seguinte, as ocorrências de ``00 00 01`` no trecho lido."""
    counts: Counter[str] = Counter()
    pos = data.find(b"\x00\x00\x01")
    while pos != -1 and pos + 3 < len(data):
        counts[f"{data[pos + 3]:02x}"] += 1
        pos = data.find(b"\x00\x00\x01", pos + 3)
    return counts


def guess_codec(start_codes: Counter[str] | dict[str, int]) -> str:
    """Palpite de codec a partir dos tipos de NAL presentes: ``h264``, ``hevc`` ou ``indefinido``."""
    values = {int(key, 16) for key in start_codes}
    nal_h264 = {v & 0x1F for v in values if not v & 0x80}
    nal_hevc = {(v >> 1) & 0x3F for v in values if not v & 0x80}
    if {7, 8} <= nal_h264:  # SPS e PPS
        return "h264"
    if {32, 33, 34} <= nal_hevc:  # VPS, SPS e PPS
        return "hevc"
    return "indefinido"


def sniff(head: bytes, size: int) -> tuple[str, dict[str, int]]:
    """Identifica o tipo de arquivo pelo conteúdo. Devolve (tipo, contagem de start codes)."""
    if size == 0:
        return "vazio", {}
    if head[4:8] == b"ftyp":
        return "mp4", {}
    if head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return "avi", {}
    if head[:3] == b"\xff\xd8\xff":
        return "jpeg", {}
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", {}
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "matroska", {}
    if len(head) > 376 and head[0] == 0x47 and head[188] == 0x47 and head[376] == 0x47:
        return "mpeg-ts", {}
    codes = count_start_codes(head)
    if sum(codes.values()) >= 4:
        return "fluxo-anexo-b", dict(codes.most_common())
    sample = head[:4096]
    printable = sum(1 for b in sample if b in (9, 10, 13) or 32 <= b < 127)
    if sample and printable / len(sample) > 0.95:
        return "texto", {}
    return "desconhecido", {}


def _ffprobe_path() -> str | None:
    return shutil.which("ffprobe")


def probe(path: Path) -> tuple[dict | None, str | None]:
    """Consulta o ffprobe. Devolve (resumo, erro); um dos dois é ``None``."""
    exe = _ffprobe_path()
    if exe is None:
        return None, "ffprobe não encontrado no PATH"
    command = [exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
    try:
        done = subprocess.run(command, capture_output=True, timeout=PROBE_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return None, f"ffprobe passou de {PROBE_TIMEOUT_S} s"
    stderr = done.stderr.decode("utf-8", "replace").strip()
    if done.returncode != 0:
        return None, (stderr.splitlines()[-1] if stderr else f"ffprobe saiu com código {done.returncode}")
    try:
        raw = json.loads(done.stdout.decode("utf-8", "replace") or "{}")
    except json.JSONDecodeError as error:
        return None, f"saída do ffprobe ilegível: {error}"
    streams = raw.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        return None, "nenhuma trilha de vídeo ou imagem reconhecida"
    fmt = raw.get("format") or {}
    summary = {
        "container": fmt.get("format_name"),
        "duracao_s": _to_float(fmt.get("duration") or video.get("duration")),
        "taxa_bits": _to_int(fmt.get("bit_rate") or video.get("bit_rate")),
        "codec": video.get("codec_name"),
        "perfil": video.get("profile"),
        "largura": video.get("width"),
        "altura": video.get("height"),
        "quadros_por_s": _rate(video.get("avg_frame_rate")) or _rate(video.get("r_frame_rate")),
        "quadros": _to_int(video.get("nb_frames")),
        "formato_pixel": video.get("pix_fmt"),
        "trilhas_de_audio": sum(1 for s in streams if s.get("codec_type") == "audio"),
    }
    return summary, None


def _to_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _rate(value: str | None) -> float | None:
    if not value or "/" not in value:
        return _to_float(value)
    num, den = value.split("/", 1)
    try:
        return round(float(num) / float(den), 3) if float(den) else None
    except ValueError:
        return None


@dataclass
class FileInfo:
    caminho: str
    tamanho: int
    modificado: str
    extensao: str
    tipo: str
    primeiros_bytes: str
    codigos_de_inicio: dict[str, int] = field(default_factory=dict)
    codec_provavel: str | None = None
    codigos_privados: dict[str, int] = field(default_factory=dict)
    ffprobe: dict | None = None
    erro_ffprobe: str | None = None


def _walk(root: Path) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    errors: list[str] = []

    def on_error(error: OSError) -> None:
        errors.append(f"{error.filename}: {error.strerror}")

    for folder, _dirs, names in os.walk(root, onerror=on_error):
        for name in sorted(names):
            files.append(Path(folder) / name)
    return sorted(files), errors


def describe_file(path: Path, root: Path, run_probe: bool = True) -> FileInfo:
    info = path.stat()
    with open(path, "rb") as handle:
        head = handle.read(SNIFF_BYTES)
    kind, codes = sniff(head, info.st_size)
    item = FileInfo(
        caminho=path.relative_to(root).as_posix(),
        tamanho=info.st_size,
        modificado=dt.datetime.fromtimestamp(info.st_mtime).isoformat(timespec="seconds"),
        extensao=path.suffix.lower(),
        tipo=kind,
        primeiros_bytes=head[:16].hex(" "),
        codigos_de_inicio=codes,
    )
    if kind == "fluxo-anexo-b":
        item.codec_provavel = guess_codec(codes)
        item.codigos_privados = {code: codes[code] for code in PRIVATE_CODES if code in codes}
    if run_probe and info.st_size > 0 and (kind in PROBE_KINDS or item.extensao in MEDIA_EXTS):
        item.ffprobe, item.erro_ffprobe = probe(path)
    return item


def inspect_card(root: Path, run_probe: bool = True) -> dict:
    """Relatório do conteúdo do cartão (ou de uma cópia dele). Não altera nada."""
    root = root.resolve()
    if not root.is_dir():
        raise SystemExit(f"Pasta não encontrada: {root}")
    paths, walk_errors = _walk(root)
    files: list[FileInfo] = []
    read_errors: list[str] = list(walk_errors)
    for path in paths:
        try:
            files.append(describe_file(path, root, run_probe))
        except OSError as error:
            read_errors.append(f"{path}: {error.strerror or error}")

    by_ext: dict[str, dict[str, int]] = {}
    by_kind: Counter[str] = Counter()
    for item in files:
        slot = by_ext.setdefault(item.extensao or "(sem extensão)", {"arquivos": 0, "bytes": 0})
        slot["arquivos"] += 1
        slot["bytes"] += item.tamanho
        by_kind[item.tipo] += 1

    probed = [f for f in files if f.ffprobe is not None or f.erro_ffprobe is not None]
    return {
        "raiz": str(root),
        "gerado_em": dt.datetime.now().isoformat(timespec="seconds"),
        "ffprobe": _ffprobe_path(),
        "total_de_arquivos": len(files),
        "total_de_bytes": sum(f.tamanho for f in files),
        "por_extensao": dict(sorted(by_ext.items())),
        "por_tipo": dict(by_kind.most_common()),
        "decodificaveis": sum(1 for f in probed if f.ffprobe is not None),
        "nao_decodificaveis": [f.caminho for f in probed if f.ffprobe is None],
        "com_codigos_privados": [f.caminho for f in files if f.codigos_privados],
        "erros_de_leitura": read_errors,
        "arquivos": [asdict(f) for f in files],
    }


# --------------------------------------------------------------------------- importação

_SESSION_RE = re.compile(r"[^A-Za-z0-9_-]+")


def session_name(raw: str | None = None) -> str:
    """Nome de sessão seguro para usar como pasta; sem nome, usa data e hora."""
    if not raw:
        return dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    cleaned = _SESSION_RE.sub("-", raw.strip()).strip("-")
    if not cleaned:
        raise SystemExit(f"Nome de sessão inválido: {raw!r}")
    return cleaned


def import_card(source: Path, data_root: Path, session: str | None = None) -> Path:
    """Copia o cartão para ``<dados>/sessoes/<sessão>/bruto`` e confere a cópia.

    Nunca sobrescreve: se a sessão já tiver arquivos, a importação é recusada.
    Devolve a pasta da sessão.
    """
    source = source.resolve()
    if not source.is_dir():
        raise SystemExit(f"Pasta não encontrada: {source}")
    name = session_name(session)
    session_dir = data_root / "sessoes" / name
    raw_dir = session_dir / "bruto"
    if raw_dir.exists() and any(raw_dir.iterdir()):
        raise SystemExit(f"A sessão {name!r} já tem arquivos em {raw_dir}. Escolha outro nome.")

    paths, walk_errors = _walk(source)
    if not paths:
        raise SystemExit(f"Nenhum arquivo em {source}.")
    raw_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict] = []
    for path in paths:
        relative = path.relative_to(source)
        target = raw_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        origin_hash = sha256_file(path)
        shutil.copy2(path, target)
        if sha256_file(target) != origin_hash:
            raise SystemExit(f"Cópia diferente do original: {relative.as_posix()}. Importação interrompida.")
        os.chmod(target, stat.S_IREAD)
        info = path.stat()
        entries.append(
            {
                "caminho": relative.as_posix(),
                "tamanho": info.st_size,
                "sha256": origin_hash,
                "modificado": dt.datetime.fromtimestamp(info.st_mtime).isoformat(timespec="seconds"),
            }
        )

    manifest = {
        "sessao": name,
        "origem": str(source),
        "importado_em": dt.datetime.now().isoformat(timespec="seconds"),
        "total_de_arquivos": len(entries),
        "total_de_bytes": sum(e["tamanho"] for e in entries),
        "erros_de_leitura": walk_errors,
        "arquivos": entries,
    }
    write_manifest(session_dir, manifest)
    return session_dir


def write_manifest(session_dir: Path, manifest: dict) -> None:
    (session_dir / "manifesto.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with open(session_dir / "manifesto.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["caminho", "tamanho", "sha256", "modificado"])
        writer.writeheader()
        writer.writerows(manifest["arquivos"])


def verify_session(session_dir: Path) -> list[str]:
    """Confere os arquivos de ``bruto`` contra o manifesto. Devolve a lista de divergências."""
    manifest_path = session_dir / "manifesto.json"
    if not manifest_path.is_file():
        return [f"manifesto ausente em {session_dir}"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_dir = session_dir / "bruto"
    found: list[str] = []
    listed = set()
    for entry in manifest["arquivos"]:
        listed.add(entry["caminho"])
        target = raw_dir / entry["caminho"]
        if not target.is_file():
            found.append(f"faltando: {entry['caminho']}")
        elif sha256_file(target) != entry["sha256"]:
            found.append(f"alterado: {entry['caminho']}")
    paths, _errors = _walk(raw_dir) if raw_dir.is_dir() else ([], [])
    for path in paths:
        relative = path.relative_to(raw_dir).as_posix()
        if relative not in listed:
            found.append(f"fora do manifesto: {relative}")
    return found
