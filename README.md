# MeetingMind

**Assistant intelligent de gestion des réunions** — projet intégré du module *Développement des Applications Intelligentes*.

MeetingMind transforme la transcription d'une réunion (texte ou PDF, en français ou en darija) en un compte rendu structuré : **résumé, décisions et tâches** avec leur responsable et leur échéance. L'administrateur vérifie et valide, puis les responsables sont **notifiés automatiquement par email** et reçoivent des **rappels** avant chaque échéance.

---

## Fonctionnalités

| Domaine | Fonctionnalités |
|---|---|
| **Extraction IA** | Résumé, décisions et tâches extraits par un LLM (Groq) au format JSON validé ; dates relatives converties (« vendredi prochain » → date) ; aucun responsable ni date inventé |
| **Import** | Transcription collée, fichier `.txt` ou `.pdf` |
| **Affectation automatique** | Le responsable détecté est relié à un compte utilisateur (prénom ou nom complet) ; homonymes et noms inconnus signalés |
| **Validation humaine** | L'administrateur corrige les tâches puis valide la réunion |
| **Automatisation (n8n)** | Email aux responsables à la validation ; rappels quotidiens des échéances proches ou dépassées |
| **Sécurité** | Authentification JWT, mots de passe hachés (Argon2), rôles *admin* / *membre* contrôlés côté API, webhook n8n protégé par secret |
| **Suivi** | Tableau de bord (indicateurs, graphiques), espace membre « Mes tâches », exports CSV / JSON |

---

## Architecture

```
                    ┌────────────────────┐
  Utilisateur ───►  │ Streamlit (UI)     │
                    └─────────┬──────────┘
                              │ HTTP + JWT
                    ┌─────────▼──────────┐        ┌──────────────┐
                    │ FastAPI (backend)  │ ─────► │ Groq (LLM)   │
                    │ auth · IA · tâches │        └──────────────┘
                    └───┬────────────┬───┘
                        │            │ webhook (secret)
              ┌─────────▼───┐   ┌────▼─────────────────┐     ┌───────────┐
              │ PostgreSQL  │   │ n8n                  │ ──► │ SMTP      │
              │ (données)   │   │ emails + rappels JWT │     │ (Mailpit) │
              └─────────────┘   └──────────────────────┘     └───────────┘
```

**Chaque échange entre composants est authentifié** : Streamlit → FastAPI par JWT ; FastAPI → n8n par en-tête secret (`X-MeetingMind-Secret`) ; n8n → FastAPI par JWT via un compte de service.

| Composant | Technologie |
|---|---|
| Backend | FastAPI, SQLAlchemy, Pydantic |
| Interface | Streamlit, Plotly, streamlit-option-menu |
| Base de données | PostgreSQL 16 (Docker) |
| IA | Groq — `qwen/qwen3.8-27b` ou `openai/gpt-oss-120b` (configurable) |
| Automatisation | n8n (Docker) |
| Emails de test | Mailpit (Docker) |
| Tests | pytest |

---

## Structure du projet

```
meetingmind/
├── backend/
│   ├── main.py            # routes FastAPI (réunions, tâches, stats, rappels, utilisateurs)
│   ├── auth.py            # inscription, connexion, /auth/me
│   ├── security.py        # JWT, hachage Argon2, rôles
│   ├── llm.py             # appel au LLM et prompt d'extraction
│   ├── assignment.py      # service d'affectation automatique des tâches
│   ├── notifications.py   # envoi des évènements vers n8n
│   ├── models.py / schemas.py / db.py
│   ├── create_admin.py    # création ou promotion d'un administrateur
│   └── schema.sql         # tables métier
├── frontend/app.py        # interface Streamlit (admin + membre)
├── n8n/                   # workflows à importer dans n8n
├── eval/                  # jeu de test annoté, métriques, script d'évaluation, résultats
├── tests/                 # tests automatiques pytest
├── .streamlit/config.toml # thème de l'interface
├── docker-compose.yml     # PostgreSQL + n8n + Mailpit
├── requirements.txt
└── .env.example
```

---

## Installation

### Prérequis
- Docker Desktop, Python 3.11 ou 3.12, Git
- Une clé API Groq gratuite : <https://console.groq.com>

### 1. Cloner et configurer
```bash
git clone https://github.com/riirii240/meetingmind.git
cd meetingmind
cp .env.example .env
```
Dans `.env`, renseigner au minimum `GROQ_API_KEY`, `JWT_SECRET_KEY` et `N8N_WEBHOOK_SECRET` :
```bash
python -c "import secrets; print(secrets.token_hex(32))"   # pour générer un secret
```

