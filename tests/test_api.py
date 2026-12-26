"""A real server on a real port, driven over HTTP and by an MCP client."""
import asyncio
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from conftest import EXAMPLE, wait_for

from yy1.api import create_app

TOKEN = "test-token-0123456789"


@pytest.fixture
def server(make_rig):
    rig = make_rig(speed=20)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(create_app(rig.machine, TOKEN), port=port, log_level="error"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    assert wait_for(lambda: srv.started, 10)
    rig.url = "http://127.0.0.1:%d" % port
    with httpx.Client(base_url=rig.url, headers={"Authorization": "Bearer " + TOKEN}, timeout=30) as http:
        yield rig, http
    srv.should_exit = True
    thread.join(5)


def test_loading_pictures_match_the_guide(server):
    from pathlib import Path
    from yy1.api import PICTURES
    _, client = server
    for name in PICTURES:
        answer = client.get("/" + name)
        assert answer.status_code == 200 and answer.headers["content-type"].startswith("image/svg")
        assert answer.content == (Path(__file__).parents[1] / "docs/images" / name).read_bytes(), "copy docs/images/%s to yy1/pictures" % name


def test_token_is_needed_everywhere(server):
    rig, http = server
    for path in ("/api/status", "/api/stop", "/api/openapi.json", "/mcp", "/nothing"):
        assert httpx.get(rig.url + path).status_code == 401
        assert httpx.post(rig.url + path, headers={"Authorization": "Bearer no"}).status_code == 401
    assert "YY1" in httpx.get(rig.url + "/").text
    assert http.post("/api/jobs", content=b"x" * 3_000_000).status_code == 413


def test_full_job_over_http(server):
    rig, http = server
    assert http.post("/api/home").status_code == 403
    assert http.post("/api/arm", json={"code": "nope"}).status_code == 409
    assert http.post("/api/arm", json={"code": rig.codes[-1]}).status_code == 200
    assert http.post("/api/home").json()["homed"]
    assert http.post("/api/move", json={"x": 9999, "y": 0}).status_code == 409
    assert http.post("/api/jobs", json={"name": "bad", "csv": "x"}).status_code == 422
    job = http.post("/api/jobs", json={"name": "demo", "csv": EXAMPLE}).json()
    for entry in http.get("/api/loading").json()["needs"]:
        http.post("/api/loading/%d" % entry["slot"], json={"part":entry["part"], "footprint":entry["footprint"]})
    assert http.post("/api/jobs/%d/start" % job["id"]).json()["state"] == "running"
    assert wait_for(lambda: http.get("/api/status").json()["jobs"][0]["state"] == "done")
    assert len(rig.world.placed) == 4
    assert http.get("/api/image/up").content.startswith(b"\x89PNG")
    assert http.get("/api/events", params={"after": 1}).json()[0]["id"] == 2


def result(reply):
    assert not reply.is_error, reply.content
    return reply.structured_content or json.loads(reply.content[0].text)


def test_agent_tools(server):
    rig, _ = server

    async def session():
        from mcp.client import Client
        from mcp.client.streamable_http import streamable_http_client
        import httpx2
        async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + TOKEN}, timeout=30) as h:
            async with Client(streamable_http_client(rig.url + "/mcp", http_client=h)) as client:
                names = {t.name for t in (await client.list_tools()).tools}
                assert "stop" in names and not any("arm" in n for n in names)
                assert (await client.call_tool("home", {})).is_error
                rig.machine.arm(rig.codes[-1])
                assert result(await client.call_tool("home", {}))["homed"]
                result(await client.call_tool("pick", {"feeder": 53, "nozzle": 2}))
                result(await client.call_tool("inspect_part", {"nozzle": 2, "footprint": "nRF9151", "angle": 90}))
                shot = await client.call_tool("get_image", {})
                assert shot.content[0].type == "image"
                result(await client.call_tool("place", {"nozzle": 2, "x": 40, "y": 40, "rotation": 90}))
                assert len(rig.world.placed) == 1
                # stop must get through while another tool call is running
                rig.world.speed = 1
                moving = asyncio.create_task(client.call_tool("move", {"x": 5, "y": 5, "speed": 100}))
                await asyncio.sleep(0.5)
                began = time.monotonic()
                assert result(await client.call_tool("stop", {}))["stopped"]
                assert time.monotonic() - began < 1
                assert (await moving).is_error
    asyncio.run(session())


