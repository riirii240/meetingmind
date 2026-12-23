<div align="center">

# 🧠 MeetingMind AI

**Assistant intelligent d'analyse des réunions : résumé, décisions et suivi des tâches**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![n8n](https://img.shields.io/badge/n8n-EA4B71?logo=n8n&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/tests-26%20passed-brightgreen)

Projet du module **Développement des Applications Intelligentes** — EMSI Marrakech, IA & Data
Réalisé par **Rihab Zitouni** et **Taha Hakim** · Encadré par **Pr. Inas Hasnaoui**

![Tableau de bord](docs/screenshots/dashboard.jpg)

</div>

---

## 📌 Le problème

Après une réunion, les décisions ne sont pas consignées, les tâches n'ont pas de responsable clair et les échéances sont oubliées.
**MeetingMind AI** transforme une transcription de réunion (texte, `.txt` ou PDF, en français ou mélangé de darija) en **résumé**, **décisions** et **tâches** avec responsable et échéance, puis les relie aux comptes de l'équipe, les fait valider par un administrateur et envoie emails et rappels automatiquement.

> **L'IA propose, l'humain décide.**

## ✨ Fonctionnalités

| | Fonctionnalité |
|---|---|
| 🤖 | Extraction par LLM (Groq) : résumé, décisions, tâches, dates relatives converties (« vendredi » → `2026-12-25`) |
| 🔗 | Affectation automatique des tâches aux comptes (`auto`, `ambiguous`, `unknown`, `manual`) |
| ✅ | Vérification, correction et validation par l'administrateur (human-in-the-loop) |
| 📧 | n8n : email à chaque responsable à la validation + rappels quotidiens à 8h |
| 📊 | Tableau de bord : KPI, répartition des tâches, charge par responsable, qualité de l'extraction |
| 👤 | Espace membre : mes tâches, mise à jour du statut |
| 🔐 | Authentification JWT, mots de passe Argon2, rôles membre / admin |
| 📤 | Export JSON des réunions, export CSV des tâches |

## 🏗️ Architecture

```mermaid
flowchart LR
    U[Utilisateur] --> S[Streamlit<br/>interface]
    S -- HTTP + JWT --> F[FastAPI<br/>API]
    F -- JSON --> L[Groq LLM]
    F -- SQL --> P[(PostgreSQL)]
    F -- webhook + secret --> N[n8n]
    N -- login JWT --> F
    N -- SMTP --> M[Mailpit / Gmail]
```

Streamlit ne parle jamais directement à la base ni au LLM : tout passe par FastAPI. PostgreSQL, n8n et Mailpit tournent dans Docker Compose.

```
meetingmind/
├── backend/          # FastAPI : main.py, auth.py, security.py, llm.py, assignment.py, notifications.py, schema.sql
├── frontend/app.py   # Interface Streamlit
├── n8n/              # Workflows exportés (validation, rappels)
├── eval/             # Jeu de 15 réunions annotées + script d'évaluation
├── tests/            # 26 tests pytest
└── docker-compose.yml
```

## 🚀 Installation

**Prérequis :** Docker Desktop, Python 3.11, une clé API [Groq](https://console.groq.com).

```bash
# 1. Cloner
git clone https://github.com/riirii240/meetingmind.git
cd meetingmind

# 2. Configurer
cp .env.example .env          # puis renseigner GROQ_API_KEY, JWT_SECRET_KEY, etc.

# 3. Lancer PostgreSQL, n8n et Mailpit
docker compose up -d
docker exec -i mm_postgres psql -U meetingmind -d meetingmind < backend/schema.sql

# 4. Environnement Python
python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 5. Créer un administrateur
cd backend && python create_admin.py

# 6. Lancer l'API (terminal 1)
python -m uvicorn main:app --reload --host 0.0.0.0

# 7. Lancer l'interface (terminal 2)
cd frontend && streamlit run app.py
```

| Service | URL |
|---|---|
| Interface Streamlit | http://localhost:8501 |
| API + documentation | http://localhost:8000/docs |
| n8n | http://localhost:5678 |
| Mailpit (boîte de test) | http://localhost:8025 |

**n8n :** importer `n8n/workflow_validation.json` et `n8n/workflow_rappels.json`, créer les credentials *SMTP (Mailpit : host `mailpit`, port 1025)* et *Header Auth (`X-MeetingMind-Secret`)*, remplacer `REMPLACER_PAR_LE_MOT_DE_PASSE` par le mot de passe du compte de service, puis publier les workflows.

## 📸 Captures

| Réunion analysée | Suivi des tâches |
|---|---|
| ![Réunion](docs/screenshots/meetings.jpg) | ![Tâches](docs/screenshots/tasks.jpg) |
| **Nouvelle réunion** | **Espace membre** |
| ![Nouvelle réunion](docs/screenshots/newmeeting.jpg) | ![Espace membre](docs/screenshots/myspace.jpg) |

## 📈 Évaluation

15 réunions annotées à la main (29 tâches, 8 décisions), avec des cas pièges : darija, dates relatives, réaffectation, texte hors réunion, injection de prompt.

| Modèle (prompt) | F1 tâches | Responsables | Échéances | Champs inventés |
|---|---|---|---|---|
| gpt-oss-20b (v1) | 85,2 % | 95,7 % | 60,9 % | 0 % |
| gpt-oss-120b (v1) | 92,1 % | 96,6 % | 86,2 % | 0 % |
| gpt-oss-120b (v2) | 95,1 % | 100 % | 89,7 % | 0 % |
| **qwen3.8-27b (v2)** | **98,3 %** | **100 %** | **89,7 %** | **0 %** |

```bash
python eval/evaluate.py --models openai/gpt-oss-120b qwen/qwen3.8-27b
```

## 🧪 Tests

```bash
pytest -q        # 26 passed — SQLite temporaire, LLM et n8n simulés
```

Les tests couvrent l'authentification, les droits par rôle, l'affectation automatique, les rappels, les métriques et un test de non-régression de sécurité (un homonyme ne voit pas les tâches d'un autre utilisateur).

## 🔐 Sécurité

- Mots de passe hachés (Argon2), jetons JWT HS256 valables 60 min, routes admin protégées.
- FastAPI → n8n : webhook protégé par l'en-tête `X-MeetingMind-Secret`.
- n8n → FastAPI : compte de service authentifié par JWT.
- Secrets dans `.env`, jamais versionné.

## ⚠️ Limites et perspectives

- Entrée texte uniquement → transcription audio avec Whisper.
- Dépendance à un LLM externe → LLM hébergé localement.
- Validation toujours manuelle → validation automatique quand toutes les affectations sont sûres.

## 📄 Documents

- [Rapport du projet (PDF)](docs/MeetingMind_Rapport.pdf)
- [Présentation (PPTX)](docs/MeetingMind_Presentation.pptx)

---

<div align="center">
Rihab Zitouni · Taha Hakim — EMSI Marrakech, 2026
</div>
