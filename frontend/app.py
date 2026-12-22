"""MeetingMind AI — interface Streamlit (connexion JWT + FastAPI)."""
import html
import json
from datetime import date

import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from pypdf import PdfReader

API_URL = "http://127.0.0.1:8000"
TIMEOUT = 10            # secondes pour les appels simples
TIMEOUT_LLM = 180       # l'analyse IA peut être plus longue
STATUSES = ["todo", "in_progress", "done"]
STATUS_LABELS = {"todo": "📝 À faire", "in_progress": "⏳ En cours", "done": "✅ Terminé"}
ASSIGN_LABELS = {
    "auto": "✅ Auto",
    "manual": "✋ Manuelle",
    "ambiguous": "⚠️ Ambigu",
    "unknown": "❓ Inconnu",
    "none": "— Aucun",
}
STATUS_COLORS = {"📝 À faire": "#F59E0B", "⏳ En cours": "#6366F1", "✅ Terminé": "#10B981"}

EXAMPLE = (
    "Rihab: Salam, on commence. On doit choisir le LLM. "
    "Taha: Je propose Groq, c'est gratuit et rapide. "
    "Rihab: D'accord, on part sur Groq. Taha, tu peux préparer les 15 transcriptions "
    "de test avant vendredi prochain ? Taha: Wakha, pas de problème. "
    "Rihab: Moi je m'occupe de l'interface Streamlit. "
    "Il faudra aussi écrire le rapport, on verra qui plus tard."
)

st.set_page_config(page_title="MeetingMind AI", page_icon="📝", layout="wide")

