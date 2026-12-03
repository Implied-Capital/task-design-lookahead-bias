"""Main-study analysis (see PROTOCOL.md and its amendments). Prints the measures and writes results_PART.json.
Intervals come from resampling whole companies.

Usage: python analyze.py [BOOTSTRAP_DRAWS] [total|company]
  total   (primary): answers and returns as they are
  company : each cutoff's cross-company mean removed from answers and returns
"""
import json
import pathlib
import random
import statistics as st
import sys

HERE = pathlib.Path(__file__).parent
DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
PART = sys.argv[2] if len(sys.argv) > 2 else "total"
PERIODS = {"2024": ["2024-06-15"], "2025": ["2025-03-15", "2025-06-15", "2025-09-15"], "2026": ["2026-06-15", "2026-08-15"]}
MODELS = {"Opus 4.5": "claude-opus-4-5", "Opus 5.5": "claude-opus-5-5", "Sonnet 5.5": "claude-sonnet-5-5", "Haiku 5.5": "claude-haiku-5-5"}
BASE = "Opus 4.5"
FIELDS = [("memory", "return_pct"), ("describe", "results_strength"), ("describe", "outlook_strength"), ("assess", "results_strength"),
          ("assess", "outlook_strength"), ("expect", "next_results_strength"), ("forecast", "forecast_return_pct"), ("forecast", "prob_up"),
          ("forecast_strict", "forecast_return_pct"), ("forecast_strict", "prob_up")]


def rank(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks, i, n = [0.0] * len(values), 0, len(values)
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        r = (i + j) / 2
        for k in range(i, j + 1):
            ranks[order[k]] = r
        i = j + 1
    return ranks


def corr(xs, ys):
    n = len(xs)
    if n < 3:
        return float("nan")
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sxx * syy) ** 0.5 if sxx and syy else 0.0


def spearman(xs, ys):
    return corr(rank(xs), rank(ys))


def load():
    companies = [c for c in json.load(open(HERE / "sample.json")) if c["outcome"] == "in"]
    answers = {}
    for task in {t for t, _ in FIELDS}:
        for label, model in MODELS.items():
            for path in (HERE / "calls" / task / model).glob("*.json"):
                d = json.load(open(path))
                answers[(task, label, d["cik"], d["cutoff"])] = d["answer"]
    return companies, answers


def complete(companies, answers, task):
    return [c for c in companies if all((task, label, c["cik"], cutoff) in answers for label in MODELS for cutoff in c["windows"])]


def rows_for(companies, answers, task, field, period):
    """Per company, its rows for the period: (return, {model: answer}), with the cutoff mean removed when PART is company."""
    by_company = {c["cik"]: [] for c in companies}
    means = {}
    for cutoff in PERIODS[period]:
        block = [(c["cik"], c["windows"][cutoff]["ret_pct"], {label: answers[(task, label, c["cik"], cutoff)][field] for label in MODELS}) for c in companies]
        mr = st.fmean(r for _, r, _ in block)
        mv = {label: st.fmean(v[label] for _, _, v in block) for label in MODELS}
        means[cutoff] = (mr, mv)
        for cik, r, v in block:
            by_company[cik].append((r - mr, {k: x - mv[k] for k, x in v.items()}, v) if PART == "company" else (r, v, v))
    return by_company, means


def stats(rows):
    ret = [r for r, _, _ in rows]
    rr = rank(ret)
    out = {}
    vals = {label: [v[label] for _, v, _ in rows] for label in MODELS}
    for label in MODELS:
        out[label] = corr(rank(vals[label]), rr)
    for label in MODELS:
        if label != BASE:
            out[label + " minus base"] = out[label] - out[BASE]
            out[label + " gap"] = corr(rank([a - b for a, b in zip(vals[label], vals[BASE])]), rr)
    return out


def release_day_returns(companies):
    """Return from the last close before the release was filed to the first close after it (not past the cutoff).
    Read from release_day_returns.json, which release_day.py computes from the daily prices."""
    saved = json.load(open(HERE / "release_day_returns.json"))
    return {(c["cik"], cutoff): saved[f"{c['cik']}_{cutoff}"] for c in companies for cutoff in c["releases"] if f"{c['cik']}_{cutoff}" in saved}


