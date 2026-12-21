"""API tests with httpx AsyncClient. Endpoints beyond /health arrive in Phase 3."""

import httpx
import pytest
from fastapi import FastAPI

from app import __version__
from app.core.config import Settings
from app.main import create_app

FRONTEND = "http://localhost:3000"


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
async def client(app: FastAPI):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_health_returns_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


async def test_cors_allows_the_frontend(client: httpx.AsyncClient) -> None:
    response = await client.options(
        "/api/health",
        headers={"Origin": FRONTEND, "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND


async def test_cors_blocks_other_origins(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_cli_plan_edits() -> None:
    from app.cli import edit_plan

    plan = {
        "sub_questions": [
            {"id": f"Q{i}", "text": "t", "search_queries": ["a", "b"], "needs_papers": False}
            for i in (1, 2, 3, 4)
        ]
    }
    assert edit_plan(plan, "Q2: Costs for rural families?") is None
    assert plan["sub_questions"][1]["text"] == "Costs for rural families?"
    assert len(plan["sub_questions"][1]["search_queries"]) == 2
    assert edit_plan(plan, "drop Q4") is None
    assert edit_plan(plan, "drop Q3") == "A plan needs at least 3 sub-questions"
    assert edit_plan(plan, "Q9: nope") == "Use 'Q2: new wording' or 'drop Q3'"
