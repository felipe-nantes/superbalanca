"""Planilha das avaliações, com os campos mínimos do contrato (item 3.12)."""

from __future__ import annotations

from pathlib import Path

from .ident import POS, PRE
from .pairing import Evaluation
from .report import write_rows_csv

COLUMNS = [
    "id_paciente",
    "id_refeicao",
    "cartao",
    "codigo_pre",
    "codigo_pos",
    "peso_pre_g",
    "peso_pos_g",
    "tara_g",
    "massa_ofertada_g",
    "massa_residual_g",
    "massa_consumida_g",
    "consumo_pct",
    "nao_consumido_pct",
    "tipo_refeicao",
    "dieta",
    "consistencia",
    "recipiente",
    "data",
    "hora_pre",
    "hora_pos",
    "operador_pre",
    "operador_pos",
    "questionario_aplicado",
    "intercorrencias",
    "observacoes",
    "fonte_do_peso",
    "status",
    "pendencias",
]
ONE_DECIMAL = {"peso_pre_g", "peso_pos_g", "tara_g", "massa_ofertada_g", "massa_residual_g", "massa_consumida_g"}
PERCENT = {"consumo_pct", "nao_consumido_pct"}


def _yes_no(value: bool | None) -> str:
    return "" if value is None else ("sim" if value else "não")


def row(evaluation: Evaluation) -> dict:
    """Uma linha da planilha. Valores numéricos ficam sem arredondar; a formatação é da planilha."""
    pre, post = evaluation.pre, evaluation.post
    first = pre or post
    events = [e for capture in (pre, post) if capture is not None for e in capture.events]
    notes = [capture.note for capture in (pre, post) if capture is not None and capture.note]
    done = post.questionnaire_done if post is not None else None
    if done is None and pre is not None:
        done = pre.questionnaire_done
    return {
        "id_paciente": f"P{evaluation.participant:03d}" if evaluation.participant is not None else "",
        "id_refeicao": f"R{evaluation.meal:02d}" if evaluation.meal is not None else "",
        "cartao": f"A{evaluation.card:03d}",
        "codigo_pre": evaluation.code(PRE) if pre is not None else "",
        "codigo_pos": evaluation.code(POS) if post is not None else "",
        "peso_pre_g": pre.typed_weight_g if pre is not None else None,
        "peso_pos_g": post.typed_weight_g if post is not None else None,
        "tara_g": evaluation.tare_g,
        "massa_ofertada_g": evaluation.offered_g,
        "massa_residual_g": evaluation.residual_g,
        "massa_consumida_g": evaluation.consumed_g,
        "consumo_pct": evaluation.consumed_pct,
        "nao_consumido_pct": evaluation.remaining_pct,
        "tipo_refeicao": first.meal_type if first else "",
        "dieta": first.diet if first else "",
        "consistencia": first.consistency if first else "",
        "recipiente": first.container if first else "",
        "data": first.recorded_at.date().isoformat() if first else "",
        "hora_pre": pre.recorded_at.strftime("%H:%M:%S") if pre is not None else "",
        "hora_pos": post.recorded_at.strftime("%H:%M:%S") if post is not None else "",
        "operador_pre": pre.operator if pre is not None else "",
        "operador_pos": post.operator if post is not None else "",
        "questionario_aplicado": _yes_no(done),
        "intercorrencias": "; ".join(events),
        "observacoes": " | ".join(notes),
        "fonte_do_peso": "digitado",
        "status": evaluation.status,
        "pendencias": "; ".join(evaluation.problems),
    }


def rows(evaluations: list[Evaluation]) -> list[dict]:
    return [row(evaluation) for evaluation in evaluations]


def write_csv(evaluations: list[Evaluation], path: Path) -> Path:
    """CSV com vírgula decimal trocada por ponto e percentuais com duas casas."""
    table = []
    for line in rows(evaluations):
        formatted = dict(line)
        for key in PERCENT:
            if formatted[key] is not None:
                formatted[key] = round(formatted[key], 2)
        for key in ONE_DECIMAL:
            if formatted[key] is not None:
                formatted[key] = round(formatted[key], 1)
        table.append({column: ("" if formatted[column] is None else formatted[column]) for column in COLUMNS})
    return write_rows_csv(table, path)


def write_xlsx(evaluations: list[Evaluation], path: Path) -> Path:
    """Planilha Excel: cabeçalho fixo, números com uma casa e uma aba de pendências."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    table = rows(evaluations)
    book = Workbook()
    sheet = book.active
    sheet.title = "avaliacoes"
    sheet.append(COLUMNS)
    for line in table:
        sheet.append([line[column] for column in COLUMNS])

    header_fill = PatternFill("solid", fgColor="0F7A6B")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    sheet.freeze_panes = "D2"
    sheet.auto_filter.ref = sheet.dimensions
    for index, column in enumerate(COLUMNS, start=1):
        letter = get_column_letter(index)
        longest = max([len(column)] + [len(str(line[column])) for line in table if line[column] is not None])
        sheet.column_dimensions[letter].width = min(max(10, longest + 2), 60)
        if column in ONE_DECIMAL or column in PERCENT:
            for cell in sheet[letter][1:]:
                cell.number_format = "0.0"

    pending = book.create_sheet("pendencias")
    pending.append(["cartao", "id_paciente", "id_refeicao", "status", "pendencia"])
    for evaluation, line in zip(evaluations, table):
        for problem in evaluation.problems:
            pending.append([line["cartao"], line["id_paciente"], line["id_refeicao"], line["status"], problem])
    for cell in pending[1]:
        cell.font = Font(bold=True)
    pending.column_dimensions["E"].width = 80

    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path
