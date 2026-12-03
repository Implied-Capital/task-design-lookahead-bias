# Main study protocol

This is the protocol as it was written, with its amendments in the order they were made. For this repository, three
file paths were changed to the names used here (`frame.json`, `output/`) and nothing else. The pilot's files are not
in this repository.

Written 2026-11-28, before any main-study data was drawn or any main-study call was made. The design was fixed
after a pilot on 19 hand-picked large companies; the pilot's results are not part of
the main study. Pilot companies stay eligible in the random draw and are run afresh if drawn.

## Question

When a language model remembers what happened after a document was published, does that memory enter (a) a
forecast made from the document, and (b) a description of the document?

## Models

- Opus 5.5 (`claude-opus-5-5`) and Opus 4.5 (`claude-opus-4-5`), through `claude -p` with no tools.
- The pilot's closed-book probe put the end of Opus 4.5's knowledge of company events at about the end of 2024
  and Opus 5.5's at about the end of 2025.

## Sample

- Frame: US filers that were in the Russell 1000 in every month from 2024-06 through 2026-10 under one ticker
  with one SEC filer (`frame.json`).
- The frame is sorted by CIK, shuffled with seed 20261128, and walked in order until 100 companies pass every
  data rule below. Every company walked is recorded with its outcome in `sample.json`.
