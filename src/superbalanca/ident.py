"""Códigos de participante, refeição e fase, e sua tradução para os marcadores do cartão.

Padrão do contrato (item 3.8):

- participante ``P001``
- fotografia da refeição ``P001_R01_PRE`` / ``P001_R01_POS``
- peso da refeição ``P001_P01_PRE`` / ``P001_P01_POS``

O cartão de identificação que aparece na foto carrega dois marcadores ArUco:
um com o número da avaliação (dicionário 5x5 de 1000) e um com a fase
(dicionário 4x4 de 50). O número da avaliação é ligado ao participante e à
refeição pelo formulário do celular.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PRE = "PRE"
POS = "POS"
PHASES = (PRE, POS)

# Dicionários ArUco (nomes de cv2.aruco) e faixas de identificadores reservadas.
CARD_SERIAL_DICT = "DICT_5X5_1000"
SMALL_DICT = "DICT_4X4_50"
PHASE_MARKER_ID = {PRE: 1, POS: 2}
MARKER_ID_PHASE = {v: k for k, v in PHASE_MARKER_ID.items()}
BOARD_CORNER_IDS = (10, 11, 12, 13)  # sentido horário a partir do canto superior esquerdo
MAX_CARD_SERIAL = 999

_CODE_RE = re.compile(r"^P(\d{3})_([RP])(\d{2})_(PRE|POS)$")


@dataclass(frozen=True)
class MealCode:
    """Código de um registro: participante, refeição e fase."""

    participant: int
    meal: int
    phase: str

    def __post_init__(self) -> None:
        if not 1 <= self.participant <= 999:
            raise ValueError(f"participante fora de 1..999: {self.participant}")
        if not 1 <= self.meal <= 99:
            raise ValueError(f"refeição fora de 1..99: {self.meal}")
        if self.phase not in PHASES:
            raise ValueError(f"fase inválida: {self.phase!r} (use PRE ou POS)")

    @property
    def participant_code(self) -> str:
        return f"P{self.participant:03d}"

    @property
    def image_code(self) -> str:
        """Código da fotografia, por exemplo ``P001_R01_PRE``."""
        return f"{self.participant_code}_R{self.meal:02d}_{self.phase}"

    @property
    def weight_code(self) -> str:
        """Código do peso, por exemplo ``P001_P01_PRE``."""
        return f"{self.participant_code}_P{self.meal:02d}_{self.phase}"

    def other_phase(self) -> "MealCode":
        return MealCode(self.participant, self.meal, POS if self.phase == PRE else PRE)


def parse_code(text: str) -> MealCode:
    """Lê ``P001_R01_PRE`` ou ``P001_P01_PRE``; aceita minúsculas e espaços nas pontas."""
    match = _CODE_RE.match(text.strip().upper())
    if not match:
        raise ValueError(f"código fora do padrão P000_R00_PRE: {text!r}")
    participant, _kind, meal, phase = match.groups()
    return MealCode(int(participant), int(meal), phase)


@dataclass(frozen=True)
class CardId:
    """Identidade de um cartão na foto: número da avaliação e fase."""

    serial: int
    phase: str

    def __post_init__(self) -> None:
        if not 1 <= self.serial <= MAX_CARD_SERIAL:
            raise ValueError(f"número de avaliação fora de 1..{MAX_CARD_SERIAL}: {self.serial}")
        if self.phase not in PHASES:
            raise ValueError(f"fase inválida: {self.phase!r} (use PRE ou POS)")

    @property
    def label(self) -> str:
        """Texto impresso no cartão e na etiqueta, por exemplo ``A017-PRE``."""
        return f"A{self.serial:03d}-{self.phase}"

    @property
    def serial_marker_id(self) -> int:
        return self.serial

    @property
    def phase_marker_id(self) -> int:
        return PHASE_MARKER_ID[self.phase]


def card_from_markers(serial_marker_id: int, phase_marker_id: int) -> CardId:
    """Reconstrói o cartão a partir dos dois marcadores lidos na imagem."""
    if phase_marker_id not in MARKER_ID_PHASE:
        raise ValueError(f"marcador de fase desconhecido: {phase_marker_id}")
    return CardId(serial_marker_id, MARKER_ID_PHASE[phase_marker_id])


_LABEL_RE = re.compile(r"^A(\d{3})-(PRE|POS)$")


def parse_card_label(text: str) -> CardId:
    """Lê o texto do cartão (``A017-PRE``), como digitado no formulário ou lido do QR."""
    match = _LABEL_RE.match(text.strip().upper())
    if not match:
        raise ValueError(f"rótulo de cartão fora do padrão A000-PRE: {text!r}")
    return CardId(int(match.group(1)), match.group(2))
