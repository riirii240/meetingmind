"""Tests unitaires du service d'affectation automatique."""
from assignment import AMBIGUOUS, AUTO, NONE, UNKNOWN, match_owner, normalize

PEOPLE = [
    {"name": "Taha Hakim", "email": "taha@test.ma"},
    {"name": "Rihab", "email": "rihab@test.ma"},
    {"name": "Youssef Alami", "email": "y1@test.ma"},
    {"name": "Youssef Benali", "email": "y2@test.ma"},
    {"name": "Imane Bennani", "email": "imane@test.ma"},
]


def test_normalize():
    assert normalize("  ÉLODIE  Dupont ") == "elodie dupont"


def test_prenom_unique():
    assert match_owner("Taha", PEOPLE) == ("taha@test.ma", AUTO)


def test_majuscules_et_accents():
    assert match_owner("RIHAB", PEOPLE) == ("rihab@test.ma", AUTO)


def test_nom_complet():
    assert match_owner("Imane Bennani", PEOPLE) == ("imane@test.ma", AUTO)


def test_homonymes_non_devines():
    assert match_owner("Youssef", PEOPLE) == (None, AMBIGUOUS)


def test_nom_complet_desambiguise():
    assert match_owner("Youssef Benali", PEOPLE) == ("y2@test.ma", AUTO)


def test_inconnu_et_tache_partagee():
    assert match_owner("Karim", PEOPLE) == (None, UNKNOWN)
    assert match_owner("Sara et Youssef", PEOPLE) == (None, UNKNOWN)


def test_aucun_responsable():
    assert match_owner(None, PEOPLE) == (None, NONE)
    assert match_owner("  ", PEOPLE) == (None, NONE)
