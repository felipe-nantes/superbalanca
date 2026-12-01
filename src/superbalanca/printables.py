"""Impressos do projeto: alvo de teste da câmera e cartões de identificação.

Tudo é desenhado em milímetros sobre uma página A4 a 300 dpi. Para a escala
valer, a impressão tem de ser em tamanho real (100%), sem "ajustar à página".
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import qrcode
from PIL import Image, ImageDraw, ImageFont

from .ident import BOARD_CORNER_IDS, CARD_SERIAL_DICT, POS, PRE, SMALL_DICT, CardId
from .markers import TARGET_ARUCO_MM, TARGET_CORNER_MM, TARGET_QR_MM, TARGET_QR_PREFIX

DPI = 300
PX_PER_MM = DPI / 25.4
A4_MM = (210.0, 297.0)
RULER_MM = 100.0

CARD_FACE_MM = (90.0, 62.0)
CARDS_PER_PAGE = 4
CARD_MARKER_MM = 26.0
CARD_QR_MM = 18.0
PHASE_COLOR = {PRE: (31, 138, 91), POS: (217, 130, 43)}
PHASE_TEXT = {PRE: ("PRÉ", "antes do consumo"), POS: ("PÓS", "depois do consumo")}


def mm(value: float) -> int:
    """Milímetros para pixels na resolução de impressão."""
    return int(round(value * PX_PER_MM))


# A fonte embutida no Pillow não tem letras acentuadas; procuramos uma fonte do sistema.
_FONT_NAMES = ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial.ttf", "Helvetica.ttc")


@lru_cache(maxsize=1)
def _font_name() -> str | None:
    for name in _FONT_NAMES:
        try:
            ImageFont.truetype(name, 20)
        except OSError:
            continue
        return name
    return None


def _font_px(size_px: int) -> ImageFont.FreeTypeFont:
    name = _font_name()
    return ImageFont.truetype(name, size_px) if name else ImageFont.load_default(size=size_px)


def _font(height_mm: float) -> ImageFont.FreeTypeFont:
    return _font_px(max(8, mm(height_mm)))


def _plain(text: str) -> str:
    """Sem fonte do sistema, tira os acentos para o texto não sair com quadrados."""
    if _font_name() is not None:
        return text
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _text(draw: ImageDraw.ImageDraw, xy_mm: tuple[float, float], text: str, height_mm: float, fill=0) -> None:
    draw.text((mm(xy_mm[0]), mm(xy_mm[1])), _plain(text), font=_font(height_mm), fill=fill)


def aruco_image(dict_name: str, marker_id: int, side_mm: float) -> Image.Image:
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, dict_name))
    return Image.fromarray(cv2.aruco.generateImageMarker(dictionary, marker_id, mm(side_mm)))


def qr_image(payload: str, side_mm: float) -> Image.Image:
    """QR sem margem, com módulos de largura inteira em pixels (lado real um pouco menor que o nominal)."""
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, box_size=1, border=0)
    code.add_data(payload)
    code.make(fit=True)
    matrix = np.array(code.get_matrix(), dtype=bool)
    module_px = max(1, mm(side_mm) // matrix.shape[0])
    pixels = np.where(matrix, 0, 255).astype(np.uint8)
    side = matrix.shape[0] * module_px
    return Image.fromarray(pixels).resize((side, side), Image.NEAREST)


def digits_image(text: str, height_mm: float) -> Image.Image:
    """Texto com altura exata dos caracteres, para servir de régua de legibilidade."""
    font = _font_px(400)
    left, top, right, bottom = font.getbbox(text)
    canvas = Image.new("L", (right - left + 20, bottom - top + 20), 255)
    ImageDraw.Draw(canvas).text((10 - left, 10 - top), text, font=font, fill=0)
    box = Image.eval(canvas, lambda value: 255 - value).getbbox()
    glyphs = canvas.crop(box)
    height = mm(height_mm)
    width = max(1, round(glyphs.width * height / glyphs.height))
    return glyphs.resize((width, height), Image.LANCZOS)


# ------------------------------------------------------------------------------- alvo


def render_target() -> Image.Image:
    """Página A4 do alvo de teste: marcadores e QR em vários tamanhos, dígitos, cinzas e linhas."""
    page = Image.new("L", (mm(A4_MM[0]), mm(A4_MM[1])), 255)
    draw = ImageDraw.Draw(page)

    corner_positions = [(12.0, 12.0), (178.0, 12.0), (178.0, 265.0), (12.0, 265.0)]
    for marker_id, (x, y) in zip(BOARD_CORNER_IDS, corner_positions):
        page.paste(aruco_image(SMALL_DICT, marker_id, TARGET_CORNER_MM), (mm(x), mm(y)))

    _text(draw, (38, 12.5), "SuperBalança · alvo de teste da câmera", 5.0)
    _text(draw, (38, 20.5), "Imprimir em tamanho real (100%), sem ajustar à página.", 3.2)
    _text(draw, (38, 25.5), "Conferir com régua: a barra abaixo mede 100 mm.", 3.2)

    ruler_x, ruler_y = 55.0, 42.0
    draw.line([(mm(ruler_x), mm(ruler_y)), (mm(ruler_x + RULER_MM), mm(ruler_y))], fill=0, width=mm(0.3))
    for step in range(0, int(RULER_MM) + 1, 5):
        tick = 4.0 if step % 10 == 0 else 2.0
        x = mm(ruler_x + step)
        draw.line([(x, mm(ruler_y)), (x, mm(ruler_y - tick))], fill=0, width=mm(0.25))
    for step in (0, 50, 100):
        _text(draw, (ruler_x + step - 1.5, ruler_y + 1.0), str(step), 3.0)
    _text(draw, (ruler_x + RULER_MM + 4, ruler_y - 3.5), "mm", 3.0)

    gap = 10.0
    sizes = list(TARGET_ARUCO_MM.items())
    x = (A4_MM[0] - (sum(size for _id, size in sizes) + gap * (len(sizes) - 1))) / 2
    baseline = 96.0
    for marker_id, size in sizes:
        page.paste(aruco_image(SMALL_DICT, marker_id, size), (mm(x), mm(baseline - size)))
        _text(draw, (x, baseline + 1.5), f"{size:g} mm", 3.0)
        x += size + gap

    gap = 12.0
    x = (A4_MM[0] - (sum(TARGET_QR_MM) + gap * (len(TARGET_QR_MM) - 1))) / 2
    baseline = 158.0
    for size in TARGET_QR_MM:
        page.paste(qr_image(f"{TARGET_QR_PREFIX}{size}", size), (mm(x), mm(baseline - size)))
        _text(draw, (x, baseline + 1.5), f"QR {size} mm", 3.0)
        x += size + gap

    digit_rows = [(166.0, [20.0]), (189.0, [15.0]), (207.0, [12.0]), (222.0, [10.0, 8.0]), (235.0, [6.0, 4.0])]
    for y, heights in digit_rows:
        x = 14.0
        for height in heights:
            glyphs = digits_image("0123456789", height)
            page.paste(glyphs, (mm(x), mm(y)))
            x += glyphs.width / PX_PER_MM + 2.0
            _text(draw, (x, y + max(0.0, height - 3.5)), f"{height:g} mm", 3.0)
            x += 18.0

    band_y, band_h = 247.0, 12.0
    x = 38.0
    for width in (2.0, 1.5, 1.0, 0.7, 0.5):
        for bar in range(5):
            left = x + bar * 2 * width
            draw.rectangle([mm(left), mm(band_y), mm(left + width) - 1, mm(band_y + band_h)], fill=0)
        _text(draw, (x, band_y + band_h + 0.8), f"{width:g}", 2.6)
        x += 9 * width + 4.0
    _text(draw, (x, band_y + band_h + 0.8), "largura da linha em mm", 2.6)

    x = 110.0
    for level in (0, 51, 102, 153, 204, 255):
        draw.rectangle([mm(x), mm(band_y), mm(x + 11.0), mm(band_y + band_h)], fill=level, outline=0, width=2)
        x += 12.5

    _text(draw, (38, 272.0), "SuperBalança · alvo v1 · marcadores ArUco 4x4 (cantos 10 a 13; tamanhos 20 a 24)", 2.8)
    return page


# ----------------------------------------------------------------------------- cartões


def render_card_face(card: CardId) -> Image.Image:
    """Uma face do cartão: faixa colorida com o rótulo, dois marcadores ArUco e um QR."""
    width, height = CARD_FACE_MM
    face = Image.new("RGB", (mm(width), mm(height)), "white")
    draw = ImageDraw.Draw(face)
    title, caption = PHASE_TEXT[card.phase]

    draw.rectangle([0, 0, mm(width), mm(15.0)], fill=PHASE_COLOR[card.phase])
    _text(draw, (5.0, 2.0), f"A{card.serial:03d}", 10.0, fill="white")
    _text(draw, (60.0, 2.0), title, 10.0, fill="white")

    serial_marker = aruco_image(CARD_SERIAL_DICT, card.serial_marker_id, CARD_MARKER_MM).convert("RGB")
    phase_marker = aruco_image(SMALL_DICT, card.phase_marker_id, CARD_MARKER_MM).convert("RGB")
    face.paste(serial_marker, (mm(5.0), mm(21.0)))
    face.paste(phase_marker, (mm(36.0), mm(21.0)))
    face.paste(qr_image(card.label, CARD_QR_MM).convert("RGB"), (mm(67.0), mm(25.0)))

    _text(draw, (5.0, 53.5), f"{card.label} · {caption}", 3.6, fill=(40, 40, 40))
    return face


def render_card_pages(serials: list[int]) -> list[Image.Image]:
    """Páginas A4 com cartões dobráveis: PRÉ à esquerda, PÓS à direita, dobra no meio."""
    face_w, face_h = CARD_FACE_MM
    strip_w = 2 * face_w
    left = (A4_MM[0] - strip_w) / 2
    spacing = 6.0
    top = (A4_MM[1] - (CARDS_PER_PAGE * face_h + (CARDS_PER_PAGE - 1) * spacing)) / 2
    pages: list[Image.Image] = []
    for start in range(0, len(serials), CARDS_PER_PAGE):
        page = Image.new("RGB", (mm(A4_MM[0]), mm(A4_MM[1])), "white")
        draw = ImageDraw.Draw(page)
        _text(draw, (left, top - 7.0), "Recortar no contorno e dobrar na linha tracejada. Imprimir em 100%.", 3.0, fill=(90, 90, 90))
        for row, serial in enumerate(serials[start : start + CARDS_PER_PAGE]):
            y = top + row * (face_h + spacing)
            page.paste(render_card_face(CardId(serial, PRE)), (mm(left), mm(y)))
            page.paste(render_card_face(CardId(serial, POS)), (mm(left + face_w), mm(y)))
            draw.rectangle([mm(left), mm(y), mm(left + strip_w), mm(y + face_h)], outline=(150, 150, 150), width=2)
            fold_x = mm(left + face_w)
            dash = mm(2.0)
            for offset in range(mm(y), mm(y + face_h), 2 * dash):
                draw.line([(fold_x, offset), (fold_x, min(offset + dash, mm(y + face_h)))], fill=(120, 120, 120), width=2)
        pages.append(page)
    return pages


def save_pdf(pages: list[Image.Image], path: Path) -> Path:
    """Grava as páginas em um PDF A4 na resolução de impressão."""
    if not pages:
        raise ValueError("nenhuma página para gravar")
    path.parent.mkdir(parents=True, exist_ok=True)
    first, rest = pages[0], pages[1:]
    first.save(path, "PDF", resolution=float(DPI), save_all=True, append_images=rest)
    return path
