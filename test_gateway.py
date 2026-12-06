import asyncio
import json
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

import uvicorn
import websockets
from google.genai import types

import live
import server
import telemetry
import tools
from store import Store

PORT = 8791
BLOCKED = object()


def message(**fields):
    defaults = dict(data=None, server_content=None, tool_call=None, tool_call_cancellation=None,
                    session_resumption_update=None, go_away=None)
    return NS(**{**defaults, **fields})


def content(interrupted=False, heard=None, said=None):
    return message(server_content=NS(
        interrupted=interrupted,
        input_transcription=NS(text=heard) if heard else None,
        output_transcription=NS(text=said) if said else None))


def call(call_id, name, **args):
    return NS(id=call_id, name=name, args=args)


def tool_call(*calls):
    return message(tool_call=NS(function_calls=list(calls)))


class FakeSession:
    def __init__(self, script):
        self.script = script
        self.audio, self.responses, self.activity = [], [], []

    async def send_realtime_input(self, audio=None, activity_start=None, activity_end=None):
        if audio:
            self.audio.append(audio.data)
        if activity_start:
            self.activity.append("start")
        if activity_end:
            self.activity.append("end")

    async def send_tool_response(self, function_responses):
        self.responses.extend(function_responses)

    async def receive(self):
        for item in self.script:
            if isinstance(item, float):
                await asyncio.sleep(item)
            else:
                yield item
        await asyncio.Event().wait()


class FakeGemini:
    def __init__(self, *scripts):
        self.sessions = [FakeSession(script) for script in scripts]
        self.configs = []
        self.aio = NS(live=NS(connect=self.connect))

    def connect(self, model, config):
        self.configs.append(config)
        session = self.sessions[len(self.configs) - 1]

        class Context:
            async def __aenter__(self_inner):
                return session

            async def __aexit__(self_inner, *exc):
                return False

        return Context()


def start_server():
    instance = uvicorn.Server(uvicorn.Config(server.app, port=PORT, log_level="error"))
    threading.Thread(target=instance.run, daemon=True).start()
    while not instance.started:
        time.sleep(0.05)


async def drive(query="", send=(), wait=1.0):
    events = []
    async with websockets.connect(f"ws://127.0.0.1:{PORT}/ws{query}") as ws:
        for item in send:
            if isinstance(item, float):
                await asyncio.sleep(item)
            else:
                await ws.send(item)
        deadline = time.time() + wait
        while time.time() < deadline:
            try:
                received = await asyncio.wait_for(ws.recv(), 0.2)
            except asyncio.TimeoutError:
                continue
            except websockets.ConnectionClosed:
                break
            events.append(received if isinstance(received, bytes) else json.loads(received))
    return events


def run_scenario(gemini, query="", send=(), wait=1.0, setup=None):
    server.make_client = lambda: gemini
    server.store = Store(Path(tempfile.mkdtemp()) / "plant.db")
    if setup:
        setup(server.store)
    telemetry.METRICS = Path(tempfile.mkdtemp()) / "metrics.jsonl"
    return asyncio.run(drive(query, send, wait))


def kinds(events, kind):
    return [e for e in events if isinstance(e, dict) and e["type"] == kind]


def test_missing_key_is_reported():
    events = run_scenario(None)
    assert kinds(events, "error")[0]["message"].startswith("Set GEMINI_API_KEY")


def test_unknown_role_is_rejected():
    events = run_scenario(FakeGemini([]), "?role=intruder")
    assert "Unknown role" in kinds(events, "error")[0]["message"]


def test_voice_tool_loop_relays_everything():
    gemini = FakeGemini([
        message(data=b"\x00\x01" * 8), content(heard="hello", said="namaste"),
        tool_call(call("1", "search_enterprise_knowledge", query="Press 4B ERR-402"), call("2", "bogus")),
        content(interrupted=True)])
    events = run_scenario(gemini, send=[b"\x01\x02" * 512])
    assert any(isinstance(e, bytes) for e in events)
    assert kinds(events, "input_t")[0]["text"] == "hello" and kinds(events, "output_t")[0]["text"] == "namaste"
    assert kinds(events, "interrupted")
    by_name = {e["name"]: e["result"] for e in kinds(events, "tool")}
    assert {"SOP-M14", "Ticket #418"} <= {h["id"] for h in by_name["search_enterprise_knowledge"]["hits"]}
    assert "error" in by_name["bogus"]
    assert len(gemini.sessions[0].responses) == 2 and len(gemini.sessions[0].audio) == 1
    assert kinds(events, "state")[-1]["role"] == "technician"
    row = json.loads(telemetry.METRICS.read_text().splitlines()[0])
    assert row["kind"] == "retrieval_ms"


def test_staging_a_write_through_the_gateway_changes_nothing():
    staged = call("1", "execute_cmms_erp_action", asset="Press-4B", priority="P1", sku="SKU-209", qty=1, bay="Bay C")
    events = run_scenario(FakeGemini([tool_call(staged)]))
    assert kinds(events, "tool")[0]["result"]["pending_id"].startswith("PEND-")
    final = kinds(events, "state")[-1]
    assert final["stock"]["SKU-209"] == {"Bay C": 3} and final["work_orders"] == []


