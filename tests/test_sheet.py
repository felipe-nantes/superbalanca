import csv

from openpyxl import load_workbook

from superbalanca import pairing, sheet

from test_pairing import post, pre


def test_linha_da_planilha():
    after = post(questionario_aplicado=True, observacao="comeu devagar")
    [evaluation] = pairing.pair([pre(), after], {"marmita": 380.0})
    line = sheet.row(evaluation)
    assert list(line) == sheet.COLUMNS
    assert (line["id_paciente"], line["id_refeicao"], line["cartao"]) == ("P003", "R01", "A017")
    assert (line["codigo_pre"], line["codigo_pos"]) == ("P003_R01_PRE", "P003_R01_POS")
    assert (line["peso_pre_g"], line["peso_pos_g"], line["tara_g"]) == (830.0, 543.5, 380.0)
    assert (line["data"], line["hora_pre"], line["hora_pos"]) == ("2026-12-03", "11:40:00", "12:30:00")
    assert line["questionario_aplicado"] == "sim" and line["observacoes"] == "comeu devagar"
    assert line["status"] == "completa" and line["pendencias"] == "" and line["fonte_do_peso"] == "digitado"


def test_arquivos_da_planilha(tmp_path):
    lost = post(
        id="r9", cartao=18, participante=4, situacao="perdida", peso_digitado_g=None, intercorrencias=["alta"]
    )
    captures = [pre(), post(), pre(id="r8", cartao=18, participante=4), lost]
    evaluations = pairing.pair(captures, {"marmita": 380.0})
    xlsx = sheet.write_xlsx(evaluations, tmp_path / "a.xlsx")
    book = load_workbook(xlsx)
    assert book.sheetnames == ["avaliacoes", "pendencias"]
    values = list(book["avaliacoes"].iter_rows(values_only=True))
    assert list(values[0]) == sheet.COLUMNS and len(values) == 3
    assert [row[4] for row in book["pendencias"].iter_rows(min_row=2, values_only=True)] == ["PÓS perdida: alta"]

    with open(sheet.write_csv(evaluations, tmp_path / "a.csv"), encoding="utf-8-sig", newline="") as handle:
        lines = list(csv.DictReader(handle))
    assert lines[0]["consumo_pct"] == "63.67" and lines[0]["massa_consumida_g"] == "286.5"
    assert lines[1]["status"] == "incompleta" and lines[1]["consumo_pct"] == ""
