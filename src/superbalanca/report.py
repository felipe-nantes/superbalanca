"""Relatórios em Markdown, JSON e CSV."""

from __future__ import annotations

import csv
import json
from pathlib import Path


def human_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def _cell(value) -> str:
    return "" if value is None else str(value).replace("|", "\\|")


def _table(header: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(_cell(v) for v in row) + " |" for row in rows]
    return lines


def card_markdown(report: dict) -> str:
    """Relatório legível da inspeção do cartão."""
    files = report["arquivos"]
    probed = [f for f in files if f["ffprobe"] is not None or f["erro_ffprobe"] is not None]
    lines = [
        "# Inspeção do cartão",
        "",
        f"- Pasta: `{report['raiz']}`",
        f"- Gerado em: {report['gerado_em']}",
        f"- Arquivos: {report['total_de_arquivos']} ({human_bytes(report['total_de_bytes'])})",
        f"- Lidos pelo ffprobe: {report['decodificaveis']} de {len(probed)} consultados",
    ]
    if report["ffprobe"] is None:
        lines.append("- **ffprobe não encontrado**: nenhum arquivo foi consultado.")
    lines += ["", "## Por extensão", ""]
    lines += _table(
        ["Extensão", "Arquivos", "Tamanho"],
        [[ext, slot["arquivos"], human_bytes(slot["bytes"])] for ext, slot in report["por_extensao"].items()],
    )
    lines += ["", "## Por tipo de conteúdo", ""]
    lines += _table(["Tipo", "Arquivos"], [[kind, count] for kind, count in report["por_tipo"].items()])

    readable = [f for f in files if f["ffprobe"] is not None]
    if readable:
        lines += ["", "## Vídeos e imagens lidos", ""]
        rows = []
        for item in readable:
            info = item["ffprobe"]
            size = f"{info['largura']}x{info['altura']}" if info["largura"] and info["altura"] else ""
            rows.append(
                [
                    item["caminho"],
                    item["tipo"],
                    info["codec"],
                    size,
                    info["quadros_por_s"],
                    info["duracao_s"],
                    info["trilhas_de_audio"],
                    human_bytes(item["tamanho"]),
                ]
            )
        lines += _table(
            ["Arquivo", "Conteúdo", "Codec", "Resolução", "Quadros/s", "Duração (s)", "Áudio", "Tamanho"], rows
        )

    unreadable = [f for f in probed if f["ffprobe"] is None]
    if unreadable:
        lines += ["", "## Não lidos pelo ffprobe", ""]
        for item in unreadable:
            lines.append(f"- `{item['caminho']}` ({item['tipo']}, {human_bytes(item['tamanho'])}): {item['erro_ffprobe']}")
            lines.append(f"  - primeiros bytes: `{item['primeiros_bytes']}`")
            if item["codigos_de_inicio"]:
                top = ", ".join(f"{code}×{count}" for code, count in list(item["codigos_de_inicio"].items())[:10])
                lines.append(f"  - códigos de início (00 00 01 xx): {top}")

    streams = [f for f in files if f["tipo"] == "fluxo-anexo-b"]
    if streams:
        lines += ["", "## Fluxos de vídeo sem contêiner", ""]
        rows = []
        for item in streams:
            private = ", ".join(f"{code}×{count}" for code, count in item["codigos_privados"].items())
            rows.append([item["caminho"], item["codec_provavel"], private or "nenhum"])
        lines += _table(["Arquivo", "Codec provável", "Códigos fora do padrão"], rows)
        if report["com_codigos_privados"]:
            lines += [
                "",
                "Códigos `f9`, `fa`, `fc` e `fd` não são NAL de H.264/HEVC. Sua presença é compatível com",
                "o formato relatado para a linha XM/iCSee e pode exigir conversão antes da leitura.",
            ]

    other = [f for f in files if f["tipo"] in ("desconhecido", "vazio")]
    if other:
        lines += ["", "## Vazios ou não reconhecidos", ""]
        lines += _table(
            ["Arquivo", "Tipo", "Tamanho", "Primeiros bytes"],
            [[f["caminho"], f["tipo"], human_bytes(f["tamanho"]), f"`{f['primeiros_bytes']}`"] for f in other],
        )

    if report["erros_de_leitura"]:
        lines += ["", "## Erros de leitura", ""]
        lines += [f"- {error}" for error in report["erros_de_leitura"]]
    return "\n".join(lines) + "\n"


def write_card_report(report: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = out_dir / "inspecao-cartao.md"
    json_path = out_dir / "inspecao-cartao.json"
    markdown_path.write_text(card_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return markdown_path, json_path


def write_rows_csv(rows: list[dict], path: Path) -> Path:
    """Grava linhas de dicionários em CSV; as colunas são a união das chaves, na ordem em que aparecem."""
    path.parent.mkdir(parents=True, exist_ok=True)
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return path
