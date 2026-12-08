/* Transmitted PCM source coordinates, not native samples or physical DAC output.
 * Integer phase maps render frames to source samples. Linear interpolation keeps
 * its next neighbour across packets; underrun/prefill/fade never consume source.
 * Flush and process run on this one render owner. */
class SophonOutput extends AudioWorkletProcessor {
  constructor() {
    super(); this.owner = null; this.retired = new Set(); this.closed = false; this.fade = null;
    this.port.onmessage = e => this.message(e.data);
  }
  message(m) {
    if (this.closed) return;
    if (m.op === 'open') {
      if (this.owner || this.retired.has(m.id) || this.retired.size >= 256) return;
      this.owner = {id: m.id, rate: m.rate, start: m.start, end: m.start,
        contextOrigin: m.context_origin, firstRendered: false,
        queuedEnd: m.start, phase: 0, queue: [], offset: 0, done: false, frames: 0,
        started: false, firstChunkFrame: null, lastAmplitude: 0,
        reserveSamples: Math.ceil(m.rate / 10), waitFrames: Math.ceil(sampleRate / 10),
        // At most 2400 progress reports in the 120s generation lifetime,
        // independent of device rate; leave room for the final/control prefix.
        reportFrames: Math.ceil(sampleRate / 20)};
    } else if (m.op === 'shutdown') {
      if (this.owner) this.finish('disconnected');
      this.fade = null; this.closed = true; this.port.postMessage({op: 'closed'});
    } else if (this.owner && this.owner.id === m.id) {
      const r = this.owner;
      if (m.op === 'chunk' && !r.done && m.start === r.queuedEnd && m.samples.length) {
        r.queue.push(m.samples); r.queuedEnd += m.samples.length;
        if (r.firstChunkFrame === null) r.firstChunkFrame = currentFrame;
      } else if (m.op === 'done' && m.end === r.queuedEnd) {
        r.done = true;
        if (!r.queue.length) this.finish('complete');
      } else if (m.op === 'flush') this.finish(m.status, m.control_id);
    }
  }
  finish(status, control_id) {
    const r = this.owner;
    if (!r) return;
    // Snapshot only the last rendered amplitude, never queued speech. The final
    // source prefix is frozen now; this synthetic decay owns no source samples.
    if (status !== 'complete' && r.lastAmplitude !== 0) {
      const frames = Math.ceil(sampleRate * 5 / 1000);
      this.fade = {amplitude: r.lastAmplitude, frames, remaining: frames};
    }
    r.queue.length = 0; r.offset = 0;
    this.retired.add(r.id); this.owner = null; // flush BEFORE next submission
    this.port.postMessage({op: 'range', id: r.id, start: r.start, end: r.end, status, control_id});
  }
  process(inputs, outputs) {
    const out = outputs[0]?.[0];
    if (out) out.fill(0);
    const r = this.owner;
    if (out) for (let i = 0; i < out.length; i++) {
      if (this.fade) {
        const f = this.fade;
        out[i] = f.amplitude * (--f.remaining / f.frames);
        if (!f.remaining) this.fade = null;
        continue; // may delay the next owner by <=5ms, consuming neither owner
      }
      if (!r) continue;
      if (!r.started && r.queue.length && (r.done || r.queuedEnd - r.start >= r.reserveSamples ||
          currentFrame + i - r.firstChunkFrame >= r.waitFrames)) r.started = true;
      if (!r.started || !r.queue.length) { r.lastAmplitude = 0; continue; }
      const head = r.queue[0], a = head[r.offset];
      const next = r.offset + 1 < head.length ? head[r.offset + 1] : r.queue[1]?.[0];
      // A streaming packet edge needs a real neighbour; do not reset phase or
      // duplicate its last sample while waiting. Natural done clamps only the
      // fractional final interval to the last sample, never inventing a sample.
      if (r.phase && next === undefined && !r.done) { r.lastAmplitude = 0; continue; }
      out[i] = a + ((next ?? a) - a) * r.phase / sampleRate;
      // This exact assignment is source rendering, including real zero PCM.
      // Prefill, starvation and the synthetic flush fade never reach here.
      if (!r.firstRendered) {
        r.firstRendered = true;
        this.port.postMessage({op: 'first_source_render', id: r.id,
          context_origin: r.contextOrigin, render_frame: currentFrame + i,
          render_sample_rate_hz: sampleRate,
          render_clock_ms: Number(((currentFrame + i) * 1000 / sampleRate).toFixed(3)),
          start: r.start, end: r.end, source_sample: r.end});
      }
      r.lastAmplitude = out[i]; r.phase += r.rate;
      while (r.phase >= sampleRate && r.queue.length) {
        r.phase -= sampleRate; r.offset++; r.end++;
        if (r.offset === r.queue[0].length) { r.queue.shift(); r.offset = 0; }
      }
    }
    if (out && r) {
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