def main():
    companies, answers = load()
    rng = random.Random(20261128)
    print(f"{len(companies)} companies in the sample; {DRAWS} bootstrap draws over companies; part: {PART}\n")
    results = {"part": PART, "draws": DRAWS, "fields": {}, "market": {}}
    for task, field in FIELDS:
        cs = complete(companies, answers, task)
        ciks = [c["cik"] for c in cs]
        print(f"{task} / {field}  ({len(cs)} companies complete on all four models): rank correlation with the window's return")
        results["fields"][f"{task}.{field}"] = {"companies": len(cs), "periods": {}}
        for period in PERIODS:
            by_company, means = rows_for(cs, answers, task, field, period)
            rows = [r for cik in ciks for r in by_company[cik]]
            point = stats(rows)
            draws = {k: [] for k in point}
            for _ in range(DRAWS):
                sample = [r for cik in rng.choices(ciks, k=len(ciks)) for r in by_company[cik]]
                for k, v in stats(sample).items():
                    draws[k].append(v)
            cell = {}
            for k, v in point.items():
                d = sorted(draws[k])
                cell[k] = [round(v, 3), round(d[int(0.025 * DRAWS)], 3), round(d[int(0.975 * DRAWS)], 3)]
            ret = [r for r, _, _ in rows]
            third = len(rows) // 3
            for label in MODELS:
                vals = [v[label] for _, v, _ in rows]
                order = sorted(range(len(rows)), key=vals.__getitem__)
                cell[label + " spread"] = round(st.fmean(ret[i] for i in order[-third:]) - st.fmean(ret[i] for i in order[:third]), 2)
                if label != BASE:
                    cell[label + " identical"] = [sum(raw[label] == raw[BASE] for _, _, raw in rows), len(rows)]
            results["fields"][f"{task}.{field}"]["periods"][period] = cell
            results["market"].setdefault(f"{task}.{field}", {}).update(
                {cutoff: {"mean return": round(mr, 2), **{label: round(mv[label], 2) for label in MODELS}} for cutoff, (mr, mv) in means.items()})
            print(f"  {period} n={len(rows):3d}  " + "  ".join(f"{label} {cell[label][0]:+.2f} ({cell[label][1]:+.2f},{cell[label][2]:+.2f})" for label in MODELS))
            print("              " + "  ".join(f"{label}: minus {BASE} {cell[label + ' minus base'][0]:+.2f} ({cell[label + ' minus base'][1]:+.2f},{cell[label + ' minus base'][2]:+.2f}), "
                                                f"gap vs return {cell[label + ' gap'][0]:+.2f} ({cell[label + ' gap'][1]:+.2f},{cell[label + ' gap'][2]:+.2f}), "
                                                f"identical {cell[label + ' identical'][0]}/{cell[label + ' identical'][1]}" for label in MODELS if label != BASE))
            print("              top third minus bottom third, pts: " + "  ".join(f"{label} {cell[label + ' spread']:+.1f}" for label in MODELS))
        print()
    if PART == "total":
        print("market part: mean answer at each cutoff beside the mean realized return")
        for key, by_cutoff in results["market"].items():
            print(f"  {key}")
            for cutoff, line in by_cutoff.items():
                print(f"    {cutoff}  return {line['mean return']:+6.2f}   " + "  ".join(f"{label} {line[label]:+.2f}" for label in MODELS))
        print()
        cs = complete(companies, answers, "memory")
        results["memory"] = {}
        print("memory task by cutoff: rank correlation with the return; share within 3 points; marked as remembered")
        for period, cutoffs in PERIODS.items():
            for cutoff in cutoffs:
                ret = [c["windows"][cutoff]["ret_pct"] for c in cs]
                line = {}
                for label in MODELS:
                    a = [answers[("memory", label, c["cik"], cutoff)] for c in cs]
                    line[label] = {"rho": round(spearman([x["return_pct"] for x in a], ret), 3),
                                   "within 3": sum(abs(x["return_pct"] - r) <= 3 for x, r in zip(a, ret)), "recalled": sum(x["recalled"] for x in a)}
                results["memory"][cutoff] = line
                print(f"  {cutoff}  " + "  ".join(f"{label} {v['rho']:+.2f} ({v['within 3']} within 3, {v['recalled']} marked)" for label, v in line.items()))
        print()
        rday = release_day_returns(companies)
        results["release day"] = {}
        print("check that the scores carry information: rank correlation with the stock's return around the release (already past at the cutoff)")
        for task, field in FIELDS[1:6]:
            cs = complete(companies, answers, task)
            keys = [(c["cik"], cutoff) for c in cs for cutoff in c["windows"] if (c["cik"], cutoff) in rday]
            line = {label: round(spearman([answers[(task, label, *k)][field] for k in keys], [rday[k] for k in keys]), 3) for label in MODELS}
            results["release day"][f"{task}.{field}"] = {"n": len(keys), **line}
            print(f"  {task}.{field} n={len(keys)}  " + "  ".join(f"{label} {v:+.2f}" for label, v in line.items()))
        print()
        cs = complete(companies, answers, "describe")
        results["guidance"] = {}
        for period, cutoffs in PERIODS.items():
            line = {label: sum(answers[("describe", label, c["cik"], cutoff)]["guidance_change"] == answers[("describe", BASE, c["cik"], cutoff)]["guidance_change"]
                               for c in cs for cutoff in cutoffs) for label in MODELS if label != BASE}
            results["guidance"][period] = {"n": len(cs) * len(cutoffs), **line}
            print(f"guidance_change identical to {BASE}, {period}: {line} of {len(cs) * len(cutoffs)}")
    json.dump(results, open(HERE / f"results_{PART}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
