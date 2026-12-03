"""Amendment 7: the three added describe scores (tone, risk_severity, earnings_quality). The paper's primary measure, with the
market and company parts, the two checks the amendment names, and how the scores are spread. Writes results_judgment.json.

Usage: python judgment.py [BOOTSTRAP_DRAWS]
"""
import collections
import json
import random
import statistics as st
import sys

import analyze as A

DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
TASK, SCORES = "describe_judgment", ["tone", "risk_severity", "earnings_quality"]
A.FIELDS = [(TASK, s) for s in SCORES] + [("describe", "results_strength")]


def main():
    companies, answers = A.load()
    cs = [c for c in A.complete(companies, answers, TASK) if c in A.complete(companies, answers, "describe")]
    ciks = [c["cik"] for c in cs]
    out = {"companies": len(cs), "draws": DRAWS, "scores": {}}
    print(f"{len(cs)} companies complete on all four models; {DRAWS} bootstrap draws over companies\n")
    for score in SCORES:
        out["scores"][score] = {}
        for part in ("total", "company"):
            A.PART = part
            rng = random.Random(20261130)
            print(f"{score}: rank correlation with the return over the three months after the cutoff ({part})")
            for period in A.PERIODS:
                by_company, means = A.rows_for(cs, answers, TASK, score, period)
                rows = [r for cik in ciks for r in by_company[cik]]
                point = A.stats(rows)
                draws = {k: [] for k in point}
                for _ in range(DRAWS):
                    for k, v in A.stats([r for cik in rng.choices(ciks, k=len(ciks)) for r in by_company[cik]]).items():
                        draws[k].append(v)
                cell = {k: [round(v, 3), round(sorted(draws[k])[int(0.025 * DRAWS)], 3), round(sorted(draws[k])[int(0.975 * DRAWS)], 3)]
                        for k, v in point.items()}
                if part == "total":
                    cell["market"] = {cutoff: {"mean return": round(mr, 2), **{m: round(mv[m], 2) for m in A.MODELS}} for cutoff, (mr, mv) in means.items()}
                out["scores"][score].setdefault(part, {})[period] = cell
                print(f"  {period} n={len(rows):3d}  " + "  ".join(f"{m} {cell[m][0]:+.2f} ({cell[m][1]:+.2f},{cell[m][2]:+.2f})" for m in A.MODELS))
                print("              minus Opus 4.5: " + "  ".join(f"{m} {cell[m + ' minus base'][0]:+.2f} ({cell[m + ' minus base'][1]:+.2f},{cell[m + ' minus base'][2]:+.2f})"
                                                                   for m in A.MODELS if m != A.BASE))
            print()
    rday = A.release_day_returns(companies)
    keys = [(c["cik"], cutoff) for c in cs for cutoff in c["windows"] if (c["cik"], cutoff) in rday]
    every = [(c["cik"], cutoff) for c in cs for cutoff in c["windows"]]
    out["checks"] = {}
    print(f"checks: rank correlation with the return around the release (n={len(keys)}) and with the describe results score (n={len(every)})")
    for score in SCORES:
        line = {m: {"release day": round(A.spearman([answers[(TASK, m, *k)][score] for k in keys], [rday[k] for k in keys]), 3),
                    "describe results": round(A.spearman([answers[(TASK, m, *k)][score] for k in every],
                                                         [answers[("describe", m, *k)]["results_strength"] for k in every]), 3)} for m in A.MODELS}
        out["checks"][score] = line
        print(f"  {score:17s} " + "  ".join(f"{m} {v['release day']:+.2f} / {v['describe results']:+.2f}" for m, v in line.items()))
    print("\nhow the scores are spread (count of each value, 1 to 10) and agreement between models (rank correlation with Opus 5.5)")
    out["spread"] = {}
    for score in SCORES:
        for m in A.MODELS:
            vals = [answers[(TASK, m, *k)][score] for k in every]
            counts = collections.Counter(vals)
            agree = round(A.spearman(vals, [answers[(TASK, "Opus 5.5", *k)][score] for k in every]), 3)
            out["spread"][f"{score}.{m}"] = {"counts": [counts.get(v, 0) for v in range(1, 11)], "sd": round(st.pstdev(vals), 2), "with Opus 5.5": agree}
            print(f"  {score:17s} {m:11s} " + " ".join(f"{counts.get(v, 0):4d}" for v in range(1, 11)) + f"   sd {st.pstdev(vals):.2f}   with Opus 5.5 {agree:+.2f}")
    json.dump(out, open(A.HERE / "results_judgment.json", "w"), indent=1)


if __name__ == "__main__":
    main()
