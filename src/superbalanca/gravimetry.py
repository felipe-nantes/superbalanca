"""Cálculo gravimétrico do consumo (método de referência do estudo).

massa ofertada   = peso pré-consumo − tara
massa residual   = peso pós-consumo − tara
massa consumida  = massa ofertada − massa residual
consumo (%)      = massa consumida / massa ofertada × 100
não consumido (%) = massa residual / massa ofertada × 100

Valores em gramas. Nada é arredondado nem corrigido aqui: leituras incoerentes
geram erro, para que alguém olhe o registro em vez de o número seguir adiante.
"""

from __future__ import annotations

from dataclasses import dataclass


class GravimetryError(ValueError):
    """Leituras que não permitem calcular o consumo."""


@dataclass(frozen=True)
class Gravimetry:
    offered_g: float
    residual_g: float
    consumed_g: float
    consumed_pct: float
    remaining_pct: float


def problems(weight_pre_g: float, weight_post_g: float, tare_g: float) -> list[str]:
    """Lista os motivos que impedem o cálculo; vazia quando as leituras são coerentes."""
    found: list[str] = []
    if tare_g < 0:
        found.append(f"tara negativa ({tare_g} g)")
    if weight_pre_g <= tare_g:
        found.append(f"peso pré ({weight_pre_g} g) não é maior que a tara ({tare_g} g)")
    if weight_post_g < tare_g:
        found.append(f"peso pós ({weight_post_g} g) é menor que a tara ({tare_g} g)")
    if weight_post_g > weight_pre_g:
        found.append(f"peso pós ({weight_post_g} g) é maior que o peso pré ({weight_pre_g} g)")
    return found


def compute(weight_pre_g: float, weight_post_g: float, tare_g: float) -> Gravimetry:
    """Calcula as massas e os percentuais; levanta ``GravimetryError`` se algo não fecha."""
    found = problems(weight_pre_g, weight_post_g, tare_g)
    if found:
        raise GravimetryError("; ".join(found))
    offered = weight_pre_g - tare_g
    residual = weight_post_g - tare_g
    consumed = offered - residual
    return Gravimetry(
        offered_g=offered,
        residual_g=residual,
        consumed_g=consumed,
        consumed_pct=consumed / offered * 100.0,
        remaining_pct=residual / offered * 100.0,
    )