### 2. Lancer les services Docker
```bash
docker compose up -d
docker exec -i mm_postgres psql -U meetingmind -d meetingmind < backend/schema.sql
```
> Si un PostgreSQL local occupe déjà le port 5432, l'arrêter (ex. `brew services stop postgresql@16`).

### 3. Environnement Python
```bash
python -m venv venv
source venv/bin/activate            # Windows : .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4. Lancer l'application (deux terminaux)
```bash
# Terminal 1 — API
cd backend && python -m uvicorn main:app --reload --host 0.0.0.0

# Terminal 2 — Interface
python -m streamlit run frontend/app.py
```
| Service | Adresse |
|---|---|
| Interface | <http://localhost:8501> |
| Documentation de l'API | <http://localhost:8000/docs> |
| n8n | <http://localhost:5678> |
| Boîte mail de test (Mailpit) | <http://localhost:8025> |

### 5. Créer un administrateur
Créer un compte depuis l'interface (onglet *Créer un compte*), puis :
```bash
cd backend && python create_admin.py
```

### 6. Configurer n8n
1. Créer le compte de service `n8n@meetingmind.ma` dans l'interface, puis le passer admin avec `create_admin.py`.
2. Dans n8n, créer deux identifiants :
   - **SMTP** : host `mailpit`, port `1025`, SSL désactivé, utilisateur/mot de passe `test`
   - **Header Auth** : nom `X-MeetingMind-Secret`, valeur = `N8N_WEBHOOK_SECRET` du `.env`
3. Importer `n8n/workflow_validation.json` et `n8n/workflow_rappels.json`, associer les identifiants, renseigner le mot de passe du compte de service dans le nœud *Connexion API (JWT)*, puis publier les deux workflows.

---

## Utilisation

1. **Nouvelle réunion** : coller une transcription ou importer un `.txt` / `.pdf`, puis *Analyser*.
2. **Réunions** (admin) : vérifier et corriger les tâches, puis *Valider la réunion* → les responsables reçoivent un email.
3. **Mon espace / Mes tâches** (membre) : consulter ses tâches et mettre à jour leur statut.
4. Chaque matin à 8 h, n8n envoie un rappel pour les tâches en retard ou à rendre sous 2 jours.

---

## Évaluation

Jeu de test : **15 transcriptions annotées à la main** (29 tâches, 8 décisions) couvrant des cas difficiles — tâche annulée, dates relatives, darija, attribution ambiguë, plusieurs responsables, injection de prompt, texte hors réunion, réattribution en cours de réunion.

```bash
python eval/evaluate.py                                    # modèle du .env
python eval/evaluate.py --models openai/gpt-oss-120b qwen/qwen3.8-27b
```

**Résultats (prompt v2, un passage par modèle) :**

| Indicateur | gpt-oss-120b | qwen3.8-27b |
|---|---|---|
| F1 (tâches) | 95,1 % | **98,3 %** |
| Exactitude des responsables | 100 % | 100 % |
| Exactitude des échéances | 89,7 % | 89,7 % |
| Taux de champs inventés (hallucination) | **0 %** | **0 %** |

L'ajout de trois règles au prompt (texte hors réunion, anti-injection, réattribution) a fait passer le F1 de **92,1 % → 95,1 %** (gpt-oss-120b) et de **93,5 % → 98,3 %** (qwen3.8-27b). Les rapports détaillés sont dans `eval/results/`.

### Tests automatiques
```bash
python -m pytest -v      # 25 tests : API, authentification, rôles, affectation, rappels, métriques
```
Les tests utilisent une base SQLite temporaire et un LLM simulé : ni Docker ni clé Groq ne sont nécessaires.

---

## Limites connues
- Les dates relatives ambiguës et les réattributions en cours de réunion restent le principal point faible (≈ 90 % d'exactitude).
- Le prompt réduit mais n'élimine pas l'injection de prompt : la **validation humaine** reste le garde-fou avant tout envoi d'email.
- Le jeu de test (15 cas) donne une tendance, pas une garantie statistique ; les LLM varient légèrement d'un passage à l'autre.
- Mailpit est une boîte de test : en production, remplacer l'identifiant SMTP de n8n par un vrai serveur (ex. Gmail), sans modifier le code.

---

## Équipe
- Rihab Zitouni
- Taha Hakim
