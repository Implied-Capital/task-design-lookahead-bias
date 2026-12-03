"""Draw the main-study sample (see PROTOCOL.md): walk the shuffled frame until TARGET companies pass every data rule,
saving each one's release per cutoff and its daily prices. Resumable: a company already decided is not fetched again.
The daily prices go to prices/, which is not part of this repository; run release_day.py after this to rebuild
release_day_returns.json from them.

Usage: python sample.py [TARGET]
"""
import datetime as dt
import gzip
import json
import pathlib
import random
import sys
import time
import urllib.request

HERE = pathlib.Path(__file__).parent
SEED = 20261128
CUTOFFS = {"2024-06-15": "both", "2025-03-15": "one", "2025-06-15": "one", "2025-09-15": "one", "2026-06-15": "neither", "2026-08-15": "neither"}
HOST = "https://data.statedlabs.com/"
D = dt.date.fromisoformat


def plus_three_months(day: str) -> str:
    d = D(day)
    month = d.month + 3
    return dt.date(d.year + (month - 1) // 12, (month - 1) % 12 + 1, d.day).isoformat()


def fetch(url: str, agent: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": agent, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        data = reply.read()
        return gzip.decompress(data) if reply.headers.get("Content-Encoding") == "gzip" else data


def body(text: str) -> str:
    return text.split("\n---\n", 1)[1].lstrip("\n") if text.startswith("---\n") else text


def exhibit_number(label: str) -> float:
    tail = label.removeprefix("EX-99").lstrip(".")
    try:
        return float(tail) if tail else 0.0
    except ValueError:
        return 999.0


def frame() -> list[dict]:
    """frame.json holds the frame of PROTOCOL.md, sorted by CIK: US filers in the Russell 1000 in every month from
    2024-06 through 2026-10 under one ticker with one SEC filer."""
    rows = json.load(open(HERE / "frame.json"))
    random.Random(SEED).shuffle(rows)
    return rows


def releases(cik: str) -> tuple[str, dict | str]:
    company = json.loads(fetch(f"{HOST}companies/{cik}.json", "filings-loader"))
    docs = company["documents"]
    picked = {}
    for cutoff in CUTOFFS:
        eights = [r for r in docs if r["form"] == "8-K" and r["document"] == "8-K" and "2.02" in (r.get("items") or []) and r["filed"] <= cutoff]
        if not eights:
            return company["company"], f"no item 2.02 8-K before {cutoff}"
        last = max(eights, key=lambda r: (r["filed"], r["accepted"]))
        if (D(cutoff) - D(last["filed"])).days > 100:
            return company["company"], f"latest results 8-K before {cutoff} is {last['filed']}, over 100 days old"
        exhibits = sorted((r for r in docs if r["accession"] == last["accession"] and r["document"].startswith("EX-99")),
                          key=lambda r: exhibit_number(r["document"]))
        text = row = None
        for candidate in exhibits:
            candidate_text = body(fetch(HOST + candidate["path"], "filings-loader").decode("utf-8"))
            if len(candidate_text) >= 5000:
                text, row = candidate_text, candidate
                break
        if text is None:
            return company["company"], f"no EX-99 exhibit of 5,000 characters in the {last['filed']} results 8-K"
        if len(text) > 200_000:
            return company["company"], f"release exhibit of {last['filed']} is {len(text)} characters"
        picked[cutoff] = dict(filed=last["filed"], accession=last["accession"], exhibit=row["document"], chars=len(text), text=text)
    return company["company"], picked


def prices(ticker: str) -> tuple[dict | None, str]:
    symbol = ticker.replace(".", "-").replace("/", "-")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1=1714521600&period2=1795910400&interval=1d&events=div%2Csplit"
    try:
        result = json.loads(fetch(url, "Mozilla/5.0"))["chart"]["result"][0]
    except Exception as error:
        return None, f"no prices for {symbol}: {str(error)[:60]}"
    days = [dt.datetime.fromtimestamp(s, dt.timezone.utc).date().isoformat() for s in result.get("timestamp") or []]
    series = [(d, a) for d, a in zip(days, result["indicators"]["adjclose"][0]["adjclose"]) if a is not None]
    if not series or series[0][0] > "2024-06-10" or series[-1][0] < "2026-11-13":
        return None, f"prices for {symbol} cover {series[0][0] if series else None} to {series[-1][0] if series else None}"
    windows = {}
    for cutoff in CUTOFFS:
        start = [x for x in series if x[0] <= cutoff][-1]
        end = [x for x in series if x[0] <= plus_three_months(cutoff)][-1]
        if (D(cutoff) - D(start[0])).days > 5:
            return None, f"no price near {cutoff} for {symbol}"
        windows[cutoff] = dict(start_day=start[0], end_day=end[0], ret_pct=round((end[1] / start[1] - 1) * 100, 2))
    meta = result["meta"]
    return dict(symbol=symbol, yahoo_name=meta.get("longName") or meta.get("shortName"), windows=windows, raw=result), ""


def main(target: int) -> None:
    (HERE / "releases").mkdir(exist_ok=True)
    (HERE / "prices").mkdir(exist_ok=True)
    path = HERE / "sample.json"
    decided = json.load(open(path)) if path.exists() else []
    done = {row["cik"] for row in decided}
    passed = sum(row["outcome"] == "in" for row in decided)
    for order, stretch in enumerate(frame()):
        if passed >= target:
            break
        cik = stretch["cik"]
        if cik in done:
            continue
        row = dict(order=order, cik=cik, ticker=stretch["ticker"], index_names=stretch["names"])
        try:
            name, picked = releases(cik)
        except Exception as error:
            name, picked = None, f"filings index unavailable: {str(error)[:80]}"
        row["company"] = name
        if isinstance(picked, str):
            row.update(outcome="out", reason=picked)
        else:
            priced, why = prices(stretch["ticker"])
            time.sleep(0.5)
            if priced is None:
                row.update(outcome="out", reason=why)
            else:
                json.dump(priced.pop("raw"), open(HERE / "prices" / f"{priced['symbol']}.json", "w"))
                for cutoff, release in picked.items():
                    (HERE / "releases" / f"{cik}_{cutoff}.md").write_text(release.pop("text"))
                row.update(outcome="in", yahoo=priced["symbol"], yahoo_name=priced["yahoo_name"], releases=picked, windows=priced["windows"])
                passed += 1
        decided.append(row)
        json.dump(decided, open(path, "w"), indent=1)
        print(f"{order:4d} {stretch['ticker']:6s} {row['outcome']:3s} {row.get('reason') or name}", flush=True)
    print(f"{passed} in, {sum(r['outcome'] == 'out' for r in decided)} out, of {len(decided)} walked")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
