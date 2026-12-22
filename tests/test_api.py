"""Tests d'intégration de l'API FastAPI (authentification, rôles, réunions, tâches)."""


def test_health(client):
    assert client.get("/health").json() == {"api": "ok", "database": "ok"}


def test_routes_protegees_sans_jeton(client):
    assert client.get("/meetings").status_code == 401
    assert client.get("/tasks/me").status_code == 401


def test_jeton_invalide(client):
    r = client.get("/auth/me", headers={"Authorization": "Bearer faux-jeton"})
    assert r.status_code == 401


def test_inscription_et_connexion(client):
    r = client.post("/auth/register", json={"name": "Imane B", "email": "imane@test.ma",
                                            "password": "motdepasse1"})
    assert r.status_code == 201 and r.json()["role"] == "membre"
    assert "hashed_password" not in r.json()            # le hash ne fuit jamais
    assert client.post("/auth/register", json={"name": "Imane B", "email": "imane@test.ma",
                                               "password": "motdepasse1"}).status_code == 409
    assert client.post("/auth/login", data={"username": "imane@test.ma",
                                            "password": "mauvais"}).status_code == 401


def test_mot_de_passe_trop_court(client):
    r = client.post("/auth/register", json={"name": "X", "email": "x@test.ma", "password": "123"})
    assert r.status_code == 422


def test_membre_n_a_pas_acces_admin(client, member_headers):
    for method, url in [("GET", "/stats"), ("GET", "/meetings"), ("GET", "/users"),
                        ("GET", "/tasks/reminders"), ("DELETE", "/meetings/1")]:
        assert client.request(method, url, headers=member_headers).status_code == 403


def test_creation_reunion_et_affectation_auto(client, admin_headers, member_headers):
    r = client.post("/meetings", headers=member_headers,
                    json={"title": "Réunion test", "meeting_date": "2026-11-21", "transcript": "..."})
    assert r.status_code == 201
    tasks = {t["description"]: t for t in r.json()["tasks"]}
    assert tasks["Préparer les slides"]["owner_email"] == "rihab@test.ma"
    assert tasks["Préparer les slides"]["assignment"] == "auto"
    assert tasks["Corriger le bug"]["owner_email"] == "taha@test.ma"      # « TAHA » -> Taha Hakim
    assert tasks["Envoyer les données"]["assignment"] == "unknown"         # Karim n'a pas de compte
    assert tasks["Relire le rapport"]["assignment"] == "none"


def test_membre_voit_et_modifie_ses_taches(client, member_headers, admin_headers):
    mine = client.get("/tasks/me", headers=member_headers).json()
    assert mine and all(t["owner"] == "Rihab" for t in mine)
    r = client.patch(f"/tasks/{mine[0]['id']}/status", headers=member_headers, json={"status": "done"})
    assert r.status_code == 200
    # une tâche qui n'est pas la sienne est refusée
    others = [t for t in client.get("/tasks", headers=admin_headers).json() if t["owner"] != "Rihab"]
    r = client.patch(f"/tasks/{others[0]['id']}/status", headers=member_headers, json={"status": "done"})
    assert r.status_code == 403


def test_statut_invalide(client, member_headers):
    mine = client.get("/tasks/me", headers=member_headers).json()
    r = client.patch(f"/tasks/{mine[0]['id']}/status", headers=member_headers, json={"status": "fini"})
    assert r.status_code == 422


def test_validation_et_rappels(client, admin_headers):
    meeting_id = client.get("/meetings", headers=admin_headers).json()[0]["id"]
    # avant validation : aucun rappel
    assert client.get("/tasks/reminders", headers=admin_headers).json() == []
    r = client.post(f"/meetings/{meeting_id}/validate", headers=admin_headers)
    assert r.json() == {"ok": True, "meeting_id": meeting_id, "notified": True}
    reminders = client.get("/tasks/reminders?days=2", headers=admin_headers).json()
    # « Corriger le bug » (échéance passée, email affecté) doit être rappelée
    assert any(t["description"] == "Corriger le bug" and t["days_left"] < 0 for t in reminders)
    assert client.get("/tasks/reminders?days=99", headers=admin_headers).status_code == 422


def test_correction_admin_relance_affectation(client, admin_headers):
    task = next(t for t in client.get("/tasks", headers=admin_headers).json()
                if t["owner"] == "Karim")
    r = client.put(f"/tasks/{task['id']}", headers=admin_headers,
                   json={"description": task["description"], "owner": "rihab"})
    assert r.json()["assignment"] == "auto" and r.json()["owner_email"] == "rihab@test.ma"


def test_admin_ne_peut_pas_se_retirer_admin(client, admin_headers):
    me = client.get("/auth/me", headers=admin_headers).json()
    r = client.patch(f"/users/{me['id']}/role", headers=admin_headers, json={"role": "membre"})
    assert r.status_code == 400


def test_stats(client, admin_headers):
    s = client.get("/stats", headers=admin_headers).json()
    assert s["meetings"]["total"] >= 1 and s["tasks"]["total"] >= 4


def test_homonyme_ne_voit_pas_les_taches_des_autres(client, member_headers):
    """Un nouveau compte avec le même prénom ne doit pas voir ni modifier les tâches d'un autre."""
    client.post("/auth/register", json={"name": "Rihab", "email": "autre.rihab@test.ma",
                                        "password": "motdepasse1"})
    token = client.post("/auth/login", data={"username": "autre.rihab@test.ma",
                                             "password": "motdepasse1"}).json()["access_token"]
    intrus = {"Authorization": f"Bearer {token}"}
    assert client.get("/tasks/me", headers=intrus).json() == []
    tache_de_rihab = client.get("/tasks/me", headers=member_headers).json()[0]
    r = client.patch(f"/tasks/{tache_de_rihab['id']}/status", headers=intrus, json={"status": "done"})
    assert r.status_code == 403