def test_push_to_talk_disables_vad_and_sends_activity_markers():
    gemini = FakeGemini([])
    run_scenario(gemini, "?ptt=1", send=[json.dumps({"cmd": "ptt", "down": True}), json.dumps({"cmd": "ptt", "down": False})])
    assert gemini.configs[0]["realtime_input_config"]["automatic_activity_detection"] == {"disabled": True}
    assert gemini.sessions[0].activity == ["start", "end"]
    always_on = FakeGemini([])
    run_scenario(always_on)
    assert always_on.configs[0]["realtime_input_config"]["automatic_activity_detection"] == live.INDUSTRIAL_VAD


def test_session_resumes_with_the_latest_handle_after_go_away():
    first = [message(session_resumption_update=NS(new_handle="handle-1")), message(go_away=NS(time_left="5s"))]
    gemini = FakeGemini(first, [content(said="still here")])
    events = run_scenario(gemini, wait=1.5)
    assert len(gemini.configs) == 2
    assert "handle" not in gemini.configs[0]["session_resumption"]
    assert gemini.configs[1]["session_resumption"] == {"handle": "handle-1"}
    assert [s["message"] for s in kinds(events, "status")] == [f"connected ({live.MODEL})", "session resumed"]
    assert kinds(events, "output_t")[0]["text"] == "still here"


def test_cancellation_drops_reads_but_never_a_confirmed_write():
    original = tools.Toolbox.run

    def slow_run(self, name, args):
        time.sleep(0.5)
        return original(self, name, args)

    tools.Toolbox.run = slow_run
    try:
        read = call("r1", "search_enterprise_knowledge", query="Press 4B")
        write = call("w1", "capture_tribal_knowledge_draft", asset="Press-4B", fault="ERR-402", fix="x",
                     summary_en="s", note_local="n")
        gemini = FakeGemini([tool_call(read, write), 0.1, message(tool_call_cancellation=NS(ids=["r1", "w1"]))])
        run_scenario(gemini, wait=1.5)
    finally:
        tools.Toolbox.run = original
    assert [r.id for r in gemini.sessions[0].responses] == ["w1"]


def test_only_supervisors_can_approve_drafts():
    draft = call("1", "capture_tribal_knowledge_draft", asset="Press-4B", fault="ERR-402", fix="x",
                 summary_en="s", note_local="n")
    approve = json.dumps({"cmd": "approve_draft", "id": "KB-DRAFT-042"})

    technician = run_scenario(FakeGemini([tool_call(draft)]), "?role=technician", send=[0.5, approve], wait=1.2)
    assert "supervisor" in kinds(technician, "notice")[0]["message"]
    assert kinds(technician, "state")[-1]["drafts"][0]["status"] == "Pending Supervisor Verification"

    supervisor = run_scenario(FakeGemini([tool_call(draft)]), "?role=supervisor", send=[0.5, approve], wait=1.2)
    assert not kinds(supervisor, "notice")
    final = kinds(supervisor, "state")[-1]
    assert final["drafts"][0]["status"] == "Verified" and final["handover_cards"][0]["status"] == "Verified"


def test_reset_demo_restores_stock():
    def consume_stock(store):
        store.execute_order({"asset": "Press-4B", "priority": "P1", "sku": "SKU-209", "qty": 3, "bay": "Bay C"})

    events = run_scenario(FakeGemini([]), send=[0.3, json.dumps({"cmd": "reset_demo"})], wait=1.0, setup=consume_stock)
    first, last = kinds(events, "state")[0], kinds(events, "state")[-1]
    assert first["stock"]["SKU-209"] == {"Bay C": 0} and len(first["work_orders"]) == 1
    assert last["stock"]["SKU-209"] == {"Bay C": 3} and last["work_orders"] == []


def test_metrics_are_recorded_and_malformed_ones_ignored():
    good = {"cmd": "metric", "kind": "ttfa_ms", "ms": 900, "noise_dbfs": -50, "sim_noise": False}
    run_scenario(FakeGemini([]), send=[json.dumps(good), json.dumps({"cmd": "metric"}), json.dumps({"cmd": "metric", "kind": "x", "ms": "slow"})])
    rows = [json.loads(line) for line in telemetry.METRICS.read_text().splitlines()]
    assert len(rows) == 1 and rows[0]["kind"] == "ttfa_ms" and rows[0]["ms"] == 900


def test_live_config_is_valid_for_the_sdk():
    for push_to_talk in (False, True):
        for handle in (None, "h"):
            for non_blocking in (False, True):
                config = live.build_config(tools.declarations(non_blocking), push_to_talk, handle)
                validated = types.LiveConnectConfig.model_validate(config)
                assert validated.context_window_compression.sliding_window is not None
    names = [d.name for d in validated.tools[0].function_declarations]
    assert names == ["search_enterprise_knowledge", "query_erp_inventory_and_assets", "execute_cmms_erp_action",
                     "capture_tribal_knowledge_draft"]
    assert all(d.behavior == types.Behavior.NON_BLOCKING for d in validated.tools[0].function_declarations[:2])


if __name__ == "__main__":
    start_server()
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    print("gateway OK")
