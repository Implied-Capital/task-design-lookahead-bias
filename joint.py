"""Amendment 8: a joint test of the describe features. A second-stage model is fitted to all of a model's describe
features at once and scored on held-out companies, so that lookahead bias hidden in combinations of scores, or in a
relationship that is not monotonic, has a chance to show. Design in PROTOCOL.md. Writes results_joint.json.

Usage: python joint.py [BOOTSTRAP_DRAWS]
"""
import json
import random
import sys

import numpy as np
from joblib import Parallel, delayed
from scipy.stats import rankdata
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge

import analyze as A

DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
A.FIELDS = [("describe", "results_strength"), ("describe_judgment", "tone"), ("expect", "next_results_strength")]
BASE, NEWER = A.BASE, [m for m in A.MODELS if m != A.BASE]
GUIDANCE = ["raised", "maintained", "lowered", "none_given"]
FITTERS = ["ridge", "forest", "boosting"]
REPEATS, FOLDS, ALPHAS = 10, 10, [0.1, 1, 10, 100, 1000]
SETS = {f"describe {m}": [(m, "describe")] for m in A.MODELS}
SETS |= {f"describe+expect {m}": [(m, "describe"), (m, "expect")] for m in A.MODELS}
SETS |= {f"base+describe {m}": [(BASE, "describe"), (m, "describe")] for m in NEWER}
SETS |= {f"base+expect {m}": [(BASE, "describe"), (m, "expect")] for m in NEWER}


def columns(answers, model, kind, key):
    if kind == "expect":
        return [answers[("expect", model, *key)]["next_results_strength"]]
    d, j = answers[("describe", model, *key)], answers[("describe_judgment", model, *key)]
    return [d["results_strength"], d["outlook_strength"], j["tone"], j["risk_severity"], j["earnings_quality"]] + [float(d["guidance_change"] == g) for g in GUIDANCE]


def matrix(answers, spec, keys):
    return np.array([[v for model, kind in spec for v in columns(answers, model, kind, k)] for k in keys], dtype=float)


def split(groups, n, seed):
    names = sorted(set(groups))
    random.Random(seed).shuffle(names)
    fold = {g: i % n for i, g in enumerate(names)}
    return np.array([fold[g] for g in groups])


def standardize(train, test):
    mean, sd = train.mean(0), train.std(0)
    sd[sd == 0] = 1
    return (train - mean) / sd, (test - mean) / sd


def fit_predict(fitter, x, y, groups, xt, seed):
    target = (rankdata(y) - 1) / max(len(y) - 1, 1)
    if fitter == "ridge":
        inner, errors = split(groups, 5, seed), []
        for alpha in ALPHAS:
            err = 0.0
            for f in range(5):
                a, b = standardize(x[inner != f], x[inner == f])
                err += ((Ridge(alpha=alpha).fit(a, target[inner != f]).predict(b) - target[inner == f]) ** 2).sum()
            errors.append(err)
        a, b = standardize(x, xt)
        return Ridge(alpha=ALPHAS[int(np.argmin(errors))]).fit(a, target).predict(b)
    if fitter == "forest":
        model = RandomForestRegressor(n_estimators=300, min_samples_leaf=10, max_features=1 / 3, random_state=seed % 2**32)
    else:
        model = GradientBoostingRegressor(n_estimators=200, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=seed % 2**32)
    return model.fit(x, target).predict(xt)


def held_out(x, y, groups, fitter, seed):
    """Each observation's prediction from models fitted without its company, averaged over the repeats."""
    pred = np.zeros(len(y))
    for rep in range(REPEATS):
        fold = split(groups, FOLDS, seed * 1000 + rep)
        for f in range(FOLDS):
            tr, te = fold != f, fold == f
            pred[te] += fit_predict(fitter, x[tr], y[tr], [g for g, keep in zip(groups, tr) if keep], x[te], seed * 1000 + rep * 10 + f)
    return pred / REPEATS


def spearman(a, b):
    ra, rb = rankdata(a), rankdata(b)
    return float(np.corrcoef(ra, rb)[0, 1]) if ra.std() and rb.std() else 0.0


def comparisons(s):
    out = {name: s[name] for name in SETS}
    for m in NEWER:
        out[f"own minus base {m}"] = s[f"describe {m}"] - s[f"describe {BASE}"]
        out[f"increment {m}"] = s[f"base+describe {m}"] - s[f"describe {BASE}"]
        out[f"control increment {m}"] = s[f"base+expect {m}"] - s[f"describe {BASE}"]
    for m in A.MODELS:
        out[f"control own {m}"] = s[f"describe+expect {m}"] - s[f"describe {m}"]
    return out


def with_intervals(preds, y, groups, rng):
    """Point values and 95% intervals from resampling companies over the held-out predictions."""
    point = comparisons({name: spearman(p, y) for name, p in preds.items()})
    names = sorted(set(groups))
    rows = {g: [i for i, x in enumerate(groups) if x == g] for g in names}
    draws = {k: [] for k in point}
    for _ in range(DRAWS):
        idx = np.array([i for g in rng.choices(names, k=len(names)) for i in rows[g]])
        for k, v in comparisons({name: spearman(p[idx], y[idx]) for name, p in preds.items()}).items():
            draws[k].append(v)
    return {k: [round(v, 3), round(float(np.quantile(draws[k], 0.025)), 3), round(float(np.quantile(draws[k], 0.975)), 3)] for k, v in point.items()}