st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem; max-width: 1250px;}
    .mm-hero {background: linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%);
              color: #FFFFFF; padding: 1.4rem 1.8rem; border-radius: 16px;
              margin-bottom: 1.4rem;}
    .mm-hero h1 {color: #FFFFFF; font-size: 1.8rem; margin: 0 0 .3rem 0; padding: 0;}
    .mm-hero p {color: rgba(255,255,255,.88); margin: 0; font-size: 1rem;}
    .mm-card {background: #FFFFFF; border: 1px solid #E5E7EB; border-radius: 14px;
              padding: 1rem 1.2rem; margin-bottom: .8rem; line-height: 1.6;
              box-shadow: 0 1px 2px rgba(16,24,40,.05);}
    .mm-card h4 {margin: 0 0 .4rem 0; font-size: .95rem; color: #4F46E5;}
    .mm-badge {display: inline-block; padding: 2px 12px; border-radius: 999px;
               font-size: .8rem; font-weight: 600; vertical-align: middle;}
    .mm-ok {background: #DCFCE7; color: #166534;}
    .mm-draft {background: #FEF3C7; color: #92400E;}
    .mm-admin {background: #EDE9FE; color: #5B21B6;}
    .mm-membre {background: #E0F2FE; color: #075985;}
    div[data-testid="stMetric"] {background: #FFFFFF; border: 1px solid #E5E7EB;
              border-radius: 14px; padding: .9rem 1rem;
              box-shadow: 0 1px 2px rgba(16,24,40,.05);}
    .stButton > button {border-radius: 10px; font-weight: 600;}
    .mm-footer {color: #9CA3AF; font-size: .8rem; text-align: center; margin-top: 2.5rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------- État de session (jeton JWT + utilisateur) ----------
for key in ("token", "user", "flash"):
    if key not in st.session_state:
        st.session_state[key] = None


# ---------- Composants visuels ----------
def hero(title, subtitle):
    st.markdown(f'<div class="mm-hero"><h1>{title}</h1><p>{subtitle}</p></div>',
                unsafe_allow_html=True)


def card(body_html, title=None):
    head = f"<h4>{title}</h4>" if title else ""
    st.markdown(f'<div class="mm-card">{head}{body_html}</div>', unsafe_allow_html=True)


def badge(text, kind):
    return f'<span class="mm-badge mm-{kind}">{text}</span>'


def footer():
    st.markdown('<div class="mm-footer">MeetingMind AI · FastAPI · Streamlit · '
                'PostgreSQL · n8n</div>', unsafe_allow_html=True)


# ---------- Appels à l'API ----------
def logout(message=None):
    st.session_state.token = None
    st.session_state.user = None
    st.session_state.flash = message


def api_request(method, endpoint, timeout=TIMEOUT, **kwargs):
    """Appelle FastAPI en ajoutant le jeton JWT ; gère les erreurs réseau et 401."""
    headers = kwargs.pop("headers", {})
    if st.session_state.token:
        headers["Authorization"] = f"Bearer {st.session_state.token}"
    try:
        r = requests.request(method, API_URL + endpoint, headers=headers,
                             timeout=timeout, **kwargs)
    except requests.exceptions.RequestException:
        st.error("🔌 Impossible de joindre l'API. Vérifie que uvicorn est lancé.")
        st.stop()
    if r.status_code == 401 and st.session_state.token:
        logout("Ta session a expiré, reconnecte-toi.")
        st.rerun()
    return r


def error_detail(r):
    """Transforme la réponse d'erreur de FastAPI en message lisible."""
    try:
        detail = r.json().get("detail")
    except ValueError:
        return f"Erreur {r.status_code}"
    if isinstance(detail, list):  # erreurs de validation 422
        return " ; ".join(f"{e.get('loc', ['', ''])[-1]} : {e.get('msg', '')}" for e in detail)
    return detail or f"Erreur {r.status_code}"


# ---------- Utilitaires ----------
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


def assignment_caption(tasks):
    """Petit résumé : combien de tâches sont reliées à un compte."""
    if not tasks:
        return
    n = len(tasks)
    linked = sum(1 for t in tasks if t.get("owner_email"))
    to_check = sum(1 for t in tasks if t.get("assignment") in ("ambiguous", "unknown"))
    msg = f"🔗 {linked}/{n} tâche(s) reliée(s) à un compte"
    if to_check:
        msg += f" · ⚠️ {to_check} à affecter à la main (nom ambigu ou inconnu)"
    st.caption(msg)


def is_admin():
    return (st.session_state.user or {}).get("role") == "admin"


# ======================================================================
#  Page de connexion / inscription
# ======================================================================
def page_login():
    _, center, _ = st.columns([1, 1.5, 1])
    with center:
        st.markdown(
            '<div class="mm-hero" style="text-align:center">'
            "<h1>📝 MeetingMind AI</h1>"
            "<p>Transformez vos réunions en comptes rendus et en tâches suivies.</p>"
            "</div>",
            unsafe_allow_html=True,
        )
        if st.session_state.flash:
            st.warning(st.session_state.flash)
            st.session_state.flash = None

        tab_login, tab_register = st.tabs(["🔐 Connexion", "✨ Créer un compte"])

        with tab_login:
            with st.form("login_form"):
                email = st.text_input("Email", placeholder="nom@exemple.com")
                password = st.text_input("Mot de passe", type="password")
                submitted = st.form_submit_button("Se connecter", type="primary")
            if submitted:
                if not email or not password:
                    st.error("Renseigne ton email et ton mot de passe.")
                else:
                    r = api_request("POST", "/auth/login",
                                    data={"username": email, "password": password})
                    if r.status_code == 200:
                        st.session_state.token = r.json()["access_token"]
                        st.session_state.user = api_request("GET", "/auth/me").json()
                        st.rerun()
                    else:
                        st.error(error_detail(r))

        with tab_register:
            with st.form("register_form"):
                name = st.text_input("Nom complet")
                email_r = st.text_input("Email", key="reg_email")
                pw1 = st.text_input("Mot de passe (8 caractères min.)", type="password")
                pw2 = st.text_input("Confirmer le mot de passe", type="password")
                submitted_r = st.form_submit_button("Créer mon compte", type="primary")
            if submitted_r:
                if pw1 != pw2:
                    st.error("Les deux mots de passe ne sont pas identiques.")
                elif len(pw1) < 8:
                    st.error("Le mot de passe doit contenir au moins 8 caractères.")
                else:
                    r = api_request("POST", "/auth/register",
                                    json={"name": name, "email": email_r, "password": pw1})
                    if r.status_code == 201:
                        st.success("Compte créé ✅ Tu peux maintenant te connecter.")
                    else:
                        st.error(error_detail(r))
    footer()


# ======================================================================
#  Tableau de bord
# ======================================================================
def page_dashboard():
    user = st.session_state.user
    hero(f"👋 Bonjour {html.escape(user['name'])}",
         "Vue d'ensemble de vos réunions et du suivi des tâches")

    s = api_request("GET", "/stats").json()
    m, t = s["meetings"], s["tasks"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Réunions", m["total"], f"{m['validated']} validées", delta_color="off")
    c2.metric("Tâches", t["total"])
    c3.metric("Terminées", t["done"])
    c4.metric("En retard", t["overdue"])

    if t["total"] == 0:
        st.info("Aucune tâche pour l'instant : analyse une première réunion "
                "dans **➕ Nouvelle réunion**.")
        return

    left, right = st.columns(2)
    with left:
        st.subheader("Répartition des tâches")
        df_status = pd.DataFrame({"Statut": [STATUS_LABELS[k] for k in STATUSES],
                                  "Nombre": [t[k] for k in STATUSES]})
        fig = px.pie(df_status, names="Statut", values="Nombre", hole=0.55,
                     color="Statut", color_discrete_map=STATUS_COLORS)
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10),
                          legend=dict(orientation="h", y=-0.1))
        st.plotly_chart(fig)
    with right:
        st.subheader("Charge par responsable")
        df_owner = pd.DataFrame(s["by_owner"]).rename(
            columns={"owner": "Responsable", "n": "Tâches"})
        fig2 = px.bar(df_owner, x="Tâches", y="Responsable", orientation="h",
                      color_discrete_sequence=["#4F46E5"])
        fig2.update_layout(margin=dict(t=10, b=10, l=10, r=10),
                           yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig2)

    st.subheader("🔎 Qualité de l'extraction IA")
    q1, q2, q3 = st.columns(3)
    q1.metric("Tâches sans responsable", f"{t['no_owner'] / t['total']:.0%}")
    q2.metric("Tâches sans échéance", f"{t['no_deadline'] / t['total']:.0%}")
    lat = m["avg_latency_ms"]
    q3.metric("Temps moyen d'analyse", f"{lat / 1000:.1f} s" if lat else "—")
    st.caption("Un champ vide n'est pas une erreur : l'IA le laisse vide quand "
               "l'information n'est pas dans la transcription, au lieu de l'inventer.")


# ======================================================================
#  Nouvelle réunion
# ======================================================================
def page_new_meeting():
    hero("➕ Nouvelle réunion",
         "Importez une transcription (.txt ou .pdf) : l'IA en extrait le résumé, "
         "les décisions et les tâches")

    if st.button("📄 Charger un exemple"):
        st.session_state["new_title"] = "Réunion projet MeetingMind"
        st.session_state["new_transcript"] = EXAMPLE

    with st.form("new_meeting"):
        c1, c2 = st.columns([2, 1])
        title = c1.text_input("Titre de la réunion", key="new_title",
                              placeholder="Réunion projet…")
        meeting_date = c2.date_input("Date de la réunion", value=date.today())
        uploaded = st.file_uploader("Importer une transcription (.txt ou .pdf)",
                                    type=["txt", "pdf"])
        transcript = st.text_area("… ou coller la transcription ici",
                                  key="new_transcript", height=220)
        submitted = st.form_submit_button("🧠 Analyser avec l'IA", type="primary")

    if not submitted:
        return

    if uploaded is not None:
        transcript = read_uploaded(uploaded)
        if not transcript.strip():
            st.error("Aucun texte trouvé dans ce fichier. S'il s'agit d'un PDF scanné "
                     "(une image), il faut d'abord le passer en OCR.")
            return
        with st.expander(f"Texte extrait de « {uploaded.name} »"):
            st.text(transcript)

    if not title or not transcript.strip():
        st.error("Le titre et la transcription sont obligatoires.")
        return

    with st.spinner("Analyse en cours…"):
        r = api_request("POST", "/meetings", timeout=TIMEOUT_LLM,
                        json={"title": title, "meeting_date": meeting_date.isoformat(),
                              "transcript": transcript})
    if r.status_code != 201:
        st.error(error_detail(r))
        return

    res = r.json()
    next_step = ("Va dans **📋 Réunions** pour vérifier et valider." if is_admin()
                 else "Un administrateur va vérifier puis valider cette réunion.")
    st.success(f"Réunion #{res['meeting_id']} enregistrée — modèle `{res['model']}`, "
               f"analyse en {res['latency_ms'] / 1000:.1f} s. {next_step}")

    left, right = st.columns(2)
    with left:
        card(html.escape(res["summary"]), "📄 Résumé")
        if res["decisions"]:
            card("<br>".join(f"• {html.escape(d)}" for d in res["decisions"]), "✅ Décisions")
        else:
            st.info("Aucune décision détectée.")
    with right:
        st.markdown("**📋 Tâches extraites**")
        if res["tasks"]:
            df_new = pd.DataFrame(res["tasks"])
            df_new["assignment"] = df_new["assignment"].map(ASSIGN_LABELS)
            st.dataframe(df_new[["description", "owner", "owner_email", "deadline", "assignment"]],
                         hide_index=True, width="stretch",
                         column_config={"description": "Tâche", "owner": "Responsable",
                                        "owner_email": "Compte", "deadline": "Échéance",
                                        "assignment": "Affectation"})
            assignment_caption(res["tasks"])
        else:
            st.info("Aucune tâche détectée.")


# ======================================================================
#  Réunions : consultation, correction, validation
# ======================================================================
def page_meetings():
    hero("📋 Réunions", "Vérifiez, corrigez puis validez les informations extraites par l'IA")

    meetings = api_request("GET", "/meetings").json()
    if not meetings:
        st.info("Aucune réunion pour l'instant.")
        return

    c1, c2 = st.columns([2, 1])
    search = c1.text_input("🔍 Rechercher", placeholder="Titre de la réunion…")
    status_filter = c2.selectbox("Statut", ["Toutes", "📝 Brouillons", "✅ Validées"])

    filtered = [m for m in meetings if search.lower() in m["title"].lower()]
    if status_filter == "📝 Brouillons":
        filtered = [m for m in filtered if m["status"] != "validated"]
    elif status_filter == "✅ Validées":
        filtered = [m for m in filtered if m["status"] == "validated"]
    if not filtered:
        st.warning("Aucune réunion ne correspond aux filtres.")
        return

    labels = {m["id"]: f"#{m['id']} — {m['title']} ({m['meeting_date'] or 's.d.'})"
              for m in filtered}
    mid = st.selectbox("Réunion", list(labels), format_func=labels.get)
    m = api_request("GET", f"/meetings/{mid}").json()

    status_badge = (badge("✅ Validée", "ok") if m["status"] == "validated"
                    else badge("📝 Brouillon", "draft"))
    st.markdown(f"### {html.escape(m['title'])} &nbsp; {status_badge}", unsafe_allow_html=True)
    lat = m.get("latency_ms")
    st.caption(f"📅 {m['meeting_date'] or 'Date non précisée'} · "
               f"🤖 {m.get('model') or '—'} · "
               f"⏱️ {f'{lat / 1000:.1f} s' if lat else '—'}")

    tab1, tab2, tab3 = st.tabs(["📄 Résumé & décisions", "📋 Tâches", "🗒️ Transcription"])

    with tab1:
        card(html.escape(m["summary"] or ""), "Résumé")
        if m["decisions"]:
            card("<br>".join(f"• {html.escape(d['text'])}" for d in m["decisions"]),
                 "Décisions")
        else:
            st.info("Aucune décision.")

    with tab3:
        st.text(m["transcript"])

    with tab2:
        if not m["tasks"]:
            st.info("Aucune tâche.")
        else:
            assignment_caption(m["tasks"])
            cols = ["id", "description", "owner", "owner_email", "deadline", "status", "assignment"]
            df = pd.DataFrame(m["tasks"])
            if "assignment" not in df:
                df["assignment"] = "none"
            df = df[cols]
            df["deadline"] = pd.to_datetime(df["deadline"]).dt.date
            df["assignment"] = df["assignment"].fillna("none").map(ASSIGN_LABELS)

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
                    "status": st.column_config.SelectboxColumn(
                        "Statut", options=STATUSES,
                        format_func=lambda s: STATUS_LABELS.get(s, s)),
                    "assignment": st.column_config.TextColumn(
                        "Affectation", disabled=True,
                        help="Auto = relié à un compte par son nom. Laisse l'email vide "
                             "et corrige le nom pour relancer l'affectation automatique."),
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
                    r = api_request("PUT", f"/tasks/{int(row['id'])}", json=payload)
                    if r.status_code != 200:
                        st.error(f"Tâche {row['id']} : {error_detail(r)}")
                        return False
                return True

            b1, b2 = st.columns(2)
            if b1.button("💾 Enregistrer les corrections"):
                if save_all():
                    st.success("Corrections enregistrées.")
            if b2.button("✅ Valider la réunion", type="primary"):
                if save_all():
                    r = api_request("POST", f"/meetings/{mid}/validate")
                    if r.json().get("notified"):
                        st.toast("Réunion validée ✅ — emails envoyés via n8n 📧")
                    else:
                        st.toast("Réunion validée ✅ (n8n injoignable : aucun email envoyé)")
                    st.rerun()

    st.divider()
    e1, e2 = st.columns(2)
    with e1:
        st.download_button(
            "⬇️ Exporter la réunion (JSON)",
            data=json.dumps(m, ensure_ascii=False, indent=2, default=str),
            file_name=f"reunion_{mid}.json",
            mime="application/json",
        )
    with e2:
        if is_admin():
            with st.expander("🗑️ Supprimer cette réunion"):
                confirm = st.checkbox("Je confirme la suppression définitive",
                                      key=f"confirm_{mid}")
                if st.button("Supprimer", disabled=not confirm, key=f"del_{mid}"):
                    r = api_request("DELETE", f"/meetings/{mid}")
                    if r.status_code == 200:
                        st.toast("Réunion supprimée")
                        st.rerun()
                    else:
                        st.error(error_detail(r))


# ======================================================================
#  Suivi des tâches
# ======================================================================
def page_tasks():
    hero("✅ Suivi des tâches", "Toutes les actions décidées en réunion, au même endroit")

    tasks = api_request("GET", "/tasks").json()
    if not tasks:
        st.info("Aucune tâche pour l'instant.")
        return

    df = pd.DataFrame(tasks)
    df["deadline"] = pd.to_datetime(df["deadline"]).dt.date
    today = date.today()
    df["en_retard"] = df.apply(
        lambda r: bool(r["deadline"] and not pd.isna(r["deadline"])
                       and r["deadline"] < today and r["status"] != "done"),
        axis=1,
    )
    df["statut"] = df["status"].map(STATUS_LABELS)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total", len(df))
    k2.metric("À faire", int((df["status"] == "todo").sum()))
    k3.metric("Terminées", int((df["status"] == "done").sum()))
    k4.metric("En retard", int(df["en_retard"].sum()))

    with st.container(border=True):
        f1, f2, f3 = st.columns([2, 2, 1])
        sel_status = f1.multiselect("Statut", STATUSES, default=STATUSES,
                                    format_func=STATUS_LABELS.get)
        owners = sorted(o for o in df["owner"].dropna().unique())
        sel_owner = f2.multiselect("Responsable", owners)
        only_late = f3.toggle("Seulement en retard")

    view = df[df["status"].isin(sel_status)]
    if sel_owner:
        view = view[view["owner"].isin(sel_owner)]
    if only_late:
        view = view[view["en_retard"]]

    st.dataframe(
        view[["meeting_title", "description", "owner", "deadline", "statut", "en_retard"]],
        hide_index=True,
        width="stretch",
        column_config={
            "meeting_title": "Réunion",
            "description": st.column_config.TextColumn("Tâche", width="large"),
            "owner": "Responsable",
            "deadline": st.column_config.DateColumn("Échéance"),
            "statut": "Statut",
            "en_retard": st.column_config.CheckboxColumn("⚠️ Retard"),
        },
    )
    st.download_button(
        "⬇️ Exporter les tâches (CSV)",
        data=view.drop(columns=["status"]).to_csv(index=False).encode("utf-8-sig"),
        file_name="taches_meetingmind.csv",
        mime="text/csv",
    )



# ======================================================================
#  ESPACE MEMBRE
# ======================================================================
def load_my_tasks():
    tasks = api_request("GET", "/tasks/me").json()
    df = pd.DataFrame(tasks)
    if df.empty:
        return df
    df["deadline"] = pd.to_datetime(df["deadline"]).dt.date
    today = date.today()
    df["en_retard"] = df.apply(
        lambda r: bool(r["deadline"] and not pd.isna(r["deadline"])
                       and r["deadline"] < today and r["status"] != "done"),
        axis=1,
    )
    return df


def page_my_space():
    user = st.session_state.user
    first_name = user["name"].split()[0]
    hero(f"👋 Bonjour {html.escape(first_name)}", "Voici les tâches qui t'ont été attribuées en réunion")

    df = load_my_tasks()
    if df.empty:
        st.info("Aucune tâche ne t'est attribuée pour l'instant.")
        card(f"Les tâches sont reliées à ton compte grâce à ton <b>prénom</b> "
             f"(« {html.escape(first_name)} ») ou à ton <b>email</b>. "
             "Si une tâche porte un autre nom, demande à un administrateur "
             "d'ajouter ton email sur la tâche.", "💡 Comment ça marche ?")
        return

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Mes tâches", len(df))
    k2.metric("À faire", int((df["status"] == "todo").sum()))
    k3.metric("Terminées", int((df["status"] == "done").sum()))
    k4.metric("En retard", int(df["en_retard"].sum()))

    done_ratio = (df["status"] == "done").mean()
    st.progress(float(done_ratio), text=f"Progression : {done_ratio:.0%} de tes tâches terminées")

    st.subheader("⏰ Prochaines échéances")
    upcoming = df[df["status"] != "done"].sort_values("deadline", na_position="last").head(5)
    if upcoming.empty:
        st.success("Bravo, toutes tes tâches sont terminées 🎉")
    for _, t in upcoming.iterrows():
        late = badge("En retard", "draft") if t["en_retard"] else ""
        due = t["deadline"].strftime("%d/%m/%Y") if not pd.isna(t["deadline"]) else "Sans échéance"
        card(f"<b>{html.escape(t['description'])}</b> &nbsp;{late}<br>"
             f"<span style='color:#6B7280;font-size:.85rem'>📅 {due} · "
             f"📋 {html.escape(t['meeting_title'])} · {STATUS_LABELS.get(t['status'], t['status'])}</span>")


def page_my_tasks():
    hero("✅ Mes tâches", "Mets à jour l'avancement de tes tâches")

    df = load_my_tasks()
    if df.empty:
        st.info("Aucune tâche ne t'est attribuée pour l'instant.")
        return

    hide_done = st.toggle("Masquer les tâches terminées")
    view = df[df["status"] != "done"] if hide_done else df

    edited = st.data_editor(
        view[["id", "description", "meeting_title", "deadline", "en_retard", "status"]],
        key="my_tasks_editor",
        hide_index=True,
        width="stretch",
        disabled=["id", "description", "meeting_title", "deadline", "en_retard"],
        column_config={
            "id": st.column_config.NumberColumn("ID"),
            "description": st.column_config.TextColumn("Tâche", width="large"),
            "meeting_title": "Réunion",
            "deadline": st.column_config.DateColumn("Échéance"),
            "en_retard": st.column_config.CheckboxColumn("⚠️ Retard"),
            "status": st.column_config.SelectboxColumn(
                "Statut", options=STATUSES, format_func=lambda s: STATUS_LABELS.get(s, s)),
        },
    )

    if st.button("💾 Enregistrer", type="primary"):
        before = dict(zip(view["id"], view["status"]))
        changed = 0
        for _, row in edited.iterrows():
            if row["status"] != before.get(row["id"]):
                r = api_request("PATCH", f"/tasks/{int(row['id'])}/status",
                                json={"status": row["status"]})
                if r.status_code != 200:
                    st.error(f"Tâche {row['id']} : {error_detail(r)}")
                    return
                changed += 1
        if changed:
            st.toast(f"{changed} tâche(s) mise(s) à jour ✅")
            st.rerun()
        else:
            st.info("Aucune modification à enregistrer.")


# ======================================================================
#  ADMIN : gestion des utilisateurs
# ======================================================================
def page_users():
    hero("👥 Utilisateurs", "Gère les comptes et les rôles")

    users = api_request("GET", "/users").json()
    df = pd.DataFrame(users)
    df["role"] = df["role"].map({"admin": "🛡️ Admin", "membre": "👤 Membre"})

    k1, k2 = st.columns(2)
    k1.metric("Comptes", len(users))
    k2.metric("Administrateurs", sum(u["role"] == "admin" for u in users))

    st.dataframe(df, hide_index=True, width="stretch",
                 column_config={"id": "ID", "name": "Nom", "email": "Email", "role": "Rôle"})

    with st.container(border=True):
        st.markdown("**Changer le rôle d'un utilisateur**")
        labels = {u["id"]: f"{u['name']} ({u['email']})" for u in users}
        c1, c2, c3 = st.columns([3, 2, 1])
        uid = c1.selectbox("Utilisateur", list(labels), format_func=labels.get)
        current = next(u["role"] for u in users if u["id"] == uid)
        role = c2.selectbox("Rôle", ["membre", "admin"],
                            index=0 if current == "membre" else 1,
                            format_func=lambda r: "👤 Membre" if r == "membre" else "🛡️ Admin")
        c3.write("")
        if c3.button("Appliquer", type="primary"):
            r = api_request("PATCH", f"/users/{uid}/role", json={"role": role})
            if r.status_code == 200:
                st.toast("Rôle mis à jour ✅")
                st.rerun()
            else:
                st.error(error_detail(r))

# ======================================================================
#  Routage
# ======================================================================
if not st.session_state.token:
    page_login()
    st.stop()

if is_admin():
    PAGES = {
        "🏠 Tableau de bord": page_dashboard,
        "➕ Nouvelle réunion": page_new_meeting,
        "📋 Réunions": page_meetings,
        "✅ Tâches": page_tasks,
        "👥 Utilisateurs": page_users,
    }
else:
    PAGES = {
        "🏠 Mon espace": page_my_space,
        "➕ Nouvelle réunion": page_new_meeting,
        "✅ Mes tâches": page_my_tasks,
    }

user = st.session_state.user
with st.sidebar:
    st.markdown("## 📝 MeetingMind AI")
    role_badge = badge("Admin", "admin") if is_admin() else badge("Membre", "membre")
    card(f"<b>{html.escape(user['name'])}</b> &nbsp;{role_badge}<br>"
         f"<span style='color:#6B7280;font-size:.85rem'>{html.escape(user['email'])}</span>")
    page = st.selectbox("Navigation", list(PAGES))
    st.divider()
    if st.button("🚪 Se déconnecter"):
        logout()
        st.rerun()

PAGES[page]()
footer()
