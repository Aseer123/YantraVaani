const MIN_LOUD_RMS = 0.02;
const LOUD_OVER_FLOOR = 4;
const FLOOR_RISE_PER_CHUNK = 1.005;
const NEW_UTTERANCE_GAP_MS = 500;
const MIN_FLOOR = 1e-5;
const MAX_BARGE_MS = 3000;
export const COST_RUPEES_PER_SECOND = 5.0 / 150;

const toDb = (ratio) => 20 * Math.log10(Math.max(ratio, MIN_FLOOR));

export class LatencyMeter {
  constructor() {
    this.floor = 1;
    this.lastLoud = 0;
    this.awaitingResponse = false;
    this.bargeStart = 0;
    this.snrDb = null;
  }

  get ambientDbfs() {
    return Math.round(toDb(this.floor));
  }

  onChunk(rms, agentSpeaking, now = performance.now()) {
    this.floor = Math.min(rms, this.floor * FLOOR_RISE_PER_CHUNK);
    if (!agentSpeaking) this.bargeStart = 0;
    if (rms <= Math.max(MIN_LOUD_RMS, this.floor * LOUD_OVER_FLOOR)) return;
    if (now - this.lastLoud > NEW_UTTERANCE_GAP_MS && agentSpeaking) this.bargeStart = now;
    this.lastLoud = now;
    this.awaitingResponse = true;
    this.snrDb = Math.round(toDb(rms / Math.max(this.floor, MIN_FLOOR)));
  }

  onAgentAudio(agentSpeaking, now = performance.now()) {
    if (agentSpeaking || !this.awaitingResponse || this.bargeStart) return null;
    this.awaitingResponse = false;
    return now - this.lastLoud;
  }

  onInterrupted(now = performance.now()) {
    if (!this.bargeStart) return null;
    const elapsed = now - this.bargeStart;
    this.bargeStart = 0;
    return elapsed <= MAX_BARGE_MS ? elapsed : null;
  }
}

export class MetricBoard {
  constructor() {
    this.samples = {};
  }

  record(kind, ms) {
    const values = (this.samples[kind] ||= []);
    values.push(Math.round(ms));
    const sorted = [...values].sort((a, b) => a - b);
    return { last: Math.round(ms), median: sorted[sorted.length >> 1], count: sorted.length };
  }
}
