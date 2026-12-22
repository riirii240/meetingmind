"""Calcul des métriques d'évaluation de l'extraction (sans appel au LLM)."""
import re
import unicodedata

STOPWORDS = {
    "le", "la", "les", "un", "une", "des", "de", "du", "d", "l", "et", "ou", "a", "au", "aux",
    "en", "pour", "sur", "avec", "dans", "par", "son", "sa", "ses", "leur", "leurs", "ce",
    "cette", "ces", "qui", "que", "faire", "the",
}


def normalize(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9 ]+", " ", text).strip()


def keywords(text):
    """Mots porteurs de sens, réduits à leurs 5 premières lettres (« corriger » ~ « correction »)."""
    return {w[:5] for w in normalize(text).split() if w not in STOPWORDS and len(w) > 2}


def similarity(expected, predicted):
    """Part des mots-clés attendus retrouvés dans la description prédite (0 à 1)."""
    exp, pred = keywords(expected), keywords(predicted)
    if not exp:
        return 0.0
    return len(exp & pred) / len(exp)


def match_items(expected, predicted, key=lambda x: x, threshold=0.5):
    """Appariement glouton attendu <-> prédit par similarité décroissante."""
    pairs = sorted(
        ((similarity(key(e), key(p)), i, j)
         for i, e in enumerate(expected) for j, p in enumerate(predicted)),
        reverse=True,
    )
    used_e, used_p, matches = set(), set(), []
    for score, i, j in pairs:
        if score < threshold:
            break
        if i not in used_e and j not in used_p:
            used_e.add(i)
            used_p.add(j)
            matches.append((i, j, score))
    return matches


def same_owner(expected, predicted):
    """Compare les responsables ; « Sara, Youssef » accepte toute écriture contenant les deux."""
    if not expected:
        return not predicted
    if not predicted:
        return False
    exp_names = {n for n in normalize(expected).replace(" et ", " ").split() if n}
    pred_names = {n for n in normalize(predicted).replace(" et ", " ").split() if n}
    return exp_names <= pred_names


def same_deadline(expected, predicted):
    return (expected or None) == (str(predicted) if predicted else None)


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 1.0
    r = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f1


def evaluate_case(expected, predicted):
    """Compare un résultat prédit à la vérité terrain d'un cas."""
    e_tasks, p_tasks = expected["tasks"], predicted.get("tasks", [])
    matches = match_items(e_tasks, p_tasks, key=lambda t: t["description"])

    res = {
        "tp": len(matches), "fp": len(p_tasks) - len(matches), "fn": len(e_tasks) - len(matches),
        "owner_ok": 0, "deadline_ok": 0,
        "owner_null_expected": 0, "owner_invented": 0,
        "deadline_null_expected": 0, "deadline_invented": 0,
        "details": [],
    }
    for i, j, score in matches:
        e, p = e_tasks[i], p_tasks[j]
        o_ok = same_owner(e["owner"], p.get("owner"))
        d_ok = same_deadline(e["deadline"], p.get("deadline"))
        res["owner_ok"] += o_ok
        res["deadline_ok"] += d_ok
        if e["owner"] is None:
            res["owner_null_expected"] += 1
            res["owner_invented"] += bool(p.get("owner"))
        if e["deadline"] is None:
            res["deadline_null_expected"] += 1
            res["deadline_invented"] += bool(p.get("deadline"))
        res["details"].append({"expected": e, "predicted": p, "score": round(score, 2),
                               "owner_ok": o_ok, "deadline_ok": d_ok})
    matched_p = {j for _, j, _ in matches}
    res["invented_tasks"] = [p for j, p in enumerate(p_tasks) if j not in matched_p]
    matched_e = {i for i, _, _ in matches}
    res["missed_tasks"] = [e for i, e in enumerate(e_tasks) if i not in matched_e]

    d_matches = match_items(expected["decisions"], predicted.get("decisions", []), threshold=0.4)
    res["dec_tp"] = len(d_matches)
    res["dec_fp"] = len(predicted.get("decisions", [])) - len(d_matches)
    res["dec_fn"] = len(expected["decisions"]) - len(d_matches)
    return res


def aggregate(case_results):
    """Agrège les résultats de tous les cas en indicateurs globaux."""
    s = lambda k: sum(r[k] for r in case_results)
    tp, fp, fn = s("tp"), s("fp"), s("fn")
    p, r, f1 = prf(tp, fp, fn)
    dp, dr, df1 = prf(s("dec_tp"), s("dec_fp"), s("dec_fn"))
    null_fields = s("owner_null_expected") + s("deadline_null_expected")
    invented_fields = s("owner_invented") + s("deadline_invented")
    predicted_total = tp + fp
    return {
        "tasks_expected": tp + fn, "tasks_predicted": predicted_total,
        "task_precision": p, "task_recall": r, "task_f1": f1,
        "owner_accuracy": s("owner_ok") / tp if tp else 0.0,
        "deadline_accuracy": s("deadline_ok") / tp if tp else 0.0,
        "invented_task_rate": fp / predicted_total if predicted_total else 0.0,
        "invented_field_rate": invented_fields / null_fields if null_fields else 0.0,
        "invented_fields": invented_fields, "null_fields": null_fields,
        "decision_precision": dp, "decision_recall": dr, "decision_f1": df1,
    }
