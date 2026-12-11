from datetime import date

import pandas as pd
import requests
import streamlit as st
from pypdf import PdfReader

API = "http://127.0.0.1:8000"
STATUSES = ["todo", "in_progress", "done"]

st.set_page_config(page_title="MeetingMind AI", page_icon="📝", layout="wide")


# ---------- Helpers ----------
def api_get(path):
    r = requests.get(API + path, timeout=30)
    r.raise_for_status()
    return r.json()


def read_uploaded(file):
    """Lit un .txt ou extrait le texte d'un .pdf."""
    if file.name.lower().endswith(".pdf"):
        reader = PdfReader(file)
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    return file.read().decode("utf-8", errors="ignore")


def clean(v):
    """Convertit les cellules vides / NaN en None pour l'API."""
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(v, str) and v.strip() == "":
        return None
    return v


def to_iso(d):
    d = clean(d)
    if d is None:
        return None
    return d.isoformat() if hasattr(d, "isoformat") else str(d)


# ---------- Navigation ----------
st.sidebar.title("📝 MeetingMind AI")
page = st.sidebar.radio(
    "Navigation", ["➕ Nouvelle réunion", "📋 Réunions", "✅ Tableau des tâches"]
)

try:
    api_get("/health")
    st.sidebar.success("API connectée")
except Exception:
    st.sidebar.error("API non joignable : lance uvicorn")
    st.stop()


# ---------- Page 1 : nouvelle réunion ----------
if page == "➕ Nouvelle réunion":
    st.title("➕ Analyser une nouvelle réunion")

    with st.form("new_meeting"):
        title = st.text_input("Titre de la réunion", placeholder="Réunion projet...")
        meeting_date = st.date_input("Date de la réunion", value=date.today())
        uploaded = st.file_uploader(
            "Importer une transcription (.txt ou .pdf)", type=["txt", "pdf"]
        )
        transcript = st.text_area("… ou coller la transcription ici", height=250)
        submitted = st.form_submit_button("🧠 Analyser avec l'IA", type="primary")

    if submitted:
        if uploaded is not None:
            transcript = read_uploaded(uploaded)
            if not transcript.strip():
                st.error("Aucun texte trouvé dans ce fichier. S'il s'agit d'un PDF "
                         "scanné (une image), il faut d'abord le passer en OCR.")
                st.stop()
            with st.expander(f"Texte extrait de « {uploaded.name} »"):
                st.text(transcript)

        if not title or not transcript.strip():
            st.error("Le titre et la transcription sont obligatoires.")
        else:
            with st.spinner("Analyse en cours…"):
                r = requests.post(
                    f"{API}/meetings",
                    json={"title": title, "meeting_date": meeting_date.isoformat(),
                          "transcript": transcript},
                    timeout=180,
                )
            if r.status_code != 200:
                st.error(f"Erreur {r.status_code} : {r.text}")
            else:
                res = r.json()
                st.success(f"Réunion enregistrée (id {res['meeting_id']}). "
                           "Va dans 📋 Réunions pour vérifier et valider.")
                st.subheader("Résumé")
                st.write(res["summary"])
                st.subheader("Décisions")
                for d in res["decisions"] or ["Aucune décision détectée."]:
                    st.markdown(f"- {d}")
                st.subheader("Tâches extraites")
                if res["tasks"]:
                    st.dataframe(pd.DataFrame(res["tasks"]), hide_index=True,
                                 width="stretch")
                else:
                    st.info("Aucune tâche détectée.")


