"""Modelo de dados da plataforma.

Segue o slide "Estrutura de dados" da apresentação: o participante tem refeições,
e a refeição (``meal_id``) é a unidade digital em que se penduram as medições PRÉ
e PÓS, as imagens, a gravimetria, os metadados e os eventos operacionais.

Com a câmera de cartão de memória, um mesmo vídeo traz vários quadros da mesma
bandeja. Por isso a medição é um evento de captura (uma bandeja na balança, numa
fase, num arquivo do cartão) e os quadros dela são imagens, uma delas a escolhida.
Nomes de participante nunca entram no banco: só códigos.
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    type_annotation_map = {dt.datetime: DateTime(timezone=True)}


class Participant(Base):
    __tablename__ = "participant"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(4), unique=True)
    created_at: Mapped[dt.datetime] = mapped_column(default=utc_now)

    meals: Mapped[list[Meal]] = relationship(back_populates="participant")


class Container(Base):
    """Modelo de recipiente e sua tara."""

    __tablename__ = "container"

    id: Mapped[int] = mapped_column(primary_key=True)
    model: Mapped[str] = mapped_column(String(80), unique=True)
    tare_g: Mapped[float]
    created_at: Mapped[dt.datetime] = mapped_column(default=utc_now)


class CollectionSession(Base):
    """Uma importação do cartão de memória da câmera."""

    __tablename__ = "collection_session"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    camera_id: Mapped[str | None] = mapped_column(String(60))
    scale_id: Mapped[str | None] = mapped_column(String(60))
    operator_code: Mapped[str | None] = mapped_column(String(20))
    software_version: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(default=utc_now)


class Meal(Base):
    """A refeição: unidade digital do estudo."""

    __tablename__ = "meal"
    __table_args__ = (UniqueConstraint("participant_id", "meal_number"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    card_serial: Mapped[int]
    pairing_status: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    opened_at: Mapped[dt.datetime | None]
    closed_at: Mapped[dt.datetime | None]
    participant_id: Mapped[int | None] = mapped_column(ForeignKey("participant.id"))
    meal_number: Mapped[int | None]
    meal_type: Mapped[str | None] = mapped_column(String(60))
    diet_type: Mapped[str | None] = mapped_column(String(60))
    diet_consistency: Mapped[str | None] = mapped_column(String(60))
    container_model: Mapped[str | None] = mapped_column(String(80))
    tare_g: Mapped[float | None]
    operational_failure: Mapped[bool] = mapped_column(default=False)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    # Metadados para preparo de IA: baratos de coletar hoje, impossíveis de recuperar depois.
    menu_id: Mapped[str | None] = mapped_column(String(60))
    recipe_id: Mapped[str | None] = mapped_column(String(60))
    food_items: Mapped[list | None] = mapped_column(JSON)
    camera_height_cm: Mapped[float | None]
    acquisition_device: Mapped[str | None] = mapped_column(String(80))
    # Gravimetria, recalculada a cada mudança nas medições, na tara ou no recipiente.
    weight_pre_g: Mapped[float | None]
    weight_post_g: Mapped[float | None]
    tare_used_g: Mapped[float | None]
    food_mass_pre_g: Mapped[float | None]
    food_mass_post_g: Mapped[float | None]
    mass_consumed_g: Mapped[float | None]
    consumption_percent: Mapped[float | None]
    remaining_percent: Mapped[float | None]
    gravimetry_problems: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[dt.datetime] = mapped_column(default=utc_now, onupdate=utc_now)

    participant: Mapped[Participant | None] = relationship(back_populates="meals")
    measurements: Mapped[list[Measurement]] = relationship(back_populates="meal")


class Measurement(Base):
    """Evento de captura: uma bandeja na balança, numa fase, num arquivo do cartão."""

    __tablename__ = "measurement"
    __table_args__ = (UniqueConstraint("session_id", "source_file", "card_serial", "phase"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("collection_session.id"))
    meal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("meal.id"))
    source_file: Mapped[str] = mapped_column(String(300))
    card_serial: Mapped[int]
    phase: Mapped[str] = mapped_column(String(3))
    captured_at: Mapped[dt.datetime | None]
    first_frame: Mapped[int] = mapped_column(default=0)
    weight_g: Mapped[float | None]
    weight_source: Mapped[str | None] = mapped_column(String(20))
    discarded: Mapped[bool] = mapped_column(default=False)
    discard_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[dt.datetime] = mapped_column(default=utc_now, onupdate=utc_now)

    session: Mapped[CollectionSession] = relationship()
    meal: Mapped[Meal | None] = relationship(back_populates="measurements")
    images: Mapped[list[Image]] = relationship(back_populates="measurement", order_by="Image.frame_index")


class Image(Base):
    """Quadro de um vídeo do cartão (ou foto), guardado como objeto."""

    __tablename__ = "image"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("collection_session.id"))
    measurement_id: Mapped[int | None] = mapped_column(ForeignKey("measurement.id"))
    source_file: Mapped[str] = mapped_column(String(300))
    frame_index: Mapped[int] = mapped_column(default=0)
    captured_at: Mapped[dt.datetime | None]
    object_key: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    content_type: Mapped[str] = mapped_column(String(60))
    size_bytes: Mapped[int]
    card_serial: Mapped[int | None]
    phase: Mapped[str | None] = mapped_column(String(3))
    card_note: Mapped[str | None] = mapped_column(Text)
    quality: Mapped[dict | None] = mapped_column(JSON)
    chosen: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[dt.datetime] = mapped_column(default=utc_now)

    measurement: Mapped[Measurement | None] = relationship(back_populates="images")


class OperationalEvent(Base):
    """Ocorrência operacional: refeição perdida, alta, recusa, derramamento, captura que falhou."""

    __tablename__ = "operational_event"

    id: Mapped[int] = mapped_column(primary_key=True)
    meal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("meal.id"))
    session_id: Mapped[int | None] = mapped_column(ForeignKey("collection_session.id"))
    kind: Mapped[str] = mapped_column(String(60))
    description: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[dt.datetime | None]
    operator_code: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[dt.datetime] = mapped_column(default=utc_now)
