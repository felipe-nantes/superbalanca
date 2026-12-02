"""Painel da plataforma SuperBalança (Streamlit). Fala só com a API.

Abra com ``uv run sb plataforma painel`` depois de ``uv run sb plataforma api``.
"""

from __future__ import annotations

import datetime as dt
import os

import httpx
import streamlit as st

API = os.environ.get("SB_API_URL", "http://127.0.0.1:8350").rstrip("/")
PHASE_LABEL = {"PRE": "PRÉ", "POS": "PÓS"}
STATUS_CODES = {"completa": "complete", "aguardando PÓS": "awaiting_post", "incompleta": "incomplete", "perdida": "lost"}

st.set_page_config(page_title="SuperBalança", layout="wide")


@st.cache_resource
def _client() -> httpx.Client:
    return httpx.Client(base_url=API, timeout=60)


def get(path: str, **params):
    response = _client().get(path, params=params or None)
    response.raise_for_status()
    return response.json()


def send(method: str, path: str, **kwargs):
    response = _client().request(method, path, **kwargs)
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = response.text
        st.error(f"A API recusou: {detail}")
        return None
    return response.json()


def image_bytes(image_id: int) -> bytes:
    response = _client().get(f"/images/{image_id}/content")
    response.raise_for_status()
    return response.content


def shown(value, unit: str = "", digits: int = 1) -> str:
    return "—" if value is None else f"{value:.{digits}f}{unit}".replace(".", ",")


def plain(value) -> str:
    return "" if value is None else f"{value:g}".replace(".", ",")


def number(text: str) -> float | None:
    """Lê número com vírgula ou ponto; vazio vira ``None``. Levanta ``ValueError`` se não for número."""
    text = text.strip().replace(",", ".")
    return float(text) if text else None


def moment(value: str | None) -> str:
    """Horário da API (UTC) no fuso deste computador."""
    return dt.datetime.fromisoformat(value).astimezone().strftime("%d/%m/%Y %H:%M") if value else "—"


# ------------------------------------------------------------------------------- refeições


def page_meals() -> None:
    st.header("Refeições")
    left, right = st.columns([1, 3])
    if left.button("Parear medições", help="refaz o pareamento PRÉ→PÓS de todas as medições"):
        summary = send("POST", "/pair")
        if summary:
            st.success(f"{summary['refeicoes']} refeições · {summary['medicoes_sem_horario']} medições sem horário")
    status = right.selectbox("Situação", ["todas", *STATUS_CODES])
    meals = get("/meals", **({} if status == "todas" else {"status": STATUS_CODES[status]}))
    if not meals:
        st.info("Nenhuma refeição. Envie uma sessão do cartão com 'uv run sb enviar <sessão>'.")
        return
    st.dataframe(
        [
            {
                "cartão": meal["card"],
                "situação": meal["status_label"],
                "participante": meal["participant_code"] or "—",
                "refeição": f"R{meal['meal_number']:02d}" if meal["meal_number"] else "—",
                "PRÉ": moment(meal["opened_at"]),
                "PÓS": moment(meal["closed_at"]),
                "peso PRÉ (g)": meal["weight_pre_g"],
                "peso PÓS (g)": meal["weight_post_g"],
                "consumo (%)": None if meal["consumption_percent"] is None else round(meal["consumption_percent"], 1),
                "pendências": "; ".join(meal["gravimetry_problems"]),
            }
            for meal in meals
        ],
        hide_index=True,
    )
    labels = {
        f"{meal['card']} · {meal['status_label']} · {meal['participant_code'] or 'sem participante'} · "
        f"{moment(meal['opened_at'] or meal['closed_at'])} · {meal['meal_id'][:8]}": meal["meal_id"]
        for meal in meals
    }
    meal_detail(labels[st.selectbox("Abrir refeição", list(labels))])


