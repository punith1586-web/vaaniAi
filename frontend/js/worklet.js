// Runs in the audio thread: averages samples down to 16 kHz and sends int16 PCM.
class PCMProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;
    this.pos = 0;
    this.sum = 0;
    this.count = 0;
    this.out = [];
  }

  process(inputs) {
    const ch = inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      this.sum += ch[i];
      this.count++;
      this.pos++;
      if (this.pos >= this.ratio) {
        this.pos -= this.ratio;
        this.out.push(this.sum / this.count);
        this.sum = 0;
        this.count = 0;
      }
    }
    if (this.out.length >= 4000) {
      const pcm = new Int16Array(this.out.length);
      for (let j = 0; j < pcm.length; j++) {
        pcm[j] = Math.max(-1, Math.min(1, this.out[j])) * 32767;
      }
      this.port.postMessage(pcm.buffer, [pcm.buffer]);
      this.out = [];
    }
    return true;
  }
}
registerProcessor("pcm-processor", PCMProcessor);
