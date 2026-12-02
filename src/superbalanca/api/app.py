"""API da plataforma: ingestão das imagens, regras da avaliação e consulta das refeições.

É a única porta de escrita no banco e no armazenamento de objetos. O computador da
coleta (``sb enviar``) e o painel falam com ela. Para subir: ``uv run sb plataforma api``.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import re
import uuid
from collections.abc import Iterator
from pathlib import PurePosixPath
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import __version__, evaluation
from ..db import models as m
from ..db.session import make_engine, make_session_factory
from ..ident import MAX_CARD_SERIAL, PHASES, POS, PRE, MealCode
from ..settings import Settings, load
from ..storage import LocalStore, ObjectStore

PARTICIPANT_RE = re.compile(r"^P(\d{3})$")
EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png"}
WEIGHT_BY_TEAM = "equipe"  # peso lido do visor na imagem por uma pessoa da equipe
EXPORT_COLUMNS = [
    "meal_id", "participant_code", "meal_number", "card", "status",
    "image_pre_code", "image_post_code", "weight_pre_code", "weight_post_code",
    "image_pre", "image_post", "timestamp_pre", "timestamp_post",
    "weight_pre", "weight_post", "tare", "food_mass_pre", "food_mass_post",
    "mass_consumed", "consumption_percent", "remaining_percent",
    "meal_type", "diet_type", "diet_consistency", "container_model",
    "operational_failure", "failure_reason", "gravimetry_problems",
    "menu_id", "recipe_id", "food_items", "camera_id", "scale_id", "camera_height",
    "acquisition_device", "software_version", "operator_id",
]  # nomes do slide "Estrutura de dados" da apresentação


# ------------------------------------------------------------------------- corpos de requisição


class SessionIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    camera_id: str | None = None
    scale_id: str | None = None
    operator_code: str | None = None
    software_version: str | None = None
    notes: str | None = None


class ImagePatch(BaseModel):
    card_serial: int = Field(ge=1, le=MAX_CARD_SERIAL)
    phase: str


class MeasurementPatch(BaseModel):
    weight_g: float | None = Field(default=None, gt=0)
    chosen_image_id: int | None = None
    discarded: bool | None = None
    discard_reason: str | None = None


class MealPatch(BaseModel):
    participant_code: str | None = None
    meal_number: int | None = Field(default=None, ge=1, le=99)
    meal_type: str | None = None
    diet_type: str | None = None
    diet_consistency: str | None = None
    container_model: str | None = None
    tare_g: float | None = Field(default=None, ge=0)
    operational_failure: bool | None = None
    failure_reason: str | None = None
    notes: str | None = None
    menu_id: str | None = None
    recipe_id: str | None = None
    food_items: list[str] | None = None
    camera_height_cm: float | None = Field(default=None, gt=0)
    acquisition_device: str | None = None


class ContainerIn(BaseModel):
    model: str = Field(min_length=1, max_length=80)
    tare_g: float = Field(ge=0)


class ContainerPatch(BaseModel):
    tare_g: float = Field(ge=0)


class EventIn(BaseModel):
    kind: str = Field(min_length=1, max_length=60)
    meal_id: uuid.UUID | None = None
    session_id: int | None = None
    description: str | None = None
    occurred_at: dt.datetime | None = None
    operator_code: str | None = None


# ---------------------------------------------------------------------------------- auxiliares


def _iso(moment: dt.datetime | None) -> str | None:
    return evaluation.as_utc(moment).isoformat() if moment else None


def _moment(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        return evaluation.as_utc(dt.datetime.fromisoformat(value))
    except ValueError as error:
        raise HTTPException(422, f"horário fora do padrão ISO 8601: {value!r}") from error


def _phase(value: str) -> str:
    phase = value.strip().upper()
    if phase not in PHASES:
        raise HTTPException(422, f"fase inválida: {value!r} (use PRE ou POS)")
    return phase


def _quality(value: str | None) -> dict | None:
    if not value:
        return None
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise HTTPException(422, "medidas de qualidade não são um JSON válido") from error
    if not isinstance(parsed, dict):
        raise HTTPException(422, "medidas de qualidade devem ser um objeto JSON")
    return parsed


def _found(item, what: str):
    if item is None:
        raise HTTPException(404, f"{what} não encontrado")
    return item


def _attach(db: Session, image: m.Image) -> m.Measurement:
    """Põe o quadro na medição do seu arquivo, cartão e fase, criando-a se preciso."""
    measurement = db.scalar(
        select(m.Measurement).where(
            m.Measurement.session_id == image.session_id,
            m.Measurement.source_file == image.source_file,
            m.Measurement.card_serial == image.card_serial,
            m.Measurement.phase == image.phase,
        )
    )
    if measurement is None:
        measurement = m.Measurement(
            session_id=image.session_id,
            source_file=image.source_file,
            card_serial=image.card_serial,
            phase=image.phase,
            captured_at=image.captured_at,
            first_frame=image.frame_index,
        )
        db.add(measurement)
        db.flush()
    else:
        measurement.first_frame = min(measurement.first_frame, image.frame_index)
        if measurement.captured_at is None:
            measurement.captured_at = image.captured_at
    image.measurement_id = measurement.id
    chosen = db.scalar(
        select(func.count()).select_from(m.Image).where(
            m.Image.measurement_id == measurement.id, m.Image.chosen.is_(True), m.Image.id != image.id
        )
    )
    image.chosen = not chosen
    return measurement


def _detach(db: Session, image: m.Image) -> None:
    """Tira o quadro da medição; medição sem quadros deixa de existir."""
    if image.measurement_id is None:
        return
    old = db.get(m.Measurement, image.measurement_id)
    was_chosen = image.chosen
    image.measurement_id, image.chosen = None, False
    db.flush()
    remaining = db.scalars(
        select(m.Image).where(m.Image.measurement_id == old.id).order_by(m.Image.frame_index, m.Image.id)
    ).all()
    if not remaining:
        db.delete(old)
    elif was_chosen:
        remaining[0].chosen = True
    db.flush()


def recompute(db: Session, meal: m.Meal) -> None:
    """Recalcula pesos, tara, gravimetria e situação da refeição."""
    members = db.scalars(
        select(m.Measurement).where(m.Measurement.meal_id == meal.id, m.Measurement.discarded.is_(False))
    ).all()
    pre = next((x for x in members if x.phase == PRE), None)
    post = next((x for x in members if x.phase == POS), None)
    tare = meal.tare_g
    if tare is None and meal.container_model:
        tare = db.scalar(select(m.Container.tare_g).where(m.Container.model == meal.container_model))
    meal.weight_pre_g = pre.weight_g if pre else None
    meal.weight_post_g = post.weight_g if post else None
    meal.tare_used_g = tare
    result = evaluation.meal_gravimetry(meal.weight_pre_g, meal.weight_post_g, tare)
    meal.food_mass_pre_g = result.food_mass_pre_g
    meal.food_mass_post_g = result.food_mass_post_g
    meal.mass_consumed_g = result.mass_consumed_g
    meal.consumption_percent = result.consumption_percent
    meal.remaining_percent = result.remaining_percent
    meal.gravimetry_problems = "; ".join(result.problems) or None
    meal.status = evaluation.final_status(meal.pairing_status, meal.operational_failure)


def pair_all(db: Session) -> dict:
    """Refaz o pareamento de todas as medições, mantendo o ``meal_id`` das refeições que continuam."""
    rows = db.scalars(select(m.Measurement)).all()
    by_id = {x.id: x for x in rows}
    usable = [
        evaluation.Capture(x.id, x.card_serial, x.phase, x.captured_at, x.first_frame)
        for x in rows
        if not x.discarded and x.captured_at is not None
    ]
    meals = {meal.id: meal for meal in db.scalars(select(m.Meal)).all()}
    kept: set[uuid.UUID] = set()
    linked: set[int] = set()
    for found in evaluation.pair(usable):
        members = [by_id[c.id] for c in (found.pre, found.post) if c is not None]
        meal = next((meals[x.meal_id] for x in members if x.meal_id in meals and x.meal_id not in kept), None)
        if meal is None:
            meal = m.Meal(id=uuid.uuid4(), card_serial=found.card_serial, pairing_status=found.status, status=found.status)
            db.add(meal)
            meals[meal.id] = meal
        kept.add(meal.id)
        meal.card_serial = found.card_serial
        meal.pairing_status = found.status
        meal.opened_at = found.pre.captured_at if found.pre else None
        meal.closed_at = found.post.captured_at if found.post else None
        for x in members:
            x.meal_id = meal.id
            linked.add(x.id)
    for x in rows:
        if x.id not in linked:
            x.meal_id = None
    db.flush()
    removed = 0
    for meal_id, meal in meals.items():
        if meal_id in kept:
            continue
        has_events = db.scalar(
            select(func.count()).select_from(m.OperationalEvent).where(m.OperationalEvent.meal_id == meal_id)
        )
        if meal.participant_id is None and meal.meal_number is None and not meal.failure_reason and not has_events:
            db.delete(meal)
            removed += 1
        else:  # refeição com dados da equipe que perdeu as medições: fica, incompleta, para alguém olhar
            meal.pairing_status = evaluation.INCOMPLETE
            meal.opened_at = meal.closed_at = None
            kept.add(meal_id)
    db.flush()
    for meal_id in kept:
        recompute(db, meals[meal_id])
    db.flush()
    return {
        "refeicoes": len(kept),
        "removidas": removed,
        "medicoes_sem_horario": sum(1 for x in rows if x.captured_at is None and not x.discarded),
    }


def _image_out(image: m.Image) -> dict:
    return {
        "id": image.id,
        "session_id": image.session_id,
        "measurement_id": image.measurement_id,
        "source_file": image.source_file,
        "frame_index": image.frame_index,
        "captured_at": _iso(image.captured_at),
        "card": evaluation.card_label(image.card_serial) if image.card_serial else None,
        "card_serial": image.card_serial,
        "phase": image.phase,
        "card_note": image.card_note,
        "quality": image.quality,
        "chosen": image.chosen,
        "object_key": image.object_key,
        "size_bytes": image.size_bytes,
    }


def _measurement_out(x: m.Measurement) -> dict:
    chosen = next((i for i in x.images if i.chosen), x.images[0] if x.images else None)
    return {
        "id": x.id,
        "session_id": x.session_id,
        "meal_id": str(x.meal_id) if x.meal_id else None,
        "source_file": x.source_file,
        "card": evaluation.card_label(x.card_serial),
        "card_serial": x.card_serial,
        "phase": x.phase,
        "captured_at": _iso(x.captured_at),
        "first_frame": x.first_frame,
        "weight_g": x.weight_g,
        "weight_source": x.weight_source,
        "discarded": x.discarded,
        "discard_reason": x.discard_reason,
        "image_ids": [i.id for i in x.images],
        "chosen_image_id": chosen.id if chosen else None,
        "chosen_image_key": chosen.object_key if chosen else None,
    }


def _codes(meal: m.Meal) -> dict:
    if meal.participant is None or meal.meal_number is None:
        return dict.fromkeys(("image_pre_code", "image_post_code", "weight_pre_code", "weight_post_code"))
    pre = MealCode(int(meal.participant.code[1:]), meal.meal_number, PRE)
    post = pre.other_phase()
    return {
        "image_pre_code": pre.image_code,
        "image_post_code": post.image_code,
        "weight_pre_code": pre.weight_code,
        "weight_post_code": post.weight_code,
    }


def _meal_out(db: Session, meal: m.Meal) -> dict:
    members = db.scalars(select(m.Measurement).where(m.Measurement.meal_id == meal.id)).all()
    pre = next((x for x in members if x.phase == PRE and not x.discarded), None)
    post = next((x for x in members if x.phase == POS and not x.discarded), None)
    plain = (
        "meal_number", "meal_type", "diet_type", "diet_consistency", "container_model", "tare_g", "tare_used_g",
        "weight_pre_g", "weight_post_g", "food_mass_pre_g", "food_mass_post_g", "mass_consumed_g",
        "consumption_percent", "remaining_percent", "operational_failure", "failure_reason", "notes",
        "menu_id", "recipe_id", "food_items", "camera_height_cm", "acquisition_device",
    )
    return {
        "meal_id": str(meal.id),
        "card": evaluation.card_label(meal.card_serial),
        "status": meal.status,
        "status_label": evaluation.STATUS_LABELS.get(meal.status, meal.status),
        "participant_code": meal.participant.code if meal.participant else None,
        **_codes(meal),
        "opened_at": _iso(meal.opened_at),
        "closed_at": _iso(meal.closed_at),
        "pre": _measurement_out(pre) if pre else None,
        "post": _measurement_out(post) if post else None,
        "gravimetry_problems": meal.gravimetry_problems.split("; ") if meal.gravimetry_problems else [],
        **{name: getattr(meal, name) for name in plain},
    }


def _session_out(db: Session, session: m.CollectionSession) -> dict:
    def count(model, *where) -> int:
        return db.scalar(select(func.count()).select_from(model).where(model.session_id == session.id, *where))

    return {
        "id": session.id,
        "name": session.name,
        "camera_id": session.camera_id,
        "scale_id": session.scale_id,
        "operator_code": session.operator_code,
        "software_version": session.software_version,
        "notes": session.notes,
        "created_at": _iso(session.created_at),
        "images": count(m.Image),
        "images_without_card": count(m.Image, m.Image.measurement_id.is_(None)),
        "measurements": count(m.Measurement),
    }


def _export_row(db: Session, meal: m.Meal) -> dict:
    out = _meal_out(db, meal)
    first = out["pre"] or out["post"]
    session = db.get(m.CollectionSession, first["session_id"]) if first else None
    return {
        "meal_id": out["meal_id"],
        "participant_code": out["participant_code"],
        "meal_number": out["meal_number"],
        "card": out["card"],
        "status": out["status_label"],
        "image_pre_code": out["image_pre_code"],
        "image_post_code": out["image_post_code"],
        "weight_pre_code": out["weight_pre_code"],
        "weight_post_code": out["weight_post_code"],
        "image_pre": out["pre"]["chosen_image_key"] if out["pre"] else None,
        "image_post": out["post"]["chosen_image_key"] if out["post"] else None,
        "timestamp_pre": out["pre"]["captured_at"] if out["pre"] else None,
        "timestamp_post": out["post"]["captured_at"] if out["post"] else None,
        "weight_pre": meal.weight_pre_g,
        "weight_post": meal.weight_post_g,
        "tare": meal.tare_used_g,
        "food_mass_pre": meal.food_mass_pre_g,
        "food_mass_post": meal.food_mass_post_g,
        "mass_consumed": meal.mass_consumed_g,
        "consumption_percent": meal.consumption_percent,
        "remaining_percent": meal.remaining_percent,
        "meal_type": meal.meal_type,
        "diet_type": meal.diet_type,
        "diet_consistency": meal.diet_consistency,
        "container_model": meal.container_model,
        "operational_failure": "sim" if meal.operational_failure else "não",
        "failure_reason": meal.failure_reason,
        "gravimetry_problems": meal.gravimetry_problems,
        "menu_id": meal.menu_id,
        "recipe_id": meal.recipe_id,
        "food_items": "; ".join(meal.food_items or []) or None,
        "camera_id": session.camera_id if session else None,
        "scale_id": session.scale_id if session else None,
        "camera_height": meal.camera_height_cm,
        "acquisition_device": meal.acquisition_device,
        "software_version": session.software_version if session else None,
        "operator_id": session.operator_code if session else None,
    }


# ---------------------------------------------------------------------------------------- app


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as db:
        yield db


Db = Annotated[Session, Depends(get_db)]


def create_app(
    settings: Settings | None = None, *, engine: Engine | None = None, store: ObjectStore | None = None
) -> FastAPI:
    if engine is None or store is None:
        settings = settings or load()
    engine = engine or make_engine(settings.database_url)
    store = store or LocalStore(settings.objects_root)
    app = FastAPI(title="SuperBalança", version=__version__, summary="Ingestão, pareamento e gravimetria das refeições")
    app.state.session_factory = make_session_factory(engine)

    def commit(db: Session, conflict: str) -> None:
        try:
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(409, conflict) from error
        db.expire_all()

    @app.get("/health")
    def health(db: Db) -> dict:
        db.execute(text("select 1"))
        return {"banco": "ok", "versao": __version__}

    # ------------------------------------------------------------------------------ sessões

    @app.post("/sessions", status_code=201)
    def create_session(body: SessionIn, db: Db) -> dict:
        session = m.CollectionSession(**body.model_dump())
        db.add(session)
        commit(db, f"já existe uma sessão chamada {body.name!r}")
        return _session_out(db, session)

    @app.get("/sessions")
    def list_sessions(db: Db, name: str | None = None) -> list[dict]:
        query = select(m.CollectionSession).order_by(m.CollectionSession.created_at.desc())
        if name is not None:
            query = query.where(m.CollectionSession.name == name)
        return [_session_out(db, s) for s in db.scalars(query).all()]

    @app.get("/sessions/{session_id}/measurements")
    def session_measurements(session_id: int, db: Db) -> list[dict]:
        _found(db.get(m.CollectionSession, session_id), "sessão")
        rows = db.scalars(
            select(m.Measurement)
            .where(m.Measurement.session_id == session_id)
            .order_by(m.Measurement.captured_at, m.Measurement.first_frame, m.Measurement.id)
        ).all()
        return [_measurement_out(x) for x in rows]

    @app.get("/sessions/{session_id}/images")
    def session_images(session_id: int, db: Db, unassigned: bool = False) -> list[dict]:
        _found(db.get(m.CollectionSession, session_id), "sessão")
        query = select(m.Image).where(m.Image.session_id == session_id)
        if unassigned:
            query = query.where(m.Image.measurement_id.is_(None))
        return [_image_out(i) for i in db.scalars(query.order_by(m.Image.source_file, m.Image.frame_index)).all()]

    @app.post("/sessions/{session_id}/images", status_code=201)
    def upload_image(
        session_id: int,
        db: Db,
        response: Response,
        file: Annotated[UploadFile, File()],
        source_file: Annotated[str, Form(min_length=1, max_length=300)],
        frame_index: Annotated[int, Form(ge=0)] = 0,
        captured_at: Annotated[str | None, Form()] = None,
        card_serial: Annotated[int | None, Form(ge=1, le=MAX_CARD_SERIAL)] = None,
        phase: Annotated[str | None, Form()] = None,
        card_note: Annotated[str | None, Form()] = None,
        quality: Annotated[str | None, Form()] = None,
    ) -> dict:
        _found(db.get(m.CollectionSession, session_id), "sessão")
        if (card_serial is None) != (phase is None):
            raise HTTPException(422, "cartão e fase vêm juntos: informe os dois ou nenhum")
        data = file.file.read()
        if not data:
            raise HTTPException(422, "arquivo vazio")
        digest = hashlib.sha256(data).hexdigest()
        existing = db.scalar(select(m.Image).where(m.Image.sha256 == digest))
        if existing is not None:
            response.status_code = 200
            return {**_image_out(existing), "duplicate": True}
        content_type = file.content_type or "application/octet-stream"
        extension = EXTENSIONS.get(content_type) or PurePosixPath(file.filename or "").suffix.lower()
        key = f"imagens/{digest[:2]}/{digest}{extension}"
        if not store.exists(key):
            store.put(key, data)
        image = m.Image(
            session_id=session_id,
            source_file=source_file,
            frame_index=frame_index,
            captured_at=_moment(captured_at),
            object_key=key,
            sha256=digest,
            content_type=content_type,
            size_bytes=len(data),
            card_serial=card_serial,
            phase=_phase(phase) if phase else None,
            card_note=card_note,
            quality=_quality(quality),
        )
        db.add(image)
        db.flush()
        if image.card_serial is not None:
            _attach(db, image)
        commit(db, "imagem repetida")
        return {**_image_out(db.get(m.Image, image.id)), "duplicate": False}

    # ------------------------------------------------------------------------------ imagens

    @app.get("/images/{image_id}/content")
    def image_content(image_id: int, db: Db) -> Response:
        image = _found(db.get(m.Image, image_id), "imagem")
        return Response(content=store.get(image.object_key), media_type=image.content_type)

    @app.patch("/images/{image_id}")
    def assign_image(image_id: int, body: ImagePatch, db: Db) -> dict:
        """Liga à mão um quadro ao cartão e à fase, quando a leitura automática não deu ou errou."""
        image = _found(db.get(m.Image, image_id), "imagem")
        _detach(db, image)
        image.card_serial, image.phase = body.card_serial, _phase(body.phase)
        image.card_note = "atribuído pela equipe"
        _attach(db, image)
        db.flush()
        pair_all(db)
        commit(db, "conflito ao atribuir a imagem")
        return _image_out(db.get(m.Image, image_id))

    # ------------------------------------------------------------------------------ medições

    @app.get("/measurements/{measurement_id}")
    def get_measurement(measurement_id: int, db: Db) -> dict:
        x = _found(db.get(m.Measurement, measurement_id), "medição")
        return {**_measurement_out(x), "images": [_image_out(i) for i in x.images]}

    @app.patch("/measurements/{measurement_id}")
    def update_measurement(measurement_id: int, body: MeasurementPatch, db: Db) -> dict:
        x = _found(db.get(m.Measurement, measurement_id), "medição")
        changes = body.model_dump(exclude_unset=True)
        if "weight_g" in changes:
            x.weight_g = body.weight_g
            x.weight_source = WEIGHT_BY_TEAM if body.weight_g is not None else None
        if body.chosen_image_id is not None:
            if body.chosen_image_id not in {i.id for i in x.images}:
                raise HTTPException(422, "a imagem escolhida não pertence a esta medição")
            for image in x.images:
                image.chosen = image.id == body.chosen_image_id
        if "discard_reason" in changes:
            x.discard_reason = body.discard_reason
        repair = body.discarded is not None and body.discarded != x.discarded
        if body.discarded is not None:
            x.discarded = body.discarded
        db.flush()
        if repair:
            pair_all(db)
        elif x.meal_id is not None:
            recompute(db, db.get(m.Meal, x.meal_id))
        commit(db, "conflito ao atualizar a medição")
        x = db.get(m.Measurement, measurement_id)
        return {**_measurement_out(x), "images": [_image_out(i) for i in x.images]}

    @app.post("/pair")
    def pair(db: Db) -> dict:
        summary = pair_all(db)
        commit(db, "conflito no pareamento")
        return summary

    # ----------------------------------------------------------------------------- refeições

    @app.get("/meals")
    def list_meals(db: Db, status: str | None = None) -> list[dict]:
        query = select(m.Meal).order_by(m.Meal.opened_at.desc().nulls_last(), m.Meal.closed_at.desc().nulls_last())
        if status:
            query = query.where(m.Meal.status == status)
        return [_meal_out(db, meal) for meal in db.scalars(query).all()]

    @app.get("/meals/{meal_id}")
    def get_meal(meal_id: uuid.UUID, db: Db) -> dict:
        meal = _found(db.get(m.Meal, meal_id), "refeição")
        events = db.scalars(
            select(m.OperationalEvent).where(m.OperationalEvent.meal_id == meal_id).order_by(m.OperationalEvent.id)
        ).all()
        return {**_meal_out(db, meal), "events": [_event_out(e) for e in events]}

    @app.patch("/meals/{meal_id}")
    def update_meal(meal_id: uuid.UUID, body: MealPatch, db: Db) -> dict:
        meal = _found(db.get(m.Meal, meal_id), "refeição")
        changes = body.model_dump(exclude_unset=True)
        if "participant_code" in changes:
            code = (changes.pop("participant_code") or "").strip().upper()
            if not code:
                meal.participant_id = None
            else:
                match = PARTICIPANT_RE.match(code)
                if not match or match.group(1) == "000":
                    raise HTTPException(422, f"código de participante fora do padrão P001: {code!r}")
                participant = db.scalar(select(m.Participant).where(m.Participant.code == code))
                if participant is None:
                    participant = m.Participant(code=code)
                    db.add(participant)
                    db.flush()
                meal.participant_id = participant.id
        if changes.get("operational_failure") is None:
            changes.pop("operational_failure", None)
        for name, value in changes.items():
            setattr(meal, name, value)
        try:
            db.flush()
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(409, "este participante já tem uma refeição com esse número") from error
        db.expire(meal, ["participant"])
        recompute(db, meal)
        commit(db, "este participante já tem uma refeição com esse número")
        return _meal_out(db, db.get(m.Meal, meal_id))

    @app.get("/participants")
    def list_participants(db: Db) -> list[dict]:
        rows = db.execute(
            select(m.Participant.code, func.count(m.Meal.id))
            .join(m.Meal, m.Meal.participant_id == m.Participant.id, isouter=True)
            .group_by(m.Participant.code)
            .order_by(m.Participant.code)
        ).all()
        return [{"code": code, "meals": meals} for code, meals in rows]

    # --------------------------------------------------------------------------- recipientes

    @app.get("/containers")
    def list_containers(db: Db) -> list[dict]:
        rows = db.scalars(select(m.Container).order_by(m.Container.model)).all()
        return [{"id": c.id, "model": c.model, "tare_g": c.tare_g} for c in rows]

    @app.post("/containers", status_code=201)
    def create_container(body: ContainerIn, db: Db) -> dict:
        container = m.Container(model=body.model.strip(), tare_g=body.tare_g)
        db.add(container)
        commit(db, f"já existe o recipiente {body.model!r}")
        return {"id": container.id, "model": container.model, "tare_g": container.tare_g}

    @app.patch("/containers/{container_id}")
    def update_container(container_id: int, body: ContainerPatch, db: Db) -> dict:
        container = _found(db.get(m.Container, container_id), "recipiente")
        container.tare_g = body.tare_g
        db.flush()
        for meal in db.scalars(select(m.Meal).where(m.Meal.container_model == container.model)).all():
            recompute(db, meal)
        commit(db, "conflito ao atualizar o recipiente")
        return {"id": container.id, "model": container.model, "tare_g": container.tare_g}

    # ------------------------------------------------------------------------------- eventos

    def _event_out(event: m.OperationalEvent) -> dict:
        return {
            "id": event.id,
            "kind": event.kind,
            "meal_id": str(event.meal_id) if event.meal_id else None,
            "session_id": event.session_id,
            "description": event.description,
            "occurred_at": _iso(event.occurred_at),
            "operator_code": event.operator_code,
            "created_at": _iso(event.created_at),
        }

    @app.get("/events")
    def list_events(db: Db, meal_id: uuid.UUID | None = None, session_id: int | None = None) -> list[dict]:
        query = select(m.OperationalEvent).order_by(m.OperationalEvent.id.desc())
        if meal_id is not None:
            query = query.where(m.OperationalEvent.meal_id == meal_id)
        if session_id is not None:
            query = query.where(m.OperationalEvent.session_id == session_id)
        return [_event_out(e) for e in db.scalars(query).all()]

    @app.post("/events", status_code=201)
    def create_event(body: EventIn, db: Db) -> dict:
        if body.meal_id is not None:
            _found(db.get(m.Meal, body.meal_id), "refeição")
        if body.session_id is not None:
            _found(db.get(m.CollectionSession, body.session_id), "sessão")
        event = m.OperationalEvent(**body.model_dump())
        event.occurred_at = evaluation.as_utc(event.occurred_at) if event.occurred_at else None
        db.add(event)
        commit(db, "conflito ao registrar o evento")
        return _event_out(event)

    # ----------------------------------------------------------------------------- exportação

    @app.get("/export.csv")
    def export_csv(db: Db) -> Response:
        meals = db.scalars(select(m.Meal).order_by(m.Meal.opened_at.nulls_last(), m.Meal.closed_at.nulls_last())).all()
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=EXPORT_COLUMNS, lineterminator="\r\n")
        writer.writeheader()
        for meal in meals:
            writer.writerow(_export_row(db, meal))
        return Response(
            content="﻿" + buffer.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="refeicoes.csv"'},
        )

    return app
