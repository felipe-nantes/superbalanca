"""Testes da API com banco SQLite em memória.

Com ``SB_TEST_DATABASE_URL`` apontando para uma base PostgreSQL descartável, os
mesmos testes rodam no PostgreSQL (a base é esvaziada antes e depois de cada teste).

O conteúdo dos arquivos enviados é uma sequência qualquer de bytes: a API guarda o
objeto sem decodificar a imagem, então nenhum teste depende de imagem inventada.
"""

import csv
import io
import os

import pytest
from fastapi.testclient import TestClient

from superbalanca.api.app import create_app
from superbalanca.db.models import Base
from superbalanca.db.session import make_engine
from superbalanca.storage import LocalStore


@pytest.fixture
def client(tmp_path):
    engine = make_engine(os.environ.get("SB_TEST_DATABASE_URL", "sqlite://"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    try:
        with TestClient(create_app(engine=engine, store=LocalStore(tmp_path / "objetos"))) as test_client:
            yield test_client
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def new_session(client, name="2026-12-10_almoco"):
    response = client.post("/sessions", json={"name": name, "camera_id": "EA-01", "operator_code": "OP1"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def upload(client, session_id, content, source, frame=0, when="2026-12-10T11:40:00+00:00", card=None, phase=None):
    data = {"source_file": source, "frame_index": str(frame), "captured_at": when}
    if card is not None:
        data |= {"card_serial": str(card), "phase": phase}
    response = client.post(
        f"/sessions/{session_id}/images", files={"file": (f"q{frame}.jpg", content, "image/jpeg")}, data=data
    )
    assert response.status_code in (200, 201), response.text
    return response.json()


def one_meal(client):
    [meal] = client.get("/meals").json()
    return meal


def complete_meal(client):
    """Uma refeição com PRÉ e PÓS do cartão A017 em arquivos diferentes, já pareada."""
    session_id = new_session(client)
    upload(client, session_id, b"pre-1", "dav/11.40.00.h264", 0, "2026-12-10T11:40:00+00:00", 17, "PRE")
    upload(client, session_id, b"pos-1", "dav/12.30.00.h264", 3, "2026-12-10T12:30:00+00:00", 17, "POS")
    assert client.post("/pair").json()["refeicoes"] == 1
    return session_id, one_meal(client)


def test_quadros_do_mesmo_arquivo_cartao_e_fase_formam_uma_medicao(client):
    session_id = new_session(client)
    first = upload(client, session_id, b"quadro-a", "dav/11.40.h264", 2, card=17, phase="pre")
    second = upload(client, session_id, b"quadro-b", "dav/11.40.h264", 5, card=17, phase="PRE")
    loose = upload(client, session_id, b"quadro-c", "dav/11.40.h264", 9)
    again = upload(client, session_id, b"quadro-a", "dav/11.40.h264", 2, card=17, phase="PRE")

    [measurement] = client.get(f"/sessions/{session_id}/measurements").json()
    assert measurement["image_ids"] == [first["id"], second["id"]] and measurement["chosen_image_id"] == first["id"]
    assert (measurement["card"], measurement["phase"], measurement["first_frame"]) == ("A017", "PRE", 2)
    assert loose["measurement_id"] is None and again["duplicate"] and again["id"] == first["id"]
    assert [i["id"] for i in client.get(f"/sessions/{session_id}/images", params={"unassigned": True}).json()] == [
        loose["id"]
    ]
    summary = client.get("/sessions").json()[0]
    assert (summary["images"], summary["images_without_card"], summary["measurements"]) == (3, 1, 1)
    assert client.get(f"/images/{first['id']}/content").content == b"quadro-a"


def test_cartao_sem_fase_e_recusado(client):
    session_id = new_session(client)
    response = client.post(
        f"/sessions/{session_id}/images",
        files={"file": ("q.jpg", b"x", "image/jpeg")},
        data={"source_file": "a.h264", "card_serial": "17"},
    )
    assert response.status_code == 422


def test_pareamento_e_gravimetria_com_codigos_do_contrato(client):
    _, meal = complete_meal(client)
    assert meal["status"] == "complete" and meal["gravimetry_problems"] == ["falta o peso PRÉ", "falta o peso PÓS", "falta a tara"]

    client.patch(f"/measurements/{meal['pre']['id']}", json={"weight_g": 830})
    client.patch(f"/measurements/{meal['post']['id']}", json={"weight_g": 543.5})
    assert client.post("/containers", json={"model": "Marmita", "tare_g": 380}).status_code == 201
    response = client.patch(
        f"/meals/{meal['meal_id']}",
        json={"participant_code": "p003", "meal_number": 1, "container_model": "Marmita", "diet_type": "Branda"},
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert (updated["participant_code"], updated["image_pre_code"], updated["weight_post_code"]) == (
        "P003",
        "P003_R01_PRE",
        "P003_P01_POS",
    )
    assert updated["tare_used_g"] == 380 and updated["mass_consumed_g"] == 286.5
    assert updated["consumption_percent"] == pytest.approx(63.6667, abs=1e-4) and updated["gravimetry_problems"] == []
    assert updated["pre"]["weight_source"] == "equipe"

    text = client.get("/export.csv").text
    assert text.startswith("﻿")
    [row] = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    assert (row["participant_code"], row["image_pre_code"], row["camera_id"], row["operator_id"]) == (
        "P003",
        "P003_R01_PRE",
        "EA-01",
        "OP1",
    )
    assert float(row["consumption_percent"]) == pytest.approx(63.6667, abs=1e-4) and row["tare"] == "380.0"

    client.patch("/containers/1", json={"tare_g": 400})
    assert client.get(f"/meals/{meal['meal_id']}").json()["tare_used_g"] == 400


def test_pos_maior_que_pre_vira_pendencia_sem_percentual(client):
    _, meal = complete_meal(client)
    client.patch(f"/measurements/{meal['pre']['id']}", json={"weight_g": 500})
    client.patch(f"/measurements/{meal['post']['id']}", json={"weight_g": 600})
    updated = client.patch(f"/meals/{meal['meal_id']}", json={"tare_g": 380}).json()
    assert updated["consumption_percent"] is None
    assert any("maior que o peso pré" in text for text in updated["gravimetry_problems"])


def test_quadro_sem_cartao_ligado_pela_equipe_entra_no_pareamento(client):
    session_id = new_session(client)
    upload(client, session_id, b"pre", "dav/a.h264", 0, "2026-12-10T11:40:00+00:00", 18, "PRE")
    loose = upload(client, session_id, b"sem-cartao", "dav/b.h264", 4, "2026-12-10T12:31:00+00:00")
    response = client.patch(f"/images/{loose['id']}", json={"card_serial": 18, "phase": "POS"})
    assert response.status_code == 200 and response.json()["measurement_id"] is not None
    meal = one_meal(client)
    assert (meal["card"], meal["status"], meal["post"]["first_frame"]) == ("A018", "complete", 4)


def test_descartar_o_pos_volta_a_refeicao_para_aguardando(client):
    _, meal = complete_meal(client)
    client.patch(f"/measurements/{meal['post']['id']}", json={"discarded": True, "discard_reason": "visor coberto"})
    again = client.get(f"/meals/{meal['meal_id']}").json()
    assert (again["meal_id"], again["status"], again["post"]) == (meal["meal_id"], "awaiting_post", None)


def test_falha_operacional_marca_refeicao_perdida(client):
    session_id = new_session(client)
    upload(client, session_id, b"pre", "dav/a.h264", 0, "2026-12-10T11:40:00+00:00", 9, "PRE")
    client.post("/pair")
    meal = one_meal(client)
    assert meal["status"] == "awaiting_post"
    lost = client.patch(f"/meals/{meal['meal_id']}", json={"operational_failure": True, "failure_reason": "alta"}).json()
    assert (lost["status"], lost["status_label"]) == ("lost", "perdida")
    event = client.post("/events", json={"kind": "alta", "meal_id": meal["meal_id"], "operator_code": "OP1"})
    assert event.status_code == 201
    assert [e["kind"] for e in client.get(f"/meals/{meal['meal_id']}").json()["events"]] == ["alta"]


def test_participante_invalido_e_refeicao_repetida(client):
    session_id = new_session(client)
    for card, hour in ((1, 11), (2, 12)):
        upload(client, session_id, f"pre-{card}".encode(), f"dav/{card}.h264", 0, f"2026-12-10T{hour}:00:00+00:00", card, "PRE")
    client.post("/pair")
    first, second = client.get("/meals").json()
    assert client.patch(f"/meals/{first['meal_id']}", json={"participant_code": "X1"}).status_code == 422
    assert client.patch(f"/meals/{first['meal_id']}", json={"participant_code": "P000"}).status_code == 422
    assert client.patch(f"/meals/{first['meal_id']}", json={"participant_code": "P001", "meal_number": 1}).status_code == 200
    conflict = client.patch(f"/meals/{second['meal_id']}", json={"participant_code": "P001", "meal_number": 1})
    assert conflict.status_code == 409
    assert client.get("/participants").json() == [{"code": "P001", "meals": 1}]


def test_sessao_repetida_e_recurso_inexistente(client):
    new_session(client, "s1")
    assert client.post("/sessions", json={"name": "s1"}).status_code == 409
    assert client.get("/meals/00000000-0000-0000-0000-000000000000").status_code == 404
    assert client.get("/sessions/99/measurements").status_code == 404
