# 04. Agents

Ten specialist agents plus a Supervisor. Each has one job, a fixed Pydantic output, its own model tier and only the tools it needs.

## Shared rules for every agent

- **Prompt structure:** role, objective, inputs, output format, boundaries (what it must not do). Prompts live in `backend/app/prompts/<agent>.md`.
- **Runner:** every agent goes through `agents/base.py`:
  1. Load the prompt file and fill in variables.
  2. Pick the model for the agent's tier from config.
  3. Wait for the per-model rate limiter.
  4. Check the response cache (key = hash of model + prompt + inputs).
  5. Call Groq with structured output for the agent's Pydantic schema.
  6. Validate. On failure retry once with the validation error appended. On second failure raise `AgentError` (the run fails clearly; never pass bad data on).
  7. Log tokens, latency and call count, and emit `agent_finished`.
- **Ownership:** an agent returns only the state keys listed as "Writes".
- **Tools:** called by plain Python before or after the LLM call. No LLM tool calling.
- **Context budget:** keep each prompt well under the model's tokens-per-minute cap (see `05-free-tier-groq.md`). Truncate long text with a clear `[truncated]` marker.

## Agent table

| # | Agent | Model tier | Reads | Writes | Tools |
| --- | --- | --- | --- | --- | --- |
| 1 | Clarifier | medium | question, depth, audience | clarifying_questions, clarified_goal | none |
| 2 | Planner | large | clarified_goal, depth | plan | none |
| 3 | Web Researcher (×N, parallel) | small | one sub_question | findings, sources | Tavily search + extract, DuckDuckGo fallback |
| 4 | Paper Researcher | small | plan.sub_questions | findings, sources | arXiv API, Semantic Scholar API |
| 5 | Source Evaluator | small | sources | ranked_sources | domain rules (code) + LLM |
| 6 | Analyst | large | findings, ranked_sources, plan | analysis, research_round | none |
| 7 | Fact-Checker | medium | analysis, ranked_sources | verified_claims | source text lookup (code) |
| 8 | Writer | large | plan.outline, verified_claims, review (if revising) | draft_sections, revision | none |
| 9 | Citation Agent | medium | draft_sections, ranked_sources | report | marker checker (code) |
| 10 | Reviewer | large | report, plan | review | none |
| S | Supervisor | medium (rarely called) | analysis, review, counters, budget | routing decision | none |

Publishing (Markdown, PDF, DOCX) is plain code in `services/export.py`, not an agent.

## Output schemas

`backend/app/schemas/agents.py` (Pydantic v2). Keep field descriptions: they are sent to the model as part of the JSON schema.

