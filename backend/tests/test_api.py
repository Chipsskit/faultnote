import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from conftest import LAB, OTHER_KEY, ScriptedModel, WordEmbedder, execute, running_server, verdict
from faultnote.ai.llm import ModelError
from faultnote.api.app import create_app
from faultnote.config import Settings
from faultnote.worker import Worker


def upload(client: TestClient, name: str = "shop-12") -> int:
    response = client.post("/v1/runs", content=(LAB / f"{name}.json").read_bytes())
    assert response.status_code == 201, response.text
    return int(response.json()["run_id"])


def group_of(client: TestClient, run_id: int) -> int:
    return int(client.get(f"/v1/runs/{run_id}").json()["groups"][0]["id"])


def events(client: TestClient, method: str, url: str, **options: Any) -> list[tuple[str, Any]]:
    """Reads a whole event stream."""
    with client.stream(method, url, **options) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        blocks = response.read().decode().strip().split("\n\n")
    pairs = [block.split("\n", 1) for block in blocks]
    return [(name.removeprefix("event: "), json.loads(data.removeprefix("data: "))) for name, data in pairs]


# --- Access ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", [None, "", "wrong"])
def test_no_valid_key_no_data(client: TestClient, key: str | None) -> None:
    del client.headers["X-API-Key"]
    headers = {"X-API-Key": key} if key is not None else {}
    for url in ("/v1/runs", "/v1/runs/1", "/v1/groups/1", "/v1/triages/1", "/v1/stats", "/v1/docs/search?q=wait"):
        assert client.get(url, headers=headers).status_code == 401, url


def test_another_teams_data_does_not_exist(client: TestClient, model: ScriptedModel) -> None:
    model.replies = [verdict()]
    run_id = upload(client)
    group_id = group_of(client, run_id)
    triage_id = client.post(f"/v1/groups/{group_id}/triages").json()["triage_id"]
    client.headers["X-API-Key"] = OTHER_KEY
    assert client.get("/v1/runs").json() == []
    assert client.get(f"/v1/runs/{run_id}").status_code == 404
    assert client.get(f"/v1/groups/{group_id}").status_code == 404
    assert client.get(f"/v1/triages/{triage_id}").status_code == 404
    assert client.get(f"/v1/triages/{triage_id}/events").status_code == 404
    assert client.post(f"/v1/groups/{group_id}/triages").status_code == 404
    assert client.put(f"/v1/groups/{group_id}/confirmed-cause", json={"cause": "timing"}).status_code == 404


# --- Upload ----------------------------------------------------------------------------------------


def test_uploading_twice_is_harmless(client: TestClient) -> None:
    body = (LAB / "shop-05.json").read_bytes()
    first, second = client.post("/v1/runs", content=body), client.post("/v1/runs", content=body)
    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json() == {"run_id": first.json()["run_id"], "created": False}
    [run] = client.get("/v1/runs").json()
    assert (run["passed"], run["failed"], run["groups"], run["confirmed"]) == (5, 1, 1, 0)


@pytest.mark.parametrize("body", ["not json", "{}", '{"run": {"ci_run_id": ""}, "tests": []}'])
def test_something_else_than_a_run_is_refused(client: TestClient, body: str) -> None:
    response = client.post("/v1/runs", content=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] is not None


def test_a_huge_upload_is_stopped(settings: Settings, model: ScriptedModel) -> None:
    small = settings.model_copy(update={"max_upload_bytes": 1_000_000})
    with running_server(small, model) as client:
        assert client.post("/v1/runs", content=b"x" * 1_000_001).status_code == 413


# --- Explaining ------------------------------------------------------------------------------------


def test_from_red_run_to_confirmed_cause(client: TestClient, model: ScriptedModel) -> None:
    model.replies = [verdict()]
    group_id = group_of(client, upload(client))
    page = client.get(f"/v1/groups/{group_id}").json()
    assert "no answer yet" in page["evidence"]["network"]
    assert page["triage_id"] is None

    started = client.post(f"/v1/groups/{group_id}/triages")
    assert started.status_code == 202
    stream = events(client, "GET", f"/v1/triages/{started.json()['triage_id']}/events")
    assert [name for name, _ in stream] == ["step", "step", "step", "result"]
    result = stream[-1][1]
    assert (result["state"], result["cause"]) == ("done", "timing")
    assert result["evidence"] == [{"source": "network", "quote": "no answer yet"}]

    confirmed = client.put(f"/v1/groups/{group_id}/confirmed-cause", json={"cause": "timing", "note": " Slow. "})
    assert confirmed.status_code == 204
    page = client.get(f"/v1/groups/{group_id}").json()
    assert (page["confirmed_cause"], page["confirmed_note"]) == ("timing", "Slow.")
    stats = client.get("/v1/stats").json()
    assert (stats["explained"], stats["agreed"], stats["used_today"]) == (1, 1, 1)