def meal_detail(meal_id: str) -> None:
    meal = get(f"/meals/{meal_id}")
    st.subheader(f"Refeição {meal['card']} · {meal['status_label']}")
    if meal["image_pre_code"]:
        st.caption(f"{meal['image_pre_code']} · {meal['image_post_code']}")
    for column, key, title in zip(st.columns(2), ("pre", "post"), ("PRÉ", "PÓS")):
        with column:
            st.markdown(f"**{title}**")
            measurement = meal[key]
            if measurement is None:
                st.write("sem medição")
                continue
            if measurement["chosen_image_id"]:
                st.image(image_bytes(measurement["chosen_image_id"]))
            st.caption(f"{measurement['source_file']} · quadro {measurement['first_frame']} · {moment(measurement['captured_at'])}")
            st.write(f"Peso no visor: {shown(measurement['weight_g'], ' g')}")
    for column, (label, value, unit) in zip(
        st.columns(4),
        (
            ("Tara usada", meal["tare_used_g"], " g"),
            ("Massa ofertada", meal["food_mass_pre_g"], " g"),
            ("Massa consumida", meal["mass_consumed_g"], " g"),
            ("Consumo", meal["consumption_percent"], " %"),
        ),
    ):
        column.metric(label, shown(value, unit))
    for problem in meal["gravimetry_problems"]:
        st.warning(problem)

    models = ["—", *(c["model"] for c in get("/containers"))]
    with st.form(f"refeicao-{meal_id}"):
        a, b = st.columns(2)
        participant = a.text_input("Participante (P001)", meal["participant_code"] or "")
        meal_number = b.text_input("Número da refeição (1 a 99)", plain(meal["meal_number"]))
        c, d, e = st.columns(3)
        meal_type = c.text_input("Tipo de refeição", meal["meal_type"] or "")
        diet = d.text_input("Dieta", meal["diet_type"] or "")
        consistency = e.text_input("Consistência", meal["diet_consistency"] or "")
        f, g = st.columns(2)
        current = meal["container_model"] if meal["container_model"] in models else "—"
        container = f.selectbox("Recipiente", models, index=models.index(current))
        tare = g.text_input("Tara própria em g (vazio: a do recipiente)", plain(meal["tare_g"]))
        failure = st.checkbox("Falha operacional", value=meal["operational_failure"])
        reason = st.text_input("Motivo da falha", meal["failure_reason"] or "")
        notes = st.text_area("Observações", meal["notes"] or "")
        if st.form_submit_button("Salvar refeição"):
            try:
                number_value, tare_value = number(meal_number), number(tare)
            except ValueError:
                st.error("Número da refeição e tara precisam ser números.")
            else:
                body = {
                    "participant_code": participant.strip() or None,
                    "meal_number": int(number_value) if number_value else None,
                    "meal_type": meal_type.strip() or None,
                    "diet_type": diet.strip() or None,
                    "diet_consistency": consistency.strip() or None,
                    "container_model": None if container == "—" else container,
                    "tare_g": tare_value,
                    "operational_failure": failure,
                    "failure_reason": reason.strip() or None,
                    "notes": notes.strip() or None,
                }
                if send("PATCH", f"/meals/{meal_id}", json=body):
                    st.rerun()

    st.markdown("**Eventos operacionais**")
    for event in meal["events"]:
        st.write(f"{moment(event['created_at'])} · {event['kind']} · {event['description'] or ''}")
    with st.form(f"evento-{meal_id}", clear_on_submit=True):
        kind = st.text_input("Tipo (ex.: alta, recusa, derramamento, captura falhou)")
        description = st.text_input("Descrição")
        if st.form_submit_button("Registrar evento") and kind.strip():
            body = {"kind": kind.strip(), "meal_id": meal_id, "description": description.strip() or None}
            if send("POST", "/events", json=body):
                st.rerun()


# -------------------------------------------------------------------------------- medições


def page_measurements() -> None:
    st.header("Medições")
    sessions = get("/sessions")
    if not sessions:
        st.info("Nenhuma sessão enviada. Use 'uv run sb enviar <sessão>'.")
        return
    names = {
        f"{s['name']} · {s['measurements']} medições · {s['images_without_card']} quadros sem cartão": s["id"]
        for s in sessions
    }
    session_id = names[st.selectbox("Sessão", list(names))]
    rows = get(f"/sessions/{session_id}/measurements")
    if rows:
        st.dataframe(
            [
                {
                    "medição": r["id"],
                    "cartão": r["card"],
                    "fase": PHASE_LABEL[r["phase"]],
                    "horário": moment(r["captured_at"]),
                    "arquivo": r["source_file"],
                    "quadros": len(r["image_ids"]),
                    "peso (g)": r["weight_g"],
                    "descartada": "sim" if r["discarded"] else "",
                }
                for r in rows
            ],
            hide_index=True,
        )
        options = {f"#{r['id']} · {r['card']} {PHASE_LABEL[r['phase']]} · {r['source_file']}": r["id"] for r in rows}
        review_measurement(options[st.selectbox("Revisar medição", list(options))])
    loose = get(f"/sessions/{session_id}/images", unassigned="true")
    if loose:
        st.subheader(f"Quadros sem cartão lido ({len(loose)})")
        for image in loose[:30]:
            left, right = st.columns([2, 1])
            left.image(
                image_bytes(image["id"]),
                caption=f"{image['source_file']} · quadro {image['frame_index']} · {image['card_note'] or ''}",
            )
            with right.form(f"atribuir-{image['id']}"):
                serial = st.number_input(
                    "Número do cartão", min_value=1, max_value=999, step=1, key=f"cartao-{image['id']}"
                )
                phase = st.radio(
                    "Fase", ["PRE", "POS"], format_func=PHASE_LABEL.get, horizontal=True, key=f"fase-{image['id']}"
                )
                if st.form_submit_button("Ligar a este cartão"):
                    if send("PATCH", f"/images/{image['id']}", json={"card_serial": int(serial), "phase": phase}):
                        st.rerun()
        if len(loose) > 30:
            st.caption(f"Mostrando 30 de {len(loose)}.")


