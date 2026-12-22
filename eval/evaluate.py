"""Évaluation de l'extraction IA de MeetingMind sur le jeu de test annoté.

Usage (depuis la racine du projet) :
    python eval/evaluate.py                                  # modèle du .env
    python eval/evaluate.py --model openai/gpt-oss-20b       # autre modèle
    python eval/evaluate.py --models openai/gpt-oss-120b openai/gpt-oss-20b qwen/qwen3.8-27b
"""
import argparse
import csv
import json
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

from metrics import aggregate, evaluate_case  # noqa: E402

RESULTS = ROOT / "eval" / "results"


def load_extractor(model):
    """Importe la fonction d'extraction du backend avec le modèle demandé."""
    if model:
        os.environ["GROQ_MODEL"] = model
    import importlib
    import llm
    importlib.reload(llm)  # relit GROQ_MODEL
    return llm.extract_meeting, llm.MODEL


def run_model(model, dataset, sleep, retries=2):
    extract, model_name = load_extractor(model)
    print(f"\n=== Modèle : {model_name} ({len(dataset)} cas) ===")
    cases = []
    for case in dataset:
        result, error, latency = None, None, None
        for attempt in range(retries + 1):
            try:
                t0 = time.perf_counter()
                out = extract(case["transcript"], date.fromisoformat(case["meeting_date"]))
                latency = time.perf_counter() - t0
                result = json.loads(out.model_dump_json())
                break
            except Exception as e:  # erreur réseau, quota (429), JSON invalide…
                error = str(e)
                time.sleep(sleep * (attempt + 2))
        if result is None:
            print(f"  {case['id']} ✗ échec : {error[:80]}")
            result = {"summary": "", "decisions": [], "tasks": []}
        ev = evaluate_case(case["expected"], result)
        cases.append({"case": case, "predicted": result, "eval": ev,
                      "latency": latency, "error": None if latency else error})
        print(f"  {case['id']} [{case['category']}] tâches {ev['tp']}/{ev['tp'] + ev['fn']} "
              f"· inventées {ev['fp']} · resp. {ev['owner_ok']}/{ev['tp']} "
              f"· dates {ev['deadline_ok']}/{ev['tp']} · {latency or 0:.1f}s")
        time.sleep(sleep)

    summary = aggregate([c["eval"] for c in cases])
    lat = [c["latency"] for c in cases if c["latency"]]
    summary["latency_avg"] = sum(lat) / len(lat) if lat else None
    summary["failures"] = sum(1 for c in cases if c["latency"] is None)
    return model_name, summary, cases


def pct(x):
    return f"{x * 100:.1f} %"


