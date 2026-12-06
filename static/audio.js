const INPUT_RATE = 16000;
const OUTPUT_RATE = 24000;
const RNNOISE_RATE = 48000;
const RNNOISE_PATH = "/static/rnnoise";
const NOISE_SECONDS = 2;
const NOISE_GAIN = 0.35;

export class Microphone {
  constructor({ denoise, onChunk }) {
    this.denoise = denoise;
    this.onChunk = onChunk;
  }

  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: !this.denoise, autoGainControl: true },
    });
    this.context = new AudioContext({ sampleRate: this.denoise ? RNNOISE_RATE : INPUT_RATE });
    await this.context.audioWorklet.addModule("/static/capture-worklet.js");
    const capture = new AudioWorkletNode(this.context, "capture");
    capture.port.onmessage = (event) => this.onChunk(event.data);
    const source = this.context.createMediaStreamSource(this.stream);
    if (this.denoise) source.connect(await this.createDenoiser()).connect(capture);
    else source.connect(capture);
  }

  async createDenoiser() {
    const { loadRnnoise, RnnoiseWorkletNode } = await import(`${RNNOISE_PATH}/index.js`);
    const wasmBinary = await loadRnnoise({
      url: `${RNNOISE_PATH}/rnnoise.wasm`,
      simdUrl: `${RNNOISE_PATH}/rnnoise_simd.wasm`,
    });
    await this.context.audioWorklet.addModule(`${RNNOISE_PATH}/workletProcessor.js`);
    return new RnnoiseWorkletNode(this.context, { maxChannels: 1, wasmBinary });
  }

  stop() {
    this.stream?.getTracks().forEach((track) => track.stop());
    this.context?.close();
  }
}

export class Speaker {
  constructor() {
    this.context = new AudioContext({ sampleRate: OUTPUT_RATE });
    this.sources = [];
    this.nextTime = 0;
    this.noise = null;
  }

  get playing() {
    return this.sources.length > 0;
  }

  enqueue(buffer) {
    const samples = new Int16Array(buffer);
    const audio = this.context.createBuffer(1, samples.length, OUTPUT_RATE);
    audio.copyToChannel(Float32Array.from(samples, (sample) => sample / 32768), 0);
    const source = this.context.createBufferSource();
    source.buffer = audio;
    source.connect(this.context.destination);
    const startAt = Math.max(this.context.currentTime + 0.02, this.nextTime);
    source.start(startAt);
    this.nextTime = startAt + audio.duration;
    this.sources.push(source);
    source.onended = () => {
      this.sources = this.sources.filter((item) => item !== source);
    };
  }

  flush() {
    this.sources.forEach((source) => {
      try {
        source.stop();
      } catch {
        return;
      }
    });
    this.sources = [];
    this.nextTime = 0;
  }

  setFactoryNoise(enabled) {
    if (!enabled) {
      this.noise?.stop();
      this.noise = null;
      return;
    }
    const bed = this.context.createBuffer(1, OUTPUT_RATE * NOISE_SECONDS, OUTPUT_RATE);
    const data = bed.getChannelData(0);
    let level = 0;
    for (let i = 0; i < data.length; i++) {
      level = (level + 0.02 * (Math.random() * 2 - 1)) / 1.02;
      data[i] = level * 3.5;
    }
    const gain = this.context.createGain();
    gain.gain.value = NOISE_GAIN;
    this.noise = this.context.createBufferSource();
    this.noise.buffer = bed;
    this.noise.loop = true;
    this.noise.connect(gain).connect(this.context.destination);
    this.noise.start();
  }

  get noiseOn() {
    return this.noise !== null;
  }

  close() {
    this.setFactoryNoise(false);
    this.flush();
    this.context.close();
  }
}
