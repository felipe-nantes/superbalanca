import datetime as dt

import pytest

from superbalanca import evaluation as ev
from superbalanca.ident import POS, PRE

UTC = dt.timezone.utc


def at(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def cap(id_: int, card: int, phase: str, moment: dt.datetime, order: int = 0) -> ev.Capture:
    return ev.Capture(id_, card, phase, moment, order)


def test_pareia_pre_e_pos_do_mesmo_cartao():
    pairs = ev.pair([
        cap(1, 17, PRE, at(10, 11, 40)),
        cap(2, 18, PRE, at(10, 11, 42)),
        cap(3, 18, POS, at(10, 12, 35)),
        cap(4, 17, POS, at(10, 12, 30)),
    ])
    assert [(p.card_serial, p.pre.id, p.post.id, p.status) for p in pairs] == [
        (17, 1, 4, ev.COMPLETE),
        (18, 2, 3, ev.COMPLETE),
    ]


def test_cartao_reutilizado_em_outro_dia_nao_mistura_refeicoes():
    pairs = ev.pair([
        cap(1, 5, PRE, at(10, 11)), cap(2, 5, POS, at(10, 12)),
        cap(3, 5, PRE, at(11, 11)), cap(4, 5, POS, at(11, 12)),
    ])
    assert [(p.pre.id, p.post.id) for p in pairs] == [(1, 2), (3, 4)]


def test_novo_pre_no_mesmo_cartao_deixa_o_anterior_incompleto():
    pairs = ev.pair([cap(1, 9, PRE, at(10, 11)), cap(2, 9, PRE, at(10, 18))])
    assert [(p.pre.id, p.post, p.status) for p in pairs] == [(1, None, ev.INCOMPLETE), (2, None, ev.AWAITING_POST)]


def test_pos_sem_pre_fica_incompleto():
    [only] = ev.pair([cap(7, 3, POS, at(10, 12))])
    assert (only.pre, only.post.id, only.status) == (None, 7, ev.INCOMPLETE)


def test_horario_sem_fuso_e_tratado_como_utc():
    naive = dt.datetime(2026, 12, 10, 11, 0)
    pairs = ev.pair([cap(1, 1, POS, at(10, 12)), cap(2, 1, PRE, naive)])
    assert [(p.pre.id, p.post.id) for p in pairs] == [(2, 1)]


def test_mesmo_horario_desempata_pelo_primeiro_quadro():
    same = at(10, 12)
    pairs = ev.pair([cap(1, 4, POS, same, order=30), cap(2, 4, PRE, same, order=2)])
    assert [(p.pre.id, p.post.id, p.status) for p in pairs] == [(2, 1, ev.COMPLETE)]


def test_fase_invalida_gera_erro():
    with pytest.raises(ValueError):
        ev.pair([cap(1, 1, "XYZ", at(10, 12))])


def test_situacao_final():
    assert ev.final_status(ev.AWAITING_POST, True) == ev.LOST
    assert ev.final_status(ev.INCOMPLETE, True) == ev.LOST
    assert ev.final_status(ev.COMPLETE, True) == ev.COMPLETE
    assert ev.final_status(ev.AWAITING_POST, False) == ev.AWAITING_POST


def test_gravimetria_da_refeicao():
    result = ev.meal_gravimetry(830.0, 543.5, 380.0)
    assert (result.food_mass_pre_g, result.food_mass_post_g, result.mass_consumed_g) == (450.0, 163.5, 286.5)
    assert result.consumption_percent == pytest.approx(63.6667, abs=1e-4)
    assert result.remaining_percent == pytest.approx(36.3333, abs=1e-4)
    assert result.problems == []


def test_gravimetria_lista_o_que_falta_e_o_que_nao_fecha():
    assert ev.meal_gravimetry(830.0, None, None).problems == ["falta o peso PÓS", "falta a tara"]
    incoherent = ev.meal_gravimetry(500.0, 600.0, 380.0)
    assert incoherent.consumption_percent is None
    assert any("maior que o peso pré" in text for text in incoherent.problems)


def test_rotulo_do_cartao():
    assert ev.card_label(17) == "A017"
