"""Regras da avaliação: pareamento PRÉ→PÓS por cartão, situação e gravimetria da refeição.

A equipe usa cartões reutilizáveis (``A001``...), com face PRÉ e face PÓS, que
aparecem na foto. A refeição nasce do pareamento: percorrendo as medições em ordem
de horário, um PRÉ abre uma refeição no seu cartão e o PÓS seguinte do mesmo
cartão a fecha. O cartão pode voltar a ser usado depois, sem misturar refeições.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field

from . import gravimetry
from .ident import POS, PRE

COMPLETE = "complete"
AWAITING_POST = "awaiting_post"
INCOMPLETE = "incomplete"
LOST = "lost"
STATUS_LABELS = {
    COMPLETE: "completa",
    AWAITING_POST: "aguardando PÓS",
    INCOMPLETE: "incompleta",
    LOST: "perdida",
}


@dataclass(frozen=True)
class Capture:
    """Uma medição válida, do jeito que o pareamento precisa."""

    id: int
    card_serial: int
    phase: str
    captured_at: dt.datetime
    order: int = 0  # desempate dentro do mesmo arquivo: o primeiro quadro em que o cartão aparece


@dataclass(frozen=True)
class Pair:
    card_serial: int
    pre: Capture | None
    post: Capture | None
    status: str


def as_utc(moment: dt.datetime) -> dt.datetime:
    """Horários sem fuso são tratados como UTC, como o banco os devolve."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc)


def card_label(serial: int) -> str:
    return f"A{serial:03d}"


def pair(captures: Iterable[Capture]) -> list[Pair]:
    """Forma as refeições a partir das medições.

    Um novo PRÉ no mesmo cartão antes de um PÓS deixa a refeição anterior
    incompleta. Um PÓS sem PRÉ aberto vira uma refeição incompleta só com o PÓS.
    O último PRÉ de cada cartão, ainda sem PÓS, fica aguardando o PÓS.
    """
    ordered = sorted(captures, key=lambda c: (as_utc(c.captured_at), c.order, c.id))
    open_by_card: dict[int, Capture] = {}
    found: list[Pair] = []
    for capture in ordered:
        if capture.phase == PRE:
            previous = open_by_card.pop(capture.card_serial, None)
            if previous is not None:
                found.append(Pair(capture.card_serial, previous, None, INCOMPLETE))
            open_by_card[capture.card_serial] = capture
        elif capture.phase == POS:
            pre = open_by_card.pop(capture.card_serial, None)
            found.append(Pair(capture.card_serial, pre, capture, COMPLETE if pre else INCOMPLETE))
        else:
            raise ValueError(f"fase inválida na medição {capture.id}: {capture.phase!r}")
    found.extend(Pair(card, pre, None, AWAITING_POST) for card, pre in open_by_card.items())
    return sorted(found, key=lambda p: (as_utc((p.pre or p.post).captured_at), p.card_serial))


def final_status(pairing_status: str, operational_failure: bool) -> str:
    """Refeição sem o par completo e marcada com falha operacional é refeição perdida."""
    if operational_failure and pairing_status != COMPLETE:
        return LOST
    return pairing_status


@dataclass(frozen=True)
class MealGravimetry:
    food_mass_pre_g: float | None = None
    food_mass_post_g: float | None = None
    mass_consumed_g: float | None = None
    consumption_percent: float | None = None
    remaining_percent: float | None = None
    problems: list[str] = field(default_factory=list)


def meal_gravimetry(weight_pre_g: float | None, weight_post_g: float | None, tare_g: float | None) -> MealGravimetry:
    """Gravimetria da refeição, ou a lista do que falta ou não fecha. Nada é corrigido em silêncio."""
    missing = [
        text
        for value, text in ((weight_pre_g, "falta o peso PRÉ"), (weight_post_g, "falta o peso PÓS"), (tare_g, "falta a tara"))
        if value is None
    ]
    if missing:
        return MealGravimetry(problems=missing)
    found = gravimetry.problems(weight_pre_g, weight_post_g, tare_g)
    if found:
        return MealGravimetry(problems=found)
    result = gravimetry.compute(weight_pre_g, weight_post_g, tare_g)
    return MealGravimetry(
        food_mass_pre_g=result.offered_g,
        food_mass_post_g=result.residual_g,
        mass_consumed_g=result.consumed_g,
        consumption_percent=result.consumed_pct,
        remaining_percent=result.remaining_pct,
    )
