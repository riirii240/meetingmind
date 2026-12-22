"""Tests du calcul des métriques d'évaluation."""
from metrics import aggregate, evaluate_case, same_owner, similarity

EXPECTED = {
    "decisions": ["Utiliser Groq"],
    "tasks": [
        {"description": "Préparer les slides", "owner": "Rihab", "deadline": "2026-11-25"},
        {"description": "Écrire le rapport", "owner": None, "deadline": None},
    ],
}


def test_similarite_paraphrase():
    assert similarity("Corriger le bug du paiement", "Correction du bug de paiement") >= 0.5
    assert similarity("Préparer les slides", "Acheter des pizzas") == 0


def test_responsables_multiples_ordre_indifferent():
    assert same_owner("Sara, Youssef", "Youssef et Sara")
    assert not same_owner("Sara, Youssef", "Sara")
    assert same_owner(None, None) and not same_owner(None, "Taha")


def test_resultat_parfait():
    r = aggregate([evaluate_case(EXPECTED, EXPECTED)])
    assert r["task_f1"] == 1.0 and r["invented_field_rate"] == 0.0


def test_oubli_invention_et_hallucination():
    predicted = {"decisions": [], "tasks": [
        {"description": "Écrire le rapport", "owner": "Taha", "deadline": None},  # responsable inventé
        {"description": "Acheter des pizzas", "owner": "Karim", "deadline": None},  # tâche inventée
    ]}
    ev = evaluate_case(EXPECTED, predicted)
    assert (ev["tp"], ev["fp"], ev["fn"]) == (1, 1, 1)
    r = aggregate([ev])
    assert r["task_precision"] == 0.5 and r["task_recall"] == 0.5
    assert r["invented_field_rate"] == 0.5     # 1 responsable inventé sur 2 champs vides attendus
