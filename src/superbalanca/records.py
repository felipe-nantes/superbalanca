"""Registros feitos no formulário do celular.

O formulário exporta um pacote ``.zip`` com ``registros.json`` e as fotos de
segurança. Cada registro é uma captura: uma pesagem PRÉ ou PÓS de um cartão.
Este módulo lê e valida esse pacote; nada é corrigido em silêncio — o que não
fecha vira uma pendência com o motivo.
"""

from __future__ import annotations

import datetime as dt
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .ident import MAX_CARD_SERIAL, PHASES, POS, PRE

FORMAT = "superbalanca-registros"
SUPPORTED_VERSIONS = (1,)
STATUS_OK = "ok"
STATUS_LOST = "perdida"
STATUSES = (STATUS_OK, STATUS_LOST)


class RecordError(ValueError):
    """Registro que não pode ser aceito."""


@dataclass(frozen=True)
class Capture:
    """Uma captura: pesagem PRÉ ou PÓS de um cartão."""

    id: str
    card: int
    phase: str
    participant: int | None
    meal: int | None
    typed_weight_g: float | None
    recorded_at: dt.datetime
    operator: str = ""
    meal_type: str = ""
    diet: str = ""
    consistency: str = ""
    container: str = ""
    tare_g: float | None = None
    events: tuple[str, ...] = ()
    note: str = ""
    status: str = STATUS_OK
    questionnaire_done: bool | None = None
    photo: str | None = None
    voided: bool = False
    updated_at: dt.datetime | None = None
    source: str = ""

    @property
    def version_time(self) -> dt.datetime:
        """Momento da última edição; serve para escolher a versão mais nova de um registro."""
        return self.updated_at or self.recorded_at


def _number(raw: dict, key: str, minimum: float, maximum: float, integer: bool, required: bool):
    value = raw.get(key)
    if value is None or value == "":
        if required:
            raise RecordError(f"campo obrigatório ausente: {key}")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RecordError(f"{key} precisa ser número, veio {value!r}")
    if integer and int(value) != value:
        raise RecordError(f"{key} precisa ser inteiro, veio {value!r}")
    if not minimum <= value <= maximum:
        raise RecordError(f"{key} fora da faixa {minimum:g} a {maximum:g}: {value!r}")
    return int(value) if integer else float(value)


def _text(raw: dict, key: str) -> str:
    value = raw.get(key)
    return "" if value is None else str(value).strip()


def parse_capture(raw: dict, source: str = "") -> Capture:
    """Valida um registro do formulário. Levanta ``RecordError`` com o motivo."""
    if not isinstance(raw, dict):
        raise RecordError("registro não é um objeto")
    record_id = _text(raw, "id")
    if not record_id:
        raise RecordError("campo obrigatório ausente: id")
    phase = _text(raw, "fase").upper()
    if phase not in PHASES:
        raise RecordError(f"fase inválida: {raw.get('fase')!r}")
    status = _text(raw, "situacao") or STATUS_OK
    if status not in STATUSES:
        raise RecordError(f"situação inválida: {status!r}")
    if status == STATUS_LOST and phase == PRE:
        raise RecordError("situação 'perdida' só existe na fase PÓS")

    weight = _number(raw, "peso_digitado_g", 0.1, 20000, integer=False, required=status == STATUS_OK)
    stamp = _text(raw, "registrado_em")
    try:
        recorded_at = dt.datetime.fromisoformat(stamp)
    except ValueError as error:
        raise RecordError(f"registrado_em não é data e hora ISO: {stamp!r}") from error

    edited = _text(raw, "atualizado_em")
    try:
        updated_at = dt.datetime.fromisoformat(edited) if edited else None
    except ValueError as error:
        raise RecordError(f"atualizado_em não é data e hora ISO: {edited!r}") from error

    events = raw.get("intercorrencias") or []
    if not isinstance(events, list):
        raise RecordError("intercorrencias precisa ser lista")
    done = raw.get("questionario_aplicado")
    if done is not None and not isinstance(done, bool):
        raise RecordError("questionario_aplicado precisa ser verdadeiro, falso ou vazio")

    return Capture(
        id=record_id,
        card=_number(raw, "cartao", 1, MAX_CARD_SERIAL, integer=True, required=True),
        phase=phase,
        participant=_number(raw, "participante", 1, 999, integer=True, required=phase == PRE),
        meal=_number(raw, "refeicao", 1, 99, integer=True, required=phase == PRE),
        typed_weight_g=weight,
        recorded_at=recorded_at,
        operator=_text(raw, "operador"),
        meal_type=_text(raw, "tipo_refeicao"),
        diet=_text(raw, "dieta"),
        consistency=_text(raw, "consistencia"),
        container=_text(raw, "recipiente"),
        tare_g=_number(raw, "tara_g", 0, 20000, integer=False, required=False),
        events=tuple(str(item).strip() for item in events if str(item).strip()),
        note=_text(raw, "observacao"),
        status=status,
        questionnaire_done=done,
        photo=_text(raw, "foto") or None,
        voided=bool(raw.get("anulado", False)),
        updated_at=updated_at,
        source=source,
    )


