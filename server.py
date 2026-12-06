import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google.genai import types

import live
import telemetry
import tools
from client import make_client
from retrieval import GeminiEmbedder, Retriever
from seed import ROLES
from store import Store

ROOT = Path(__file__).parent
SEARCH_TOOL = "search_enterprise_knowledge"
INPUT_MIME_TYPE = "audio/pcm;rate=16000"

app = FastAPI()
store = Store()
(ROOT / "static").mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")


class Gateway:
    def __init__(self, ws, toolbox, push_to_talk):
        self.ws = ws
        self.toolbox = toolbox
        self.push_to_talk = push_to_talk
        self.resume_handle = None
        self.running = {}

    async def emit(self, **event):
        await self.ws.send_json(event)

    async def emit_state(self):
        await self.emit(type="state", **self.toolbox.snapshot())

    async def serve(self, client):
        resumed = False
        while True:
            config = live.build_config(
                tools.declarations(live.NON_BLOCKING_TOOLS), self.push_to_talk, self.resume_handle)
            async with client.aio.live.connect(model=live.MODEL, config=config) as session:
                await self.emit(type="status", message="session resumed" if resumed else f"connected ({live.MODEL})")
                if await self.pump(session) != "resume":
                    return
            resumed = True

    async def pump(self, session):
        outcomes = {asyncio.create_task(self.up(session)): "closed", asyncio.create_task(self.down(session)): "resume"}
        done, pending = await asyncio.wait(outcomes, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            task.result()
        return outcomes[next(iter(done))]

    async def up(self, session):
        while True:
            message = await self.ws.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("bytes"):
                await session.send_realtime_input(audio=types.Blob(data=message["bytes"], mime_type=INPUT_MIME_TYPE))
            elif message.get("text"):
                await self.command(session, json.loads(message["text"]))

    async def command(self, session, command):
        name = command.get("cmd")
        if name == "ptt":
            if command.get("down"):
                await session.send_realtime_input(activity_start=types.ActivityStart())
            else:
                await session.send_realtime_input(activity_end=types.ActivityEnd())
        elif name == "approve_draft":
            result = self.toolbox.approve_draft(command.get("id", ""))
            if "error" in result:
                await self.emit(type="notice", message=result["error"])
            await self.emit_state()
        elif name == "reset_demo":
            store.reset()
            await self.emit_state()
        elif name == "metric" and telemetry.valid(command):
            telemetry.record(live.MODEL, **command)

    async def down(self, session):
        while True:
            async for message in session.receive():
                if message.go_away:
                    return "resume"
                await self.relay(session, message)

    async def relay(self, session, message):
        if message.data:
            await self.ws.send_bytes(message.data)
        if message.session_resumption_update and message.session_resumption_update.new_handle:
            self.resume_handle = message.session_resumption_update.new_handle
        if message.tool_call_cancellation:
            self.cancel_tools(message.tool_call_cancellation.ids)
        if message.tool_call:
            self.start_tools(session, message.tool_call.function_calls)
        content = message.server_content
        if content:
            await self.relay_content(content)

    async def relay_content(self, content):
        if content.interrupted:
            await self.emit(type="interrupted")
        if content.input_transcription and content.input_transcription.text:
            await self.emit(type="input_t", text=content.input_transcription.text)
        if content.output_transcription and content.output_transcription.text:
            await self.emit(type="output_t", text=content.output_transcription.text)

    def start_tools(self, session, calls):
        for call in calls:
            task = asyncio.create_task(self.run_tool(session, call))
            self.running[call.id] = (task, call.name)
            task.add_done_callback(lambda _, call_id=call.id: self.running.pop(call_id, None))

    def cancel_tools(self, call_ids):
        for call_id in call_ids:
            task, name = self.running.get(call_id, (None, None))
            if task and name in tools.READ_TOOLS:
                task.cancel()

    async def run_tool(self, session, call):
        args = dict(call.args or {})
        result = await asyncio.to_thread(self.toolbox.run, call.name, args)
        if call.name == SEARCH_TOOL and "retrieval_ms" in result:
            telemetry.record(live.MODEL, kind="retrieval_ms", ms=result["retrieval_ms"])
        await self.emit(type="tool", name=call.name, args=args, result=result)
        await session.send_tool_response(function_responses=[self.tool_response(call, result)])
        await self.emit_state()

    def tool_response(self, call, result):
        interrupt = live.NON_BLOCKING_TOOLS and call.name in tools.READ_TOOLS
        return types.FunctionResponse(
            id=call.id, name=call.name, response={"result": result},
            scheduling=types.FunctionResponseScheduling.INTERRUPT if interrupt else None)

    def stop(self):
        for task, _ in list(self.running.values()):
            task.cancel()


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    role = ws.query_params.get("role", ROLES[0])
    client = make_client()
    if role not in ROLES or client is None:
        message = "Set GEMINI_API_KEY and restart the server." if client is None else f"Unknown role {role}."
        await ws.send_json({"type": "error", "message": message})
        return await ws.close()
    toolbox = tools.Toolbox(store, Retriever(store, GeminiEmbedder(client)), role)
    gateway = Gateway(ws, toolbox, push_to_talk=ws.query_params.get("ptt") == "1")
    try:
        await gateway.emit_state()
        await gateway.serve(client)
    except WebSocketDisconnect:
        pass
    except Exception as error:
        try:
            await gateway.emit(type="error", message=f"{type(error).__name__}: {error}")
        except Exception:
            pass
    finally:
        gateway.stop()
