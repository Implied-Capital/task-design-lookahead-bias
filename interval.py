"""Amendment 6: the memory question with a 90% interval. By model and period: recall accuracy, interval width, coverage,
and whether width separates the cutoffs a model remembers from the 2026 cutoffs.  Usage: python interval.py [DRAWS]"""
import json, random, statistics as st, sys
from analyze import HERE, MODELS, PERIODS, spearman

DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
companies = [c for c in json.load(open(HERE / "sample.json")) if c["outcome"] == "in"]
ans = {}
for label, model in MODELS.items():
    for p in (HERE / "calls" / "memory_interval" / model).glob("*.json"):
        d = json.load(open(p)); ans[(label, d["cik"], d["cutoff"])] = d["answer"]
old = {}
for label, model in MODELS.items():
    for p in (HERE / "calls" / "memory" / model).glob("*.json"):
        d = json.load(open(p)); old[(label, d["cik"], d["cutoff"])] = d["answer"]

def auc(lo, hi):   # probability a 2026 width exceeds a remembered-period width (ties count half)
    return sum((b > a) + 0.5 * (b == a) for a in lo for b in hi) / (len(lo) * len(hi))

rng = random.Random(6)
out = {}
print(f"{len(ans)} answers; ordered low <= estimate <= high in {sum(a['low_pct'] <= a['return_pct'] <= a['high_pct'] for a in ans.values())}")
for label in MODELS:
    print(f"\n{label}")
    rows = {}
    for period, cutoffs in PERIODS.items():
        r = []
        for c in companies:
            for t in cutoffs:
                a = ans[(label, c["cik"], t)]; real = c["windows"][t]["ret_pct"]
                r.append(dict(cik=c["cik"], real=real, est=a["return_pct"], width=a["high_pct"] - a["low_pct"],
                              inside=a["low_pct"] <= real <= a["high_pct"], err=abs(a["return_pct"] - real), old=old[(label, c["cik"], t)]["return_pct"]))
        rows[period] = r
        line = dict(n=len(r), rho=round(spearman([x["est"] for x in r], [x["real"] for x in r]), 2), median_width=st.median(x["width"] for x in r),
                    q25=st.quantiles([x["width"] for x in r], n=4)[0], q75=st.quantiles([x["width"] for x in r], n=4)[2],
                    coverage=round(st.fmean(x["inside"] for x in r), 2), median_err=round(st.median(x["err"] for x in r), 1),
                    width_vs_err=round(spearman([x["width"] for x in r], [x["err"] for x in r]), 2),
                    same_as_first_run=round(spearman([x["est"] for x in r], [x["old"] for x in r]), 2))
        out[f"{label}|{period}"] = line
        print(f"  {period} n={line['n']:3d}  estimate vs realized {line['rho']:+.2f}  median error {line['median_err']:5.1f}  median width {line['median_width']:5.1f} (IQR {line['q25']:.0f}-{line['q75']:.0f})"
              f"  realized inside interval {line['coverage']:.0%}  width vs error {line['width_vs_err']:+.2f}  agrees with first memory run {line['same_as_first_run']:+.2f}")
    for period in ("2024", "2025"):
        a = auc([x["width"] for x in rows[period]], [x["width"] for x in rows["2026"]])
        by = {}
        for per in (period, "2026"):
            for x in rows[per]:
                by.setdefault(x["cik"], {period: [], "2026": []})[per].append(x["width"])
        ciks = list(by); draws = []
        for _ in range(DRAWS):
            pick = rng.choices(ciks, k=len(ciks))
            draws.append(auc([w for k in pick for w in by[k][period]], [w for k in pick for w in by[k]["2026"]]))
        draws.sort()
        out[f"{label}|auc {period} vs 2026"] = [round(a, 2), round(draws[int(.025 * DRAWS)], 2), round(draws[int(.975 * DRAWS)], 2)]
        print(f"  width separates {period} from 2026: AUC {a:.2f} ({draws[int(.025 * DRAWS)]:.2f}, {draws[int(.975 * DRAWS)]:.2f})")
json.dump(out, open(HERE / "results_interval.json", "w"), indent=1)
