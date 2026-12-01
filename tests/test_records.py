import json
import zipfile

import pytest

from superbalanca import records
from superbalanca.records import RecordError, parse_capture, parse_export


def raw(**changes):
    base = {
        "id": "r1",
        "cartao": 17,
        "fase": "PRE",
        "participante": 3,
        "refeicao": 1,
        "peso_digitado_g": 830,
        "registrado_em": "2026-12-03T11:40:00-03:00",
        "operador": "OP1",
        "tipo_refeicao": "Almoço",
        "dieta": "Geral",
        "consistencia": "Normal",
        "recipiente": "Marmita",
        "intercorrencias": [],
    }
    base.update(changes)
    return base


def document(*items):
    return {"formato": records.FORMAT, "versao": 1, "registros": list(items)}


def test_registro_pre_valido():
    capture = parse_capture(raw())
    assert (capture.card, capture.phase, capture.participant, capture.meal) == (17, "PRE", 3, 1)
    assert capture.typed_weight_g == 830.0 and capture.status == "ok" and not capture.voided
    assert capture.recorded_at.isoformat() == "2026-12-03T11:40:00-03:00"
    assert capture.version_time == capture.recorded_at


def test_pos_perdida_dispensa_peso_e_pos_dispensa_participante():
    lost = parse_capture(
        raw(fase="POS", situacao="perdida", peso_digitado_g=None, intercorrencias=["bandeja descartada"])
    )
    assert lost.typed_weight_g is None and lost.events == ("bandeja descartada",)
    post = parse_capture(raw(fase="POS", participante=None, refeicao=None, peso_digitado_g=543.5))
    assert post.participant is None and post.typed_weight_g == 543.5


@pytest.mark.parametrize(
    "changes",
    [
        {"id": ""},
        {"fase": "ANTES"},
        {"cartao": 0},
        {"cartao": 17.5},
        {"participante": None},
        {"peso_digitado_g": None},
        {"peso_digitado_g": -5},
        {"peso_digitado_g": "830"},
        {"registrado_em": "ontem"},
        {"intercorrencias": "nenhuma"},
        {"situacao": "perdida"},
        {"situacao": "talvez"},
        {"atualizado_em": "depois"},
        {"questionario_aplicado": "sim"},
    ],
)
def test_registro_recusado(changes):
    with pytest.raises(RecordError):
        parse_capture(raw(**changes))


def test_pacote_separa_validos_de_pendencias():
    captures, problems = parse_export(document(raw(), raw(id="r2", cartao=0), raw()), "pacote")
    assert [c.id for c in captures] == ["r1"]
    assert len(problems) == 2 and "cartao" in problems[0] and "id repetido" in problems[1]
    with pytest.raises(RecordError):
        parse_export({"formato": "outro", "versao": 1}, "x")
    with pytest.raises(RecordError):
        parse_export({"formato": records.FORMAT, "versao": 99}, "x")


def _zip(path, doc, extra=None):
    with zipfile.ZipFile(path, "w") as package:
        package.writestr("registros.json", json.dumps(doc, ensure_ascii=False))
        for name, data in (extra or {}).items():
            package.writestr(name, data)
    return path


def test_importacao_guarda_pacote_e_nao_sobrescreve(tmp_path):
    extra = {"fotos/r1.jpg": b"conteudo", "fotos/../../fora.jpg": b"x"}
    package = _zip(tmp_path / "coleta_manha.zip", document(raw()), extra)
    session = tmp_path / "dados" / "sessoes" / "s1"
    target, captures, problems = records.import_package(package, session)
    assert target == session / "registros" / "coleta_manha"
    assert [c.id for c in captures] == ["r1"] and problems == []
    assert (target / "fotos" / "r1.jpg").read_bytes() == b"conteudo"
    assert (target / "fotos" / "fora.jpg").is_file() and not (tmp_path / "fora.jpg").exists()
    with pytest.raises(SystemExit):
        records.import_package(package, session)
    with pytest.raises(SystemExit):
        records.import_package(_zip(tmp_path / "ruim.zip", {"formato": "outro"}), session)


def test_versao_mais_nova_do_registro_prevalece(tmp_path):
    session = tmp_path / "sessoes" / "s1"
    first = _zip(tmp_path / "a.zip", document(raw(), raw(id="r2", cartao=18)))
    edited = raw(peso_digitado_g=835, atualizado_em="2026-12-03T12:10:00-03:00")
    second = _zip(tmp_path / "b.zip", document(edited, raw(id="r2", cartao=18)))
    records.import_package(first, session)
    records.import_package(second, session)
    captures, problems = records.load_folder(session)
    assert problems == []
    assert {c.id: c.typed_weight_g for c in captures} == {"r1": 835.0, "r2": 830.0}
