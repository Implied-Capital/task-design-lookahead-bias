"""Compute each release's release-day return from the daily prices that sample.py saves in prices/, and write
release_day_returns.json (keyed CIK_CUTOFF, in percent). The daily prices are not part of this repository.

Usage: python release_day.py
"""
import datetime as dt
import json
import pathlib

HERE = pathlib.Path(__file__).parent


def release_day_returns(companies):
    """Return from the last close before the release was filed to the first close after it (not past the cutoff)."""
    out = {}
    for c in companies:
        raw = json.load(open(HERE / "prices" / f"{c['yahoo']}.json"))
        days = [dt.datetime.fromtimestamp(s, dt.timezone.utc).date().isoformat() for s in raw["timestamp"]]
        series = [(d, a) for d, a in zip(days, raw["indicators"]["adjclose"][0]["adjclose"]) if a is not None]
        for cutoff, rel in c["releases"].items():
            before = [x for x in series if x[0] < rel["filed"]]
            after = [x for x in series if rel["filed"] < x[0] <= cutoff] or [x for x in series if rel["filed"] <= x[0] <= cutoff]
            if before and after:
                out[(c["cik"], cutoff)] = (after[0][1] / before[-1][1] - 1) * 100
    return out


if __name__ == "__main__":
    companies = [c for c in json.load(open(HERE / "sample.json")) if c["outcome"] == "in"]
    returns = release_day_returns(companies)
    json.dump({f"{cik}_{cutoff}": v for (cik, cutoff), v in sorted(returns.items())}, open(HERE / "release_day_returns.json", "w"), indent=0)
    print(len(returns), "release-day returns")
