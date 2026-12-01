"""Leitura de marcadores ArUco e QR nas imagens.

Três usos: os cantos da placa-base e do alvo de teste, os marcadores de tamanho
conhecido do alvo (dão a escala em px/mm) e o par de marcadores do cartão de
identificação.
"""

from __future__ import annotations

from statistics import median

import cv2
import numpy as np

from .ident import BOARD_CORNER_IDS, CARD_SERIAL_DICT, MARKER_ID_PHASE, SMALL_DICT, CardId, card_from_markers

# Alvo de teste: identificador do marcador -> lado impresso em milímetros.
TARGET_ARUCO_MM = {20: 15.0, 21: 20.0, 22: 25.0, 23: 30.0, 24: 40.0}
TARGET_CORNER_MM = 20.0
TARGET_QR_MM = (20, 30, 40, 50)
TARGET_QR_PREFIX = "SB-QR-"


def _dictionary(name: str):
    return cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, name))


def _gray(image: np.ndarray) -> np.ndarray:
    return image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def _side_px(corners: np.ndarray) -> float:
    points = np.asarray(corners, dtype=np.float64).reshape(4, 2)
    edges = [np.linalg.norm(points[i] - points[(i + 1) % 4]) for i in range(4)]
    return float(np.mean(edges))


def detect_aruco(image: np.ndarray, dict_name: str) -> list[dict]:
    """Marcadores ArUco do dicionário pedido: identificador, lado em px, centro e cantos."""
    detector = cv2.aruco.ArucoDetector(_dictionary(dict_name), cv2.aruco.DetectorParameters())
    corners, ids, _rejected = detector.detectMarkers(_gray(image))
    found: list[dict] = []
    if ids is None:
        return found
    for marker_corners, marker_id in zip(corners, ids.ravel().tolist()):
        points = np.asarray(marker_corners, dtype=np.float64).reshape(4, 2)
        found.append(
            {
                "id": int(marker_id),
                "lado_px": round(_side_px(points), 2),
                "centro": [round(float(v), 1) for v in points.mean(axis=0)],
                "cantos": [[round(float(x), 1), round(float(y), 1)] for x, y in points],
            }
        )
    return sorted(found, key=lambda m: m["id"])


def detect_qr(image: np.ndarray) -> list[dict]:
    """Códigos QR lidos na imagem: texto e lado em px.

    Os dois detectores do OpenCV falham em casos diferentes (o clássico perde QR
    grande em imagem de alta resolução), então usamos os dois, também em meia
    escala, e ficamos com a união das leituras.
    """
    gray = _gray(image)
    passes = [(gray, 1.0)]
    if max(gray.shape) > 2000:
        passes.append((cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA), 0.5))
    best: dict[str, float] = {}
    for detector in (cv2.QRCodeDetectorAruco(), cv2.QRCodeDetector()):
        for picture, scale in passes:
            ok, texts, points, _straight = detector.detectAndDecodeMulti(picture)
            if not ok or points is None:
                continue
            for text, quad in zip(texts, points):
                if text:
                    best[text] = max(best.get(text, 0.0), _side_px(quad) / scale)
    return [{"texto": text, "lado_px": round(side, 2)} for text, side in sorted(best.items())]


def read_card(image: np.ndarray) -> tuple[CardId | None, str]:
    """Lê o cartão de identificação. Devolve (cartão, motivo quando não foi possível)."""
    serials = detect_aruco(image, CARD_SERIAL_DICT)
    phases = [m for m in detect_aruco(image, SMALL_DICT) if m["id"] in MARKER_ID_PHASE]
    if len(serials) != 1:
        return None, f"{len(serials)} marcadores de avaliação na imagem (esperado 1)"
    if len(phases) != 1:
        return None, f"{len(phases)} marcadores de fase na imagem (esperado 1)"
    try:
        return card_from_markers(serials[0]["id"], phases[0]["id"]), ""
    except ValueError as error:
        return None, str(error)


def read_target(image: np.ndarray) -> dict:
    """Mede o alvo de teste: quais marcadores e QR foram lidos e a escala em px/mm."""
    small = detect_aruco(image, SMALL_DICT)
    by_id = {m["id"]: m for m in small}
    sizes = {}
    scales: list[float] = []
    for marker_id, size_mm in TARGET_ARUCO_MM.items():
        marker = by_id.get(marker_id)
        key = f"aruco_{size_mm:g}mm"
        if marker is None:
            sizes[key] = None
            continue
        sizes[key] = marker["lado_px"]
        scales.append(marker["lado_px"] / size_mm)
    corners = [by_id[i] for i in BOARD_CORNER_IDS if i in by_id]
    scales.extend(m["lado_px"] / TARGET_CORNER_MM for m in corners)

    qr_found = {q["texto"]: q["lado_px"] for q in detect_qr(image)}
    qr_sizes = {f"qr_{size}mm": qr_found.get(f"{TARGET_QR_PREFIX}{size}") for size in TARGET_QR_MM}

    return {
        "cantos_lidos": len(corners),
        "px_por_mm": round(median(scales), 3) if scales else None,
        "px_por_mm_min": round(min(scales), 3) if scales else None,
        "px_por_mm_max": round(max(scales), 3) if scales else None,
        **sizes,
        **qr_sizes,
    }
