import { Microphone, Speaker } from "./audio.js";
import { ProofCards, Transcript, renderGate, renderState, setCost, setMetric, setSnr, setStatus } from "./render.js";
import { COST_RUPEES_PER_SECOND, LatencyMeter, MetricBoard } from "./telemetry.js";

const $ = (id) => document.getElementById(id);
const COST_TICK_MS = 500;

const transcript = new Transcript($("chat"));
const proofs = new ProofCards($("proofs"));
const board = new MetricBoard();

const session = { ws: null, mic: null, speaker: null, meter: null, pushToTalk: false, held: false, costTimer: null };

function send(command) {
  if (session.ws?.readyState === WebSocket.OPEN) session.ws.send(JSON.stringify(command));
}

function recordMetric(kind, ms) {
  setMetric(kind, board.record(kind, ms));
  send({
    cmd: "metric", kind: `${kind}_ms`, ms: Math.round(ms),
    noise_dbfs: session.meter.ambientDbfs, sim_noise: session.speaker.noiseOn,
  });
}

function onChunk({ pcm, rms }) {
  const { ws, meter, speaker } = session;
  const transmitting = !session.pushToTalk || session.held;
  if (transmitting && ws?.readyState === WebSocket.OPEN) ws.send(pcm);
  meter.onChunk(rms, speaker.playing);
  setSnr(meter.ambientDbfs, meter.snrDb, speaker.noiseOn);
}

function onAgentAudio(buffer) {
  const ttfa = session.meter.onAgentAudio(session.speaker.playing);
  if (ttfa !== null) recordMetric("ttfa", ttfa);
  session.speaker.enqueue(buffer);
}

function onTool(event) {
  if (event.name === "search_enterprise_knowledge") {
    proofs.showSearch(event);
    if (event.result.retrieval_ms !== undefined) setMetric("retrieval", board.record("retrieval", event.result.retrieval_ms));
  } else if (event.name === "query_erp_inventory_and_assets") proofs.showInventory(event);
  else if (event.name === "execute_cmms_erp_action") renderGate(event);
}

function onInterrupted() {
  session.speaker.flush();
  const halted = session.meter.onInterrupted();
  if (halted !== null) recordMetric("barge", halted);
  transcript.endTurn();
}

const handlers = {
  input_t: (event) => transcript.say("you", event.text),
  output_t: (event) => transcript.say("agent", event.text),
  interrupted: onInterrupted,
  tool: onTool,
  state: renderState,
  status: (event) => setStatus(event.message),
  notice: (event) => setStatus(event.message),
  error: (event) => {
    setStatus("error");
    alert(event.message);
    stop();
  },
};

function onMessage(event) {
  if (typeof event.data !== "string") return onAgentAudio(event.data);
  const message = JSON.parse(event.data);
  handlers[message.type]?.(message);
}

function connect() {
  const params = new URLSearchParams({ role: $("role").value, ptt: session.pushToTalk ? "1" : "0" });
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${protocol}://${location.host}/ws?${params}`);
  ws.binaryType = "arraybuffer";
  ws.onmessage = onMessage;
  ws.onclose = stop;
  session.ws = ws;
  return new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = () => reject(new Error("cannot reach server"));
  });
}

function startCostTicker() {
  const startedAt = performance.now();
  session.costTimer = setInterval(() => setCost(((performance.now() - startedAt) / 1000) * COST_RUPEES_PER_SECOND), COST_TICK_MS);
}

function setSessionControls(active) {
  $("mic").textContent = active ? "Stop" : "Start talking";
  $("mic").className = active ? "on" : "";
  $("mic").disabled = false;
  ["role", "ptt", "denoise"].forEach((id) => ($(id).disabled = active));
  $("hold").hidden = !(active && session.pushToTalk);
}

async function start() {
  $("mic").disabled = true;
  session.pushToTalk = $("ptt").checked;
  session.meter = new LatencyMeter();
  session.speaker = new Speaker();
  session.speaker.setFactoryNoise($("noise").checked);
  try {
    session.mic = new Microphone({ denoise: $("denoise").checked, onChunk });
    await session.mic.start();
    await connect();
    startCostTicker();
    setSessionControls(true);
    setStatus("listening…");
  } catch (error) {
    alert(error.message);
    stop();
  }
}

function stop() {
  clearInterval(session.costTimer);
  session.mic?.stop();
  session.speaker?.close();
  const { ws } = session;
  Object.assign(session, { ws: null, mic: null, speaker: null, held: false });
  if (ws && ws.readyState < WebSocket.CLOSING) ws.close();
  setSessionControls(false);
  if ($("status").textContent !== "error") setStatus("idle");
}

function setHeld(held) {
  if (!session.ws || !session.pushToTalk || session.held === held) return;
  session.held = held;
  $("hold").classList.toggle("on", held);
  send({ cmd: "ptt", down: held });
}

$("mic").onclick = () => (session.ws ? stop() : start());
$("noise").onchange = (event) => session.speaker?.setFactoryNoise(event.target.checked);
$("reset").onclick = () => send({ cmd: "reset_demo" });
$("hold").onpointerdown = () => setHeld(true);
$("hold").onpointerup = () => setHeld(false);
$("hold").onpointerleave = () => setHeld(false);

function onSpaceKey(held) {
  return (event) => {
    if (event.code !== "Space" || event.repeat || event.target !== document.body) return;
    event.preventDefault();
    setHeld(held);
  };
}

addEventListener("keydown", onSpaceKey(true));
addEventListener("keyup", onSpaceKey(false));

$("drafts").addEventListener("click", ({ target }) => {
  if (target.dataset.approve) send({ cmd: "approve_draft", id: target.dataset.approve });
  if (target.dataset.copy) navigator.clipboard.writeText(target.dataset.copy);
});
