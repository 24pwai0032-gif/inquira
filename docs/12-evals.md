# 12. Evals

A small, fixed test set run before and after prompt changes, scored by an LLM judge. Twenty questions is enough at this stage because early changes have large effects.

## Test set (`backend/evals/queries.jsonl`)

20 questions, one JSON object per line:

```json
{"id": "e01", "question": "What is the impact of AI tutors on student learning in Pakistan?", "depth": "quick", "type": "regional", "must_cover": ["learning outcomes", "access", "cost"]}
```

Mix of types (about 4 each):
- **Regional:** Pakistan or South Asia specific (education, energy, agriculture, fintech)
- **Technical:** explain and compare technologies (for example RAG vs fine-tuning)
- **Comparison:** "X vs Y" questions
- **Fact check:** "Is it true that ..." questions
- **Recent:** topics from the last 12 months

## Judge (`backend/evals/judge.py`)

One call per report, large-tier model, JSON output:

| Criterion | 0 to 1 means |
| --- | --- |
| factual_accuracy | Claims match their cited sources |
| citation_accuracy | Every factual sentence has a valid marker that supports it |
| completeness | Covers the question and the `must_cover` points |
| source_quality | Primary and authoritative sources over content farms |
| tool_efficiency | Reasonable number of searches and LLM calls for the depth |

Plus `pass` (true if the mean ≥ 0.75) and a one-line reason per criterion.

Code checks that need no LLM, reported alongside:
- Percent of `[S#]` markers that point to stored sources (target 100%)
- LLM calls, tokens and seconds per run
- Number of sources kept vs dropped

## Running

The runner talks to a running API (start it first), so every eval run is stored and can be replayed:

```bash
uv run python -m evals.run --limit 10             # reuse finished runs, start the rest
uv run python -m evals.run --judge-only           # judge stored runs, start none
uv run python -m evals.run --ids e01,e05 --fresh  # start new runs even if some exist
uv run python -m evals.run --ids e03 --depth standard
```

A finished run for the same question and depth is reused unless `--fresh`, and the runner stops
when `/api/usage` says no run of that depth is left today. Each new Quick run costs about 20 to 26
Groq requests and each judgement one large-model request, so the full set takes several days of
free quota. Results merge into `evals/results/<date>.json` by question and depth, and the runner
prints a table.

## Results so far (2026-12-21 and 22)

9 of the 20 questions are judged; the rest need more days of free quota. The runner writes the
full results, with the judge's reason for each score, to `backend/evals/results/` (kept local, not
committed).

| id | type | depth | fact | cite | comp | srcq | eff | mean | calls | secs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| e01 | regional | quick | 0.85 | 0.70 | 0.90 | 0.75 | 0.90 | 0.820 | 14 | 484 |
| e02 | regional | quick | 0.90 | 0.85 | 1.00 | 0.80 | 0.75 | 0.860 | 26 | 280 |
| e03 | regional | standard | 0.75 | 0.85 | 0.60 | 0.75 | 0.80 | 0.750 | 29 | 734 |
| e05 | technical | quick | 0.85 | 0.80 | 0.90 | 0.75 | 0.90 | 0.840 | 16 | 211 |
| e06 | technical | quick | 0.85 | 0.90 | 0.95 | 0.70 | 0.90 | 0.860 | 17 | 320 |
| e09 | comparison | quick | 0.90 | 0.90 | 1.00 | 0.75 | 0.90 | 0.890 | 14 | 300 |
| e13 | fact_check | quick | 0.85 | 0.80 | 0.90 | 0.88 | 0.83 | 0.852 | 24 | 197 |
| e14 | fact_check | quick | 0.90 | 0.90 | 0.90 | 0.75 | 0.90 | 0.870 | 19 | 202 |
| e17 | recent | quick | 0.95 | 0.95 | 0.95 | 0.95 | 0.95 | 0.950 | 22 | 204 |

Average 0.855 (gate 0.75), all 9 pass, 100% of citation markers point to stored sources.

What changed after the baseline: the two weakest reports (e01 at 0.760, e03 at 0.750) lost most
on completeness (cost and rural users missing) and source quality (LinkedIn and blogs kept). Fixes:
duplicate papers merge (D53), low-trust domains are dropped (D54), and the Planner now covers who
gains, who is left out and cost (D57). A fresh run of e01 went from 0.760 to 0.820, completeness
from 0.60 to 0.90; citation accuracy fell from 0.90 to 0.70, because the Citation Agent left an unsupported fact in place (fixed by D59). The four reports judged after that fix score 0.85 to 0.90 on citation accuracy.
e03 was not re-run (the medium model's daily quota was used up). Caveats: one judge model, one
run per question, and e17's uniform 0.95 suggests the judge is generous on easy questions.

## Human check

After each eval round, read 3 reports fully. Judges miss things people catch, such as reliance on SEO sites or a claim that sounds right but is out of date.