# ---------- Page 2 : réunions (vérification + validation) ----------
elif page == "📋 Réunions":
    st.title("📋 Réunions")
    meetings = api_get("/meetings")
    if not meetings:
        st.info("Aucune réunion pour l'instant.")
        st.stop()

    labels = {m["id"]: f"#{m['id']} — {m['title']} ({m['meeting_date'] or 's.d.'}) "
                       f"{'✅' if m['status'] == 'validated' else '📝'}"
              for m in meetings}
    mid = st.selectbox("Choisir une réunion", list(labels), format_func=labels.get)
    m = api_get(f"/meetings/{mid}")

    if m["status"] == "validated":
        st.success("Réunion validée")
    else:
        st.warning("Brouillon : vérifie les informations puis valide")

    st.subheader("Résumé")
    st.write(m["summary"])
    st.subheader("Décisions")
    for d in m["decisions"] or [{"text": "Aucune décision."}]:
        st.markdown(f"- {d['text']}")
    with st.expander("Voir la transcription"):
        st.text(m["transcript"])

    st.subheader("Tâches (modifiables)")
    if not m["tasks"]:
        st.info("Aucune tâche.")
        st.stop()

    cols = ["id", "description", "owner", "owner_email", "deadline", "status"]
    df = pd.DataFrame(m["tasks"])[cols]
    df["deadline"] = pd.to_datetime(df["deadline"]).dt.date

    edited = st.data_editor(
        df,
        key=f"editor_{mid}",
        hide_index=True,
        width="stretch",
        column_config={
            "id": st.column_config.NumberColumn("ID", disabled=True),
            "description": st.column_config.TextColumn("Tâche", width="large"),
            "owner": st.column_config.TextColumn("Responsable"),
            "owner_email": st.column_config.TextColumn("Email"),
            "deadline": st.column_config.DateColumn("Échéance"),
            "status": st.column_config.SelectboxColumn("Statut", options=STATUSES),
        },
    )

    def save_all():
        for _, row in edited.iterrows():
            payload = {
                "description": row["description"],
                "owner": clean(row["owner"]),
                "owner_email": clean(row["owner_email"]),
                "deadline": to_iso(row["deadline"]),
                "status": clean(row["status"]) or "todo",
            }
            r = requests.put(f"{API}/tasks/{int(row['id'])}", json=payload, timeout=30)
            if r.status_code != 200:
                st.error(f"Tâche {row['id']} : {r.text}")
                return False
        return True

    c1, c2 = st.columns(2)
    if c1.button("💾 Enregistrer les corrections"):
        if save_all():
            st.success("Corrections enregistrées.")
    if c2.button("✅ Valider la réunion", type="primary"):
        if save_all():
            requests.post(f"{API}/meetings/{mid}/validate", timeout=30)
            st.success("Réunion validée !")
            st.rerun()


# ---------- Page 3 : tableau de suivi ----------
else:
    st.title("✅ Tableau de suivi des tâches")
    tasks = api_get("/tasks")
    if not tasks:
        st.info("Aucune tâche pour l'instant.")
        st.stop()

    df = pd.DataFrame(tasks)
    df["deadline"] = pd.to_datetime(df["deadline"]).dt.date
    today = date.today()
    df["en_retard"] = df.apply(
        lambda r: bool(r["deadline"] and not pd.isna(r["deadline"])
                       and r["deadline"] < today and r["status"] != "done"),
        axis=1,
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total", len(df))
    k2.metric("À faire", int((df["status"] == "todo").sum()))
    k3.metric("Terminées", int((df["status"] == "done").sum()))
    k4.metric("En retard", int(df["en_retard"].sum()))

    f1, f2 = st.columns(2)
    sel_status = f1.multiselect("Statut", STATUSES, default=STATUSES)
    owners = sorted(o for o in df["owner"].dropna().unique())
    sel_owner = f2.multiselect("Responsable", owners)

    view = df[df["status"].isin(sel_status)]
    if sel_owner:
        view = view[view["owner"].isin(sel_owner)]

    st.dataframe(
        view[["meeting_title", "description", "owner", "deadline", "status", "en_retard"]],
        hide_index=True,
        width="stretch",
        column_config={
            "meeting_title": "Réunion",
            "description": "Tâche",
            "owner": "Responsable",
            "deadline": "Échéance",
            "status": "Statut",
            "en_retard": st.column_config.CheckboxColumn("⚠️ Retard"),
        },
    )
