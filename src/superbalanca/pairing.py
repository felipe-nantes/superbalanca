"""Pareamento das capturas PRÉ e PÓS e cálculo do consumo de cada avaliação.

As capturas são percorridas em ordem de horário. Um PRÉ abre uma avaliação no
seu cartão; o PÓS seguinte do mesmo cartão a fecha. Assim o mesmo cartão pode
ser reutilizado em outro dia sem misturar avaliações.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from . import gravimetry
from .ident import POS, PRE, MealCode
from .records import STATUS_LOST, Capture

COMPLETE = "completa"
INCOMPLETE = "incompleta"


@dataclass
class Evaluation:
    """Uma avaliação: o par PRÉ/PÓS de uma refeição, com o que foi possível calcular."""

    card: int
    pre: Capture | None = None
    post: Capture | None = None
    tare_g: float | None = None
    offered_g: float | None = None
    residual_g: float | None = None
    consumed_g: float | None = None
    consumed_pct: float | None = None
    remaining_pct: float | None = None
    status: str = INCOMPLETE
    problems: list[str] = field(default_factory=list)

    @property
    def participant(self) -> int | None:
        for capture in (self.pre, self.post):
            if capture is not None and capture.participant is not None:
                return capture.participant
        return None

    @property
    def meal(self) -> int | None:
        for capture in (self.pre, self.post):
            if capture is not None and capture.meal is not None:
                return capture.meal
        return None

    def code(self, phase: str) -> str:
        """Código do registro no padrão do contrato, ou vazio se faltar participante ou refeição."""
        if self.participant is None or self.meal is None:
            return ""
        return MealCode(self.participant, self.meal, phase).image_code


def load_tares(path: Path) -> dict[str, float]:
    """Lê ``taras.csv`` (colunas ``recipiente`` e ``tara_g``; vírgula ou ponto e vírgula)."""
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8-sig")
    delimiter = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    tares: dict[str, float] = {}
    for row in csv.DictReader(text.splitlines(), delimiter=delimiter):
        name = (row.get("recipiente") or "").strip()
        raw = (row.get("tara_g") or "").strip().replace(",", ".")
        if not name or not raw:
            continue
        tares[name.casefold()] = float(raw)
    return tares


def _tare_for(capture: Capture | None, tares: dict[str, float]) -> float | None:
    if capture is None:
        return None
    if capture.tare_g is not None:
        return capture.tare_g
    return tares.get(capture.container.casefold()) if capture.container else None


def _finish(evaluation: Evaluation, tares: dict[str, float]) -> Evaluation:
    pre, post = evaluation.pre, evaluation.post
    problems = evaluation.problems
    if pre is None:
        problems.append("PÓS sem PRÉ correspondente")
    if post is None:
        problems.append("sem PÓS")
    elif post.status == STATUS_LOST:
        reason = "; ".join(post.events) or "motivo não informado"
        problems.append(f"PÓS perdida: {reason}")

    if pre is not None and post is not None:
        for label, a, b in (("participante", pre.participant, post.participant), ("refeição", pre.meal, post.meal)):
            if a is not None and b is not None and a != b:
                problems.append(f"{label} diferente entre PRÉ ({a}) e PÓS ({b})")

    weight_pre = pre.typed_weight_g if pre is not None else None
    weight_post = post.typed_weight_g if post is not None else None
    evaluation.tare_g = _tare_for(pre, tares)
    if weight_pre is None or weight_post is None:
        return evaluation

    evaluation.status = COMPLETE
    if evaluation.tare_g is None:
        problems.append("tara não informada: percentuais não calculados")
        if weight_post > weight_pre:
            problems.append(f"peso pós ({weight_post} g) é maior que o peso pré ({weight_pre} g)")
        else:
            evaluation.consumed_g = weight_pre - weight_post
        return evaluation

    found = gravimetry.problems(weight_pre, weight_post, evaluation.tare_g)
    if found:
        problems.extend(found)
        return evaluation
    result = gravimetry.compute(weight_pre, weight_post, evaluation.tare_g)
    evaluation.offered_g = result.offered_g
    evaluation.residual_g = result.residual_g
    evaluation.consumed_g = result.consumed_g
    evaluation.consumed_pct = result.consumed_pct
    evaluation.remaining_pct = result.remaining_pct
    return evaluation


def pair(captures: list[Capture], tares: dict[str, float] | None = None) -> list[Evaluation]:
    """Monta as avaliações a partir das capturas. Registros anulados são ignorados."""
    tares = tares or {}
    evaluations: list[Evaluation] = []
    open_by_card: dict[int, Evaluation] = {}
    ordered = sorted((c for c in captures if not c.voided), key=lambda c: (c.recorded_at, c.id))
    for capture in ordered:
        if capture.phase == PRE:
            evaluation = Evaluation(card=capture.card, pre=capture)
            evaluations.append(evaluation)
            open_by_card[capture.card] = evaluation
        elif capture.phase == POS:
            evaluation = open_by_card.pop(capture.card, None)
            if evaluation is None:
                evaluation = Evaluation(card=capture.card)
                evaluations.append(evaluation)
            evaluation.post = capture
    return [_finish(evaluation, tares) for evaluation in evaluations]