def parse_export(document: dict, source: str = "") -> tuple[list[Capture], list[str]]:
    """Lê o conteúdo de ``registros.json``. Devolve (capturas válidas, pendências)."""
    if document.get("formato") != FORMAT:
        raise RecordError(f"arquivo não é um pacote de registros do SuperBalança ({source})")
    if document.get("versao") not in SUPPORTED_VERSIONS:
        raise RecordError(f"versão de pacote não suportada: {document.get('versao')!r}")
    captures: list[Capture] = []
    problems: list[str] = []
    seen: set[str] = set()
    for index, raw in enumerate(document.get("registros") or [], start=1):
        try:
            capture = parse_capture(raw, source)
        except RecordError as error:
            problems.append(f"{source} registro {index}: {error}")
            continue
        if capture.id in seen:
            problems.append(f"{source} registro {index}: id repetido {capture.id}")
            continue
        seen.add(capture.id)
        captures.append(capture)
    return captures, problems


def read_package(path: Path) -> dict:
    """Abre o ``.zip`` exportado pelo formulário (ou um ``registros.json`` solto)."""
    if path.suffix.lower() == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    with zipfile.ZipFile(path) as package:
        with package.open("registros.json") as handle:
            return json.loads(handle.read().decode("utf-8"))


def load_folder(folder: Path) -> tuple[list[Capture], list[str]]:
    """Lê todos os ``registros.json`` já importados sob uma pasta."""
    latest: dict[str, Capture] = {}
    problems: list[str] = []
    for document_path in sorted(folder.rglob("registros.json")):
        source = document_path.parent.name
        try:
            found, issues = parse_export(json.loads(document_path.read_text(encoding="utf-8")), source)
        except (RecordError, json.JSONDecodeError) as error:
            problems.append(f"{source}: {error}")
            continue
        problems.extend(issues)
        for capture in found:
            # O celular exporta tudo de novo a cada vez: fica a versão editada por último.
            known = latest.get(capture.id)
            if known is None or capture.version_time > known.version_time:
                latest[capture.id] = capture
    return list(latest.values()), problems


def import_package(package_path: Path, session_dir: Path) -> tuple[Path, list[Capture], list[str]]:
    """Guarda o pacote na sessão, sem sobrescrever, e devolve o que ele contém."""
    if not package_path.is_file():
        raise SystemExit(f"Arquivo não encontrado: {package_path}")
    try:
        document = read_package(package_path)
        captures, problems = parse_export(document, package_path.stem)
    except (RecordError, KeyError, zipfile.BadZipFile, json.JSONDecodeError) as error:
        raise SystemExit(f"Pacote inválido ({package_path.name}): {error}") from error

    target = session_dir / "registros" / package_path.stem
    if target.exists():
        raise SystemExit(f"Este pacote já foi importado: {target}")
    target.mkdir(parents=True)
    (target / "registros.json").write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    if package_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(package_path) as package:
            for name in package.namelist():
                if name.startswith("fotos/") and not name.endswith("/"):
                    photo = target / "fotos" / Path(name).name  # só o nome: nada sai da pasta da sessão
                    photo.parent.mkdir(exist_ok=True)
                    photo.write_bytes(package.read(name))
    return target, captures, problems