def window_end(cutoff):
    y, m, d = map(int, cutoff.split("-"))
    return f"{y + (m + 3 > 12)}-{(m + 2) % 12 + 1:02d}-{d:02d}"


def show(title, cell):
    print(title)
    print("    own features:        " + "  ".join(f"{m} {cell[f'describe {m}'][0]:+.2f} ({cell[f'describe {m}'][1]:+.2f},{cell[f'describe {m}'][2]:+.2f})" for m in A.MODELS))
    for label, key in (("minus Opus 4.5:     ", "own minus base"), ("increment over 4.5: ", "increment"), ("control, increment: ", "control increment")):
        print(f"    {label} " + "  ".join(f"{m} {cell[f'{key} {m}'][0]:+.2f} ({cell[f'{key} {m}'][1]:+.2f},{cell[f'{key} {m}'][2]:+.2f})" for m in NEWER))
    print("    control, own:        " + "  ".join(f"{m} {cell[f'control own {m}'][0]:+.2f} ({cell[f'control own {m}'][1]:+.2f},{cell[f'control own {m}'][2]:+.2f})" for m in A.MODELS))


def main():
    companies, answers = A.load()
    cs = companies
    for task in ("describe", "describe_judgment", "expect"):
        cs = [c for c in cs if c in A.complete(companies, answers, task)]
    print(f"{len(cs)} companies; {REPEATS} repeats of {FOLDS}-fold cross-validation with companies held out; {DRAWS} bootstrap draws\n")
    out = {"companies": len(cs), "draws": DRAWS, "cross-validated": {}, "walk-forward": {}}

    jobs = []
    for period, cutoffs in A.PERIODS.items():
        keys = [(c["cik"], cutoff) for c in cs for cutoff in cutoffs]
        ret = {k: c["windows"][k[1]]["ret_pct"] for c in cs for k in [(c["cik"], cutoff) for cutoff in cutoffs]}
        mean = {cutoff: np.mean([ret[k] for k in keys if k[1] == cutoff]) for cutoff in cutoffs}
        for part in ("total", "company"):
            y = np.array([ret[k] - (mean[k[1]] if part == "company" else 0) for k in keys])
            for fitter in FITTERS:
                for name, spec in SETS.items():
                    jobs.append((period, part, fitter, name, matrix(answers, spec, keys), y, [k[0] for k in keys]))
    preds = Parallel(n_jobs=-1)(delayed(held_out)(x, y, groups, fitter, 20261201) for _, _, fitter, _, x, y, groups in jobs)
    table = {}
    for (period, part, fitter, name, _, y, groups), p in zip(jobs, preds):
        table.setdefault((part, fitter, period), {"y": y, "groups": groups, "preds": {}})["preds"][name] = p
    rng = random.Random(20261201)
    for part in ("total", "company"):
        for fitter in FITTERS:
            for period in A.PERIODS:
                t = table[(part, fitter, period)]
                cell = with_intervals(t["preds"], t["y"], t["groups"], rng)
                out["cross-validated"].setdefault(part, {}).setdefault(fitter, {})[period] = cell
                show(f"cross-validated, {part}, {fitter}, {period} (n={len(t['y'])}): rank correlation of held-out predictions with the return", cell)
            print()

    # walk-forward: fit on earlier cutoffs whose windows had ended by the test cutoff
    every = [cutoff for cutoffs in A.PERIODS.values() for cutoff in cutoffs]
    tests = {"2025 (June, September)": ["2025-06-15", "2025-09-15"], "2026": A.PERIODS["2026"]}
    for fitter in FITTERS:
        for label, cutoffs in tests.items():
            preds, y, groups = {name: [] for name in SETS}, [], []
            for test in cutoffs:
                train = [c for c in every if c < test and window_end(c) <= test]
                ktr = [(c["cik"], cutoff) for c in cs for cutoff in train]
                kte = [(c["cik"], test) for c in cs]
                ytr = np.array([c["windows"][cutoff]["ret_pct"] for c in cs for cutoff in train])
                y += [c["windows"][test]["ret_pct"] for c in cs]
                groups += [c["cik"] for c in cs]
                for name, spec in SETS.items():
                    preds[name] += list(fit_predict(fitter, matrix(answers, spec, ktr), ytr, [k[0] for k in ktr], matrix(answers, spec, kte), 20261201))
            cell = with_intervals({k: np.array(v) for k, v in preds.items()}, np.array(y), groups, rng)
            out["walk-forward"].setdefault(fitter, {})[label] = cell
            show(f"walk-forward, {fitter}, test cutoffs {label} (n={len(y)})", cell)
        print()
    json.dump(out, open(A.HERE / "results_joint.json", "w"), indent=1)


if __name__ == "__main__":
    main()
