import cv2
import numpy as np
import pytest

from superbalanca import markers, printables
from superbalanca.ident import BOARD_CORNER_IDS, POS, PRE, SMALL_DICT, CardId


def _bgr(image):
    return cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)


@pytest.fixture(scope="module")
def target():
    return printables.render_target()


def test_alvo_tem_tamanho_a4(target):
    assert target.size == (printables.mm(210), printables.mm(297))


def test_marcadores_do_alvo_sao_legiveis(target):
    found = {m["id"]: m for m in markers.detect_aruco(_bgr(target), SMALL_DICT)}
    assert set(found) == set(BOARD_CORNER_IDS) | set(markers.TARGET_ARUCO_MM)
    for marker_id, size_mm in markers.TARGET_ARUCO_MM.items():
        assert found[marker_id]["lado_px"] == pytest.approx(size_mm * printables.PX_PER_MM, rel=0.01)


def test_escala_e_qr_do_alvo(target):
    measured = markers.read_target(_bgr(target))
    assert measured["cantos_lidos"] == 4
    assert measured["px_por_mm"] == pytest.approx(printables.PX_PER_MM, rel=0.01)
    for size in markers.TARGET_QR_MM:
        assert measured[f"qr_{size}mm"] is not None


def test_regua_mede_100_mm(target):
    pixels = np.asarray(target)
    row = pixels[printables.mm(42.0)]
    dark = np.flatnonzero(row < 128)
    assert dark[-1] - dark[0] == pytest.approx(100.0 * printables.PX_PER_MM, abs=6)


@pytest.mark.parametrize("phase", [PRE, POS])
def test_face_do_cartao_identifica_avaliacao_e_fase(phase):
    card = CardId(17, phase)
    face = _bgr(printables.render_card_face(card))
    assert markers.read_card(face) == (card, "")
    assert [q["texto"] for q in markers.detect_qr(face)] == [card.label]


def test_paginas_de_cartoes_e_pdf(tmp_path):
    pages = printables.render_card_pages([1, 2, 3, 4, 5])
    assert len(pages) == 2
    path = printables.save_pdf(pages, tmp_path / "cartoes.pdf")
    assert path.read_bytes()[:5] == b"%PDF-"
    with pytest.raises(ValueError):
        printables.save_pdf([], tmp_path / "vazio.pdf")
