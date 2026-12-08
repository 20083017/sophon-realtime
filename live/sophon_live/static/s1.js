/* S1 wire -> local renderer only. No invented server playback capability. */
class SophonS1Playback {
  constructor(player, send, notice) {
    this.player = player; this.send = send; this.notice = notice;
    this.owners = new Map(); this.retired = new Set(); this.serial = 0; this.exhausted = false;
  }
  created(session) {
    this.player.localStarted(session.id);
  }
  id(value) { return typeof value === 'string' && /^[\w-]{1,128}$/.test(value); }
  event(ev, receivedMonoMs = null) {
    if (this.player.closed || !this.player.localOnly) return false;
    const rid = ev.response_id || ev.response?.id;
    if (ev.type === 'input_audio_buffer.speech_started') { this.control('stop', false); return true; }
    if (!this.id(rid)) return false;
    if (ev.type === 'response.done') {
      for (const r of this.owners.values()) if (r.rid === rid) this.finish(r, ev.response?.status);
      this.retireId(rid); return true;
    }
    if (!['response.output_audio.delta', 'response.output_audio.done'].includes(ev.type)) return false;
    if (!this.id(ev.item_id) || this.retired.has(rid) || this.exhausted) return false;
    const key = rid + ':' + ev.item_id;
    let r = this.owners.get(key);
    if (ev.type.endsWith('.done')) { if (r) this.finish(r, 'completed'); return true; }
    if (r?.ended) return false;
    if (!r) {
      if (this.owners.size >= 256) { this.notice('S1 local output limit reached; reconnect.'); return false; }
      const n = ++this.serial;
      const p = {version: SophonPlayback.version, session_id: this.player.session,
        delivery_id: 's1_delivery_' + n, audio_generation_id: 's1_audio_' + n,
        format: 'pcm16le', rate: 24000, start_sample: 0,
        deadline_ms: 120000, reorder_timeout_ms: 1000};
      r = {rid, p, end: 0, seq: 0, ended: false}; this.owners.set(key, r);
      if (!this.player.event({type:'session.output_audio.started', playback:p})) return false;
      this.player.bindResponse(p, rid); // Verified response/item -> client-local owner, not native IDs.
    }
    try {
      if (typeof ev.delta !== 'string' || ev.delta.length > 128000) throw Error('invalid PCM');
      const binary = atob(ev.delta);
      if (!binary.length || binary.length % 2 || btoa(binary) !== ev.delta) throw Error('invalid PCM');
      const end = r.end + binary.length / 2;
      const accepted = this.player.event({type:'session.output_audio.delta', delta:ev.delta,
        playback:{...r.p, sequence:r.seq, start_sample:r.end, end_sample:end}});
      if (accepted) { this.player.firstAudioReceived(r.p, receivedMonoMs ?? performance.now()); r.end = end; r.seq++; }
      return accepted;
    } catch (_) { this.notice('Invalid S1 audio frame rejected.'); return false; }
  }
  finish(r, status) {
    if (status && status !== 'completed') { this.flush(r, 'stop'); return; }
    if (r.ended) return;
    r.ended = true;
    this.player.event({type:'session.output_audio.done', playback:{...r.p,end_sample:r.end}});
  }
  retireId(rid) {
    if (this.retired.has(rid)) return;
    if (this.retired.size < 256) this.retired.add(rid);
    else this.exhausted = true;
  }
  flush(r, kind) {
    r.ended = true; this.retireId(r.rid);
    this.player.event({type:'session.output_audio.' + kind,
      playback:{...r.p,control_id:'s1_control_' + (++this.serial)}});
  }
  control(kind, native = true) {
    if (!['stop','discard'].includes(kind)) return;
    const stopped = new Set();
    for (const r of this.owners.values()) {
      const local = this.player.records.get(this.player.key(r.p));
      if (!local || local.final || local.retiring) continue;
      this.flush(r, kind); stopped.add(r.rid);
    }
    if (native) for (const rid of stopped) this.send({type:'response.cancel',response_id:rid});
    this.notice('S1 local output flushed; native stop/history and physical playback remain unverified.');
  }
}
