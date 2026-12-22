"""MeetingMind — interface Streamlit (connexion JWT + FastAPI)."""
import html
import json
from datetime import date

import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from pypdf import PdfReader

try:
    from streamlit_option_menu import option_menu
except ImportError:  # repli si le paquet n'est pas installé
    option_menu = None

API_URL = "http://127.0.0.1:8000"
TIMEOUT = 10
TIMEOUT_LLM = 180

STATUSES = ["todo", "in_progress", "done"]
STATUS_LABELS = {"todo": "À faire", "in_progress": "En cours", "done": "Terminé"}
STATUS_COLORS = {"À faire": "#F59E0B", "En cours": "#3B82F6", "Terminé": "#10B981"}
ASSIGN_LABELS = {"auto": "Auto", "manual": "Manuelle", "ambiguous": "Ambigu",
                 "unknown": "Inconnu", "none": "—"}

PRIMARY = "#2563EB"
MUTED = "#64748B"
AMBER, BLUE, GREEN, RED, SLATE = "#F59E0B", "#2563EB", "#10B981", "#EF4444", "#64748B"

EXAMPLE = (
    "Rihab: Salam, on commence. On doit choisir le LLM. "
    "Taha: Je propose Groq, c'est gratuit et rapide. "
    "Rihab: D'accord, on part sur Groq. Taha, tu peux préparer les 15 transcriptions "
    "de test avant vendredi prochain ? Taha: Wakha, pas de problème. "
    "Rihab: Moi je m'occupe de l'interface Streamlit. "
    "Il faudra aussi écrire le rapport, on verra qui plus tard."
)

st.set_page_config(page_title="MeetingMind", page_icon="◆", layout="wide")