def review_measurement(measurement_id: int) -> None:
    x = get(f"/measurements/{measurement_id}")
    st.markdown(f"**{x['card']} · {PHASE_LABEL[x['phase']]}** · {x['source_file']}")
    images = x["images"]
    for start in range(0, len(images), 4):
        for column, image in zip(st.columns(4), images[start : start + 4]):
            column.image(
                image_bytes(image["id"]),
                caption=f"quadro {image['frame_index']}" + (" · escolhido" if image["chosen"] else ""),
            )
            if not image["chosen"] and column.button("Escolher este quadro", key=f"escolher-{image['id']}"):
                if send("PATCH", f"/measurements/{measurement_id}", json={"chosen_image_id": image["id"]}):
                    st.rerun()
    with st.form(f"medicao-{measurement_id}"):
        weight = st.text_input("Peso no visor, em g, lido na imagem", plain(x["weight_g"]))
        discarded = st.checkbox("Descartar esta medição", value=x["discarded"])
        reason = st.text_input("Motivo do descarte", x["discard_reason"] or "")
        if st.form_submit_button("Salvar medição"):
            try:
                weight_value = number(weight)
            except ValueError:
                st.error("O peso precisa ser um número.")
            else:
                body = {"weight_g": weight_value, "discarded": discarded, "discard_reason": reason.strip() or None}
                if send("PATCH", f"/measurements/{measurement_id}", json=body):
                    st.rerun()


# --------------------------------------------------------------------- sessões e recipientes


def page_sessions() -> None:
    st.header("Sessões do cartão")
    sessions = get("/sessions")
    if not sessions:
        st.info("Nenhuma sessão enviada. Use 'uv run sb enviar <sessão>'.")
        return
    st.dataframe(
        [
            {
                "sessão": s["name"],
                "enviada em": moment(s["created_at"]),
                "câmera": s["camera_id"] or "—",
                "balança": s["scale_id"] or "—",
                "operador": s["operator_code"] or "—",
                "quadros": s["images"],
                "sem cartão": s["images_without_card"],
                "medições": s["measurements"],
            }
            for s in sessions
        ],
        hide_index=True,
    )


def page_containers() -> None:
    st.header("Recipientes e taras")
    containers = get("/containers")
    if containers:
        st.dataframe([{"recipiente": c["model"], "tara (g)": c["tare_g"]} for c in containers], hide_index=True)
    with st.form("novo-recipiente", clear_on_submit=True):
        model = st.text_input("Modelo do recipiente")
        tare = st.text_input("Tara (g)")
        if st.form_submit_button("Cadastrar") and model.strip():
            try:
                tare_value = number(tare)
            except ValueError:
                tare_value = None
            if tare_value is None:
                st.error("Informe a tara em gramas.")
            elif send("POST", "/containers", json={"model": model.strip(), "tare_g": tare_value}):
                st.rerun()
    if containers:
        with st.form("corrigir-tara"):
            chosen = st.selectbox("Corrigir a tara de", [c["model"] for c in containers])
            tare = st.text_input("Nova tara (g)")
            if st.form_submit_button("Corrigir e recalcular as refeições"):
                try:
                    tare_value = number(tare)
                except ValueError:
                    tare_value = None
                if tare_value is None:
                    st.error("Informe a tara em gramas.")
                else:
                    container_id = next(c["id"] for c in containers if c["model"] == chosen)
                    if send("PATCH", f"/containers/{container_id}", json={"tare_g": tare_value}):
                        st.rerun()


def page_export() -> None:
    st.header("Exportar")
    st.write("Banco pareado com uma linha por refeição, nos campos do modelo de dados e com os códigos do contrato.")
    response = _client().get("/export.csv")
    response.raise_for_status()
    st.download_button("Baixar refeicoes.csv", data=response.content, file_name="refeicoes.csv", mime="text/csv")


PAGES = {
    "Refeições": page_meals,
    "Medições": page_measurements,
    "Sessões": page_sessions,
    "Recipientes": page_containers,
    "Exportar": page_export,
}

st.sidebar.title("SuperBalança")
choice = st.sidebar.radio("Página", list(PAGES))
try:
    health = get("/health")
except httpx.HTTPError:
    st.error(f"A API não respondeu em {API}. Suba com: uv run sb plataforma api")
    st.stop()
st.sidebar.caption(f"API {API} · versão {health['versao']}")
PAGES[choice]()
