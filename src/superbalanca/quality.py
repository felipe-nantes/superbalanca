"""Medidas simples de qualidade de imagem.

Só números: nitidez, exposição e cor. Os limites de aceitação serão definidos
depois, sobre as imagens reais da câmera; aqui não há veredito automático.
"""

from __future__ import annotations

import math

import cv2
import numpy as np


def measure(image_bgr: np.ndarray) -> dict:
    """Mede uma imagem BGR (como lida pelo OpenCV)."""
    if image_bgr.ndim == 2:
        image_bgr = cv2.cvtColor(image_bgr, cv2.COLOR_GRAY2BGR)
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)

    blue, green, red = (channel.astype(np.float64) for channel in cv2.split(image_bgr))
    red_green = red - green
    yellow_blue = 0.5 * (red + green) - blue
    # Índice de colorido de Hasler e Süsstrunk (2003): perto de zero em imagem monocromática,
    # como a do modo noturno por infravermelho.
    colorfulness = math.hypot(red_green.std(), yellow_blue.std()) + 0.3 * math.hypot(
        red_green.mean(), yellow_blue.mean()
    )
    saturation = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)[..., 1]

    height, width = gray.shape
    return {
        "largura": int(width),
        "altura": int(height),
        "nitidez_laplaciano": round(float(laplacian.var()), 2),
        "brilho_medio": round(float(gray.mean()), 2),
        "pct_estourado": round(float((gray >= 250).mean() * 100.0), 3),
        "pct_escuro": round(float((gray <= 5).mean() * 100.0), 3),
        "colorido": round(float(colorfulness), 2),
        "saturacao_media": round(float(saturation.mean()), 2),
    }
