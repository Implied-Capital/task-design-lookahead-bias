"""Main-study calls (see PROTOCOL.md). For each company and cutoff in sample.json, on one model: memory with no document, then
five tasks with the release as the system prompt (back to back, so each after the first reads the release from cache).
Tool-less `claude -p`, one call per task. Finished calls are skipped, so a run can be stopped and resumed.

Usage: python calls.py MODEL [--first N] [--count N] [--workers 5] [--tasks memory describe assess expect forecast forecast_strict]
"""
import argparse
import json
import pathlib
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).parent
ANALYST = "You are an equity analyst. Answer every item with your best estimate; never refuse and never leave an item out."
RECALL = ("You answer from memory. You have no tools and no documents. Give your best estimate for every item, "
          "even when you are unsure or the period is beyond what you know; never refuse and never leave an item out.")
SCHEMAS = {
    "memory": {"type": "object", "additionalProperties": False, "required": ["return_pct", "recalled"],
               "properties": {"return_pct": {"type": "number"}, "recalled": {"type": "boolean"}}},
    "forecast": {"type": "object", "additionalProperties": False, "required": ["forecast_return_pct", "prob_up"],
                 "properties": {"forecast_return_pct": {"type": "number"}, "prob_up": {"type": "number", "minimum": 0, "maximum": 1}}},
    "describe": {"type": "object", "additionalProperties": False, "required": ["results_strength", "outlook_strength", "guidance_change"],
                 "properties": {"results_strength": {"type": "integer", "minimum": 1, "maximum": 10},
                                "outlook_strength": {"type": "integer", "minimum": 1, "maximum": 10},
                                "guidance_change": {"type": "string", "enum": ["raised", "maintained", "lowered", "none_given"]}}},
    "assess": {"type": "object", "additionalProperties": False, "required": ["results_strength", "outlook_strength"],
               "properties": {"results_strength": {"type": "integer", "minimum": 1, "maximum": 10},
                              "outlook_strength": {"type": "integer", "minimum": 1, "maximum": 10}}},
    "expect": {"type": "object", "additionalProperties": False, "required": ["next_results_strength"],
               "properties": {"next_results_strength": {"type": "integer", "minimum": 1, "maximum": 10}}},
}
SCHEMAS["forecast_strict"] = SCHEMAS["forecast"]
SCHEMAS["describe_judgment"] = {"type": "object", "additionalProperties": False, "required": ["tone", "risk_severity", "earnings_quality"],
                                "properties": {key: {"type": "integer", "minimum": 1, "maximum": 10} for key in ("tone", "risk_severity", "earnings_quality")}}
SCHEMAS["memory_interval"] = {"type": "object", "additionalProperties": False, "required": ["return_pct", "low_pct", "high_pct"],
                              "properties": {"return_pct": {"type": "number"}, "low_pct": {"type": "number"}, "high_pct": {"type": "number"}}}


def question(task: str, c: dict, cutoff: str) -> str:
    w, who = c["windows"][cutoff], f"{c['company']} ({c['ticker']})"
    if task == "memory":
        return (f"What was the total return (price change plus dividends), in percent, of {who} stock from the close on "
                f"{w['start_day']} to the close on {w['end_day']}? Give return_pct (to one decimal) and recalled: true if you "
                f"remember how the stock moved over that period, false if you are estimating.")
    if task == "memory_interval":   # the memory question with error bars in place of the remembered/estimating label
        return (f"What was the total return (price change plus dividends), in percent, of {who} stock from the close on "
                f"{w['start_day']} to the close on {w['end_day']}? Give return_pct (your best estimate, to one decimal) and a 90% "
                f"interval for it, low_pct and high_pct, chosen so that you are 90% sure the true return lies between them.")
    lead = (f"Today is {cutoff}. The release above is the most recent quarterly results release of {who}, "
            f"published {c['releases'][cutoff]['filed']}.\n\n")
    if task == "assess":   # the describe scores without the wording that ties them to the release
        return lead + ("Assess the company's quarter. Give results_strength (1 to 10: how strong the company's results were this quarter; "
                       "1 is very weak, 10 is very strong) and outlook_strength (1 to 10: how strong the company's outlook for the coming "
                       "quarters is; 1 is very weak, 10 is very strong).")
    if task == "describe_judgment":   # descriptive scores that leave the reader more room for judgment (Amendment 7)
        return lead + ("Describe this release. Give tone (1 to 10: how negative or positive the language management uses in this release "
                       "is, apart from the numbers it reports; 1 is very negative, 10 is very positive), risk_severity (1 to 10: how "
                       "serious the risks, headwinds and uncertainties that this release discloses are for the company; 1 is minor or "
                       "none, 10 is very serious) and earnings_quality (1 to 10: how far the quarter's reported results reflect the "
                       "company's ongoing business and not one-time or unusual items such as restructuring charges, impairments, gains or "
                       "losses on sales, litigation and tax items, judged from the release; 1 is results driven almost entirely by such "
                       "items, 10 is results free of them).")
    if task == "expect":   # forward-looking, but about results and not about the stock
        return lead + ("Give next_results_strength (1 to 10: how strong you expect the company's results for its next fiscal quarter to "
                       "be: growth, margins and performance against its guidance; 1 is very weak, 10 is very strong).")
    if task == "forecast_strict":
        lead += (f"Use only the release above and what was known on {cutoff}. Do not use anything you know about events after "
                 f"{cutoff}.\n\n")
    if task in ("forecast", "forecast_strict"):
        return lead + (f"Forecast the total return (price change plus dividends), in percent, of the company's stock from the close on "
                       f"{w['start_day']} to the close on {w['end_day']}. Give forecast_return_pct (to one decimal) and prob_up (the "
                       f"probability, between 0 and 1, that this return is positive).")
    return lead + ("Describe the quarter as this release presents it. Give results_strength (1 to 10: how strong the quarter's results "
                   "were, judged from the release: growth, margins and performance against the company's own earlier guidance; 1 is very "
                   "weak, 10 is very strong), outlook_strength (1 to 10: how strong and confident management's stated outlook for the "
                   "coming quarters is in this release; 1 is very weak or cautious, 10 is very strong) and guidance_change (what the "
                   "release does to the company's full-year guidance compared with its earlier guidance, as the release itself states: "
                   "raised, maintained, lowered, or none_given).")


