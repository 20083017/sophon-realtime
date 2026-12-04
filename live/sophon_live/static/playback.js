/* Negotiated output owner. Time, energy and transcripts never create owners. */
class SophonPlayback {
  static version = 'playback_evidence_v1';
  constructor(context, output, send, notice = () => {}) {
    this.context = context; this.output = output; this.send = send; this.notice = notice;
    this.session = null; this.negotiated = false; this.closed = false;
    this.records = new Map(); this.active = null; this.order = [];
    this.bytes = 0; this.reports = new Map(); this.reportSequence = 0;
    this.closePromise = null;
    output.port.onmessage = e => this.render(e.data);
    output.connect(context.destination);
  }
  identity(p) {
    return {version: SophonPlayback.version, session_id: p.session_id,
      delivery_id: p.delivery_id, audio_generation_id: p.audio_generation_id};
  }
  key(p) {
    if (!p || p.version !== SophonPlayback.version || p.session_id !== this.session ||
        ![p.delivery_id, p.audio_generation_id].every(x => typeof x === 'string' && /^[\w-]{1,128}$/.test(x)))
      throw Error('missing or stale playback identity');
    return p.audio_generation_id + ':' + p.delivery_id;
  }
  started(session) {
    this.session = session.id;
    this.negotiated = session.playback_evidence === SophonPlayback.version;
    if (!this.negotiated) this.notice('Legacy server: output disabled; ownership/render evidence unavailable.');
  }
  localStarted(sessionId) {
    if (this.session !== null || typeof sessionId !== 'string' || !/^[\w-]{1,128}$/.test(sessionId))
      throw Error('invalid local S1 session');
    this.session = sessionId; this.localOnly = true;
    // No server capability was negotiated; reports stay in this browser.
    this.notice('S1 local render evidence only; device playback/native history unknown.');
  }
  event(ev) {
    if (this.closed || (!this.negotiated && !this.localOnly)) return false;
    if (!ev.type.startsWith('session.output_audio.') && !['session.playback.ack', 'session.playback.control_acknowledged'].includes(ev.type)) return false;
    try {
      const p = ev.playback, key = this.key(p);
      if (ev.type === 'session.output_audio.started') return this.open(key, p);
      const r = this.records.get(key);
      if (!r) throw Error('unknown playback generation');
      if (ev.type === 'session.playback.control_acknowledged') {
        const receipt = r.controlReceipts.get(p.control_id);
        if (!receipt || receipt.report_id !== p.report_id || receipt.outcome !== p.outcome ||
            p.meaning !== 'recorded-client-render-control-only') throw Error('conflicting control receipt');
        r.controlAcks.add(p.control_id); return true;
      }
      if (ev.type === 'session.playback.ack') {
        const report = this.reports.get(p.report_id);
        if (!report || ['session_id', 'delivery_id', 'audio_generation_id', 'start_sample', 'end_sample', 'status', 'control_id']
            .some(k => (report[k] ?? null) !== (p[k] ?? null)) || p.meaning !== 'recorded-client-render-only')
          throw Error('conflicting render receipt');
        r.acks.add(p.report_id); return true;
      }
      if (ev.type.endsWith('.stop') || ev.type.endsWith('.discard')) {
        if (typeof p.control_id !== 'string' || !/^[\w-]{1,128}$/.test(p.control_id)) throw Error('invalid control');
        const kind = ev.type.endsWith('.stop') ? 'stopped' : 'discarded';
        if (r.controls.has(p.control_id) && r.controls.get(p.control_id) !== kind) throw Error('conflicting control');
        if (!r.controls.has(p.control_id) && r.controls.size >= 32) throw Error('control capacity');
        r.controls.set(p.control_id, kind);
        if (r.final) this.controlReceipt(r, p.control_id, 'already-retired');
        else this.retire(r, kind, p.control_id);
        return true;
      }
      if (r.retiring || r.final) return false;
      if (ev.type.endsWith('.delta')) return this.chunk(r, p, ev.delta);
      if (ev.type.endsWith('.done')) {
        if (!Number.isSafeInteger(p.end_sample) || p.end_sample < r.queuedEnd ||
            [...r.chunks.values()].some(c => c.end > p.end_sample) ||
            r.doneEnd !== null && r.doneEnd !== p.end_sample) throw Error('conflicting natural completion');
        r.doneEnd = p.end_sample; this.drain(r); return true;
      }
    } catch (e) { this.notice('Playback rejected: ' + e.message); }
    return false;
  }
  open(key, p) {
    const existing = this.records.get(key);
    if (existing) {
      if (existing.openWire !== JSON.stringify(p)) throw Error('conflicting generation start');
      return !existing.final && !existing.retiring;
    }
    if ([...this.records.values()].some(r =>
        r.identity.audio_generation_id === p.audio_generation_id || r.identity.delivery_id === p.delivery_id))
      throw Error('reused generation or delivery identity');
    if (this.records.size >= 256 || p.format !== 'pcm16le' || ![16000, 24000].includes(p.rate) ||
        !Number.isSafeInteger(p.start_sample) || p.start_sample < 0 ||
        p.deadline_ms !== 120000 || p.reorder_timeout_ms !== 1000) throw Error('invalid generation start');
    if (p.replay_of) {
      const source = this.records.get(this.key({...p, ...p.replay_of}));
      if (!source || !source.final) throw Error('replay lacks closed source delivery');
    }
    const r = {key, identity: Object.freeze(this.identity(p)), openWire: JSON.stringify(p),
      rate: p.rate, start: p.start_sample, queuedEnd: p.start_sample, consumedEnd: p.start_sample,
      sequence: 0, chunks: new Map(), waiting: [], doneEnd: null, doneSent: false,
      retiring: false, final: null, controls: new Map(), acks: new Set(),
      controlReceipts: new Map(), controlAcks: new Set(),
      metrics: {chunks: 0, rendered_samples: 0}, gapTimer: null, deadlineTimer: null};
    this.records.set(key, r); this.order.push(key);
    r.deadlineTimer = setTimeout(() => this.retire(r, 'deadline'), 120000);
    this.activate(); return true;
  }
  chunk(r, p, raw) {
    if (p.format !== 'pcm16le' || p.rate !== r.rate || !Number.isSafeInteger(p.sequence) || p.sequence < 0 ||
        !Number.isSafeInteger(p.start_sample) || !Number.isSafeInteger(p.end_sample) ||
        p.start_sample < r.start || p.end_sample <= p.start_sample || typeof raw !== 'string' || raw.length > 128000)
      throw Error('invalid PCM chunk');
    const old = r.chunks.get(p.sequence);
    if (old) {
      if (old.raw !== raw || old.start !== p.start_sample || old.end !== p.end_sample) throw Error('conflicting PCM chunk');
      return false;
    }
    if (p.sequence < r.sequence || p.sequence > r.sequence + 32 || r.chunks.size >= 4096 ||
        r.doneEnd !== null && p.end_sample > r.doneEnd) throw Error('reorder/capacity boundary');
    for (const [seq, c] of r.chunks) {
      if ((seq < p.sequence && c.end > p.start_sample) || (seq > p.sequence && c.start < p.end_sample) ||
          (seq === p.sequence - 1 && c.end !== p.start_sample) || (seq === p.sequence + 1 && c.start !== p.end_sample))
        throw Error('conflicting source range');
    }
    if (p.sequence === r.sequence && p.start_sample !== r.queuedEnd) throw Error('source gap');
    const binary = atob(raw);
    if (btoa(binary) !== raw) throw Error('noncanonical PCM base64');
    if (binary.length !== (p.end_sample - p.start_sample) * 2 || this.bytes + binary.length > 16777216)
      throw Error('PCM length/capacity mismatch');
    const bytes = Uint8Array.from(binary, c => c.charCodeAt(0)), view = new DataView(bytes.buffer);
    const samples = new Float32Array(binary.length / 2);
    for (let i = 0; i < samples.length; i++) samples[i] = view.getInt16(i * 2, true) / 32768;
    // Complete validation before changing queues, counters or coordinates.
    this.bytes += binary.length;
    r.chunks.set(p.sequence, {raw, start: p.start_sample, end: p.end_sample, samples});
    r.metrics.chunks++;
    this.drain(r); return true;
  }
  drain(r) {
    while (r.chunks.has(r.sequence)) {
      const c = r.chunks.get(r.sequence);
      r.queuedEnd = c.end; r.sequence++;
      r.waiting.push({op: 'chunk', id: r.key, start: c.start, samples: c.samples});
    }
    if (this.active === r.key) {
      for (const m of r.waiting.splice(0)) this.output.port.postMessage(m);
      if (r.doneEnd === r.queuedEnd && !r.doneSent) {
        r.doneSent = true;
        this.output.port.postMessage({op: 'done', id: r.key, end: r.doneEnd});
      }
    }
    const gap = [...r.chunks.keys()].some(seq => seq > r.sequence) ||
      r.doneEnd !== null && r.doneEnd > r.queuedEnd;
    if (gap && r.gapTimer === null) r.gapTimer = setTimeout(() => this.retire(r, 'gap'), 1000);
    if (!gap && r.gapTimer !== null) { clearTimeout(r.gapTimer); r.gapTimer = null; }
  }
  activate() {
    if (this.closed || this.active) return;
    while (this.order.length) {
      const r = this.records.get(this.order.shift());
      if (r.final || r.retiring) continue;
      this.active = r.key;
      this.output.port.postMessage({op: 'open', id: r.key, rate: r.rate, start: r.start});
      this.drain(r); break;
    }
  }
  retire(r, status, control_id) {
    if (r.final || r.retiring) return;
    r.retiring = true; r.waiting.length = 0; r.chunks.clear();
    clearTimeout(r.gapTimer); clearTimeout(r.deadlineTimer);
    r.gapTimer = r.deadlineTimer = null;
    if (this.active === r.key)
      this.output.port.postMessage({op: 'flush', id: r.key, status, control_id});
    else this.render({op: 'range', id: r.key, start: r.start, end: r.start, status, control_id});
  }
  render(m) {
    if (m.op === 'closed') { this.finishClose?.(); return; }
    const r = this.records.get(m.id);
    if (!r || r.final || m.op !== 'range' || m.start !== r.start ||
        !Number.isSafeInteger(m.end) || m.end < r.consumedEnd || m.end > r.queuedEnd ||
        !['rendering', 'complete', 'stopped', 'discarded', 'gap', 'deadline', 'disconnected'].includes(m.status)) return;
    if (m.status === 'complete' && (r.doneEnd !== m.end || !r.doneSent)) return;
    if (m.control_id !== undefined && !r.controls.has(m.control_id)) return;
    r.consumedEnd = m.end; r.metrics.rendered_samples = m.end - r.start;
    const report = Object.freeze({...r.identity, report_id: 'render_' + (++this.reportSequence),
      start_sample: r.start, end_sample: m.end, status: m.status, ...(m.control_id ? {control_id: m.control_id} : {})});
    this.reports.set(report.report_id, report);
    this.send({type: 'session.playback.report', playback: report});
    if (m.status !== 'rendering') {
      r.final = report; r.retiring = true; r.waiting.length = 0; r.chunks.clear();
      for (const id of r.controls.keys()) this.controlReceipt(r, id,
        id === m.control_id ? 'flushed' : 'already-retired');
      clearTimeout(r.gapTimer); clearTimeout(r.deadlineTimer);
      r.gapTimer = r.deadlineTimer = null;
      // Retain only tombstone/metadata; all decoded/queued PCM is released.
      if (this.active === r.key) this.active = null;
      this.activate();
    }
  }
  controlReceipt(r, control_id, outcome) {
    if (!r.final || r.controlReceipts.has(control_id)) return;
    const receipt = Object.freeze({...r.identity, control_id, report_id: r.final.report_id, outcome});
    r.controlReceipts.set(control_id, receipt);
    this.send({type: 'session.playback.control_ack', playback: receipt});
  }
  control(kind) {
    const r = this.records.get(this.active);
    if (!r || r.final || r.retiring) return;
    const control_id = 'client_' + (++this.reportSequence);
    r.controls.set(control_id, kind === 'stop' ? 'stopped' : 'discarded');
    // Send request before the flush report, while revoking local rights now.
    this.send({type: 'session.playback.' + kind, playback: {...r.identity, control_id}});
    this.retire(r, kind === 'stop' ? 'stopped' : 'discarded', control_id);
  }
  replay() {
    const r = [...this.records.values()].reverse().find(r => r.final);
    if (r && !this.active) this.send({type: 'session.playback.replay', playback: {...r.identity}});
  }
  close() {
    if (this.closePromise) return this.closePromise;
    this.closed = true;
    this.closePromise = new Promise(resolve => {
      this.finishClose = () => { this.output.disconnect(); this.output.port.onmessage = null; resolve(); };
    });
    for (const r of this.records.values()) this.retire(r, 'disconnected');
    this.output.port.postMessage({op: 'shutdown'});
    return this.closePromise;
  }
}
