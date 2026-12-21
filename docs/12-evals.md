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

```bash
uv run python -m evals.run --depth quick --limit 20
```

Writes `evals/results/<date>.json` and prints a table. The eval set uses real quota: with Groq free limits, run it over two days or with `--limit 10`, and keep the response cache on for unchanged agents.

## Human check

After each eval round, read 3 reports fully. Judges miss things people catch, such as reliance on SEO sites or a claim that sounds right but is out of date.
