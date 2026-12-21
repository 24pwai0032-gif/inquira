"""Build and compile the research graph.

Phase 1 (minimal): planner -> web_researcher x N (Send) -> source_evaluator -> writer.
The full graph with Clarifier, plan review, Paper Researcher, Analyst, Fact-Checker, Citation
Agent, Reviewer and both loops arrives in Phase 2 (docs/diagrams/03-agent-graph.png).
"""

from langgraph.graph import END, START, StateGraph

from app.agents import planner, source_evaluator, web_researcher, writer
from app.graph import routing
from app.graph.state import ResearchState
from app.schemas.agents import VerifiedClaim

PHASE1_NOTE = "Not fact-checked yet (Phase 1 pipeline)"


async def unchecked_claims(state: ResearchState) -> dict:
    """Phase 1 stand-in for the Fact-Checker: pass findings through, clearly marked unchecked."""
    claims = [
        VerifiedClaim(claim=f.claim, source_ids=f.source_ids, status="supported", note=PHASE1_NOTE)
        for f in state.get("ranked_findings", [])
    ]
    return {"verified_claims": claims}


def build_graph(*, checkpointer=None):
    g = StateGraph(ResearchState)
    g.add_node("planner", planner.run)
    g.add_node("web_researcher", web_researcher.run)
    g.add_node("source_evaluator", source_evaluator.run)
    g.add_node("unchecked_claims", unchecked_claims)
    g.add_node("writer", writer.run)

    g.add_edge(START, "planner")
    g.add_conditional_edges("planner", routing.fan_out_research, ["web_researcher"])
    g.add_edge("web_researcher", "source_evaluator")
    g.add_edge("source_evaluator", "unchecked_claims")
    g.add_edge("unchecked_claims", "writer")
    g.add_edge("writer", END)
    return g.compile(checkpointer=checkpointer)