st.markdown(
    """
    <style>
    header[data-testid="stHeader"] {background: transparent;}
    .block-container {padding-top: 3rem; padding-bottom: 2rem; max-width: 1200px;}
    h1, h2, h3 {letter-spacing: -0.02em;}
    .mm-title {font-size: 1.75rem !important; font-weight: 700; color: #0F172A; margin: 0; line-height: 1.25;}
    .mm-sub {color: #64748B; font-size: .93rem; margin: .25rem 0 1.5rem 0;}
    .mm-section {font-size: .74rem; font-weight: 600; color: #64748B; text-transform: uppercase;
                 letter-spacing: .08em; margin: 1.6rem 0 .6rem 0;}
    .mm-box {border: 1px solid #E2E8F0; border-radius: .6rem; padding: 1rem 1.2rem;
             margin-bottom: .8rem; line-height: 1.65; background: #FFFFFF;
             box-shadow: 0 1px 2px rgba(15,23,42,.04);}
    .mm-box-title {font-size: .72rem; font-weight: 600; color: #64748B; text-transform: uppercase;
                   letter-spacing: .08em; margin-bottom: .4rem;}
    .mm-muted {color: #64748B; font-size: .86rem;}
    .mm-badge {display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .74rem;
               font-weight: 600; vertical-align: middle;}
    .mm-badge-ok {background: #DCFCE7; color: #15803D;}
    .mm-badge-draft {background: #FEF3C7; color: #B45309;}
    .mm-badge-late {background: #FEE2E2; color: #B91C1C;}
    .mm-badge-neutral {background: #E2E8F0; color: #334155;}
    .mm-badge-dark {background: #1E293B; color: #93C5FD;}
    /* Cartes indicateurs */
    .mm-kpi {background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: .7rem;
             padding: 1rem 1.15rem .9rem 1.15rem; box-shadow: 0 1px 2px rgba(15,23,42,.04);
             position: relative; overflow: hidden; height: 100%;}
    .mm-kpi::before {content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px;
                     background: var(--accent);}
    .mm-kpi-label {font-size: .78rem; font-weight: 500; color: #64748B; margin-bottom: .35rem;}
    .mm-kpi-value {font-size: 1.85rem; font-weight: 700; color: #0F172A; line-height: 1.1;}
    .mm-kpi-sub {font-size: .76rem; color: #64748B; margin-top: .3rem;}
    div[data-testid="stMetric"] {border: 1px solid #E2E8F0; border-radius: .7rem;
                                 padding: .8rem 1rem; background: #FFFFFF;}
    /* Barre latérale */
    section[data-testid="stSidebar"] {border-right: 1px solid #1E293B;}
    .mm-brand {font-weight: 700; font-size: 1.3rem !important; color: #FFFFFF; letter-spacing: -0.02em; margin: 0;}
    .mm-brand span {color: #60A5FA;}
    .mm-brand-sub {font-size: .74rem; color: #94A3B8; margin: .1rem 0 1.2rem 0;}
    .mm-user-name {font-weight: 600; color: #F1F5F9;}
    .mm-user-mail {color: #94A3B8; font-size: .82rem; margin-bottom: .5rem;}
    .mm-footer {color: #94A3B8; font-size: .75rem; text-align: center; margin-top: 3rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

for key in ("token", "user", "flash"):
    if key not in st.session_state:
        st.session_state[key] = None


# ---------------------------------------------------------------- UI helpers
def page_header(title, subtitle=""):
    st.markdown(f'<div class="mm-title">{title}</div><div class="mm-sub">{subtitle}</div>',
                unsafe_allow_html=True)


def section(label):
    st.markdown(f'<div class="mm-section">{label}</div>', unsafe_allow_html=True)


def box(body_html, title=None):
    head = f'<div class="mm-box-title">{title}</div>' if title else ""
    st.markdown(f'<div class="mm-box">{head}{body_html}</div>', unsafe_allow_html=True)


def badge(text, kind="neutral"):
    return f'<span class="mm-badge mm-badge-{kind}">{text}</span>'


def kpis(items):
    """items : liste de (libellé, valeur, sous-texte, couleur)."""
    cols = st.columns(len(items))
    for col, (label, value, sub, color) in zip(cols, items):
        col.markdown(
            f'<div class="mm-kpi" style="--accent:{color}"><div class="mm-kpi-label">{label}</div>'
            f'<div class="mm-kpi-value">{value}</div><div class="mm-kpi-sub">{sub or "&nbsp;"}</div></div>',
            unsafe_allow_html=True,
        )


PLOT_CONFIG = {"displayModeBar": False}


def footer():
    st.markdown('<div class="mm-footer">MeetingMind · FastAPI · Streamlit · PostgreSQL · n8n</div>',
                unsafe_allow_html=True)


def style_fig(fig):
    fig.update_layout(template="plotly_white", font=dict(family="Inter", size=12, color="#334155"),
                      margin=dict(t=10, b=10, l=10, r=10), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", showlegend=True, height=320)
    return fig


# ---------------------------------------------------------------- API
def logout(message=None):
    st.session_state.token = None
    st.session_state.user = None
    st.session_state.flash = message


def api_request(method, endpoint, timeout=TIMEOUT, **kwargs):
    """Appelle FastAPI avec le jeton JWT ; gère les erreurs réseau et 401."""
    headers = kwargs.pop("headers", {})
    if st.session_state.token:
        headers["Authorization"] = f"Bearer {st.session_state.token}"
    try:
        r = requests.request(method, API_URL + endpoint, headers=headers,
                             timeout=timeout, **kwargs)
    except requests.exceptions.RequestException:
        st.error("Impossible de joindre l'API. Vérifiez que le serveur FastAPI est lancé.")
        st.stop()
    if r.status_code == 401 and st.session_state.token:
        logout("Votre session a expiré. Veuillez vous reconnecter.")
        st.rerun()
    return r


def error_detail(r):
    try:
        detail = r.json().get("detail")
    except ValueError:
        return f"Erreur {r.status_code}"
    if isinstance(detail, list):
        return " ; ".join(f"{e.get('loc', ['', ''])[-1]} : {e.get('msg', '')}" for e in detail)
    return detail or f"Erreur {r.status_code}"


# ---------------------------------------------------------------- utils
def read_uploaded(file):
    if file.name.lower().endswith(".pdf"):
        reader = PdfReader(file)
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    return file.read().decode("utf-8", errors="ignore")


def clean(v):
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


def is_admin():
    return (st.session_state.user or {}).get("role") == "admin"


def assignment_caption(tasks):
    if not tasks:
        return
    n = len(tasks)
    linked = sum(1 for t in tasks if t.get("owner_email"))
    to_check = sum(1 for t in tasks if t.get("assignment") in ("ambiguous", "unknown"))
    msg = f"{linked} tâche(s) sur {n} reliée(s) à un compte"
    if to_check:
        msg += f" · {to_check} à affecter manuellement"
    st.caption(msg)


def add_late_flag(df):
    df["deadline"] = pd.to_datetime(df["deadline"]).dt.date
    today = date.today()
    df["en_retard"] = df.apply(
        lambda r: bool(r["deadline"] and not pd.isna(r["deadline"])
                       and r["deadline"] < today and r["status"] != "done"),
        axis=1,
    )
    return df


# ================================================================ Connexion
def page_login():
    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        st.markdown("<div style='height:3rem'></div>", unsafe_allow_html=True)
        st.markdown('<p class="mm-brand" style="font-size:1.8rem;color:#0F172A">Meeting<span style="color:#2563EB">Mind</span></p>',
                    unsafe_allow_html=True)
        st.markdown('<p class="mm-sub">Comptes rendus de réunion et suivi des tâches.</p>',
                    unsafe_allow_html=True)
        if st.session_state.flash:
            st.warning(st.session_state.flash)
            st.session_state.flash = None

        # Sélecteur piloté par le code (contrairement à st.tabs)
        # (un widget déjà affiché ne peut pas être modifié : on applique la bascule
        # au rendu suivant, avant de recréer le sélecteur)
        if st.session_state.pop("goto_login", False) or "auth_mode" not in st.session_state:
            st.session_state.auth_mode = "Connexion"
        mode = st.segmented_control("Mode", ["Connexion", "Créer un compte"],
                                    key="auth_mode", label_visibility="collapsed")
        if mode is None:  # clic sur l'option déjà active : on la garde
            mode = "Connexion"

        if st.session_state.get("register_ok"):
            st.success("Compte créé. Connectez-vous avec votre mot de passe.")
            st.session_state.register_ok = False

        if mode == "Connexion":
            with st.form("login_form"):
                email = st.text_input("Email", key="login_email", placeholder="nom@exemple.com")
                password = st.text_input("Mot de passe", type="password")
                submitted = st.form_submit_button("Se connecter", type="primary")
            if submitted:
                if not email or not password:
                    st.error("Renseignez votre email et votre mot de passe.")
                else:
                    r = api_request("POST", "/auth/login",
                                    data={"username": email, "password": password})
                    if r.status_code == 200:
                        st.session_state.token = r.json()["access_token"]
                        st.session_state.user = api_request("GET", "/auth/me").json()
                        st.rerun()
                    else:
                        st.error(error_detail(r))
        else:
            with st.form("register_form"):
                name = st.text_input("Nom complet")
                email_r = st.text_input("Email", key="reg_email")
                pw1 = st.text_input("Mot de passe (8 caractères minimum)", type="password")
                pw2 = st.text_input("Confirmer le mot de passe", type="password")
                submitted_r = st.form_submit_button("Créer le compte", type="primary")
            if submitted_r:
                if pw1 != pw2:
                    st.error("Les mots de passe ne correspondent pas.")
                elif len(pw1) < 8:
                    st.error("Le mot de passe doit contenir au moins 8 caractères.")
                else:
                    r = api_request("POST", "/auth/register",
                                    json={"name": name, "email": email_r, "password": pw1})
                    if r.status_code == 201:
                        # Redirection vers la connexion, email pré-rempli
                        st.session_state.goto_login = True
                        st.session_state.login_email = email_r
                        st.session_state.register_ok = True
                        st.rerun()
                    else:
                        st.error(error_detail(r))
    footer()


# ================================================================ Admin : tableau de bord
def page_dashboard():
    user = st.session_state.user
    page_header("Tableau de bord", f"Bonjour {html.escape(user['name'])} — vue d'ensemble des réunions et des tâches.")

    s = api_request("GET", "/stats").json()
    m, t = s["meetings"], s["tasks"]

    kpis([
        ("Réunions", m["total"], f"{m['validated']} validée(s)", BLUE),
        ("Tâches", t["total"], f"{t['in_progress']} en cours", SLATE),
        ("Terminées", t["done"], f"{t['done'] / t['total']:.0%} du total" if t["total"] else "", GREEN),
        ("En retard", t["overdue"], "échéance dépassée", RED),
    ])

    if t["total"] == 0:
        st.info("Aucune tâche pour l'instant. Analysez une première réunion.")
        return

    st.write("")
    left, right = st.columns([1, 1.25], gap="medium")
    with left:
        with st.container(border=True):
            section("Répartition des tâches")
            df_status = pd.DataFrame({"Statut": [STATUS_LABELS[k] for k in STATUSES],
                                      "Nombre": [t[k] for k in STATUSES]})
            fig = px.pie(df_status, names="Statut", values="Nombre", hole=0.68,
                         color="Statut", color_discrete_map=STATUS_COLORS)
            fig.update_traces(textinfo="none", sort=False,
                              hovertemplate="%{label} : %{value} (%{percent})<extra></extra>",
                              marker=dict(line=dict(color="#FFFFFF", width=2)))
            fig = style_fig(fig)
            fig.update_layout(legend=dict(orientation="h", y=-0.05, x=0.5, xanchor="center"),
                              annotations=[dict(text=f"<b>{t['total']}</b><br><span style='font-size:12px;color:#64748B'>tâches</span>",
                                                x=0.5, y=0.5, showarrow=False, font=dict(size=26, color="#0F172A"))])
            st.plotly_chart(fig, config=PLOT_CONFIG)
    with right:
        with st.container(border=True):
            section("Charge par responsable")
            df_owner = pd.DataFrame(s["by_owner"]).rename(columns={"owner": "Responsable", "n": "Tâches"})
            if len(df_owner) > 8:  # on garde les 7 premiers, le reste dans « Autres »
                rest = df_owner.iloc[7:]["Tâches"].sum()
                df_owner = pd.concat([df_owner.iloc[:7],
                                      pd.DataFrame([{"Responsable": "Autres", "Tâches": rest}])])
            df_owner["color"] = df_owner["Responsable"].map(
                lambda r: "#CBD5E1" if r in ("Non attribué", "Autres") else BLUE)
            fig2 = px.bar(df_owner, x="Tâches", y="Responsable", orientation="h", text="Tâches")
            fig2.update_traces(marker_color=df_owner["color"], textposition="outside",
                               cliponaxis=False, hovertemplate="%{y} : %{x}<extra></extra>")
            fig2 = style_fig(fig2)
            fig2.update_layout(showlegend=False, bargap=0.35,
                               yaxis=dict(autorange="reversed", title=None),
                               xaxis=dict(title=None, showgrid=True, gridcolor="#F1F5F9", zeroline=False))
            st.plotly_chart(fig2, config=PLOT_CONFIG)

    section("Qualité de l'extraction")
    lat = m["avg_latency_ms"]
    kpis([
        ("Tâches sans responsable", f"{t['no_owner'] / t['total']:.0%}", "laissé vide si non mentionné", AMBER),
        ("Tâches sans échéance", f"{t['no_deadline'] / t['total']:.0%}", "aucune date inventée", AMBER),
        ("Temps moyen d'analyse", f"{lat / 1000:.1f} s" if lat else "—", "par réunion", BLUE),
    ])
    st.caption("Un champ vide n'est pas une erreur : l'IA le laisse vide lorsque l'information "
               "est absente de la transcription.")


# ================================================================ Nouvelle réunion
def page_new_meeting():
    page_header("Nouvelle réunion",
                "Importez ou collez une transcription. L'IA en extrait le résumé, les décisions et les tâches.")

    if st.button("Charger un exemple", type="tertiary"):
        st.session_state["new_title"] = "Réunion projet MeetingMind"
        st.session_state["new_transcript"] = EXAMPLE

    with st.form("new_meeting"):
        c1, c2 = st.columns([2, 1])
        title = c1.text_input("Titre", key="new_title", placeholder="Réunion projet")
        meeting_date = c2.date_input("Date", value=date.today(), format="DD/MM/YYYY")
        uploaded = st.file_uploader("Fichier de transcription (.txt ou .pdf)", type=["txt", "pdf"])
        transcript = st.text_area("Ou collez la transcription", key="new_transcript", height=220)
        submitted = st.form_submit_button("Analyser", type="primary")

    if not submitted:
        return

    if uploaded is not None:
        transcript = read_uploaded(uploaded)
        if not transcript.strip():
            st.error("Aucun texte trouvé dans ce fichier. Un PDF scanné doit d'abord passer par un OCR.")
            return
        with st.expander(f"Texte extrait de {uploaded.name}"):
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
    next_step = ("Vérifiez puis validez-la dans Réunions." if is_admin()
                 else "Un administrateur la vérifiera avant validation.")
    st.success(f"Réunion n°{res['meeting_id']} enregistrée en {res['latency_ms'] / 1000:.1f} s "
               f"(modèle {res['model']}). {next_step}")

    left, right = st.columns([1, 1.3])
    with left:
        box(html.escape(res["summary"]), "Résumé")
        if res["decisions"]:
            box("<br>".join(f"– {html.escape(d)}" for d in res["decisions"]), "Décisions")
        else:
            box('<span class="mm-muted">Aucune décision détectée.</span>', "Décisions")
    with right:
        section("Tâches extraites")
        if res["tasks"]:
            df_new = pd.DataFrame(res["tasks"])
            df_new["assignment"] = df_new["assignment"].map(ASSIGN_LABELS)
            st.dataframe(df_new[["description", "owner", "owner_email", "deadline", "assignment"]],
                         hide_index=True, width="stretch",
                         column_config={"description": st.column_config.TextColumn("Tâche", width="large"),
                                        "owner": "Responsable", "owner_email": "Compte",
                                        "deadline": st.column_config.DateColumn("Échéance", format="DD/MM/YYYY"),
                                        "assignment": "Affectation"})
            assignment_caption(res["tasks"])
        else:
            st.info("Aucune tâche détectée.")


# ================================================================ Réunions
def page_meetings():
    page_header("Réunions", "Vérifiez, corrigez puis validez les informations extraites par l'IA.")

    meetings = api_request("GET", "/meetings").json()
    if not meetings:
        st.info("Aucune réunion pour l'instant.")
        return

    c1, c2 = st.columns([2, 1])
    search = c1.text_input("Rechercher", placeholder="Titre de la réunion", label_visibility="collapsed")
    status_filter = c2.selectbox("Statut", ["Toutes", "Brouillons", "Validées"],
                                 label_visibility="collapsed")

    filtered = [m for m in meetings if search.lower() in m["title"].lower()]
    if status_filter == "Brouillons":
        filtered = [m for m in filtered if m["status"] != "validated"]
    elif status_filter == "Validées":
        filtered = [m for m in filtered if m["status"] == "validated"]
    if not filtered:
        st.warning("Aucune réunion ne correspond aux filtres.")
        return

    labels = {m["id"]: f"{m['title']} — {m['meeting_date'] or 'sans date'}" for m in filtered}
    mid = st.selectbox("Réunion", list(labels), format_func=labels.get)
    m = api_request("GET", f"/meetings/{mid}").json()

    status_badge = badge("Validée", "ok") if m["status"] == "validated" else badge("Brouillon", "draft")
    st.markdown(f"<h3 style='margin-bottom:.1rem'>{html.escape(m['title'])} &nbsp;{status_badge}</h3>",
                unsafe_allow_html=True)
    lat = m.get("latency_ms")
    st.caption(f"{m['meeting_date'] or 'Date non précisée'} · Modèle : {m.get('model') or '—'} · "
               f"Analyse : {f'{lat / 1000:.1f} s' if lat else '—'}")

    tab1, tab2, tab3 = st.tabs(["Résumé et décisions", "Tâches", "Transcription"])

    with tab1:
        box(html.escape(m["summary"] or ""), "Résumé")
        if m["decisions"]:
            box("<br>".join(f"– {html.escape(d['text'])}" for d in m["decisions"]), "Décisions")
        else:
            box('<span class="mm-muted">Aucune décision.</span>', "Décisions")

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
                df, key=f"editor_{mid}", hide_index=True, width="stretch",
                column_config={
                    "id": st.column_config.NumberColumn("ID", disabled=True, width="small"),
                    "description": st.column_config.TextColumn("Tâche", width="large"),
                    "owner": st.column_config.TextColumn("Responsable"),
                    "owner_email": st.column_config.TextColumn("Email"),
                    "deadline": st.column_config.DateColumn("Échéance", format="DD/MM/YYYY"),
                    "status": st.column_config.SelectboxColumn(
                        "Statut", options=STATUSES, format_func=lambda s: STATUS_LABELS.get(s, s)),
                    "assignment": st.column_config.TextColumn(
                        "Affectation", disabled=True,
                        help="Auto : relié à un compte par son nom. Laissez l'email vide et "
                             "corrigez le nom pour relancer l'affectation automatique."),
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

            b1, b2, _ = st.columns([1, 1, 2])
            if b1.button("Enregistrer", width="stretch"):
                if save_all():
                    st.success("Corrections enregistrées.")
            if b2.button("Valider la réunion", type="primary", width="stretch"):
                if save_all():
                    r = api_request("POST", f"/meetings/{mid}/validate")
                    if r.json().get("notified"):
                        st.toast("Réunion validée. Les notifications ont été envoyées.")
                    else:
                        st.toast("Réunion validée. Service de notification indisponible.")
                    st.rerun()

    st.divider()
    e1, e2 = st.columns(2)
    with e1:
        st.download_button("Exporter en JSON",
                           data=json.dumps(m, ensure_ascii=False, indent=2, default=str),
                           file_name=f"reunion_{mid}.json", mime="application/json")
    with e2:
        if is_admin():
            with st.expander("Supprimer cette réunion"):
                confirm = st.checkbox("Je confirme la suppression définitive", key=f"confirm_{mid}")
                if st.button("Supprimer", disabled=not confirm, key=f"del_{mid}"):
                    r = api_request("DELETE", f"/meetings/{mid}")
                    if r.status_code == 200:
                        st.toast("Réunion supprimée.")
                        st.rerun()
                    else:
                        st.error(error_detail(r))


# ================================================================ Tâches (admin)
def page_tasks():
    page_header("Tâches", "Toutes les actions décidées en réunion.")

    tasks = api_request("GET", "/tasks").json()
    if not tasks:
        st.info("Aucune tâche pour l'instant.")
        return

    df = add_late_flag(pd.DataFrame(tasks))
    df["statut"] = df["status"].map(STATUS_LABELS)

    kpis([
        ("Total", len(df), "", SLATE),
        ("À faire", int((df["status"] == "todo").sum()), "", AMBER),
        ("Terminées", int((df["status"] == "done").sum()), "", GREEN),
        ("En retard", int(df["en_retard"].sum()), "", RED),
    ])
    st.write("")

    f1, f2, f3 = st.columns([2, 2, 1])
    sel_status = f1.multiselect("Statut", STATUSES, default=STATUSES, format_func=STATUS_LABELS.get)
    owners = sorted(o for o in df["owner"].dropna().unique())
    sel_owner = f2.multiselect("Responsable", owners)
    only_late = f3.toggle("En retard uniquement")

    view = df[df["status"].isin(sel_status)]
    if sel_owner:
        view = view[view["owner"].isin(sel_owner)]
    if only_late:
        view = view[view["en_retard"]]

    st.dataframe(
        view[["meeting_title", "description", "owner", "deadline", "statut", "en_retard"]],
        hide_index=True, width="stretch",
        column_config={
            "meeting_title": "Réunion",
            "description": st.column_config.TextColumn("Tâche", width="large"),
            "owner": "Responsable",
            "deadline": st.column_config.DateColumn("Échéance", format="DD/MM/YYYY"),
            "statut": "Statut",
            "en_retard": st.column_config.CheckboxColumn("Retard"),
        },
    )
    st.download_button("Exporter en CSV",
                       data=view.drop(columns=["status"]).to_csv(index=False).encode("utf-8-sig"),
                       file_name="taches_meetingmind.csv", mime="text/csv")


# ================================================================ Membre
def load_my_tasks():
    df = pd.DataFrame(api_request("GET", "/tasks/me").json())
    return df if df.empty else add_late_flag(df)


def page_my_space():
    user = st.session_state.user
    first_name = user["name"].split()[0]
    page_header(f"Bonjour {html.escape(first_name)}", "Les tâches qui vous ont été attribuées en réunion.")

    df = load_my_tasks()
    if df.empty:
        st.info("Aucune tâche ne vous est attribuée pour l'instant.")
        box(f"Les tâches sont reliées à votre compte par votre prénom ({html.escape(first_name)}) "
            "ou votre email. Si une tâche porte un autre nom, demandez à un administrateur "
            "d'ajouter votre email.", "Fonctionnement")
        return

    kpis([
        ("Mes tâches", len(df), "", BLUE),
        ("À faire", int((df["status"] == "todo").sum()), "", AMBER),
        ("Terminées", int((df["status"] == "done").sum()), "", GREEN),
        ("En retard", int(df["en_retard"].sum()), "", RED),
    ])
    st.write("")

    done_ratio = float((df["status"] == "done").mean())
    st.progress(done_ratio, text=f"Progression : {done_ratio:.0%}")

    section("Prochaines échéances")
    upcoming = df[df["status"] != "done"].sort_values("deadline", na_position="last").head(5)
    if upcoming.empty:
        st.success("Toutes vos tâches sont terminées.")
    for _, t in upcoming.iterrows():
        late = badge("En retard", "late") if t["en_retard"] else ""
        due = t["deadline"].strftime("%d/%m/%Y") if not pd.isna(t["deadline"]) else "Sans échéance"
        box(f"<b>{html.escape(t['description'])}</b> &nbsp;{late}<br>"
            f"<span class='mm-muted'>{due} · {html.escape(t['meeting_title'])} · "
            f"{STATUS_LABELS.get(t['status'], t['status'])}</span>")


def page_my_tasks():
    page_header("Mes tâches", "Mettez à jour l'avancement de vos tâches.")

    df = load_my_tasks()
    if df.empty:
        st.info("Aucune tâche ne vous est attribuée pour l'instant.")
        return

    hide_done = st.toggle("Masquer les tâches terminées")
    view = df[df["status"] != "done"] if hide_done else df

    edited = st.data_editor(
        view[["id", "description", "meeting_title", "deadline", "en_retard", "status"]],
        key="my_tasks_editor", hide_index=True, width="stretch",
        disabled=["id", "description", "meeting_title", "deadline", "en_retard"],
        column_config={
            "id": st.column_config.NumberColumn("ID", width="small"),
            "description": st.column_config.TextColumn("Tâche", width="large"),
            "meeting_title": "Réunion",
            "deadline": st.column_config.DateColumn("Échéance", format="DD/MM/YYYY"),
            "en_retard": st.column_config.CheckboxColumn("Retard"),
            "status": st.column_config.SelectboxColumn(
                "Statut", options=STATUSES, format_func=lambda s: STATUS_LABELS.get(s, s)),
        },
    )

    if st.button("Enregistrer", type="primary"):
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
            st.toast(f"{changed} tâche(s) mise(s) à jour.")
            st.rerun()
        else:
            st.info("Aucune modification à enregistrer.")


# ================================================================ Admin : utilisateurs
def page_users():
    page_header("Utilisateurs", "Comptes et rôles.")

    users = api_request("GET", "/users").json()
    df = pd.DataFrame(users)
    df["role"] = df["role"].map({"admin": "Administrateur", "membre": "Membre"})

    kpis([
        ("Comptes", len(users), "", BLUE),
        ("Administrateurs", sum(u["role"] == "admin" for u in users), "", SLATE),
    ])
    st.write("")

    st.dataframe(df, hide_index=True, width="stretch",
                 column_config={"id": st.column_config.NumberColumn("ID", width="small"),
                                "name": "Nom", "email": "Email", "role": "Rôle"})

    section("Modifier un rôle")
    labels = {u["id"]: f"{u['name']} ({u['email']})" for u in users}
    c1, c2, c3 = st.columns([3, 2, 1], vertical_alignment="bottom")
    uid = c1.selectbox("Utilisateur", list(labels), format_func=labels.get)
    current = next(u["role"] for u in users if u["id"] == uid)
    role = c2.selectbox("Rôle", ["membre", "admin"], index=0 if current == "membre" else 1,
                        format_func=lambda r: "Membre" if r == "membre" else "Administrateur")
    if c3.button("Appliquer", type="primary", width="stretch"):
        r = api_request("PATCH", f"/users/{uid}/role", json={"role": role})
        if r.status_code == 200:
            st.toast("Rôle mis à jour.")
            st.rerun()
        else:
            st.error(error_detail(r))


# ================================================================ Routage
if not st.session_state.token:
    page_login()
    st.stop()

if is_admin():
    PAGES = [("Tableau de bord", "grid", page_dashboard),
             ("Nouvelle réunion", "plus-square", page_new_meeting),
             ("Réunions", "journal-text", page_meetings),
             ("Tâches", "check2-square", page_tasks),
             ("Utilisateurs", "people", page_users)]
else:
    PAGES = [("Mon espace", "house", page_my_space),
             ("Nouvelle réunion", "plus-square", page_new_meeting),
             ("Mes tâches", "check2-square", page_my_tasks)]

user = st.session_state.user
with st.sidebar:
    st.markdown('<div class="mm-brand">Meeting<span>Mind</span></div>'
                '<div class="mm-brand-sub">Comptes rendus intelligents</div>', unsafe_allow_html=True)
    names = [p[0] for p in PAGES]
    if option_menu is not None:
        page = option_menu(
            menu_title=None, options=names, icons=[p[1] for p in PAGES], default_index=0,
            key="nav",
            styles={
                "container": {"padding": "0", "background-color": "transparent"},
                "icon": {"color": "#94A3B8", "font-size": "15px"},
                "nav-link": {"font-size": "14px", "font-family": "Inter, sans-serif",
                             "color": "#CBD5E1", "padding": "9px 12px", "margin": "2px 0",
                             "border-radius": "8px", "--hover-color": "#1E293B"},
                "nav-link-selected": {"background-color": "#2563EB", "color": "#FFFFFF",
                                      "font-weight": "600"},
            },
        )
    else:
        page = st.radio("Navigation", names, label_visibility="collapsed")

    st.divider()
    role_badge = badge("Administrateur" if is_admin() else "Membre", "dark")
    st.markdown(f"<div class='mm-user-name'>{html.escape(user['name'])}</div>"
                f"<div class='mm-user-mail'>{html.escape(user['email'])}</div>{role_badge}",
                unsafe_allow_html=True)
    st.write("")
    if st.button("Se déconnecter", type="secondary", width="stretch"):
        logout()
        st.rerun()

if page not in names:  # premier rendu du composant
    page = names[0]
dict((p[0], p[2]) for p in PAGES)[page]()
footer()
