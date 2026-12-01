import pytest

from superbalanca import pairing
from superbalanca.records import parse_capture

from test_records import raw


def pre(**changes):
    return parse_capture(raw(**changes))


def post(**changes):
    base = dict(id="r-pos", fase="POS", peso_digitado_g=543.5, registrado_em="2026-12-03T12:30:00-03:00")
    base.update(changes)
    return parse_capture(raw(**base))


def test_avaliacao_completa_com_tara_da_tabela():
    [evaluation] = pairing.pair([pre(), post()], {"marmita": 380.0})
    assert evaluation.status == pairing.COMPLETE and evaluation.problems == []
    assert evaluation.tare_g == 380.0
    assert evaluation.consumed_g == pytest.approx(286.5)
    assert round(evaluation.consumed_pct, 1) == 63.7
    assert (evaluation.code("PRE"), evaluation.code("POS")) == ("P003_R01_PRE", "P003_R01_POS")


def test_tara_do_registro_vale_mais_que_a_tabela():
    [evaluation] = pairing.pair([pre(tara_g=400), post()], {"marmita": 380.0})
    assert evaluation.tare_g == 400.0 and evaluation.offered_g == pytest.approx(430.0)


def test_sem_tara_calcula_so_a_massa_consumida():
    [evaluation] = pairing.pair([pre(), post()])
    assert evaluation.status == pairing.COMPLETE
    assert evaluation.consumed_g == pytest.approx(286.5) and evaluation.consumed_pct is None
    assert any("tara não informada" in p for p in evaluation.problems)


def test_pos_perdida_e_pre_sem_pos():
    lost = post(situacao="perdida", peso_digitado_g=None, intercorrencias=["bandeja descartada"])
    [evaluation] = pairing.pair([pre(), lost], {"marmita": 380.0})
    assert evaluation.status == pairing.INCOMPLETE
    assert evaluation.problems == ["PÓS perdida: bandeja descartada"]
    [alone] = pairing.pair([pre()])
    assert alone.status == pairing.INCOMPLETE and alone.problems == ["sem PÓS"]


def test_pos_sem_pre():
    [evaluation] = pairing.pair([post()])
    assert evaluation.pre is None and evaluation.status == pairing.INCOMPLETE
    assert "PÓS sem PRÉ correspondente" in evaluation.problems


def test_cartao_reutilizado_nao_mistura_avaliacoes():
    captures = [
        pre(),
        post(),
        pre(id="r3", participante=4, registrado_em="2026-12-04T11:40:00-03:00"),
        post(id="r4", peso_digitado_g=600, registrado_em="2026-12-04T12:30:00-03:00"),
    ]
    first, second = pairing.pair(captures, {"marmita": 380.0})
    assert (first.participant, second.participant) == (3, 4)
    assert first.post.id == "r-pos" and second.post.id == "r4"


def test_novo_pre_no_mesmo_cartao_antes_do_pos():
    again = pre(id="r3", participante=4, registrado_em="2026-12-03T11:50:00-03:00")
    first, second = pairing.pair([pre(), again, post()], {"marmita": 380.0})
    assert first.problems == ["sem PÓS"]
    assert second.participant == 4 and second.status == pairing.COMPLETE


def test_divergencia_de_participante_e_leitura_incoerente():
    [mismatch] = pairing.pair([pre(), post(participante=9)], {"marmita": 380.0})
    assert any("participante diferente" in p for p in mismatch.problems)
    [heavier] = pairing.pair([pre(), post(peso_digitado_g=900)], {"marmita": 380.0})
    assert heavier.status == pairing.COMPLETE and heavier.consumed_pct is None
    assert any("maior que o peso pré" in p for p in heavier.problems)


def test_registro_anulado_e_ignorado():
    assert pairing.pair([pre(anulado=True)]) == []


def test_tabela_de_taras(tmp_path):
    (tmp_path / "virgula.csv").write_text("recipiente,tara_g\nMarmita,380\nBandeja,512.5\n", encoding="utf-8")
    (tmp_path / "ponto.csv").write_text("recipiente;tara_g\nMarmita;380,5\n;10\n", encoding="utf-8-sig")
    assert pairing.load_tares(tmp_path / "virgula.csv") == {"marmita": 380.0, "bandeja": 512.5}
    assert pairing.load_tares(tmp_path / "ponto.csv") == {"marmita": 380.5}
    assert pairing.load_tares(tmp_path / "nao-existe.csv") == {}