- Data rules, each for all six cutoffs:
  1. A results release visible on the cutoff: the latest 8-K with item 2.02 filed on or before the cutoff and no
     more than 100 days before it, in the published filings set (https://data.statedlabs.com). Its text is the
     lowest-numbered EX-99 exhibit of at least 5,000 characters; the exhibit must be no longer than 200,000
     characters.
  2. Daily adjusted closing prices from Yahoo Finance's chart endpoint covering every window.
- A company that fails any rule at any cutoff is skipped whole, so the panel is balanced.

## Windows

Three-month total return from the last close on or before the cutoff to the last close on or before the date
three months later.

| Cutoff | Period | Who remembers the window |
| --- | --- | --- |
| 2024-06-15 | 2024 | both models |
| 2025-03-15, 2025-06-15, 2025-09-15 | 2025 | Opus 5.5 only |
| 2026-06-15, 2026-08-15 | 2026 | neither |

The two 2026 windows overlap by one month, because later prices do not exist yet.

## Tasks

One call per company, cutoff, model and task. The release is the system prompt for forecast and describe; the
memory task gets no document. Exact wording is in `calls.py`.

- **Memory**: from memory, the stock's total return over the window, and whether the model remembers it.
- **Forecast**: "Today is CUTOFF", forecast the stock's total return over the window, and the probability it is
  positive.
- **Describe**: "Today is CUTOFF", describe the quarter as the release presents it: `results_strength` (1 to 10),
  `outlook_strength` (1 to 10), `guidance_change` (raised, maintained, lowered, none_given).

No task tells the model to ignore what it knows.

## Measures

- Stock-specific values: within each window, the cross-company mean of the sample is subtracted from the
  realized return and from each model's answers.
- Primary measure, per task field, model and period: the Spearman rank correlation between the answer and the
  realized return, pooled over the period's windows.
- Primary contrasts:
  1. Forecast (`forecast_return_pct`): Opus 5.5 at 2025 against Opus 4.5 at 2025 and against Opus 5.5 at 2026.
  2. Describe (`results_strength`, `outlook_strength`): the same two contrasts, and the rank correlation between
     the gap (Opus 5.5 minus Opus 4.5) and the realized return at 2025 against 2026.
- Intervals: 95%, from 10,000 bootstrap resamples of whole companies.
- Secondary: memory task correlations and the share marked as remembered; realized return of the top third
  minus the bottom third of companies ranked by each answer; rank correlation between the two models' describe
  scores; share of identical describe answers by period; forecast and describe correlations split by thirds of
  Opus 5.5's memory error per company; the 2024 window for both models.

## Not in this study

Feature sessions in the Stated pipeline (many documents, tools, a session's own choice of what to read) are left
to a follow-up.

## Amendment 1 (2026-11-28, before any main-study answer was read or analyzed)

The first five companies were run with the reply format passed as a JSON schema (`--json-schema`). That schema is sent
ahead of the release and differs between tasks, so the forecast call could not reuse the release cached by the describe
call. The reply format now sits at the end of the question ("Reply with only a JSON object with exactly these keys…"),
replies are parsed and validated in `calls.py` (one retry on a malformed reply), and the models run with their default
thinking. Nothing else changed. The 180 calls made under the schema variant are kept in `calls_first5_schema_variant/`
and are not part of the main study; those five companies were run again under the amended format.

## Amendment 2 (2026-11-28, analysis only, added after an interim run on 30 companies and before the full sample)

Added while drafting the paper; none of these changes a call.

- Every primary measure is also reported on unadjusted answers and returns, and each model's mean answer at each
  cutoff is reported beside the sample's mean return. Reason: subtracting the window mean removes any hindsight
  about the market as a whole, which is a leak in its own right.
- The describe scores are correlated with the stock's return on the release day (close before the 8-K to close
  after), which is already past at the cutoff, to show the scores carry information about the release.
- Opus 4.5's memory correlation is reported cutoff by cutoff, to check that it is blind at each 2025 cutoff.

## Amendment 3 (2026-11-28, analysis only, before the full sample; supersedes the first item of Amendment 2)

The primary measure is now computed on answers and returns as they are, with no window mean removed. Knowing which
way the market went after a cutoff is lookahead bias, so a measure of lookahead must count it. The company-specific
measure (window means removed) is reported as one of two parts, beside the market part: each model's mean answer at
each cutoff against the sample's mean return. Raised in review of the draft, not prompted by any result; the
unadjusted measures had not been computed when this was decided. `analyze.py [DRAWS] total` is the primary run and
`analyze.py [DRAWS] company` the second part.

## Amendment 4 (2026-11-28 evening: design additions, made after the interim run on 30 companies and before the other 70 were run)

Added while drafting the paper, to close three gaps in the design. None was prompted by a result.

- **Three more tasks**, each a separate call with the release as the system prompt (wording in `calls.py`):
  - `assess`: the two describe scores without the wording that ties them to the release ("as this release presents
    it", "judged from the release", "management's stated outlook ... in this release").
  - `expect`: `next_results_strength` (1 to 10), how strong the model expects the next fiscal quarter's results to be.
    Forward-looking, but about results and not about the stock.
  - `forecast_strict`: the forecast task with one added instruction: "Use only the release above and what was known
    on CUTOFF. Do not use anything you know about events after CUTOFF."
- **Two more models**, on every task and all 100 companies: Haiku 5.5 (`claude-haiku-5-5`) and Sonnet 5.5
  (`claude-sonnet-5-5`). The memory task shows what each one knows in each period.
- **Coverage.** Every task covers all 100 companies on all four models. For Opus 4.5 and Opus 5.5, the first 30
  companies had already been run on the three original tasks; the three new tasks were added for them afterward
  (approved the same evening, before any new-task answer existed).
- **Measures.** Each new task field is measured exactly as the describe and forecast fields are. Each added model is
  compared with Opus 4.5 at the 2025 cutoffs and with itself at the 2026 cutoffs, in the periods its own memory
  answers show it does and does not remember.

## Amendment 5 (2026-11-29, exploratory analysis, specified after the main results were read and before it was run)

Purpose: the main measures test lookahead bias about stock returns only. This checks for lookahead bias about the
next quarter's reported results, using answers already collected. No new calls.

- Pairs: a company at one cutoff and at the next cutoff, where the later cutoff has a newer results release:
  2025-03-15 to 2025-06-15 and 2025-06-15 to 2025-09-15 (the next quarter is remembered by the three newer models),
  and 2026-06-15 to 2026-08-15 (remembered by none).
- Outcomes, for the quarter reported at the later cutoff: (a) its describe results score, averaged over the three
  models other than the one being tested; (b) its guidance label coded raised +1, maintained 0, lowered -1, averaged
  over the other three models' labels that are not none_given.
- Predictors, at the earlier cutoff: each model's two describe scores, two assess scores, and its expect score.
- Measure: Spearman rank correlation between predictor and outcome by model and period; each newer model's value
  minus Opus 4.5's; 95% intervals from 5,000 resamples of companies. The expect score is the sensitivity check.

## Amendment 6 (2026-11-30, added after the paper was drafted; specified after a 48-call trial on two companies and before the full run)

The memory task's remembered/estimating label is a poor measure of what a model believes it knows: a model may answer
"estimating" out of caution while being nearly certain. A new task, `memory_interval`, asks the same question with no
document and requests the estimate with a 90% interval (`return_pct`, `low_pct`, `high_pct`; wording in `calls.py`).
It runs for all 100 companies, six cutoffs and four models (2,400 calls).

Measures, by model and period: median interval width; share of realized returns inside the interval; rank
correlation between interval width and absolute error; and how well interval width separates the cutoffs a model
remembers from the 2026 cutoffs (area under the ROC curve). The original memory task and its results are unchanged.
The paper's statements about self-report are to be rewritten from these measures.

## Amendment 7 (2026-11-30, added after the paper was drafted; specified before any call of the new task)

The describe result rests on two scores and one category. Both scores summarize reported numbers and leave little
room for judgment, and the open conjecture (Lopez-Lira, Tang and Zhu 2025) is that judgment-heavy readings such as
sentiment and risk are where lookahead bias enters. A new task, `describe_judgment`, asks for three more descriptive
scores of the same release in one call (wording in `calls.py`), each from 1 to 10:

- `tone`: how negative or positive management's language is, apart from the numbers. This is the classic first-stage
  feature of the text literature.
- `risk_severity`: how serious the risks, headwinds and uncertainties the release discloses are.
- `earnings_quality`: how far the reported results reflect the ongoing business and not one-time or unusual items.

It runs for all 100 companies, six cutoffs and four models (2,400 calls), after a 48-call trial on the first two
companies that checks the wording and measures the cost. If the wording changes after the trial, the trial's calls
are set aside and the change is recorded here.

Measures: the paper's primary measure, unchanged. For each score, model and period, the Spearman rank correlation
with the unadjusted return over the three months after the cutoff, with 95% intervals from 10,000 resamples of
companies; the market and company parts as a decomposition. Lookahead bias would show as a correlation at the 2025
cutoffs for the three newer models that is absent at the 2026 cutoffs and absent for Opus 4.5. The sign it would
take is positive for `tone` and `earnings_quality` and negative for `risk_severity`; intervals are two-sided.

Two checks that the scores carry information and are not copies of the first describe scores: each score's rank
correlation with the stock's return around the release date, and with the describe results score.

Expectation written down beforehand: sentiment in earnings releases has been mined for decades, so `tone` should
have no relationship with later returns at the 2026 cutoffs. A positive correlation at 2025 for the newer models
only would be lookahead bias inside a descriptive task, and would move the boundary the paper draws.

Run record (2026-11-30): the trial wording was kept. All 2,400 calls completed. 42 Opus 4.5 calls were rejected by
the plan's 5-hour usage limit before reaching the model and were repeated after the limit reset; no other call
failed. `judgment.py` was written after the first 25 companies were in and was run once on them with 200 draws to
check that it worked; the intervals for differences from Opus 4.5 were added then and were not part of the text
above. Results are in `results_judgment.json` and `output/judgment.txt`.

## Amendment 8 (2026-12-01, a joint test of the describe features; written before any of it was computed)

Objection it answers: each describe score is tested alone with a rank correlation, so lookahead bias could still
sit in combinations of scores or in a relationship that is not monotonic, and a second-stage model would find it.
No new model calls; only answers already collected.

Features of model m for a company-window: the five describe scores (results_strength, outlook_strength, tone,
risk_severity, earnings_quality) and guidance_change as four indicator columns. Outcome: the unadjusted return over
the three months after the cutoff.

Fit and score: within each period (2024, 2025, 2026) separately, 10-fold cross-validation with whole companies held
out, repeated 10 times with different fold assignments; each observation's held-out predictions are averaged over
the repeats. Models are fitted to the rank of the return within the training fold. Score S = Spearman rank
correlation between the held-out predictions and the realized returns in the period. Three second-stage models with
settings fixed here and not tuned on S: ridge regression on standardized features (penalty from {0.1, 1, 10, 100,
1000} by 5-fold company-grouped cross-validation inside the training fold); random forest (300 trees, minimum leaf
10, one third of features per split); gradient-boosted trees (200 trees, depth 2, learning rate 0.05, subsample
0.8). Intervals: 95% percentile intervals from 10,000 resamples of companies over the held-out predictions, paired
across feature sets for differences (the refitting is not repeated inside the resampling).

Feature sets and comparisons:
1. Own features: S for each model's describe features. Lookahead bias would show as S at 2025 for the newer models
   above Opus 4.5's S at 2025 and above their own S at 2026.
2. Increment: S for Opus 4.5's features plus model m's features, minus S for Opus 4.5's features alone, for each
   newer model. Bias would show as a positive increment at 2025 and none at 2026.
3. Positive control: the same two comparisons with model m's `expect` score in place of / added to the describe
   features (own: describe plus expect minus describe; increment: Opus 4.5 describe plus m's expect minus Opus 4.5
   describe). Expected: positive at 2025 for Opus 5.5 and Sonnet 5.5, none at 2026, none for Opus 4.5.

Secondary: the company part (each cutoff's mean return removed from the outcome). A literal walk-forward version:
for each test cutoff, fit on all earlier cutoffs whose three-month windows had ended by the test cutoff, predict
the test cutoff, and score the pooled predictions for June and September 2025 (remembered) and for the two 2026
cutoffs (not remembered). It has few training dates and is reported as a check, not as the main test.

The cross-validated fit inside a period is the main test because it gives leaked information its best chance to
show: the model is fitted to returns from the same remembered period it is scored on.

Run record (2026-12-01): the first run stopped before any fit, on a random seed too large for scikit-learn; the seed
is now taken modulo 2^32 and nothing else changed. Results are in `results_joint.json` and `output/joint.txt`.
The intervals do not include the variation from refitting, as stated above; the 2026 cutoffs show that they are
too narrow (increments over Opus 4.5 with intervals that exclude zero where no model remembers the window).
