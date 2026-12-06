const TARGET_RATE = 16000;
const CHUNK_SAMPLES = 1024;

class CaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = Math.round(sampleRate / TARGET_RATE);
    this.chunk = new Int16Array(CHUNK_SAMPLES);
    this.filled = 0;
    this.energy = 0;
    this.sum = 0;
    this.summed = 0;
  }

  process(inputs) {
    const channel = inputs[0][0];
    if (!channel) return true;
    for (const sample of channel) this.push(Math.max(-1, Math.min(1, sample)));
    return true;
  }

  push(sample) {
    this.sum += sample;
    if (++this.summed < this.step) return;
    const mean = this.sum / this.step;
    this.sum = 0;
    this.summed = 0;
    this.chunk[this.filled++] = mean < 0 ? mean * 32768 : mean * 32767;
    this.energy += mean * mean;
    if (this.filled === CHUNK_SAMPLES) this.flush();
  }

  flush() {
    this.port.postMessage({ pcm: this.chunk.buffer.slice(0), rms: Math.sqrt(this.energy / CHUNK_SAMPLES) });
    this.filled = 0;
    this.energy = 0;
  }
}

registerProcessor("capture", CaptureProcessor);