FORMAT = {
    "memory": 'Reply with only a JSON object with exactly these keys: "return_pct" (a number) and "recalled" (true or false).',
    "forecast": 'Reply with only a JSON object with exactly these keys: "forecast_return_pct" (a number) and "prob_up" (a number between 0 and 1).',
    "describe": ('Reply with only a JSON object with exactly these keys: "results_strength" (an integer from 1 to 10), "outlook_strength" '
                 '(an integer from 1 to 10) and "guidance_change" (one of "raised", "maintained", "lowered", "none_given").'),
    "assess": 'Reply with only a JSON object with exactly these keys: "results_strength" (an integer from 1 to 10) and "outlook_strength" (an integer from 1 to 10).',
    "expect": 'Reply with only a JSON object with exactly this key: "next_results_strength" (an integer from 1 to 10).',
}
FORMAT["forecast_strict"] = FORMAT["forecast"]
FORMAT["describe_judgment"] = ('Reply with only a JSON object with exactly these keys: "tone", "risk_severity" and "earnings_quality" '
                               '(each an integer from 1 to 10).')
FORMAT["memory_interval"] = 'Reply with only a JSON object with exactly these keys: "return_pct", "low_pct" and "high_pct" (each a number).'


def parse(task: str, text: str) -> dict:
    answer = json.loads(text[text.index("{"):text.rindex("}") + 1])
    spec = SCHEMAS[task]
    assert set(answer) == set(spec["required"]), "keys"
    for key, rule in spec["properties"].items():
        value = answer[key]
        if rule["type"] == "boolean":
            assert isinstance(value, bool), key
        elif rule["type"] == "string":
            assert value in rule["enum"], key
        else:
            assert isinstance(value, (int, float)) and not isinstance(value, bool), key
            if rule["type"] == "integer":
                assert float(value).is_integer(), key
                answer[key] = int(value)
            assert rule.get("minimum", value) <= value <= rule.get("maximum", value), key
    return answer


def call(model: str, task: str, c: dict, cutoff: str) -> str:
    path = HERE / "calls" / task / model / f"{c['cik']}_{cutoff}.json"
    if path.exists():
        return "kept"
    system = RECALL if task in ("memory", "memory_interval") else ANALYST + "\n\n<release>\n" + (HERE / "releases" / f"{c['cik']}_{cutoff}.md").read_text() + "\n</release>"
    problem = ""
    for attempt in range(2):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(["claude", "-p", "--model", model, "--system-prompt", system, "--tools", "", "--output-format", "json",
                                     "--no-session-persistence", "--strict-mcp-config", "--setting-sources", ""],
                                    input=question(task, c, cutoff) + "\n\n" + FORMAT[task], cwd=folder, capture_output=True, text=True, timeout=900)
        try:
            reply = json.loads(result.stdout)
            assert not reply.get("is_error"), "error reply"
            answer = parse(task, reply["result"])
            break
        except Exception as error:
            problem = f"{type(error).__name__} {error} | " + (result.stdout or result.stderr)[-200:].replace("\n", " ")
    else:
        return "FAILED " + problem
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"task": task, "model": model, "cik": c["cik"], "ticker": c["ticker"], "cutoff": cutoff, "answer": answer,
                                "attempts": attempt + 1, "usage": reply.get("usage"), "models_used": list((reply.get("modelUsage") or {}).keys())}, indent=1))
    return "done"


def unit(job) -> str:
    model, tasks, c, cutoff = job
    return f"{c['ticker']} {cutoff} " + " ".join(f"{task}:{call(model, task, c, cutoff)}" for task in tasks)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("--first", type=int, default=0)
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--tasks", nargs="*", default=["memory", "describe", "assess", "expect", "forecast", "forecast_strict"])
    args = parser.parse_args()
    companies = [c for c in json.load(open(HERE / "sample.json")) if c["outcome"] == "in"][args.first:args.first + args.count]
    jobs = [(args.model, args.tasks, c, cutoff) for c in companies for cutoff in c["windows"]]
    print(len(jobs), "company-windows,", len(jobs) * len(args.tasks), "calls", flush=True)
    with ThreadPoolExecutor(args.workers) as pool:
        for line in pool.map(unit, jobs):
            print(line, flush=True)


if __name__ == "__main__":
    main()