def test_a_new_job_wakes_the_worker(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    woken: list[bool] = []
    monkeypatch.setattr(Worker, "wake", lambda _: woken.append(True))
    client.post(f"/v1/groups/{group_of(client, upload(client))}/triages")
    assert woken == [True]


def test_a_failed_explanation_says_why(client: TestClient, model: ScriptedModel) -> None:
    model.replies = [ModelError("The model server answered 503")]
    triage_id = client.post(f"/v1/groups/{group_of(client, upload(client))}/triages").json()["triage_id"]
    name, result = events(client, "GET", f"/v1/triages/{triage_id}/events")[-1]
    assert (name, result["state"], result["error"]) == ("result", "failed", "The model server answered 503")


def test_a_person_can_only_choose_a_real_cause(client: TestClient) -> None:
    url = f"/v1/groups/{group_of(client, upload(client))}/confirmed-cause"
    assert client.put(url, json={"cause": "needs_human"}).status_code == 422
    assert client.put(url, json={"cause": "gremlins"}).status_code == 422


def test_the_daily_limit_covers_explanations_and_questions(
    client: TestClient, settings: Settings, model: ScriptedModel
) -> None:
    execute(settings, "UPDATE projects SET daily_model_limit = 1")
    model.replies = [verdict()]
    group_id = group_of(client, upload(client))
    assert client.post(f"/v1/groups/{group_id}/triages").status_code == 202
    assert client.post(f"/v1/groups/{group_id}/triages").status_code == 429
    refused = client.post("/v1/docs/ask", json={"question": "How do I wait?"})
    assert refused.status_code == 429
    assert "Try again tomorrow" in refused.json()["detail"]


# --- Docs ------------------------------------------------------------------------------------------


@pytest.fixture
def one_page(client: TestClient, settings: Settings) -> None:
    execute(
        settings,
        """
        INSERT INTO doc_chunks (collection, page, heading, url, content, search_text, embedding)
        VALUES ('playwright', 'network', 'Events', 'u#events', 'wait for it', 'wait for it',
                array_fill(0.05, ARRAY[384])::vector)
        """,
    )


@pytest.mark.usefixtures("one_page")
def test_ask_streams_an_answer_and_reports_invented_sources(client: TestClient, model: ScriptedModel) -> None:
    model.replies = [["Wait ", "for it [1][7]."]]
    stream = events(client, "POST", "/v1/docs/ask", json={"question": "How do I wait?"})
    assert [name for name, _ in stream] == ["sources", "text", "text", "done"]
    assert stream[-1][1]["invalid_citations"] == [7]


@pytest.mark.usefixtures("one_page")
def test_search_shows_the_position_in_both_halves(client: TestClient) -> None:
    [row] = client.get("/v1/docs/search?q=wait").json()
    assert (row["heading"], row["vector_position"], row["keyword_position"]) == ("Events", 1, 1)


@pytest.mark.parametrize("query", ["q=x", "q=wait&limit=0", "q=wait&mode=magic", ""])
def test_a_wrong_search_is_refused(client: TestClient, query: str) -> None:
    assert client.get(f"/v1/docs/search?{query}").status_code == 422


# --- Everything else ---------------------------------------------------------------------------------


def test_health_and_headers(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.json() == {"status": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-request-id"]


def test_the_demo_key_is_only_shown_in_a_demo(client: TestClient) -> None:
    assert client.get("/v1/config").json()["demo_key"] is None


def test_the_evaluation_report(client: TestClient, tmp_path: Path) -> None:
    services = client.app.state.services  # type: ignore[attr-defined]
    services.settings.backend_dir = tmp_path
    assert client.get("/v1/evaluation").status_code == 404
    results = tmp_path / "evals" / "results"
    results.mkdir(parents=True)
    (results / "report.json").write_text('{"triage": []}')
    assert client.get("/v1/evaluation").json() == {"triage": []}


def test_the_server_delivers_the_web_page_and_its_files(settings: Settings, tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>FaultNote</title>")
    (tmp_path / "favicon.svg").write_text("<svg></svg>")
    with_web = settings.model_copy(update={"web_dir": tmp_path})
    with TestClient(create_app(with_web, embedder=WordEmbedder())) as client:
        for address in ("/", "/docs", "/runs/7", "/../.env"):
            page = client.get(address)
            assert page.text == "<title>FaultNote</title>", address
            assert "default-src 'self'" in page.headers["content-security-policy"]
        assert client.get("/favicon.svg").headers["content-type"].startswith("image/svg")
        assert client.head("/").status_code == 200  # monitors ask like this
        assert client.get("/v1/no-such-thing").status_code == 404
        assert client.get("/v1/runs").status_code == 401
        assert "swagger" in client.get("/api-docs").text.lower()
