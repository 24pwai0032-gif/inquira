# 14. Pitch and demo

Five minutes, built around one live run in Quick mode. Replay mode and the backup video are ready in case anything fails.

## Script

1. **Hook (30 s).** "How long did your last literature review take? And how many of the sources could you actually trust?"
2. **Problem (30 s).** Research is slow and scattered, and chatbots invent citations.
3. **Live demo (2.5 min).**
   - Type: "What is the impact of AI tutors on student learning in Pakistan?" Pick Quick.
   - Answer the Clarifier with one tap. Approve the plan.
   - Let the graph light up. Narrate: "Three web researchers are working in parallel, the paper researcher is on arXiv, now the evaluator is throwing out weak sources."
   - Point at sources arriving and at a loop if one fires.
   - Open the report: hover a citation, show a fact-check badge, show the review score, export to PDF.
4. **How it works (45 s).** Architecture slide: 10 agents, parallel research, two quality loops, every claim tied to a source, all on free open models through Groq.
5. **Results (30 s).** Eval scores on 20 questions, average time and LLM calls per report.
6. **Close (15 s).** Who it helps and what's next: your own PDFs, Urdu reports, follow-up chat.

## Deck (8 to 10 slides)

1. Title and one-line pitch
2. Problem
3. Solution (screenshot of live run)
4. Live demo
5. The agent team (diagram)
6. Trust: citations, fact-check, review score
7. Built on free tiers (Groq, Tavily, arXiv)
8. Results (eval table)
9. Roadmap
10. Team and ask

## Demo safety checklist

- [ ] Groq quota checked that morning (`GET /api/usage`)
- [ ] Response cache warm for the demo question
- [ ] Replay run loaded in a second tab
- [ ] Backup video on the laptop, offline
- [ ] Browser zoom and font size checked on the projector
