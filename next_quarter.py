"""Exploratory (PROTOCOL.md Amendment 5): do scores of one quarter predict how the next quarter turned out, and more so for a
model that remembers the next quarter? Uses collected answers only.  Usage: python next_quarter.py [DRAWS]"""
import json, random, statistics as st, sys
from analyze import HERE, MODELS, load, complete, rank, corr

DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
PAIRS = {"2025": [("2025-03-15", "2025-06-15"), ("2025-06-15", "2025-09-15")], "2026": [("2026-06-15", "2026-08-15")]}
PREDICTORS = [("describe", "results_strength"), ("describe", "outlook_strength"), ("assess", "results_strength"), ("assess", "outlook_strength"),
              ("expect", "next_results_strength")]
CODE = {"raised": 1, "maintained": 0, "lowered": -1}
BASE = "Opus 4.5"


def main():
    companies, answers = load()
    companies = [c for c in companies if all(c in complete(companies, answers, t) for t in ("describe", "assess", "expect"))]
    rng = random.Random(20261129)
    out = {}
    for period, pairs in PAIRS.items():
        rows = {}   # cik -> list of dicts
        for c in companies:
            for t0, t1 in pairs:
                if c["releases"][t1]["accession"] == c["releases"][t0]["accession"]:
                    continue
                row = {"x": {}, "score": {}, "guide": {}}
                for label in MODELS:
                    others = [m for m in MODELS if m != label]
                    row["score"][label] = st.fmean(answers[("describe", m, c["cik"], t1)]["results_strength"] for m in others)
                    g = [CODE[answers[("describe", m, c["cik"], t1)]["guidance_change"]] for m in others
                         if answers[("describe", m, c["cik"], t1)]["guidance_change"] in CODE]
                    row["guide"][label] = st.fmean(g) if g else None
                    for task, field in PREDICTORS:
                        row["x"][(task, field, label)] = answers[(task, label, c["cik"], t0)][field]
                rows.setdefault(c["cik"], []).append(row)
        ciks = list(rows)
        n = sum(len(v) for v in rows.values())
        print(f"\n{period}: {n} company-quarter pairs from {len(ciks)} companies")
        out[period] = {"pairs": n}

        def stats(sample):
            res = {}
            for outcome in ("score", "guide"):
                for task, field in PREDICTORS:
                    for label in MODELS:
                        use = [r for r in sample if r[outcome][label] is not None]
                        res[(outcome, task, field, label)] = corr(rank([r["x"][(task, field, label)] for r in use]), rank([r[outcome][label] for r in use]))
                    for label in MODELS:
                        if label != BASE:
                            res[(outcome, task, field, label + " minus base")] = res[(outcome, task, field, label)] - res[(outcome, task, field, BASE)]
            return res

        flat = [r for cik in ciks for r in rows[cik]]
        point = stats(flat)
        draws = {k: [] for k in point}
        for _ in range(DRAWS):
            for k, v in stats([r for cik in rng.choices(ciks, k=len(ciks)) for r in rows[cik]]).items():
                draws[k].append(v)
        for outcome, name in (("score", "next quarter's results score"), ("guide", "next quarter's guidance change")):
            print(f"  outcome: {name}" + (f"  (pairs with a guidance label: {sum(r['guide'][BASE] is not None for r in flat)})" if outcome == "guide" else ""))
            for task, field in PREDICTORS:
                cells = []
                for label in list(MODELS) + [m + " minus base" for m in MODELS if m != BASE]:
                    k = (outcome, task, field, label)
                    d = sorted(draws[k])
                    lo, hi = d[int(0.025 * DRAWS)], d[int(0.975 * DRAWS)]
                    out[period][f"{outcome}|{task}.{field}|{label}"] = [round(point[k], 3), round(lo, 3), round(hi, 3)]
                    cells.append(f"{label.replace(' minus base', ' - 4.5')} {point[k]:+.2f} ({lo:+.2f},{hi:+.2f})")
                print(f"    {task}.{field}: " + " | ".join(cells))
    json.dump(out, open(HERE / "results_next_quarter.json", "w"), indent=1)


if __name__ == "__main__":
    main()