def test_agent_token_cannot_arm_or_lift_the_switch(make_rig):
    from starlette.testclient import TestClient
    rig = make_rig()
    with TestClient(create_app(rig.machine, TOKEN, "agent-token-0123456789")) as web:
        person, agent = ({"Authorization": "Bearer " + t} for t in (TOKEN, "agent-token-0123456789"))
        for path in ("/api/arm", "/api/arm/", "//api/arm", "/api//arm", "/api/%61rm"):
            web.post(path, json={"confirmed": True}, headers=agent)
            assert not rig.machine.armed, path
        assert web.post("/api/agent", json={"on": True}, headers=agent).status_code == 403
        assert web.post("/api/loading/1", json={"part": "100nF"}, headers=agent).status_code == 403
        assert web.get("/api/status", headers=agent).status_code == 200
        assert web.post("/api/arm", json={}, headers=person).status_code == 409
        assert web.post("/api/arm", json={"confirmed": True}, headers=person).status_code == 200
        assert web.post("/api/home", headers=agent).status_code == 200
        web.post("/api/agent", json={"on": False}, headers=person)
        assert web.post("/api/home", headers=agent).status_code == 403
        assert web.post("/api/home", headers=person).status_code == 200
        assert web.post("/api/stop", headers=agent).status_code == 200


def test_loading_and_jog_over_http(server):
    rig, http = server
    http.post("/api/jobs", json={"name": "demo", "csv": EXAMPLE})
    needs = http.get("/api/loading").json()["needs"]
    assert [n["slot"] for n in needs] == [1, 27, 53] and needs[0]["count"] == 2
    after = http.post("/api/loading/1", json={"part": "100nF", "footprint": "0603"}).json()
    assert after["needs"][0]["loaded"] and not after["needs"][1]["loaded"]
    assert not http.delete("/api/loading/1").json()["needs"][0]["loaded"]
    assert http.post("/api/loading/99", json={"part": "x"}).status_code == 409
    http.post("/api/arm", json={"confirmed": True})
    http.post("/api/home")
    assert http.post("/api/jog", json={"axis": "x", "distance": 10}).json()["X"] == 10
    assert http.post("/api/jog", json={"axis": "x", "distance": 11}).status_code == 409


def test_loading_survives_a_restart(tmp_path, make_rig):
    from yy1.loading import Loading
    rig = make_rig()
    Loading(rig.cfg, tmp_path / "l.json").set(5, "10k", "0402")
    assert Loading(rig.cfg, tmp_path / "l.json").loaded == {5: {"part": "10k", "footprint": "0402", "left": None, "note": "", "tape": None}}


def test_only_people_vouch_for_nozzles(make_rig):
    """An agent may change a nozzle, but cannot say what is where or that a change went well."""
    from fastapi.testclient import TestClient

    from yy1.config import Config
    rig = make_rig(speed=2000, caps=("stop", "watchdog", "holder"), cfg=Config(holder=(20.0, 6.0)))
    agent = "agent-token-0123456789"
    http = TestClient(create_app(rig.machine, TOKEN, agent_token=agent))
    person, robot = {"Authorization": "Bearer " + TOKEN}, {"Authorization": "Bearer " + agent}
    list_ = {"fitted": {"1": "CN065", "2": "CN400"}, "places": {"1": "", "2": "CN100", "3": ""}}
    for path in ("", "/checked", "/free", "/rehearse"):
        assert http.post("/api/nozzles" + path, json=list_, headers=robot).status_code == 403
    assert http.post("/api/nozzles", json=list_, headers=person).json()["confirmed"]
    rig.ready()
    rig.machine.allow_agent(True)
    assert http.post("/api/nozzles/1/change", json={"name": "CN100"}, headers=robot).json()["fitted"]["1"] == "CN100"
    assert "Check that head 1" in http.get("/api/status", headers=robot).json()["rack"]["check"]
    assert http.post("/api/nozzles/checked", headers=person).json()["check"] == ""