def write_outputs(runs, stamp):
    RESULTS.mkdir(parents=True, exist_ok=True)

    # 1) Détail par tâche (CSV)
    for model, summary, cases in runs:
        safe = model.replace("/", "_")
        with open(RESULTS / f"details_{safe}_{stamp}.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["cas", "catégorie", "type", "tâche attendue", "tâche prédite",
                        "resp. attendu", "resp. prédit", "resp. OK",
                        "échéance attendue", "échéance prédite", "échéance OK"])
            for c in cases:
                cid, cat, ev = c["case"]["id"], c["case"]["category"], c["eval"]
                for d in ev["details"]:
                    e, p = d["expected"], d["predicted"]
                    w.writerow([cid, cat, "trouvée", e["description"], p.get("description"),
                                e["owner"], p.get("owner"), d["owner_ok"],
                                e["deadline"], p.get("deadline"), d["deadline_ok"]])
                for e in ev["missed_tasks"]:
                    w.writerow([cid, cat, "OUBLIÉE", e["description"], "", e["owner"], "", "",
                                e["deadline"], "", ""])
                for p in ev["invented_tasks"]:
                    w.writerow([cid, cat, "INVENTÉE", "", p.get("description"), "",
                                p.get("owner"), "", "", p.get("deadline"), ""])

    # 2) Résultats bruts (JSON)
    with open(RESULTS / f"results_{stamp}.json", "w", encoding="utf-8") as f:
        json.dump([{"model": m, "summary": s,
                    "cases": [{"id": c["case"]["id"], "predicted": c["predicted"],
                               "latency": c["latency"], "error": c["error"],
                               "eval": {k: v for k, v in c["eval"].items() if k != "details"}}
                              for c in cs]} for m, s, cs in runs],
                  f, ensure_ascii=False, indent=2, default=str)

    # 3) Rapport lisible (Markdown)
    n_cases = len(runs[0][2])
    lines = [f"# Évaluation de l'extraction — MeetingMind",
             "", f"Date : {datetime.now():%d/%m/%Y %H:%M} · Jeu de test : {n_cases} transcriptions, "
             f"{runs[0][1]['tasks_expected']} tâches annotées à la main.", "",
             "## Résultats globaux", "",
             "| Indicateur | " + " | ".join(m for m, _, _ in runs) + " |",
             "|---|" + "---|" * len(runs)]
    rows = [
        ("Précision (tâches)", "task_precision", pct),
        ("Rappel (tâches)", "task_recall", pct),
        ("F1 (tâches)", "task_f1", pct),
        ("Exactitude des responsables", "owner_accuracy", pct),
        ("Exactitude des échéances", "deadline_accuracy", pct),
        ("Taux de tâches inventées", "invented_task_rate", pct),
        ("Taux de champs inventés (resp./date absents)", "invented_field_rate", pct),
        ("F1 (décisions)", "decision_f1", pct),
        ("Temps moyen par réunion", "latency_avg", lambda x: f"{x:.2f} s" if x else "—"),
        ("Échecs d'appel", "failures", str),
    ]
    for label, key, fmt in rows:
        lines.append(f"| {label} | " + " | ".join(fmt(s[key]) for _, s, _ in runs) + " |")

    lines += ["", "## Détail par cas", ""]
    for model, _, cases in runs:
        lines += [f"### {model}", "",
                  "| Cas | Catégorie | Tâches trouvées | Inventées | Responsables OK | Échéances OK |",
                  "|---|---|---|---|---|---|"]
        for c in cases:
            ev = c["eval"]
            exp = ev["tp"] + ev["fn"]
            lines.append(f"| {c['case']['id']} | {c['case']['category']} | {ev['tp']}/{exp} | "
                         f"{ev['fp']} | {ev['owner_ok']}/{ev['tp']} | {ev['deadline_ok']}/{ev['tp']} |")
        lines.append("")

    lines += ["## Définitions", "",
              "- **Précision** : part des tâches prédites qui existent vraiment dans la réunion.",
              "- **Rappel** : part des tâches réelles retrouvées par l'IA.",
              "- **F1** : moyenne harmonique de la précision et du rappel.",
              "- **Exactitude responsables / échéances** : calculée sur les tâches correctement trouvées ; "
              "« vide » attendu et « vide » prédit compte comme correct.",
              "- **Taux de champs inventés** : parmi les cas où la transcription ne donne **pas** de "
              "responsable ou de date, part des fois où l'IA en a quand même inventé un (hallucination).",
              "- Appariement des tâches : par mots-clés (au moins 50 % des mots-clés attendus retrouvés)."]
    path = RESULTS / f"rapport_{stamp}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description="Évaluation de l'extraction MeetingMind")
    parser.add_argument("--model", help="un modèle Groq (sinon celui du .env)")
    parser.add_argument("--models", nargs="+", help="plusieurs modèles à comparer")
    parser.add_argument("--sleep", type=float, default=2.0, help="pause entre appels (quota Groq)")
    parser.add_argument("--only", nargs="+", help="ids de cas à lancer (ex. t01 t05)")
    args = parser.parse_args()

    dataset = json.loads((ROOT / "eval" / "dataset.json").read_text(encoding="utf-8"))
    if args.only:
        dataset = [c for c in dataset if c["id"] in args.only]

    models = args.models or [args.model]
    runs = [run_model(m, dataset, args.sleep) for m in models]
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    report = write_outputs(runs, stamp)

    print("\n=== Résumé ===")
    for model, s, _ in runs:
        print(f"{model:28} F1 tâches {pct(s['task_f1'])} · resp. {pct(s['owner_accuracy'])} · "
              f"dates {pct(s['deadline_accuracy'])} · champs inventés {pct(s['invented_field_rate'])}")
    print(f"\nRapport : {report}")


if __name__ == "__main__":
    main()
