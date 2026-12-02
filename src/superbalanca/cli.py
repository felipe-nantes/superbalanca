"""Linha de comando ``sb``."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from . import card, config, gravimetry, report

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp"}
VIDEO_EXTS = {".h264", ".h265", ".264", ".265", ".hevc", ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".ts"}


def _stamp() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")


def _data_root(args: argparse.Namespace) -> Path:
    return config.data_root(getattr(args, "dados", None))


def _out_dir(args: argparse.Namespace, *default: str) -> Path:
    if getattr(args, "saida", None):
        return config.ensure_outside_repo(Path(args.saida))
    return _data_root(args).joinpath(*default)


def _files(entry: Path, extensions: set[str]) -> list[Path]:
    if entry.is_file():
        return [entry]
    if entry.is_dir():
        return sorted(p for p in entry.rglob("*") if p.is_file() and p.suffix.lower() in extensions)
    raise SystemExit(f"Não encontrado: {entry}")


# ------------------------------------------------------------------------------ cartão


def cmd_card_inspect(args: argparse.Namespace) -> int:
    result = card.inspect_card(Path(args.pasta), run_probe=not args.sem_ffprobe)
    out_dir = _out_dir(args, "relatorios", f"cartao_{_stamp()}")
    markdown_path, json_path = report.write_card_report(result, out_dir)
    print(f"Arquivos: {result['total_de_arquivos']} ({report.human_bytes(result['total_de_bytes'])})")
    for kind, count in result["por_tipo"].items():
        print(f"  {kind}: {count}")
    consulted = result["decodificaveis"] + len(result["nao_decodificaveis"])
    print(f"Lidos pelo ffprobe: {result['decodificaveis']} de {consulted}")
    if result["com_codigos_privados"]:
        print(f"Com códigos fora do padrão (possível formato XM): {len(result['com_codigos_privados'])}")
    if result["erros_de_leitura"]:
        print(f"Erros de leitura: {len(result['erros_de_leitura'])}")
    print(f"Relatório: {markdown_path}")
    print(f"Detalhe:   {json_path}")
    return 0


def cmd_card_import(args: argparse.Namespace) -> int:
    session_dir = card.import_card(Path(args.pasta), _data_root(args), args.sessao)
    print(f"Sessão importada e conferida: {session_dir}")
    print(f"Manifesto: {session_dir / 'manifesto.json'}")
    return 0


def cmd_card_verify(args: argparse.Namespace) -> int:
    session_dir = _data_root(args) / "sessoes" / args.sessao
    found = card.verify_session(session_dir)
    if not found:
        print(f"Sessão íntegra: {session_dir}")
        return 0
    print(f"Divergências em {session_dir}:")
    for line in found:
        print(f"  {line}")
    return 1


# ------------------------------------------------------------------------------- vídeo


def _remove_if_empty(folder: Path) -> bool:
    """Apaga a pasta se ela existir e estiver vazia. Devolve True quando apagou."""
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        return True
    return False


def cmd_video_frames(args: argparse.Namespace) -> int:
    from . import video

    videos = _files(Path(args.entrada), VIDEO_EXTS)
    if not videos:
        raise SystemExit("Nenhum vídeo encontrado.")
    base = _out_dir(args, "quadros", _stamp())
    failures = 0
    for item in videos:
        target = base / item.stem
        try:
            if args.a_cada:
                frames = video.extract_every(item, target, args.a_cada, args.formato, args.limite)
            else:
                frames = video.extract_keyframes(item, target, args.formato, args.limite)
        except video.VideoError as error:
            failures += 1
            print(f"FALHOU {item.name}: {error}")
            _remove_if_empty(target)
            continue
        print(f"{item.name}: {len(frames)} quadros em {target}")
    if _remove_if_empty(base):
        print("Nenhum quadro extraído.")
    else:
        print(f"Saída: {base}")
    return 1 if failures else 0


# ------------------------------------------------------------------------------ imagem


def _read_image(path: Path):
    import cv2
    import numpy as np

    data = np.fromfile(path, dtype=np.uint8)  # imread não aceita caminho com acento no Windows
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def cmd_image_measure(args: argparse.Namespace) -> int:
    from . import markers, quality

    images = _files(Path(args.entrada), IMAGE_EXTS)
    if not images:
        raise SystemExit("Nenhuma imagem encontrada.")
    rows: list[dict] = []
    for item in images:
        image = _read_image(item)
        if image is None:
            rows.append({"arquivo": item.name, "erro": "imagem ilegível"})
            print(f"{item.name}: ilegível")
            continue
        found_card, reason = markers.read_card(image)
        row = {"arquivo": item.name, **quality.measure(image), **markers.read_target(image)}
        row["cartao"] = found_card.label if found_card else ""
        row["cartao_motivo"] = reason
        rows.append(row)
        scale = f"{row['px_por_mm']} px/mm" if row["px_por_mm"] else "sem escala"
        print(
            f"{item.name}: {row['largura']}x{row['altura']} · nitidez {row['nitidez_laplaciano']} · "
            f"colorido {row['colorido']} · {scale} · cartão {row['cartao'] or '-'}"
        )
    entry = Path(args.entrada)
    default = (entry if entry.is_dir() else entry.parent) / "medidas.csv"
    target = Path(args.saida) if args.saida else default
    config.ensure_outside_repo(target)
    report.write_rows_csv(rows, target)
    print(f"Medidas: {target}")
    return 0


# ---------------------------------------------------------------------------- impressos


def cmd_print_target(args: argparse.Namespace) -> int:
    from . import printables

    out_dir = _out_dir(args, "impressos")
    path = printables.save_pdf([printables.render_target()], out_dir / "alvo-teste-camera.pdf")
    print(f"Alvo: {path}")
    print("Imprimir em tamanho real (100%) e conferir a régua de 100 mm.")
    return 0


def cmd_print_cards(args: argparse.Namespace) -> int:
    from . import printables

    if args.ate < args.de:
        raise SystemExit("--ate precisa ser maior ou igual a --de")
    serials = list(range(args.de, args.ate + 1))
    out_dir = _out_dir(args, "impressos")
    path = printables.save_pdf(
        printables.render_card_pages(serials), out_dir / f"cartoes_A{args.de:03d}-A{args.ate:03d}.pdf"
    )
    print(f"Cartões: {path} ({len(serials)} cartões)")
    return 0


# ------------------------------------------------------------------------------- backup


def cmd_backup_copy(args: argparse.Namespace) -> int:
    from . import backup, cli_platform

    source = _data_root(args)
    database_missing = False
    if not args.sem_banco:
        if cli_platform.database_running():
            dump, changed = cli_platform.dump_database(source)
            state = "copiado para" if changed else "sem mudanças desde a última cópia:"
            print(f"Banco {state} {dump} ({report.human_bytes(dump.stat().st_size)})")
        else:
            database_missing = True
            print(
                "Atenção: o banco da plataforma não está no ar. Este backup leva só a cópia do banco que já estava "
                "na pasta de dados. Suba com 'sb plataforma subir' e repita, ou use --sem-banco."
            )
    result = backup.make_backup(source, Path(args.destino), check_all=args.conferir_tudo)
    print(f"Pasta de dados: {source}")
    print(f"Backup:         {result.root}")
    if result.same_disk:
        print("Atenção: o backup está no mesmo disco da pasta de dados. Protege contra apagamento, não contra perda do disco.")
    print(f"Novos: {len(result.new)} · alterados: {len(result.changed)} · iguais: {result.unchanged}")
    print(f"Copiado e conferido por SHA-256: {report.human_bytes(result.copied_bytes)}")
    if result.changed:
        print(f"Versões anteriores dos alterados: {result.versions_dir}")
    if result.repaired:
        print(f"Cópias do backup refeitas: {len(result.repaired)}")
        for item in result.repaired:
            print(f"  {item}")
    if result.only_in_backup:
        print(f"Só no backup, não estão mais na pasta de dados: {len(result.only_in_backup)}")
        for item in result.only_in_backup[:20]:
            print(f"  {item}")
        if len(result.only_in_backup) > 20:
            print("  ...")
    for error in result.errors:
        print(f"ERRO {error}")
    return 1 if result.errors or database_missing else 0


def cmd_backup_verify(args: argparse.Namespace) -> int:
    from . import backup

    total, found = backup.verify_backup(Path(args.destino))
    if not found:
        print(f"Backup íntegro: {total} arquivos conferidos por SHA-256.")
        return 0
    print(f"Divergências ({len(found)}) no backup de {total} arquivos:")
    for line in found:
        print(f"  {line}")
    return 1


# ------------------------------------------------------------------------------ cálculo


def cmd_compute(args: argparse.Namespace) -> int:
    try:
        result = gravimetry.compute(args.pre, args.pos, args.tara)
    except gravimetry.GravimetryError as error:
        print(f"Leituras incoerentes: {error}")
        return 1
    print(f"Massa ofertada:   {result.offered_g:.1f} g")
    print(f"Massa residual:   {result.residual_g:.1f} g")
    print(f"Massa consumida:  {result.consumed_g:.1f} g")
    print(f"Consumo:          {result.consumed_pct:.1f} %")
    print(f"Não consumido:    {result.remaining_pct:.1f} %")
    return 0


# ------------------------------------------------------------------------------ parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sb", description="SuperBalança: captura por cartão, pesagem e pareamento.")
    groups = parser.add_subparsers(dest="grupo", required=True)

    cartao = groups.add_parser("cartao", help="cartão de memória da câmera").add_subparsers(dest="acao", required=True)
    inspect = cartao.add_parser("inspecionar", help="lista e identifica o conteúdo do cartão, sem alterar nada")
    inspect.add_argument("pasta")
    inspect.add_argument("--saida", help="pasta do relatório (padrão: <dados>/relatorios)")
    inspect.add_argument("--dados", help="pasta de dados")
    inspect.add_argument("--sem-ffprobe", action="store_true", help="não consultar o ffprobe")
    inspect.set_defaults(run=cmd_card_inspect)
    imp = cartao.add_parser("importar", help="copia o cartão para a pasta de dados e confere por SHA-256")
    imp.add_argument("pasta")
    imp.add_argument("--sessao", help="nome da sessão (padrão: data e hora)")
    imp.add_argument("--dados", help="pasta de dados")
    imp.set_defaults(run=cmd_card_import)
    verify = cartao.add_parser("conferir", help="confere uma sessão importada contra o manifesto")
    verify.add_argument("sessao")
    verify.add_argument("--dados", help="pasta de dados")
    verify.set_defaults(run=cmd_card_verify)

    video = groups.add_parser("video", help="vídeos do cartão").add_subparsers(dest="acao", required=True)
    frames = video.add_parser("quadros", help="extrai quadros-chave (ou um quadro a cada N segundos)")
    frames.add_argument("entrada", help="vídeo ou pasta")
    frames.add_argument("--saida", help="pasta de saída (padrão: <dados>/quadros)")
    frames.add_argument("--dados", help="pasta de dados")
    frames.add_argument("--formato", choices=("h264", "hevc"), help="força o formato de fluxos sem contêiner")
    frames.add_argument("--a-cada", type=float, help="um quadro a cada N segundos, em vez dos quadros-chave")
    frames.add_argument("--limite", type=int, help="máximo de quadros por vídeo")
    frames.set_defaults(run=cmd_video_frames)

    imagem = groups.add_parser("imagem", help="imagens e quadros").add_subparsers(dest="acao", required=True)
    measure = imagem.add_parser("medir", help="mede nitidez, exposição, cor, escala do alvo e cartão")
    measure.add_argument("entrada", help="imagem ou pasta")
    measure.add_argument("--saida", help="arquivo CSV (padrão: medidas.csv ao lado das imagens)")
    measure.set_defaults(run=cmd_image_measure)

    imprimir = groups.add_parser("imprimir", help="impressos").add_subparsers(dest="acao", required=True)
    target = imprimir.add_parser("alvo", help="alvo de teste da câmera (A4)")
    target.add_argument("--saida", help="pasta de saída (padrão: <dados>/impressos)")
    target.add_argument("--dados", help="pasta de dados")
    target.set_defaults(run=cmd_print_target)
    cards = imprimir.add_parser("cartoes", help="cartões de identificação dobráveis")
    cards.add_argument("--de", type=int, default=1)
    cards.add_argument("--ate", type=int, default=8)
    cards.add_argument("--saida", help="pasta de saída (padrão: <dados>/impressos)")
    cards.add_argument("--dados", help="pasta de dados")
    cards.set_defaults(run=cmd_print_cards)

    copia = groups.add_parser("backup", help="backup verificado da pasta de dados").add_subparsers(
        dest="acao", required=True
    )
    bk_copy = copia.add_parser("copiar", help="copia o que é novo ou mudou e confere cada cópia por SHA-256")
    bk_copy.add_argument("destino", help="pasta ou disco de destino; o backup fica em <destino>/superbalanca-backup")
    bk_copy.add_argument(
        "--conferir-tudo", action="store_true", help="recalcula o SHA-256 de todos os arquivos e refaz cópias estragadas"
    )
    bk_copy.add_argument("--dados", help="pasta de dados")
    bk_copy.add_argument("--sem-banco", action="store_true", help="não grava antes a cópia do banco da plataforma")
    bk_copy.set_defaults(run=cmd_backup_copy)
    bk_verify = copia.add_parser("conferir", help="confere o backup contra o manifesto")
    bk_verify.add_argument("destino", help="o mesmo destino usado em 'sb backup copiar'")
    bk_verify.set_defaults(run=cmd_backup_verify)

    calc = groups.add_parser("calcular", help="cálculo gravimétrico de uma refeição")
    calc.add_argument("--pre", type=float, required=True, help="peso pré-consumo, em gramas")
    calc.add_argument("--pos", type=float, required=True, help="peso pós-consumo, em gramas")
    calc.add_argument("--tara", type=float, required=True, help="tara do recipiente, em gramas")
    calc.set_defaults(run=cmd_compute)
    from . import cli_platform

    cli_platform.register(groups)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
