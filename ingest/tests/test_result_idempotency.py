"""Result uploads are idempotent per execution_id."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio

HEADERS = {"Authorization": "Bearer test-api-key"}


async def _make_case(client) -> str:
    resp = await client.post(
        "/v1/regression-cases/capture-production",
        json={"entrypoint": "my_agent.module:run", "title": "idempotency case"},
        headers=HEADERS,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _result_body(**overrides) -> dict:
    body = {
        "agent_version": "v1",
        "trials": 3,
        "passes": 3,
        "verdict": "pass",
        "details": [],
    }
    body.update(overrides)
    return body


async def _list_results(client, case_id: str) -> list:
    resp = await client.get(f"/v1/regression-cases/{case_id}/results", headers=HEADERS)
    assert resp.status_code == 200, resp.text
    return resp.json()["results"]


async def test_same_execution_id_is_idempotent(client):
    case_id = await _make_case(client)
    url = f"/v1/regression-cases/{case_id}/results"
    body = _result_body(execution_id="exec-1")

    first = await client.post(url, json=body, headers=HEADERS)
    retry = await client.post(url, json=body, headers=HEADERS)

    assert first.status_code == 201, first.text
    assert retry.status_code == 201, retry.text
    assert retry.json()["id"] == first.json()["id"]
    assert len(await _list_results(client, case_id)) == 1


async def test_distinct_execution_ids_create_distinct_rows(client):
    case_id = await _make_case(client)
    url = f"/v1/regression-cases/{case_id}/results"

    a = await client.post(url, json=_result_body(execution_id="exec-a"), headers=HEADERS)
    b = await client.post(url, json=_result_body(execution_id="exec-b"), headers=HEADERS)

    assert a.status_code == 201 and b.status_code == 201
    assert a.json()["id"] != b.json()["id"]
    results = await _list_results(client, case_id)
    assert len(results) == 2
    assert {r["agent_version"] for r in results} == {"v1"}


async def test_no_execution_id_keeps_old_behaviour(client):
    case_id = await _make_case(client)
    url = f"/v1/regression-cases/{case_id}/results"

    a = await client.post(url, json=_result_body(), headers=HEADERS)
    b = await client.post(url, json=_result_body(), headers=HEADERS)

    assert a.status_code == 201 and b.status_code == 201
    assert a.json()["id"] != b.json()["id"]
    assert len(await _list_results(client, case_id)) == 2
