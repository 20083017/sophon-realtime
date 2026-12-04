/* Transmitted PCM source coordinates, not native samples or physical DAC output.
 * Integer phase maps render frames to source samples. Underrun silence does not
 * advance the phase. Flush and process run on this one render owner. */
class SophonOutput extends AudioWorkletProcessor {
  constructor() {
    super(); this.owner = null; this.retired = new Set(); this.closed = false;
    this.port.onmessage = e => this.message(e.data);
  }
  message(m) {
    if (this.closed) return;
    if (m.op === 'open') {
      if (this.owner || this.retired.has(m.id) || this.retired.size >= 256) return;
      this.owner = {id: m.id, rate: m.rate, start: m.start, end: m.start,
        queuedEnd: m.start, phase: 0, queue: [], offset: 0, done: false, frames: 0,
        // At most 2400 progress reports in the 120s generation lifetime,
        // independent of device rate; leave room for the final/control prefix.
        reportFrames: Math.ceil(sampleRate / 20)};
    } else if (m.op === 'shutdown') {
      if (this.owner) this.finish('disconnected');
      this.closed = true; this.port.postMessage({op: 'closed'});
    } else if (this.owner && this.owner.id === m.id) {
      const r = this.owner;
      if (m.op === 'chunk' && !r.done && m.start === r.queuedEnd && m.samples.length) {
        r.queue.push(m.samples); r.queuedEnd += m.samples.length;
      } else if (m.op === 'done' && m.end === r.queuedEnd) {
        r.done = true;
        if (!r.queue.length) this.finish('complete');
      } else if (m.op === 'flush') this.finish(m.status, m.control_id);
    }
  }
  finish(status, control_id) {
    const r = this.owner;
    if (!r) return;
    r.queue.length = 0; r.offset = 0;
    this.retired.add(r.id); this.owner = null; // flush BEFORE next submission
    this.port.postMessage({op: 'range', id: r.id, start: r.start, end: r.end, status, control_id});
  }
  process(inputs, outputs) {
    const out = outputs[0]?.[0];
    if (out) out.fill(0);
    const r = this.owner;
    if (out && r) {
      for (let i = 0; i < out.length && r.queue.length; i++) {
        out[i] = r.queue[0][r.offset]; r.phase += r.rate;
        while (r.phase >= sampleRate && r.queue.length) {
          r.phase -= sampleRate; r.offset++; r.end++;
          if (r.offset === r.queue[0].length) { r.queue.shift(); r.offset = 0; }
        }
        if (!r.queue.length) r.phase = 0;
      }
      r.frames += out.length;
      if (r.done && !r.queue.length) this.finish('complete');
      else if (r.frames >= r.reportFrames) {
        r.frames = 0;
        this.port.postMessage({op: 'range', id: r.id, start: r.start, end: r.end, status: 'rendering'});
      }
    }
    return !this.closed;
  }
}
registerProcessor('sophon-output', SophonOutput);