```python
from pydantic import BaseModel, Field
from typing import Literal

class ClarifiedGoal(BaseModel):
    goal: str = Field(description="One paragraph: what the report must answer")
    audience: str
    scope_in: list[str]
    scope_out: list[str]
    time_frame: str | None = None
    region: str | None = None

class ClarifierOutput(BaseModel):
    needs_clarification: bool
    questions: list[str] = Field(default_factory=list, max_length=3)
    clarified_goal: ClarifiedGoal | None = None   # set when needs_clarification is false

class OutlineSection(BaseModel):
    title: str
    purpose: str
    sub_question_ids: list[str]

class SubQuestion(BaseModel):
    id: str                      # "Q1", "Q2", ...
    text: str
    search_queries: list[str] = Field(min_length=2, max_length=4, description="Broad first, then narrow")
    needs_papers: bool

class ResearchPlan(BaseModel):
    brief: str
    sub_questions: list[SubQuestion] = Field(min_length=3, max_length=6)
    outline: list[OutlineSection]

class Source(BaseModel):
    id: str                      # temporary "tmp-..." until the Source Evaluator assigns "S1".."Sn"
    url: str
    title: str
    kind: Literal["web", "paper"]
    authors: list[str] = []
    year: int | None = None
    publisher: str | None = None
    snippet: str

class Finding(BaseModel):
    sub_question_id: str
    claim: str
    source_ids: list[str]
    quote: str = Field(description="Short supporting text copied from the source, under 40 words")

class ResearcherOutput(BaseModel):
    findings: list[Finding]

class SourceScore(BaseModel):
    id: str
    credibility: float = Field(ge=0, le=1)
    relevance: float = Field(ge=0, le=1)
    reason: str
    keep: bool

class SourceEvalOutput(BaseModel):          # what the LLM returns
    scores: list[SourceScore]

class RankedSource(Source):                 # what code builds: Source + its score, final S# id
    credibility: float = Field(ge=0, le=1)
    relevance: float = Field(ge=0, le=1)
    reason: str
    keep: bool

class Analysis(BaseModel):
    themes: list[str]
    key_claims: list[Finding]
    contradictions: list[str]
    gaps: list[str]
    follow_up_questions: list[SubQuestion] = []
    needs_more_research: bool

class VerifiedClaim(BaseModel):
    claim: str
    source_ids: list[str]
    status: Literal["supported", "weak", "unsupported"]
    note: str

class FactCheckOutput(BaseModel):
    claims: list[VerifiedClaim]

class DraftSection(BaseModel):
    title: str
    markdown: str = Field(description="Section body with [S#] citation markers after each claim")

class WriterOutput(BaseModel):
    title: str
    summary: str
    sections: list[DraftSection]

class Reference(BaseModel):
    id: str
    formatted: str

class FixedSentence(BaseModel):
    section_title: str
    original: str
    fixed: str

class CitationOutput(BaseModel):            # what the LLM returns
    fixed_sentences: list[FixedSentence]
    removed_sentences: list[str]
    kept_sentences: list[str]                # framing sentences, not factual claims (D59)
    references: list[Reference]

class CitedReport(BaseModel):               # what code builds after applying CitationOutput
    title: str
    summary: str
    sections: list[DraftSection]
    references: list[Reference]
    removed_claims: list[str] = []

class RubricScores(BaseModel):
    factual_accuracy: float = Field(ge=0, le=1)
    citation_accuracy: float = Field(ge=0, le=1)
    completeness: float = Field(ge=0, le=1)
    source_quality: float = Field(ge=0, le=1)
    clarity: float = Field(ge=0, le=1)

class Review(BaseModel):
    scores: RubricScores
    overall: float = Field(ge=0, le=1)
    passed: bool
    fixes: list[str]

class SupervisorDecision(BaseModel):
    next: Literal["research_more", "continue"]
    reason: str
```

## Agent details

### 1. Clarifier
- **Job:** decide if the question is clear enough. If not, ask up to 3 short questions (audience, scope, time frame, region). Then turn question + answers into a `ClarifiedGoal`.
- **Two LLM calls max:** one to produce questions, one after answers to build the goal. If `needs_clarification` is false, build the goal in the same call.
- **Interrupt:** `interrupt({"type": "clarify", "questions": [...]})`.
- **Must not:** start researching, ask more than 3 questions, ask things the question already answers.

### 2. Planner
- **Job:** research brief, 3 to 6 sub-questions (count set by depth), 2 to 4 search queries each (broad then narrow), whether each needs papers, and a report outline mapping sections to sub-questions.
- **Interrupt:** `interrupt({"type": "plan_review", "plan": plan})`. User can edit sub-questions and outline. The edited plan replaces the original.
- **Depth:** quick = 3 sub-questions, standard = 4 to 5, deep = 6.
- **Must not:** answer the questions itself.

