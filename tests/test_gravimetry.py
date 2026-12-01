import pytest

from superbalanca.gravimetry import GravimetryError, compute, problems


def test_exemplo_da_apresentacao():
    result = compute(weight_pre_g=830.0, weight_post_g=543.5, tare_g=380.0)
    assert result.offered_g == pytest.approx(450.0)
    assert result.residual_g == pytest.approx(163.5)
    assert result.consumed_g == pytest.approx(286.5)
    assert round(result.consumed_pct, 1) == 63.7
    assert round(result.remaining_pct, 1) == 36.3
    assert result.consumed_pct + result.remaining_pct == pytest.approx(100.0)


def test_nada_consumido_e_tudo_consumido():
    assert compute(830.0, 830.0, 380.0).consumed_pct == pytest.approx(0.0)
    assert compute(830.0, 380.0, 380.0).consumed_pct == pytest.approx(100.0)


@pytest.mark.parametrize(
    "pre, post, tare",
    [
        (830.0, 900.0, 380.0),  # pós maior que o pré
        (380.0, 380.0, 380.0),  # nada ofertado
        (830.0, 300.0, 380.0),  # pós menor que a tara
        (830.0, 500.0, -1.0),  # tara negativa
    ],
)
def test_leituras_incoerentes(pre, post, tare):
    assert problems(pre, post, tare)
    with pytest.raises(GravimetryError):
        compute(pre, post, tare)
