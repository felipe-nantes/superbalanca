"""Envio de uma sessão importada do cartão para a plataforma (lado da coleta).

Para cada vídeo da sessão: extrai os quadros, tenta ler o cartão de identificação
em cada quadro, mede a qualidade e envia tudo à API; fotos do cartão vão direto.
No fim, pede o pareamento. Nada aqui escolhe quadro nem lê o visor da balança:
isso depende das imagens reais e, até lá, é revisão da equipe no painel.

O horário de cada quadro, por enquanto, é a data de modificação do arquivo no
cartão, preservada na importação. Quando o formato real do cartão for conhecido,
o horário passa a vir do próprio arquivo.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from . import __version__, markers, quality, video

IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
VIDEO_EXTS = {".h264", ".h265", ".264", ".265", ".hevc", ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".ts"}


@dataclass
class SendResult:
    session_id: int
    sent: int = 0
    duplicates: int = 0
    with_card: int = 0
    failures: list[str] = field(default_factory=list)
    pairing: dict | None = None


def _read_image(path: Path):
    import cv2
    import numpy as np

    data = np.fromfile(path, dtype=np.uint8)  # imread não aceita caminho com acento no Windows
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def _modified_at(path: Path) -> dt.datetime:
    return dt.datetime.fromtimestamp(path.stat().st_mtime, tz=dt.timezone.utc)


def _open_session(client: httpx.Client, name: str, **context: str | None) -> int:
    response = client.post("/sessions", json={"name": name, "software_version": __version__, **context})
    if response.status_code == 409:
        return client.get("/sessions", params={"name": name}).raise_for_status().json()[0]["id"]
    return response.raise_for_status().json()["id"]


def _send(
    client: httpx.Client, session_id: int, path: Path, source: str, frame: int, moment: dt.datetime, result: SendResult
) -> None:
    form = {"source_file": source, "frame_index": str(frame), "captured_at": moment.isoformat()}
    image = _read_image(path)
    if image is None:
        form["card_note"] = "imagem ilegível"
    else:
        found, reason = markers.read_card(image)
        if found is not None:
            form |= {"card_serial": str(found.serial), "phase": found.phase}
            result.with_card += 1
        else:
            form["card_note"] = reason
        form["quality"] = json.dumps(quality.measure(image), default=float)
    content_type = IMAGE_TYPES.get(path.suffix.lower(), "application/octet-stream")
    reply = client.post(
        f"/sessions/{session_id}/images", data=form, files={"file": (path.name, path.read_bytes(), content_type)}
    ).raise_for_status()
    if reply.json().get("duplicate"):
        result.duplicates += 1
    else:
        result.sent += 1


def send_session(
    session_dir: Path,
    frames_root: Path,
    api_url: str,
    *,
    every: float | None = None,
    forced_format: str | None = None,
    camera_id: str | None = None,
    scale_id: str | None = None,
    operator_code: str | None = None,
) -> SendResult:
    raw = session_dir / "bruto"
    if not raw.is_dir():
        raise SystemExit(f"Sessão sem a pasta bruto/: {session_dir}")
    files = sorted(p for p in raw.rglob("*") if p.is_file())
    videos = [p for p in files if p.suffix.lower() in VIDEO_EXTS]
    photos = [p for p in files if p.suffix.lower() in IMAGE_TYPES]
    if not videos and not photos:
        raise SystemExit("Nenhum vídeo nem foto na sessão.")
    with httpx.Client(base_url=api_url, timeout=120) as client:
        session_id = _open_session(
            client, session_dir.name, camera_id=camera_id, scale_id=scale_id, operator_code=operator_code
        )
        result = SendResult(session_id)
        for item in videos:
            source = item.relative_to(raw).as_posix()
            target = frames_root / item.relative_to(raw).with_suffix("")
            try:
                if every:
                    frames = video.extract_every(item, target, every, forced_format)
                else:
                    frames = video.extract_keyframes(item, target, forced_format)
            except video.VideoError as error:
                result.failures.append(f"{source}: {error}")
                continue
            moment = _modified_at(item)
            for index, frame in enumerate(frames):
                _send(client, session_id, frame, source, index, moment, result)
        for item in photos:
            _send(client, session_id, item, item.relative_to(raw).as_posix(), 0, _modified_at(item), result)
        result.pairing = client.post("/pair").raise_for_status().json()
    return result
