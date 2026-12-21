# 13. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Groq per-minute or per-day limits stop a run mid-demo or during testing | Per-model rate limiter, retry after 429, response cache, fallback to another Groq model, quota check before a run, replay mode for the pitch |
| Token use grows fast (multi-agent uses about 15x a chat) | Depth modes, per-run budget enforced by the Supervisor, loop caps of 2, trimmed snippets |
| Fake or wrong citations | Citation Agent can only use stored source IDs; code checks every marker; Fact-Checker drops unsupported claims |
| Low-quality SEO sources | Source Evaluator domain rules and credibility scores; papers from arXiv and Semantic Scholar |
| Structured output fails on an open model | Pydantic validation, one retry with the error message, fallback model, clear failure instead of bad data |
| Tavily credits run out (1,000 a month) | Basic depth for Quick and Standard, cache search results, DuckDuckGo fallback |
| A run takes too long for a live pitch | Quick mode live, Deep mode in the recorded video |
| Live demo fails (internet, API down) | Replay mode with stored runs, plus the backup video |
| WeasyPrint won't install on Windows | `xhtml2pdf` fallback, or generate PDFs in the Docker container |
| Scope creep | Stretch goals start only after the Phase 5 gate |
