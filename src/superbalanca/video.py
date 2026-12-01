"""Extração de quadros dos vídeos do cartão, pelo ffmpeg.

O áudio nunca é extraído (``-an``). Os quadros-chave são a fonte preferida das
imagens: são os únicos codificados inteiros, sem depender dos vizinhos.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

FFMPEG_TIMEOUT_S = 1800
FORCED_FORMATS = ("h264", "hevc")


class VideoError(RuntimeError):
    """O ffmpeg não conseguiu ler o arquivo."""


def _ffmpeg_path() -> str:
    exe = shutil.which("ffmpeg")
    if exe is None:
        raise VideoError("ffmpeg não encontrado no PATH")
    return exe


def _run(command: list[str]) -> None:
    try:
        done = subprocess.run(command, capture_output=True, timeout=FFMPEG_TIMEOUT_S)
    except subprocess.TimeoutExpired as error:
        raise VideoError(f"ffmpeg passou de {FFMPEG_TIMEOUT_S} s") from error
    if done.returncode != 0:
        stderr = done.stderr.decode("utf-8", "replace").strip()
        raise VideoError(stderr.splitlines()[-1] if stderr else f"ffmpeg saiu com código {done.returncode}")


def _input_args(video: Path, forced_format: str | None) -> list[str]:
    if forced_format is not None and forced_format not in FORCED_FORMATS:
        raise VideoError(f"formato forçado inválido: {forced_format!r} (use h264 ou hevc)")
    return (["-f", forced_format] if forced_format else []) + ["-i", str(video)]


def _collect(out_dir: Path, stem: str) -> list[Path]:
    frames = sorted(out_dir.glob(f"{stem}_*.jpg"))
    if not frames:
        raise VideoError("o ffmpeg terminou sem gravar nenhum quadro")
    return frames


def extract_keyframes(
    video: Path, out_dir: Path, forced_format: str | None = None, limit: int | None = None
) -> list[Path]:
    """Grava em ``out_dir`` os quadros-chave do vídeo, como JPEG de alta qualidade."""
    out_dir.mkdir(parents=True, exist_ok=True)
    command = [_ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-skip_frame", "nokey"]
    command += _input_args(video, forced_format)
    command += ["-an", "-fps_mode", "vfr", "-q:v", "2"]
    if limit:
        command += ["-frames:v", str(limit)]
    command.append(str(out_dir / f"{video.stem}_%05d.jpg"))
    _run(command)
    return _collect(out_dir, video.stem)


def extract_every(
    video: Path, out_dir: Path, seconds: float, forced_format: str | None = None, limit: int | None = None
) -> list[Path]:
    """Grava um quadro a cada ``seconds`` segundos, para quando os quadros-chave são poucos."""
    if seconds <= 0:
        raise VideoError("o intervalo entre quadros precisa ser positivo")
    out_dir.mkdir(parents=True, exist_ok=True)
    command = [_ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    command += _input_args(video, forced_format)
    command += ["-an", "-vf", f"fps=1/{seconds:g}", "-q:v", "2"]
    if limit:
        command += ["-frames:v", str(limit)]
    command.append(str(out_dir / f"{video.stem}_%05d.jpg"))
    _run(command)
    return _collect(out_dir, video.stem)
