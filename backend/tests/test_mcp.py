"""AquaLens's read-only MCP endpoint: protocol handshake, tool listing, tool calls, errors."""

from __future__ import annotations

from sqlmodel import Session

from app.core.database import get_engine
from tests.test_pipeline import _seed_water_body
from tests.test_planner import _assessment

URL = "/api/v1/mcp"


def _rpc(client, method, params=None, id_=1, **headers):
    body = {"jsonrpc": "2.0", "id": id_, "method": method}
    if params is not None:
        body["params"] = params
    return client.post(URL, json=body, headers=headers)


def test_initialize_negotiates_the_protocol_and_offers_tools(client):
    r = _rpc(client, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "t", "version": "0"}})  # fmt: skip
    result = r.json()["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["capabilities"] == {"tools": {"listChanged": False}}
    assert (
        result["serverInfo"]["name"] == "aqualens" and "not a laboratory" in result["instructions"]
    )
    unknown = _rpc(client, "initialize", {"protocolVersion": "1999-01-01"}).json()["result"]
    assert unknown["protocolVersion"] == "2025-06-18"  # the server's latest


def test_notifications_are_acknowledged_without_a_body(client):
    r = client.post(URL, json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert r.status_code == 202 and r.content == b""


def test_every_tool_is_listed_read_only_with_a_schema(client):
    tools = _rpc(client, "tools/list").json()["result"]["tools"]
    assert {t["name"] for t in tools} == {
        "list_water_bodies", "latest_assessment", "get_assessment",
        "list_restatements", "sampling_plan", "verified", "lifecycle",
    }  # fmt: skip
    for t in tools:
        assert t["annotations"]["readOnlyHint"] is True
        assert t["inputSchema"]["type"] == "object"


def test_tools_answer_from_the_records(client, sample_polygon):
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        sess = _assessment(db, wb, 45.0, 3)
        sess.quality = {"level": "medium", "reasons": ["water reads bright in shortwave infrared"],
                        "water_pixels": 900, "scored_pixels": 800, "water_fraction": 0.9,
                        "hazard_ci": [0.4, 0.5], "chla_ug_l": 14.2}  # fmt: skip
        db.add(sess)
        db.commit()
        name, session_id = wb.name, str(sess.id)

    listed = _rpc(client, "tools/call", {"name": "list_water_bodies", "arguments": {}}).json()
    bodies = listed["result"]["structuredContent"]["water_bodies"]
    assert (
        bodies[0]["latest"]["level"] == "medium" and bodies[0]["latest"]["confidence"] == "medium"
    )

    latest = _rpc(client, "tools/call", {"name": "latest_assessment",
                                         "arguments": {"water_body": name}}).json()["result"]  # fmt: skip
    assert latest["isError"] is False
    data = latest["structuredContent"]
    assert data["assessment_id"] == session_id and data["score"] == 45.0
    assert data["confidence"]["chla_ug_l"] == 14.2
    assert "not a laboratory result" in data["advisory"]


def test_an_insufficient_look_has_no_level_or_score(client, sample_polygon):
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        sess = _assessment(db, wb, 80.0, 1)
        sess.quality = {
            "level": "insufficient",
            "reasons": ["only 12 clear water pixels"],
        }
        db.add(sess)
        db.commit()
        session_id = str(sess.id)
    data = _rpc(client, "tools/call", {"name": "get_assessment",
                                       "arguments": {"assessment_id": session_id}}).json()  # fmt: skip
    got = data["result"]["structuredContent"]
    assert got["level"] is None and got["score"] is None


def test_tool_errors_are_readable_results_and_protocol_errors_are_jsonrpc_errors(
    client,
):
    missing = _rpc(client, "tools/call", {"name": "latest_assessment",
                                          "arguments": {"water_body": "Atlantis"}}).json()  # fmt: skip
    assert (
        missing["result"]["isError"] is True
        and "no water body" in missing["result"]["content"][0]["text"]
    )
    bad_limit = _rpc(client, "tools/call", {"name": "list_restatements", "arguments": {"limit": 0}})
    assert bad_limit.json()["result"]["isError"] is True
    assert (
        _rpc(client, "tools/call", {"name": "delete_everything"}).json()["error"]["code"] == -32602
    )
    assert _rpc(client, "resources/list").json()["error"]["code"] == -32601
    assert client.post(URL, content=b"{not json").json()["error"]["code"] == -32700


def test_no_server_stream_and_foreign_browser_origins_are_refused(client):
    assert client.get(URL).status_code == 405
    assert _rpc(client, "ping", **{"Origin": "https://evil.example"}).status_code == 403
    assert _rpc(client, "ping").json()["result"] == {}


def test_malformed_params_and_oversized_batches_are_jsonrpc_errors(client):
    assert _rpc(client, "tools/list", [1]).json()["error"]["code"] == -32602
    assert _rpc(client, "tools/call", {"name": []}).json()["error"]["code"] == -32602
    batch = [{"jsonrpc": "2.0", "id": i, "method": "ping"} for i in range(21)]
    assert client.post(URL, json=batch).json()["error"]["code"] == -32600
    small = client.post(URL, json=batch[:3]).json()
    assert [a["id"] for a in small] == [0, 1, 2]
