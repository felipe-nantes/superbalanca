import pytest

from superbalanca.ident import POS, PRE, CardId, MealCode, card_from_markers, parse_card_label, parse_code


def test_codigos_do_contrato():
    code = MealCode(1, 1, PRE)
    assert code.participant_code == "P001"
    assert code.image_code == "P001_R01_PRE"
    assert code.weight_code == "P001_P01_PRE"
    assert code.other_phase().image_code == "P001_R01_POS"


@pytest.mark.parametrize("text", ["P001_R01_PRE", "P001_P01_PRE", " p012_r03_pos "])
def test_leitura_de_codigo(text):
    code = parse_code(text)
    assert text.strip().upper() in (code.image_code, code.weight_code)
    assert parse_code(code.image_code) == code
    assert parse_code(code.weight_code) == code


@pytest.mark.parametrize("text", ["", "P1_R1_PRE", "P001_R01", "P001_R01_ANTES", "X001_R01_PRE", "P001-R01-PRE"])
def test_codigo_fora_do_padrao(text):
    with pytest.raises(ValueError):
        parse_code(text)


@pytest.mark.parametrize("args", [(0, 1, PRE), (1000, 1, PRE), (1, 0, PRE), (1, 100, PRE), (1, 1, "ANTES")])
def test_codigo_com_valores_invalidos(args):
    with pytest.raises(ValueError):
        MealCode(*args)


def test_cartao_e_marcadores():
    card = CardId(17, POS)
    assert card.label == "A017-POS"
    assert card_from_markers(card.serial_marker_id, card.phase_marker_id) == card
    assert parse_card_label(" a017-pos ") == card
    assert CardId(17, PRE).phase_marker_id != card.phase_marker_id


@pytest.mark.parametrize("text", ["A17-PRE", "A017", "A017_PRE", "B017-PRE"])
def test_rotulo_de_cartao_invalido(text):
    with pytest.raises(ValueError):
        parse_card_label(text)


def test_marcador_de_fase_desconhecido():
    with pytest.raises(ValueError):
        card_from_markers(17, 9)
