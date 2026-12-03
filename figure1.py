"""Rows of the paper's Figure 1 that combine several scores: the average of the scores' rank correlations with the three-month
return, with risk_severity reversed so that lookahead bias would be positive for every score. Intervals resample companies.
Writes results_figure1.json. Usage: python figure1.py [DRAWS]"""
import json
import random
import sys

import numpy as np
from scipy.stats import rankdata

import analyze as A

DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
ROWS = {"describe: results and outlook": [("describe", "results_strength", 1), ("describe", "outlook_strength", 1)],
        "describe: tone, risk, and quality": [("describe_judgment", "tone", 1), ("describe_judgment", "risk_severity", -1), ("describe_judgment", "earnings_quality", 1)],
        "assess": [("assess", "results_strength", 1), ("assess", "outlook_strength", 1)]}
A.FIELDS = [(t, f) for parts in ROWS.values() for t, f, _ in parts]


def rho(a, b):
    return float(np.corrcoef(rankdata(a), rankdata(b))[0, 1])


def main():
    companies, answers = A.load()
    ciks = [c["cik"] for c in companies]
    rng, out = random.Random(20261201), {}
    for period in ("2025", "2026"):
        keys = [(c["cik"], cutoff) for c in companies for cutoff in A.PERIODS[period]]
        ret = np.array([c["windows"][cutoff]["ret_pct"] for c in companies for cutoff in A.PERIODS[period]])
        rows_of = {cik: [i for i, k in enumerate(keys) if k[0] == cik] for cik in ciks}
        vals = {(t, f, m): np.array([answers[(t, m, *k)][f] for k in keys], dtype=float) for t, f in A.FIELDS for m in A.MODELS}
        stat = lambda idx: {(row, m): float(np.mean([s * rho(vals[(t, f, m)][idx], ret[idx]) for t, f, s in parts])) for row, parts in ROWS.items() for m in A.MODELS}
        point = stat(np.arange(len(keys)))
        draws = {k: [] for k in point}
        for _ in range(DRAWS):
            idx = np.array([i for cik in rng.choices(ciks, k=len(ciks)) for i in rows_of[cik]])
            for k, v in stat(idx).items():
                draws[k].append(v)
        for (row, m), v in point.items():
            out.setdefault(row, {}).setdefault(period, {})[m] = [round(v, 3), round(float(np.quantile(draws[(row, m)], 0.025)), 3), round(float(np.quantile(draws[(row, m)], 0.975)), 3)]
            print(period, row, m, out[row][period][m])
    json.dump(out, open(A.HERE / "results_figure1.json", "w"), indent=1)


if __name__ == "__main__":
    main()