### 3. Web Researcher (runs once per sub-question, in parallel)
- **Code first:** run each search query through Tavily (`search_depth="basic"` for quick/standard, `"advanced"` for deep, `max_results=5`). If Tavily fails or credits run out, use DuckDuckGo (`ddgs`). Dedupe URLs. Take the top 4 to 6 results. For deep runs, extract page text for the top 2 with Tavily extract.
- **LLM:** read the results (trimmed snippets) and return `ResearcherOutput`: 3 to 8 findings, each a single claim with source IDs and a short quote.
- **Emits:** `source_found` for each kept source, `agent_log` like "Found 6 sources on solar subsidies in Pakistan".
- **Must not:** state anything not in the given text, write opinions, cite a URL it was not given.

### 4. Paper Researcher
- **Code first:** for sub-questions with `needs_papers: true`, query arXiv and Semantic Scholar (title, abstract, authors, year, citation count, URL). Keep the top 3 per sub-question by relevance and citation count.
- **LLM:** one call over all abstracts, returning findings tied to paper source IDs.
- **Must not:** claim more than the abstract says.

### 5. Source Evaluator
- **Code first:** dedupe by normalised URL. Apply domain rules from `app/core/domains.py`: boost `.gov`, `.edu`, `.ac.*`, known journals, major news and statistics bodies; penalise known content farms, coupon and SEO sites. Then assign final IDs `S1..Sn` and rewrite IDs in findings.
- **LLM:** score credibility and relevance per source with a one-line reason, set `keep`.
- **Rule:** drop sources with `keep: false` unless that would leave a sub-question with zero sources.

### 6. Analyst
- **Job:** group findings into themes, pick the key claims for the report, list contradictions between sources, list gaps against the plan.
- **Loop:** if important gaps remain and `research_round < MAX_RESEARCH_ROUNDS`, set `needs_more_research: true` and give 1 to 3 `follow_up_questions`.
- **Must not:** add facts that aren't in the findings.

### 7. Fact-Checker
- **Code first:** for each key claim, collect the stored snippet/quote/extracted text of its cited sources.
- **LLM:** mark each claim `supported` (text clearly says it), `weak` (partly or indirectly) or `unsupported`, with a short note.
- **Rule:** `unsupported` claims are dropped and logged in `warnings`.

### 8. Writer
- **Job:** write the report: title, 3 to 5 sentence summary, one section per outline item. Every factual sentence ends with `[S#]` markers. Uses only `supported` and `weak` claims. Weak claims are worded with care ("some sources suggest").
- **Revision mode:** when `review.passed` is false, rewrite only the sections the fixes mention.
- **Token tip:** if the outline is long, write in two calls (first half, second half) to stay under the tokens-per-minute cap.
- **Must not:** introduce claims or sources not in `verified_claims`.

### 9. Citation Agent
- **Code first:** parse every `[S#]` marker, check the ID exists in `ranked_sources`, find sentences with no marker.
- **LLM:** for unmarked factual sentences, match them to a verified claim and add the marker, or flag them. Format references in APA or IEEE from source metadata.
- **Rule:** never create a reference for an ID that doesn't exist. Sentences it can't support go into `removed_claims` and are removed from the text.
- **Every sentence gets a verdict (D59):** the LLM puts each unmarked sentence in `fixed_sentences`, `removed_sentences` or `kept_sentences` (framing, not a factual claim). Code removes any sentence that is still unmarked and was not kept, unless the reply was empty, in which case it keeps them and warns.

### 10. Reviewer
- **Job:** score the report on the rubric (factual accuracy, citation accuracy, completeness against the plan, source quality, clarity). `overall` = mean. `passed` = overall ≥ `REVIEW_PASS_SCORE` (0.75). List concrete fixes.
- **Loop:** if not passed and `revision < MAX_REVISIONS`, route back to the Writer with the fixes.

### S. Supervisor
- **Code:** `routing.py` holds the decisions: loop caps, pass score, and a token/call budget per depth. If the budget is nearly used, it forces "continue" and adds a warning.
- **LLM (rare):** only when the Analyst says `needs_more_research` but its gaps are minor, the Supervisor decides `research_more` or `continue`.
