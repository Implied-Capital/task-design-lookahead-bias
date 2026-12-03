# Replication files for "Describe, Don't Predict: Task Design as a Lever for Controlling Lookahead Bias"

Code and data for the paper by Zach McCormick (Implied Capital, December 2026):
https://statedlabs.com/task-design-lookahead-bias.pdf

The paper measures lookahead bias in signals that large language models (LLMs) generate from earnings releases, and
shows that it depends on the task the LLM is given. Four LLMs each answer eight calls for 100 randomly drawn Russell 1000
companies at six cutoff dates: 19,200 calls. Every answer is here, with the releases the LLMs read, the realized
returns, and the code that turns them into the paper's tables.

## What is here

| Path | Contents |
| --- | --- |
| `PROTOCOL.md` | The study protocol and its amendments, in the order they were written. |
| `frame.json` | The sampling frame: 839 US companies in the Russell 1000 in every month from June 2024 through October 2026. |
| `sample.py` | Draws the sample from the frame and fetches each company's releases and prices. |
| `sample.json` | Every company walked in the draw, with its outcome. For the 100 in the sample: the release used at each cutoff and the stock's return over each three-month window. |
| `releases/` | The 600 earnings releases, one per company and cutoff, as the LLMs received them. |
| `calls.py` | The prompts and the code that makes the LLM calls. |
| `calls/TASK/MODEL/CIK_CUTOFF.json` | The 19,200 answers, one file per call, with token usage. |
| `release_day.py`, `release_day_returns.json` | Each stock's return from the close before its release to the close after it. |
| `analyze.py`, `interval.py`, `next_quarter.py`, `judgment.py`, `figure1.py`, `joint.py` | The analysis. |
| `results_*.json`, `output/*.txt` | What the analysis scripts write and print. |
| `calls_first5_schema_variant/` | 180 calls made under an earlier reply format and set aside (Amendment 1 of the protocol). They are not part of the results. |

The folders in `calls/` use the protocol's task names. The paper's names for them:

| Folder | Task in the paper |
| --- | --- |
| `memory` | Memory, with label |
| `memory_interval` | Memory, with interval |
| `describe` | Describe: results and outlook |
| `describe_judgment` | Describe: tone, risk, and quality |
| `assess` | Assess |
| `expect` | Expect |
| `forecast` | Forecast, no instruction |
| `forecast_strict` | Forecast, with instruction |

The LLMs are Claude Opus 4.5 (`claude-opus-4-5`), Claude Opus 5.5 (`claude-opus-5-5`), Claude Sonnet 5.5
(`claude-sonnet-5-5`) and Claude Haiku 5.5 (`claude-haiku-5-5`).

## Reproducing the tables

The analysis needs Python 3.12 and the packages in `requirements.txt`. It reads only the files in this repository
and makes no LLM calls.

```
pip install -r requirements.txt
python analyze.py 10000 total
python analyze.py 10000 company
python interval.py
python next_quarter.py
python judgment.py 10000
python figure1.py 10000
python joint.py 10000
```

Random seeds are fixed, so each script rewrites its `results_*.json` file with the same numbers. On a laptop the seven
commands take about 20 minutes in all, half of it in `joint.py`.

| In the paper | Script | Results file |
| --- | --- | --- |
| Tables 3, 4 and 8 (rank correlations by task at the 2025, 2026 and 2024 cutoffs) | `analyze.py 10000 total`; `judgment.py` for the tone, risk severity and earnings quality rows | `results_total.json`, `results_judgment.json` |
| Figure 1 | the same, and `figure1.py` for the rows that average several scores | `results_total.json`, `results_figure1.json` |
| Table 5 (Memory with a 90% interval) | `interval.py` | `results_interval.json` |
| Table 6 (Memory by cutoff) | `analyze.py 10000 total` | `results_total.json`, under `memory` |
| Table 7 (next quarter's results) | `next_quarter.py` | `results_next_quarter.json` |
| Table 9 (market component) | `analyze.py 10000 total` | `results_total.json`, under `market` |
| Tables 10, 11 and 13 (second-stage models) | `joint.py` | `results_joint.json` |
| Table 12 (differences from Opus 4.5 for tone, risk severity and earnings quality) | `judgment.py` | `results_judgment.json` |
| Company-specific component (Section 6.8) | `analyze.py 10000 company` | `results_company.json` |
| Release-day checks (Sections 6.5 and 6.6) | `analyze.py 10000 total`, `judgment.py` | `results_total.json` under `release day`, `results_judgment.json` under `checks` |

## Repeating the LLM calls

`calls.py` makes each call through the Claude Code command line (`claude -p`) with no tools, so it needs Claude Code
installed and signed in. A call that already has a file in `calls/` is skipped; to repeat calls, move `calls/` aside
first.

```
python calls.py claude-opus-5-5
python calls.py claude-opus-5-5 --tasks memory_interval describe_judgment
```

The first command runs the six tasks of the original design and the second the two added later. An LLM's answers
vary from one call to the next, so repeated calls will not match the saved answers exactly.

## Redrawing the sample

`python sample.py` walks the shuffled frame and fetches each company's releases from the public filings set at
https://data.statedlabs.com and its daily prices from Yahoo Finance. It skips companies already in `sample.json`,
so move that file aside to draw from the start. `python release_day.py` then rebuilds `release_day_returns.json`.
Prices and filings change over time (new filings, adjusted closes restated for later dividends), so a fresh draw can
differ slightly from the saved one.

## What is not here

- **Daily prices.** They came from Yahoo Finance and are not redistributed. The repository has what was computed
  from them: each window's return in `sample.json` and each release-day return in `release_day_returns.json`.
- **The pilot.** The design was fixed after a pilot on 19 hand-picked companies. Its results are not part of the
  paper and its files are not in this repository.

## License

The code is under the MIT License (`LICENSE`). The data files this study produced (`sample.json`, `frame.json`,
`release_day_returns.json`, `calls/`, `calls_first5_schema_variant/`, `results_*.json` and `output/`) are under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The files in `releases/` are the text of exhibits that
companies filed with the SEC.

## Citation

```
@unpublished{mccormick2026describe,
  author = {McCormick, Zach},
  title  = {Describe, Don't Predict: Task Design as a Lever for Controlling Lookahead Bias},
  year   = {2026},
  note   = {Working paper},
  url    = {https://statedlabs.com/task-design-lookahead-bias.pdf}
}
```
