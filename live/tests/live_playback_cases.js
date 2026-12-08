(async () => {
const results = {}; let group; let serial = 0;
function check(value, text) { group.checks++; if (!value) group.failures.push(text); }
async function section(name, fn) {
  group = results[name] = {checks: 0, failures: []};
  try { await fn(); } catch (e) { group.failures.push(e.message); }
}
const microtasks = async () => { for (let i = 0; i < 12; i++) await Promise.resolve(); };
async function end() {
  if (current) { const promise = stop(false); __pump(); await promise; }
  __sendHook = null;
}
async function begin(negotiated = true) {
  await end(); await start(); const s = __sockets.at(-1); s.open();
  s.receive({type: 'session.started', session: {id: 'sess_' + (++serial),
    ...(negotiated ? {playback_evidence: 'playback_evidence_v1'} : {})}});
  return {l: current, s, player: current.player, output: current.output};
}
function owner(env, name, start = 0, extra = {}) {
  const p = {version: 'playback_evidence_v1', session_id: env.player.session,
    delivery_id: 'delivery_' + name, audio_generation_id: 'generation_' + name,
    format: 'pcm16le', rate: 16000, start_sample: start, deadline_ms: 120000,
    reorder_timeout_ms: 1000, ...extra};
  env.s.receive({type: 'session.output_audio.started', playback: p}); return p;
}
function packet(env, p, seq, start, count, value = 8192, extra = {}) {
  const data = new Uint8Array(count * 2), v = new DataView(data.buffer);
  for (let i = 0; i < count; i++) v.setInt16(i * 2, typeof value === 'function' ? value(i) : value, true);
  const ev = {type: 'session.output_audio.delta', playback: {...p, sequence: seq,
    start_sample: start, end_sample: start + count, ...extra}, delta: b64(data)};
  env.s.receive(ev); return ev;
}
function done(env, p, end) { env.s.receive({type: 'session.output_audio.done', playback: {...p, end_sample: end}}); }
function control(env, p, kind = 'stop', id = 'control_A') {
  env.s.receive({type: 'session.output_audio.' + kind, playback: {...p, control_id: id}});
}
const record = (e, p) => e.player.records.get(e.player.key(p));
const reports = e => e.s.sent.filter(x => x.type === 'session.playback.report').map(x => x.playback);
const nonzero = out => out.filter(x => x !== 0).length;

// Synthetic exact alignment owner, deliberately NOT a native history adapter.
class History {
  constructor() { this.committed = ['prior-turn']; this.turns = new Map(); this.ranges = new Map();
    this.receipt = Object.freeze({operation: 'synthetic-operation', revision: 1});
    this.applications = 1; this.invalidations = 0; this.rebuilds = 0; this.cacheReady = true; this.alignment = new Map(); }
  snapshot() { return JSON.stringify([this.committed, [...this.turns], this.invalidations, this.rebuilds, this.receipt]); }
  bind(p, root, spans) { this.alignment.set(p.audio_generation_id, {root, spans}); }
  apply(p) {
    const key = p.audio_generation_id + ':' + p.delivery_id;
    const old = this.ranges.get(key);
    if (old && (p.start_sample !== old.start_sample || p.end_sample < old.end_sample) || p.start_sample < 0 || p.end_sample < p.start_sample) throw Error('history conflicting range');
    if (old && old.end_sample === p.end_sample) return;
    this.ranges.set(key, Object.freeze({...p}));
    const a = this.alignment.get(p.audio_generation_id);
    if (!a || p.start_sample === p.end_sample) return; // no heard-prefix authority
    let next = p.start_sample, text = '';
    for (const span of a.spans) {
      if (span.start !== next || span.end > p.end_sample) break;
      text += span.text; next = span.end;
    }
    if (!text) return;
    const previous = this.turns.get(a.root) || '';
    if (text.length <= previous.length) return; // replay updates ONE canonical turn
    this.cacheReady = false; this.invalidations++;
    this.turns.set(a.root, text); this.rebuilds++; this.cacheReady = true;
  }
  followup() { if (!this.cacheReady) throw Error('followup crossed invalid cache'); return [...this.turns.values()].join(''); }
}
// Synthetic render-clock waits never consume PCM or create source positions.
const ready = () => { __advance(100); __pump(); };
const closeEnough = (a, b) => a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) < 1e-7);
function fadeTail(amplitude) {
  const frames = Math.ceil(sampleRate * 5 / 1000);
  return closeEnough(__render(frames + 128), Array.from({length:frames + 128}, (_,i) =>
    i < frames ? amplitude * (frames-i-1) / frames : 0));
}
await section('startup', async () => {
  for (const rate of [16000, 24000]) {
    let e = await begin(), a = owner(e, 'reserve', 0, {rate});
    const reserve = rate / 10;
    __pump(); __advance(500); packet(e,a,0,0,reserve-1); __pump();
    check(nonzero(__render(128)) === 0 && e.output.processor.owner.end === 0,
      rate+' waits for 100ms SOURCE samples; idle/prebuffer silence consumes zero');
    packet(e,a,1,reserve-1,1); __pump();
    check(nonzero(__render(128)) === 128, rate+' exact source reserve opens on next quantum');
    control(e,a); __pump();

    e = await begin(); a = owner(e,'timeout',0,{rate}); packet(e,a,0,0,4); __pump();
    const deadlineFrames = sampleRate / 10;
    check(nonzero(__render(deadlineFrames)) === 0 && e.output.processor.owner.end === 0,
      rate+' startup silence stays source-neutral until the 100ms render deadline');
    check(nonzero(__render(1)) === 1, rate+' bounded startup deadline releases partial buffer');
    control(e,a); __pump();

    e = await begin(); a = owner(e,'shortdone',0,{rate}); packet(e,a,0,0,4); __pump();
    check(nonzero(__render(1)) === 0,'short reply initially prefills');
    done(e,a,4); __pump();
    check(nonzero(__render(Math.ceil(4*sampleRate/rate))) > 0,'short natural done releases immediately without timeout'); __pump();
    check(record(e,a).final?.end_sample === 4,'short natural tail consumes exactly four integer samples');

    for (const kind of ['stop','discard']) {
      e = await begin(); a = owner(e,'prefill_stop',0,{rate}); packet(e,a,0,0,4); __pump();
      __render(128); control(e,a,kind); control(e,a,kind); __pump();
      check(record(e,a).final?.end_sample === 0 && nonzero(__render(6000)) === 0,
        kind+' during prefill freezes empty prefix, with no source-derived fade');
      check(reports(e).filter(x=>x.status!=='rendering').length === 1,
        'duplicate prefill '+kind+' has one terminal report');
    }

    e = await begin(); a = owner(e,'staggered',0,{rate});
    packet(e,a,0,0,Math.round(rate*0.06)); __pump();
    check(nonzero(__render(128)) === 0,'first 60ms packet prefills rather than starving early');
    __advance(55); packet(e,a,1,Math.round(rate*0.06),Math.round(rate*0.06),16384); __pump();
    check(nonzero(__render(4800)) === 4800,'staggered contiguous packets render 100ms continuously after one startup reserve');
    __render(2000); __pump(); const prefix = e.output.processor.owner.end;
    check(prefix < Math.round(rate*0.12) && nonzero(__render(128)) === 0 && e.output.processor.owner.end === prefix,
      'later starvation holds the missing interpolation neighbour, never consumes silence');
    packet(e,a,2,Math.round(rate*0.12),4,24576); __pump();
    check(nonzero(__render(1)) === 1,'starvation recovery does not rebuffer or reset startup phase');
    control(e,a); __pump();
  }
});
await section('interpolation', async () => {
  const pcm = [0,16384,-8192,24576,-16384,8192,4096];
  for (const renderRate of [48000,44100]) {
    sampleRate = renderRate;
    const expected = Array.from({length:Math.ceil(pcm.length*renderRate/24000)},(_,i)=>{
      const numerator=i*24000, index=Math.floor(numerator/renderRate), phase=numerator%renderRate;
      return (pcm[index]+(pcm[Math.min(index+1,pcm.length-1)]-pcm[index])*phase/renderRate)/32768;
    });
    let e=await begin(), a=owner(e,'whole',100,{rate:24000});
    packet(e,a,0,100,pcm.length,i=>pcm[i]); done(e,a,100+pcm.length); __pump();
    const whole=__render(expected.length); __pump();
    check(closeEnough(whole,expected),'linear interpolation matches exact integer phase '+renderRate);
    check(record(e,a).final?.end_sample===107 && nonzero(__render(128))===0,
      'fractional final render interval consumes seven samples once, without an extra sample '+renderRate);
    e=await begin(); a=owner(e,'split',100,{rate:24000});
    packet(e,a,0,100,2,i=>pcm[i]); __pump(); ready();
    const firstFrames=Math.floor(renderRate/24000)+1;
    const first=__render(firstFrames); __pump();
    const prefixEnd=e.output.processor.owner.end, phase=e.output.processor.owner.phase;
    check(nonzero(__render(128))===0 && e.output.processor.owner.end===prefixEnd && e.output.processor.owner.phase===phase,
      'packet edge without neighbour freezes integer prefix AND fractional phase '+renderRate);
    packet(e,a,1,102,3,i=>pcm[i+2]); __pump();
    const middle=__render(8-firstFrames); __pump();
    packet(e,a,2,105,2,i=>pcm[i+5]); done(e,a,107); __pump();
    const tail=__render(expected.length-8); __pump();
    check(closeEnough([...first,...middle,...tail],whole),
      'split/staggered vs unsplit waveform invariant across packet boundaries '+renderRate);
    check(record(e,a).final?.end_sample===107 && reports(e).filter(x=>x.status==='complete').length===1,
      'split natural tail has one exact final integer range '+renderRate);
    e=await begin(); a=owner(e,'single',0,{rate:24000});
    packet(e,a,0,0,1,16384); __pump(); ready();
    check(__render(1)[0]===0.5 && nonzero(__render(128))===0 && e.output.processor.owner.end===0,
      'one streaming sample holds its fractional interval without invented next sample '+renderRate);
    done(e,a,1); __pump(); const finalInterval=__render(Math.ceil(renderRate/24000)-1); __pump();
    check(finalInterval.every(v=>v===0.5) && record(e,a).final?.end_sample===1,
      'late natural done clamps only the remaining fractional interval and consumes one sample '+renderRate);
    await end(); sampleRate=48000;
  }
});
await section('fade', async () => {
  for (const renderRate of [48000,44100]) for (const kind of ['stop','discard']) {
    sampleRate=renderRate;
    const e=await begin(), a=owner(e,'fade_old',100,{rate:24000});
    packet(e,a,0,100,2400,i=>i<100?-16384:30000); __pump();
    const rendered=__render(17), amplitude=rendered.at(-1), consumed=100+Math.floor(17*24000/renderRate);
    control(e,a,kind,'fade_control'); __pump(); const frozen=record(e,a).final;
    check(frozen?.end_sample===consumed && frozen.status===(kind==='stop'?'stopped':'discarded'),
      'flush immediately freezes the exact integer prefix '+renderRate+'/'+kind);
    check(record(e,a).chunks.size===0 && !e.output.processor.owner,
      'old decoded/queued PCM fenced BEFORE any fade frame');
    const b=owner(e,'fade_new',0,{rate:24000}); packet(e,b,0,0,2400,8192); __pump();
    control(e,a,kind,'fade_control'); control(e,a,kind,'another_control');
    packet(e,a,1,2500,8,30000); done(e,a,2508); __pump();
    const frames=Math.ceil(renderRate*5/1000), fadeHead=__render(17); __pump();
    control(e,b,kind,'next_during_fade'); __pump();
    check(record(e,b).final?.end_sample===0,'cancelling a next owner during fade freezes its empty prefix');
    const c=owner(e,'fade_next',0,{rate:24000}); packet(e,c,0,0,2400,8192); __pump();
    const tail=[...fadeHead,...__render(frames-17)]; __pump();
    const envelope=Array.from({length:frames},(_,i)=>amplitude*(frames-i-1)/frames);
    check(amplitude===-0.5 && closeEnough(tail,envelope),'only bounded synthetic 5ms linear decay, no stale queued speech '+renderRate+'/'+kind);
    check(e.output.processor.owner.end===0 && record(e,c).consumedEnd===0 && record(e,b).final.end_sample===0 && record(e,a).final===frozen,
      'fade consumes ZERO old OR next-owner source samples; final immutable');
    check(__render(1)[0]===0.25,'next owner begins immediately after at most ceil(rate*5ms) frames'); __pump();
    check(reports(e).filter(x=>x.audio_generation_id===a.audio_generation_id&&x.status!=='rendering').length===1 &&
      e.s.sent.filter(x=>x.type==='session.playback.control_ack'&&x.playback.control_id==='fade_control').length===1,
      'duplicate controls and late PCM cannot extend fade or duplicate final/control receipt');
    control(e,c); __pump(); const shutdown=e.player.close(); __pump(); await shutdown;
    check(e.output.processor.closed && nonzero(__render(frames+1))===0,
      'shutdown clears pending fade promptly, without old source resurrection');
    await end(); sampleRate=48000;
  }
});

await section('order', async () => {
  const e = await begin(), a = owner(e, 'A'), b = owner(e, 'B');
  packet(e, a, 0, 0, 8); packet(e, a, 2, 16, 8, 16384);
  packet(e, b, 0, 0, 8, 24576); __pump(); ready();
  check(nonzero(__render(60)) === 22, 'never render beyond missing A neighbour or overlap waiting B'); __pump();
  check(record(e, a).consumedEnd === 0, 'unreported render is not invented from queue/time');
  packet(e, a, 1, 8, 8, 12288); done(e, a, 24); __pump();
  check(nonzero(__render(50)) === 50, '0,2,1 drains in source order including held fractional edge'); __pump();
  check(record(e, a).final.end_sample === 24, 'A exact contiguous prefix');
  done(e, b, 8); __pump(); const bout = __render(24); __pump();
  check(bout.every(x => x === 0.75) && record(e, b).final.end_sample === 8, 'equal sequences/coordinates B isolated');
  const c = owner(e, 'gap'); packet(e, c, 0, 0, 8); packet(e, c, 2, 16, 8); __pump(); ready();
  __render(24); __advance(1000); __pump();
  check(record(e, c).final.status === 'gap' && record(e, c).final.end_sample === 7, 'controlled gap timeout keeps unresolved suffix unconsumed');
  const d = owner(e, 'invalid'); const before = e.player.bytes;
  packet(e, {...d, audio_generation_id: undefined}, 0, 0, 8);
  packet(e, {...d, session_id: 'stale_session'}, 0, 0, 8);
  packet(e, d, 33, 264, 8);
  check(e.player.bytes === before && record(e, d).metrics.chunks === 0, 'missing/stale identity and finite reorder window fail closed');
  control(e, d); __pump();
});
await section('duplicates', async () => {
  const e = await begin(), a = owner(e, 'A');
  const x = packet(e, a, 0, 0, 16); e.s.receive(x); done(e,a,16); __pump(); e.s.receive(x);
  __render(12); e.s.receive(x);
  const before = JSON.stringify([record(e, a).metrics, e.player.bytes, record(e, a).queuedEnd]);
  packet(e, a, 0, 0, 16, 16384); packet(e, a, 0, 1, 16); packet(e, a, 0, 0, 16, 8192, {rate: 24000});
  check(JSON.stringify([record(e, a).metrics, e.player.bytes, record(e, a).queuedEnd]) === before, 'conflicting bytes/range/format cannot mutate accepted state');
  __render(36); e.s.receive(x); control(e, a); __pump();
  check(record(e, a).final.end_sample === 16 && record(e, a).metrics.chunks === 1, 'duplicates before queue/after scheduling/after render count once');
  const r = reports(e).at(-1), ack = {type: 'session.playback.ack', playback: {...r, meaning: 'recorded-client-render-only'}};
  e.s.receive(ack); e.s.receive(ack);
  check(record(e, a).acks.size === 1, 'duplicate ACK idempotent');
  const b = owner(e, 'B'); packet(e, b, 0, 0, 4); __pump();
  e.s.receive({...ack, playback: {...ack.playback, ...b}});
  control(e, a); __pump(); check(record(e, b).metrics.chunks === 1 && !record(e, b).final, 'old controls/ACKs cannot clear B');
  control(e, b); __pump();
});
await section('retired', async () => {
  for (const reason of ['stop', 'discard', 'deadline']) {
    const e = await begin(), a = owner(e, 'A'); packet(e, a, 0, 0, 8); __pump();
    const oldOutput = e.output;
    if (reason === 'deadline') __advance(120000); else control(e, a, reason);
    __pump(); const original = record(e, a).final;
    const b = owner(e, 'B'); packet(e, b, 0, 0, 8, 16384); done(e,b,8); __pump();
    packet(e, a, 1, 8, 8); control(e, a); done(e, a, 16);
    e.s.receive({type: 'session.output_transcript.delta', delta: 'synthetic text'});
    e.s.receive({type: 'session.commentary.appended'});
    __command({node: oldOutput, m: {op: 'chunk', id: record(e, a).key, start: 8, samples: new Float32Array(8).fill(1)}});
    __command({node: oldOutput, m: {op: 'open', id: record(e, a).key, rate: 16000, start: 0}});
    __report({node: oldOutput, m: {op: 'range', id: record(e, a).key, start: 0, end: 8, status: 'rendering'}});
    __pump(); check(__render(24).every(x => x === 0.5), reason + ' stale callbacks cannot overlap B');
    control(e, b); __pump();
    check(record(e, a).final === original && original.end_sample === 0, reason + ' immutable retired range');
    check(record(e, b).final.end_sample === 8, reason + ' B metrics intact');
  }
});
await section('zero', async () => {
  for (const kind of ['stop', 'discard']) for (const queued of [false, true]) {
    const e = await begin(), h = new History(), snapshot = h.snapshot(), a = owner(e, 'A', 100);
    h.bind(a, 'canonical', [{start:100, end:108, text:'heard'}]);
    __sendHook = ev => { if (ev.type === 'session.playback.report') h.apply(ev.playback); };
    packet(e, a, 0, 100, 16); if (queued) __pump();
    control(e, a, kind); __pump();
    const out = __render(128); __pump();
    check(record(e, a).final.start_sample === 100 && record(e, a).final.end_sample === 100, kind + ' exact empty interval before render');
    check(nonzero(out) === 0 && h.snapshot() === snapshot && h.applications === 1, kind + ' no tail/history/KV mutation/receipt replay');
    check(record(e,a).chunks.size===0 && record(e,a).waiting.length===0 && e.output.processor.owner===null,
      kind+' zero-cancel releases decoded/player/worklet buffers');
    __report({node: e.output, m: {op:'range', id:record(e,a).key, start:100, end:116, status:'complete'}});
    check(record(e, a).final.end_sample === 100, 'late consumption callback cannot restore cancelled audio');
  }
});
await section('prefix', async () => {
  for (const kind of ['stop', 'discard']) for (const n of [0, 42, 43]) {
    const e = await begin(), h = new History(), a = owner(e, 'A', 100);
    h.bind(a, 'canonical', [{start:100, end:107, text:'exact '}, {start:107, end:114, text:'prefix'}, {start:114, end:128, text:' unheard'}]);
    __sendHook = ev => { if (ev.type === 'session.playback.report') h.apply(ev.playback); };
    packet(e, a, 0, 100, 28); __pump(); ready();
    const out = __render(n); control(e, a, kind); __pump();
    const expected = 100 + Math.floor(n / 3);
    check(record(e, a).final.end_sample === expected && nonzero(out) === n, kind + ' exact source mapping before/after render boundary');
    check(fadeTail(n ? 0.25 : 0), kind + ' flush removes queued tail immediately; only source-neutral decay remains');
    check(record(e,a).chunks.size===0 && record(e,a).waiting.length===0 && e.output.processor.owner===null,
      kind+' prefix-stop releases every owned tail buffer');
    const cap = e.l.node, sent = e.s.sent.length;
    cap.port.onmessage({data: new Float32Array(4096).fill(0.1)});
    check(e.s.sent.slice(sent).some(x => x.type === 'session.input_audio.append'), 'synthetic microphone continues during output stop');
    const r = reports(e).at(-1); h.apply(r); h.apply(r);
    check(h.followup() === (n ? 'exact prefix' : '') && h.invalidations === (n ? 1 : 0) && h.rebuilds === h.invalidations, 'only exact aligned prefix reaches modeled rebuilt followup');
    const b = owner(e, 'B'); packet(e, b, 0, 0, 8, 16384); done(e,b,8); __pump(); control(e, a, kind); __pump();
    check(__render(24).every(x => x === 0.5), 'duplicate stale stop cannot touch new owner'); control(e,b); __pump();
    check(h.applications === 1 && h.receipt.revision === 1, 'business receipt survives speech stop');
  }
  for (const spans of [[], [{start:101,end:108,text:'gap'}], [{start:100,end:120,text:'partial'}]]) {
    const h = new History(), p = {audio_generation_id:'missing',delivery_id:'missing',start_sample:100,end_sample:114};
    h.bind(p,'canonical',spans); const before = h.snapshot(); h.apply(p);
    check(h.snapshot() === before, 'missing/gapped/partial alignment stays unknown, no character ratio');
  }
  for (const rate of [16000, 24000]) for (const outputRate of [48000, 44100]) {
    const e = await begin(); sampleRate = outputRate;
    const a = owner(e,'resample',0,{rate}); packet(e,a,0,0,100); __pump(); ready();
    __render(128); control(e,a); __pump();
    check(record(e,a).final.end_sample === Math.floor(128*rate/outputRate), 'integer source-coordinate render mapping '+rate+'/'+outputRate);
    sampleRate = 48000;
  }
});
await section('replay', async () => {
  for (const fullOriginal of [false,true]) {
    const e = await begin(), h = new History(), a = owner(e,'original');
    const spans = [{start:0,end:8,text:'one '},{start:8,end:16,text:'turn'}];
    h.bind(a,'canonical',spans);
    __sendHook = ev => { if (ev.type === 'session.playback.report') h.apply(ev.playback); };
    packet(e,a,0,0,16); if (fullOriginal) done(e,a,16); __pump(); ready();
    __render(fullOriginal?48:24); if (!fullOriginal) control(e,a); __pump();
    const original = record(e,a).final, immutable = JSON.stringify(original), originalMetrics = JSON.stringify(record(e,a).metrics);
    check(fadeTail(fullOriginal ? 0 : 0.25), 'replay follows source-neutral flush decay, never old queued PCM');
    $('#replay').click();
    check(e.s.sent.at(-1).type === 'session.playback.replay', 'actual replay UI requests source delivery');
    const b = owner(e,'replay',0,{replay_of:{delivery_id:a.delivery_id,audio_generation_id:a.audio_generation_id}});
    h.bind(b,'canonical',spans); packet(e,b,0,0,16); done(e,b,16); __pump();
    packet(e,a,1,16,8); control(e,a); __pump();
    if (fullOriginal) { $('#audioDiscard').click(); __pump(); }
    else { __render(48); __pump(); }
    check(a.delivery_id !== b.delivery_id && a.audio_generation_id !== b.audio_generation_id, 'replay distinct identity even with same coordinates');
    check(JSON.stringify(record(e,a).final) === immutable && JSON.stringify(record(e,a).metrics) === originalMetrics, 'original range/metrics immutable under replay');
    check(record(e,b).final.end_sample === (fullOriginal?0:16), 'partial-original/full-replay and full-original/cancelled-replay');
    check(h.followup() === 'one turn' && h.turns.size === 1 && h.applications === 1, 'one canonical history application and one business execution');
    check(h.ranges.get(a.audio_generation_id+':'+a.delivery_id).end_sample === (fullOriginal?16:8), 'replay report cannot replace original consumption');
    const count = reports(e).length; control(e,b,'discard'); __pump(); check(reports(e).length === count, 'duplicate replay control has no new metric/history application');
  }
});
await section('lifetime', async () => {
  let e = await begin(); const a = owner(e,'tail'); packet(e,a,0,0,16); done(e,a,16); __pump();
  check(!record(e,a).final && record(e,a).consumedEnd === 0, 'natural done is not render completion');
  check(nonzero(__render(48)) === 48, 'natural completion preserves valid tail'); __pump();
  check(record(e,a).final.status === 'complete' && record(e,a).final.end_sample === 16, 'playback complete after exact tail drain');
  check(record(e,a).chunks.size===0 && e.output.processor.owner===null,'natural completion releases PCM but retains immutable range/tombstone');
  const old = e, staleMessage = old.s.onmessage, staleClose = old.s.onclose, staleCapture = old.l.node.port.onmessage;
  $('#be').value = 'demo'; $('#bdelay').value = '10';
  old.s.receive({type:'session.delegation.created',delegation:{id:'old_timer',task:'what time'}}); await microtasks();
  check(old.l.timers.size === 1, 'actual backend delay is session-owned');
  old.s.receive({type:'session.delegation.created',delegation:{id:'old_fetch',task:'weather'}}); await microtasks();
  check(__fetches.length > 0, 'actual weather backend reaches mocked fetch boundary');
  e = await begin(); const b = owner(e,'new'); packet(e,b,0,0,8); done(e,b,8); __pump();
  const sent = e.s.sent.length;
  staleMessage({data:JSON.stringify({type:'session.output_audio.delta',playback:a,delta:'AAAA'})}); staleClose();
  staleCapture({data:new Float32Array(4096)}); __advance(10000); await microtasks(); __pump();
  check(e.s.sent.length === sent && current === e.l && nonzero(__render(24)) === 24, 'old socket/capture/fetch/timers cannot mutate new session');
  check(old.l.timers.size === 0 && old.l.abort.signal.aborted && old.l.ctx.closed && old.l.output.disconnected, 'old owned timers/context/output joined cleanup');
  control(e,b); __pump(); await end();
  check(__contexts.every(x=>x.closed) && __tracks.every(x=>x.stopped) && __nodes.every(x=>x.disconnected), 'all owned capture/output resources cleaned');
  check(__commands.length === 0 && __renderMessages.length === 0 && __timers.size === 0, 'zero stale output/messages/timers');
  e = await begin(false); packet(e,{session_id:e.player.session},0,0,8); __pump();
  check($('#evidence').textContent.includes('Legacy') && e.player.records.size === 0, 'legacy server honestly labelled and anonymous output refused');
  await end();
});
// Actual Python gateway trace -> actual page/worklet -> actual Python report validator.
{
  group = results.replay;
  await end(); await start(); const s = __sockets.at(-1); s.open();
  for (const ev of __producerFixture.initial) s.receive(ev);
  const e = {l:current,s,player:current.player,output:current.output};
  const a = __producerFixture.initial.find(x=>x.type==='session.output_audio.started').playback;
  __pump(); __render(24);
  for (const ev of __producerFixture.stopped) s.receive(ev);
  __pump(); check(fadeTail(0.25), 'actual producer stop retains only bounded synthetic fade');
  for (const ev of __producerFixture.replay) s.receive(ev);
  __pump(); __render(48); __pump();
  check(record(e,a).final.end_sample===8, 'actual producer original exact partial consumption');
  const b = __producerFixture.replay.find(x=>x.type==='session.output_audio.started').playback;
  check(record(e,b).final.end_sample===16 && b.replay_of.audio_generation_id===a.audio_generation_id,
    'actual producer replay ownership/ranges connect to normal page');
  results._producer_reports = s.sent.filter(x=>['session.playback.report','session.playback.control_ack'].includes(x.type));
  const ack = s.sent.find(x=>x.type==='session.playback.control_ack');
  check(ack.playback.outcome==='flushed' && ack.playback.audio_generation_id===a.audio_generation_id,
    'targeted control receipt is render-flush only');
  s.receive({type:'session.playback.control_acknowledged',playback:{...ack.playback,meaning:'recorded-client-render-control-only'}});
  check(record(e,a).controlAcks.size===1, 'explicit control receipt scoped to original');
}
{
  group = results.duplicates;
  const e = await begin(), a=owner(e,'A'); packet(e,a,0,0,8); done(e,a,8); __pump(); __render(24); __pump();
  const final=record(e,a).final;
  control(e,a,'stop','late_control'); control(e,a,'stop','late_control'); __pump();
  const acks=e.s.sent.filter(x=>x.type==='session.playback.control_ack');
  check(acks.length===1 && acks[0].playback.outcome==='already-retired' && record(e,a).final===final,
    'late duplicate control acknowledged once without rewriting original consumption');
  const size=e.player.records.size;
  owner(e,'different',0,{audio_generation_id:a.audio_generation_id});
  owner(e,'different2',0,{delivery_id:a.delivery_id});
  check(e.player.records.size===size,'generation/delivery namespace reuse rejected');
}
{
  group=results.prefix;
  for(const kind of ['stop','discard']) for(const n of [127,128,129,2048]) {
    const e=await begin(), a=owner(e,'quantum'); packet(e,a,0,0,4096); __pump();
    __render(n); // keep progress callbacks pending across the stop/flush barrier
    if(kind==='stop') $('#audioStop').click(); else $('#audioDiscard').click();
    __pump();
    check(record(e,a).final.end_sample===Math.floor(n/3),kind+' pending progress/render barrier exact '+n);
    check(fadeTail(0.25),kind+' only bounded source-neutral fade after flush quantum '+n);
  }
}
{
  group=results.lifetime;
  await end();
  const originalMedia=navigator.mediaDevices.getUserMedia;
  let rejectMedia;
  navigator.mediaDevices.getUserMedia=()=>new Promise((resolve,reject)=>{rejectMedia=reject;});
  const oldStart=start(), old=current;
  const close=stop(true,old); __pump(); await close;
  navigator.mediaDevices.getUserMedia=originalMedia;
  const e=await begin();
  rejectMedia(Error('synthetic late capture rejection')); await oldStart;
  check(current===e.l && !e.l.closed && old.ctx.closed,'late startup rejection cannot stop replacement session');
  await end();
  let resolveMedia;
  navigator.mediaDevices.getUserMedia=()=>new Promise(resolve=>{resolveMedia=resolve;});
  const pending=start(), late=current;
  const stopping=stop(true,late); __pump(); await stopping;
  navigator.mediaDevices.getUserMedia=originalMedia;
  const track={stopped:false,stop(){this.stopped=true;}};
  resolveMedia({getTracks:()=>[track]}); await pending;
  check(track.stopped && late.ctx.closed && current===null,'late capture acquisition released without startup resurrection');
  check(__timers.size===0 && __commands.length===0 && __renderMessages.length===0,'late startup cleanup leaves zero owned callbacks');
}

{
  group=results.order;
  const e=await begin(), h=new History(), a=owner(e,'aligned_gap');
  h.bind(a,'canonical',[{start:0,end:7,text:'known '},{start:16,end:24,text:'forbidden suffix'}]);
  __sendHook=ev=>{if(ev.type==='session.playback.report')h.apply(ev.playback);};
  packet(e,a,0,0,8); packet(e,a,2,16,8); __pump(); ready(); __render(24); __advance(1000); __pump();
  check(h.followup()==='known ' && record(e,a).final.end_sample===7,'packet gap cannot bridge unknown PCM/text/history ranges');
  const snapshot=h.snapshot(), r=record(e,a).final;
  let rejected=false; try { h.apply({...r,start_sample:9,end_sample:24}); } catch(e) { rejected=true; }
  check(rejected && h.snapshot()===snapshot,'conflicting/gapped reconciliation cannot mutate modeled cache');
  const b=owner(e,'silence'); packet(e,b,0,0,8,0); done(e,b,8); __pump();
  check(nonzero(__render(24))===0,'genuine source silence renders as declared PCM, no invented boundary'); __pump();
  check(record(e,b).final.end_sample===8,'declared generated silence is distinct from unowned idle/padding');
  await end();
}
{
  group=results.lifetime;
  const e=await begin(), a=owner(e,'close_bound'); packet(e,a,0,0,8); __pump();
  const sent=reports(e).length, closing=stop(false); // withhold render shutdown ACK deliberately
  __advance(500); await closing;
  check(e.l.ctx.closed && e.output.disconnected,'missing output ACK has bounded context/disconnect cleanup');
  check(reports(e).length===sent,'cleanup timeout never fabricates a consumed report');
  __pump();
  check(__commands.length===0 && __renderMessages.length===0 && __timers.size===0,'late closed-worklet callbacks stay fenced after cleanup bound');
}

await section('sustained', async () => {
  const e = await begin(); sampleRate = 96000;
  e.s.receive({type: 'session.started', session: {id: 'sess_sustained', playback_evidence: 'playback_evidence_v1'}});
  const a = owner(e, 'sustained', 0, __sustainedFixture);
  for (let seq = 0; seq < 30; seq++) packet(e, a, seq, seq * 48000, 48000);
  done(e, a, 1440000); __pump();
  const out = new Float32Array(128);
  // Ordinary render quanta, no giant quantum masking the old 2048-frame cadence.
  for (let q = 0; q < 67500; q++) {
    e.output.processor.process([], [[out]]); __pump();
  }
  const trace = reports(e);
  check(67500 * 128 / 96000 === 90 && 67500 * 128 / 2048 > 4096,
    '96kHz 90-second trace crosses old report limit inside the generation deadline');
  check(record(e, a).final?.end_sample === 1440000 && record(e, a).final.status === 'complete',
    'sustained worklet final is exact source prefix, not wall time');
  check(trace.length <= 1801, 'at most 20 progress reports per rendered second plus final');
  check(trace.filter(x => x.status !== 'rendering').length === 1,
    'one immutable final report after natural tail drain');
  check(e.output.processor.owner === null, 'sustained natural completion releases render owner');
  results._sustained_reports = trace;
  sampleRate = 48000;
  await end();
});

await section('s1', async () => {
  await end();
  const selector = document.querySelector('#route');
  check(!!selector, 'route selector exists on actual index.html');
  if (!selector) return;
  const originalFetch = window.fetch;
  try {
    window.fetch = async () => ({ok: true, json: async () => ({routes: {s1_b: true, s1_a: false}})});
    selector.value = 's1_b'; selector.onchange?.();
    const diagnostic = document.querySelector('#s1diagnostics');
    check(!!diagnostic && !diagnostic.hidden, 'S1 observation panel is required on actual page');
    check(document.querySelector('#s2hint')?.hidden === true, 'S1 hides unrelated weather/device instructions');
    check(document.querySelector('#routehint').textContent.includes('DEMO_CAR'), 'S1 gives the actual fictional script test guidance');
    const observed = key => document.querySelector('#s1-' + key)?.textContent || '';
    await start(); const s = __sockets.at(-1); s.open();
    check(s.url.includes('/v1/realtime?route=s1_b'), 'S1 uses actual Realtime route and explicit strategy');
    check(s.sent[0]?.type === 'session.update', 'S1 starts with session.update, not Live session.start');
    check(s.sent[0]?.session?.audio?.input?.format?.rate === 16000, 'S1 PCM format matches Windows capture');
    s.receive({type:'session.created',session:{id:'sess_s1_browser'}});
    s.receive({type:'session.updated',session:{id:'sess_s1_browser'}});
    const l = current;
    check(running && l.player.localOnly && !l.player.negotiated, 'S1 render owner is local only, not fake negotiated capability');
    check(selector.disabled, 'strategy locked for current session');
    check(observed('session').includes('session.updated'), 'native session update observation is distinct from wrapper health');
    check(observed('transcript').includes('未观察到') && observed('tool').includes('未观察到'), 'session readiness invents no transcript or tool receipt');
    s.receive({type:'input_audio_buffer.speech_stopped',item_id:'item_input'});
    s.receive({type:'input_audio_buffer.committed',item_id:'item_input'});
    check(observed('input').includes('committed') && observed('input').includes('item_input'), 'input commit is not an ASR completion');
    const secret='PRIVATE_DIAGNOSTIC_PAYLOAD';
    s.receive({type:'conversation.item.input_audio_transcription.completed',item_id:'item_input',transcript:secret});
    check(observed('transcript').includes('completed') && observed('transcript').includes('item_input'), 'ASR observation retains actual input ID');
    check(!diagnostic?.textContent.includes(secret), 'diagnostic stages exclude transcript payload');
    s.receive({type:'conversation.item.input_audio_transcription.completed',item_id:'item_empty',transcript:'   '});
    check(observed('transcript').includes('无可用文本'), 'empty ASR completion does not advertise usable query evidence');
    s.receive({type:'conversation.item.input_audio_transcription.failed',item_id:'item_empty'});
    check(observed('transcript').includes('failed'), 'ASR failure is distinct from a completed transcript');
    s.receive({type:'input_audio_buffer.committed',item_id:'<private-id>'});
    check(!observed('input').includes('<private-id>'), 'invalid diagnostic IDs are not copied to the observation view');
    const raw = b64(new Uint8Array([0,32,0,32,0,32,0,32]));
    s.receive({type:'response.output_audio.delta',response_id:'resp_s1_a',item_id:'item_s1_a',delta:raw});
    __pump(); check(__render(3).every(v=>v===0), 'S1 short PCM reaches startup prefill without source consumption'); __pump();
    s.receive({type:'response.output_audio.done',response_id:'resp_s1_a',item_id:'item_s1_a'});
    __pump(); __render(24); __pump();
    check([...l.player.records.values()].some(r=>r.final?.end_sample===4), 'S1 natural done drains exact local source prefix');
    check(observed('audio').includes('response.output_audio'), 'wire audio receipt is visible without claiming audibility');
    check(observed('render').includes('[0, 4)') && observed('render').includes('24000'), 'local render panel retains integer source samples and rate');
    const trace=l.renderEvidence;
    check(trace?.sample_start===0 && trace.sample_end===4 && trace.consumed_samples===4 && trace.sample_rate_hz===24000,
      'S1 local telemetry keeps integer sample positions and explicit source rate');
    check(trace?.clock_domain==='browser_perf_now' && !!trace.ts_utc && Number.isFinite(trace.mono_ms) && !!trace.clock_origin,
      'S1 render receipt uses explicit monotonic milliseconds/origin and human UTC');
    check(trace?.turn_id===null && trace.native_generation_id===null && trace.trace_complete===false && trace.speculative_release==='unknown',
      'missing native turn/release mapping is explicitly incomplete, never fabricated');
    s.receive({type:'response.output_audio.delta',response_id:'resp_s1_b',item_id:'item_s1_b',delta:raw});
    __pump(); s.receive({type:'input_audio_buffer.speech_started'}); __pump();
    check(__render(12).every(v=>v===0), 'S1 barge-in flushes local queued output'); __pump();
    s.receive({type:'response.output_audio.delta',response_id:'resp_s1_b',item_id:'item_s1_b',delta:raw});
    __pump(); check(__render(12).every(v=>v===0), 'S1 late stopped output remains fenced'); __pump();
    const activePCM=b64(Uint8Array.from({length:4800},(_,i)=>i%2?32:0));
    s.receive({type:'response.output_audio.delta',response_id:'resp_s1_active',item_id:'item_s1_active',delta:activePCM});
    __pump(); check(__render(17).every(v=>v===0.25),'S1 source reserve releases active output');
    const activeRecord=l.player.records.get(l.player.active);
    s.receive({type:'input_audio_buffer.speech_started'});
    check(activeRecord.retiring && l.s1.retired.has('resp_s1_active'),
      'speech_started fences S1 rights synchronously, without waiting for fade/render ACK');
    __pump(); const frozenActive=activeRecord.final;
    check(frozenActive?.end_sample===8 && fadeTail(0.25),
      'S1 active barge-in freezes exact prefix then emits only bounded synthetic fade');
    s.receive({type:'response.output_audio.delta',response_id:'resp_s1_active',item_id:'item_s1_active',delta:activePCM});
    __pump(); check(activeRecord.final===frozenActive && nonzero(__render(128))===0,
      'late S1 audio cannot resurrect output after active barge-in');
    check(!s.sent.some(e=>e.type.startsWith('session.playback.') || e.type==='session.start'), 'No S2 playback/control reports on S1 wire');
    const before=__fetches.length;
    s.receive({type:'response.function_call_arguments.done',call_id:'call_s1',name:'switch_script',arguments:'{}'});
    check(__fetches.length===before, 'S1 does not run browser weather/demo business backend');
    check(observed('tool').includes('switch_script') && observed('tool').includes('不等于执行成功'), 'tool proposal is never labelled successful execution');
    s.receive({type:'response.function_call_arguments.done',call_id:'call_private',name:secret,arguments:secret});
    s.receive({type:'response.output_text.delta',response_id:'resp_text',delta:secret});
    check(observed('reply').includes('response.output_text.delta'), 'reply text receipt is visible without copying its content');
    s.receive({type:'error',error:{code:secret,message:secret}});
    check(observed('error').includes('error'), 'error boundary is explicit');
    check(!diagnostic?.textContent.includes(secret), 'diagnostic view excludes raw names/arguments/text/error payloads');
    s.receive({type:'response.done',response:{id:'resp_fail',status:'failed'}});
    check(observed('reply').includes('failed'), 'failed terminal is not displayed as completed speech');
    s.receive({type:'response.done',response:{id:'resp_bad',status:secret}});
    check(observed('reply').includes('unknown') && !diagnostic?.textContent.includes(secret), 'malformed terminal status stays unknown without raw payload');
    for (let i=0;i<280;i++) s.receive({type:'input_audio_buffer.committed',item_id:'item_' + i});
    check(diagnostic?.querySelectorAll('[data-stage]').length===8, 'observations remain bounded across long sessions');
    check(diagnostic?.textContent.includes('未知') && diagnostic?.textContent.includes('同一轮'), 'missing guard/business evidence and cross-turn ordering are explicit');
    const delayed=s.onmessage;
    await end();
    check(!selector.disabled && l.ctx.closed && l.stream.getTracks()[0].stopped, 'S1 closes Windows audio and unlocks route');
    check(observed('session').includes('结束'), 'closed browser session does not claim confirmed native cancellation');
    selector.value='s2'; selector.onchange?.(); await start(); const next=current;
    check(diagnostic?.hidden === true && !document.querySelector('#s2hint')?.hidden, 'legacy S2 restores only its own guidance');
    const frozen=diagnostic?.textContent;
    delayed({data:JSON.stringify({type:'response.output_audio.delta',response_id:'resp_old',item_id:'old',delta:raw})});
    check(current===next && next.player.records.size===0, 'old S1 socket cannot mutate replacement S2 session');
    check(diagnostic?.textContent===frozen, 'late retired S1 callback cannot mutate diagnostic view');
    await end();
    selector.value='s1_a'; selector.onchange?.();
    await start();
    check(!current && __sockets.at(-1)===next.ws, 'disabled s1_a rejected before websocket/native request');
    check(observed('transcript').includes('未观察到') && observed('tool').includes('未观察到'), 'new attempt clears prior-session evidence');
    check(observed('error').includes('启动失败'), 'capability denial is visible, not mistaken for native inference failure');
  } finally {
    await end(); window.fetch=originalFetch; selector.value='s2'; selector.onchange?.();
  }
});


await section('ui_mode', async () => {
  const selector = document.querySelector('#route'), originalFetch = window.fetch;
  try {
    window.fetch = async () => ({ok:true,json:async()=>({routes:{s1_b:true,s1_a:false}})});
    for (const route of ['s1_b','s2']) for (const mode of ['debug','release']) {
      await end(); selector.value=route; selector.onchange?.();
      await start(); const s=__sockets.at(-1); s.open();
      const session={id:'sess_mode_'+route+'_'+mode,ui_mode:mode,ui_asr_enabled:mode==='debug'};
      if(route!=='s2')s.receive({type:'session.created',session});
      s.receive({type:route==='s2'?'session.started':'session.updated',session});
      const l=current;
      check(l.uiMode===mode && l.uiAsrEnabled===(mode==='debug'),route+' effective '+mode+' is acknowledged');
      const before={chat:$('#chat').innerHTML,transcript:$('#s1-transcript').textContent,cnt:$('#cnt').textContent,log:$('#log').innerHTML};
      let mutations=0;
      const observer=new MutationObserver(list=>{mutations+=list.length;});
      for(const id of ['#chat','#s1-transcript','#cnt','#log'])observer.observe($(id),{childList:true,subtree:true,characterData:true});
      for(let i=0;i<12;i++)s.receive(route==='s2'
        ?{type:'session.input_transcript.delta',delta:'mode input'}
        :{type:'conversation.item.input_audio_transcription.completed',item_id:'item_mode_'+i,transcript:'mode input'});
      await microtasks();observer.disconnect();
      if(mode==='release') {
        check(mutations===0,route+' release ASR causes zero caption/count/log mutations');
        check($('#chat').innerHTML===before.chat && $('#s1-transcript').textContent===before.transcript && $('#cnt').textContent===before.cnt && $('#log').innerHTML===before.log,route+' release ignores ASR presentation');
        check(!l.userItems && !$('#chat .user'),route+' release retains no ASR dedupe/caption history');
      } else check(mutations>0 && !!$('#chat .user'),route+' debug retains ASR rendering');
      s.receive(route==='s2'?{type:'session.output_transcript.delta',delta:'assistant visible'}:{type:'response.output_text.delta',response_id:'resp_mode',delta:'assistant visible'});
      check($('#chat').textContent.includes('assistant visible'),route+' '+mode+' preserves assistant text');
      await end();
    }
    check(readUiMode('?route=s1_b')===null && readUiMode('?mode=debug')==='debug' && readUiMode('?mode=release')==='release','URL mode parser supports omission and both overrides');
    for(const query of ['?mode=','?mode=other','?mode=release&mode=debug']) {
      let rejected=false;try{readUiMode(query);}catch(_){rejected=true;}
      check(rejected,'invalid/duplicate URL modes reject');
    }
  } finally {await end();window.fetch=originalFetch;selector.value='s2';selector.onchange?.();}
});

await section('latency', async () => {
  const e = await begin();
  const p = owner(e, 'latency_zero');
  __pump(); __render(128,e.output); __pump();
  check(!window.__sophonLatencyEvents?.some(x=>x.delivery_id===p.delivery_id), 'empty owner has no source marker');
  packet(e,p,0,0,1600,0); __pump();
  const frame = currentFrame;
  __render(128,e.output);
  __advance(37); __pump();
  const marks = window.__sophonLatencyEvents?.filter(x=>x.event==='browser_first_source_render' && x.delivery_id===p.delivery_id) || [];
  check(marks.length===1,'real zero PCM gets one actual first-source marker');
  if(marks[0]) {
    check(marks[0].render_frame===frame,'marker is exact first assignment frame');
    check(marks[0].clock_origin===e.l.contextOrigin,'marker has current context lifetime');
    check(marks[0].report_received_mono_ms===performance.now(),'report receipt separate from rendering clock');
  }
  __render(512,e.output); __pump();
  check(window.__sophonLatencyEvents?.filter(x=>x.event==='browser_first_source_render' && x.delivery_id===p.delivery_id).length===1,'marker once per delivery');
  const markers=p=>__sophonLatencyEvents.filter(x=>x.event==='browser_first_source_render' && x.delivery_id===p.delivery_id);
  control(e,p);__pump();
  const prefill=owner(e,'marker_prefill',10);packet(e,prefill,0,10,1);__pump();
  __render(128,e.output);__pump();
  check(markers(prefill).length===0 && record(e,prefill).consumedEnd===10,'prefill does not mark source rendering');
  const template={op:'first_source_render',id:record(e,prefill).key,context_origin:e.l.contextOrigin,
    render_frame:currentFrame,render_sample_rate_hz:e.l.ctx.sampleRate,
    render_clock_ms:Number((currentFrame*1000/e.l.ctx.sampleRate).toFixed(3)),start:10,end:10,source_sample:10};
  for(const wrong of [{id:'unknown_owner'}, {context_origin:'stale_context'}, {render_frame:0.5}, {render_sample_rate_hz:44100}, {start:0}, {end:11}, {source_sample:11}, {render_clock_ms:-1}]) {
    e.player.render({...template,...wrong});
    check(!record(e,prefill).firstRender && markers(prefill).length===0,'invalid/stale first render rejected before state mutation');
  }
  done(e,prefill,11);__pump();const releaseFrame=currentFrame;__render(8,e.output);__pump();
  check(markers(prefill).length===1 && markers(prefill)[0].render_frame===releaseFrame && markers(prefill)[0].sample_start===10,'done releases short prefill at real source assignment, keeping integer source origin');
  e.player.render(template);
  check(markers(prefill).length===1,'retired delivery rejects late first-render marker');
  const cancelled=owner(e,'marker_cancelled');packet(e,cancelled,0,0,1600);__pump();
  control(e,cancelled);__pump();__render(512,e.output);__pump();
  check(markers(cancelled).length===0,'queued then flushed PCM never becomes a first-render event');
  const empty=owner(e,'marker_empty');done(e,empty,0);__pump();__render(128,e.output);__pump();
  check(markers(empty).length===0,'empty natural completion has no source marker');
  const a=owner(e,'marker_fade_a');packet(e,a,0,0,1600,16384);__pump();__render(1,e.output);__pump();
  control(e,a);__pump();
  const b=owner(e,'marker_fade_b');packet(e,b,0,0,1600,0);__pump();const fadeFrame=currentFrame;
  __render(100,e.output);__pump();
  check(markers(b).length===0 && record(e,b).consumedEnd===0,'synthetic fade does not mark/consume next owner');
  __render(141,e.output);__pump();
  check(markers(a).length===1 && markers(b).length===1 && markers(b)[0].render_frame===fadeFrame+240,'new owner first render includes exact intra-quantum offset after 5ms fade');
  __render(6000,e.output);__pump();__render(128,e.output);__pump();
  check(markers(b).length===1,'underrun silence does not create another render marker');
  control(e,b);__pump();
  const replay=owner(e,'marker_replay',0,{replay_of:{delivery_id:a.delivery_id,audio_generation_id:a.audio_generation_id}});
  packet(e,replay,0,0,1600,0);__pump();__render(128,e.output);__pump();
  check(markers(replay).length===1 && markers(replay)[0].delivery_id!==markers(a)[0].delivery_id,'replay gets a distinct once-only delivery marker');
  const oldOrigin=e.l.contextOrigin,oldMessage={...template};
  await end();let binding=null;
  window.__s1Fixture={bindContext:(context,origin)=>{binding={context,origin};}};
  const next=await begin();delete window.__s1Fixture;
  check(binding?.context===next.l.ctx && binding.origin===next.l.contextOrigin,'page binds its own playback context before fixture getUserMedia');
  check(next.l.contextOrigin!==oldOrigin,'reconnect creates a new AudioContext lifetime origin');
  const before=__sophonLatencyEvents.length;next.player.render(oldMessage);
  check(__sophonLatencyEvents.length===before,'old-context worklet marker cannot enter replacement lease');
  await end();
});

await section('s1_latency', async () => {
  await end();
  const originalFetch=window.fetch, selector=$('#route');
  try {
    window.fetch=async()=>({ok:true,json:async()=>({routes:{s1_b:true}})});
    selector.value='s1_b';selector.onchange?.();
    for(const mode of ['debug','release']) {
      await start(); const l=current, socket=__sockets.at(-1);socket.open();
      socket.receive({type:'session.created',session:{id:'sess_timing_'+mode}});
      socket.receive({type:'session.updated',session:{id:'sess_timing_'+mode,ui_mode:mode,ui_asr_enabled:mode==='debug'}});
      const response='resp_timing_'+mode, raw=b64(new Uint8Array(4800));
      __advance(0.123456);const received=performance.now();
      socket.receive({type:'response.output_audio.delta',response_id:response,item_id:'item_timing_a',delta:raw});
      const audio=()=>__sophonLatencyEvents.filter(x=>x.event==='browser_first_audio_received' && x.response_id===response);
      check(audio().length===1 && audio()[0].mono_ms===Number(received.toFixed(3)),mode+' records first public audio on dispatch clock');
      const owner=[...l.s1.owners.values()][0], r=l.player.records.get(l.player.key(owner.p));
      check(audio()[0]?.delivery_id===owner.p.delivery_id && audio()[0]?.audio_generation_id===owner.p.audio_generation_id && r.responseId===response,mode+' maps actual response to local aliases explicitly');
      socket.receive({type:'response.output_audio.delta',response_id:response,item_id:'item_timing_a',delta:raw});
      socket.receive({type:'response.output_audio.delta',response_id:response,item_id:'item_timing_b',delta:raw});
      check(audio().length===1,mode+' multiple deltas/items do not duplicate first response receipt');
      const count=__sophonLatencyEvents.length;
      let rejected=false;try{l.player.bindResponse(owner.p,'different_response');}catch(_){rejected=true;}
      check(rejected && r.responseId===response && __sophonLatencyEvents.length===count,'conflicting mapping rejected without diagnostic mutation');
      __pump();const frame=currentFrame;__render(128,l.output);__advance(19);__pump();
      const rendered=__sophonLatencyEvents.find(x=>x.event==='browser_first_source_render' && x.delivery_id===owner.p.delivery_id && x.session_id===l.player.session);
      check(rendered?.response_id===response && rendered.render_frame===frame,mode+' actual first-source render keeps response/local delivery mapping');
      check(rendered?.report_received_clock_origin===browserClockOrigin && rendered.clock_origin===l.contextOrigin && rendered.clock_origin!==browserClockOrigin,mode+' no clock-origin conflation');
      check(rendered?.turn_id===null && rendered.generation_id===null && rendered.speculative_release==='unknown' && rendered.trace_complete===false,mode+' never fabricates native trace identity');
      const all=[audio()[0],rendered];
      check(all.every(x=>x.schema==='sophon.s1.browser-latency.v1' && !!x.ts_utc && !!x.utc_observation_boundary && x.sample_rate_hz===24000),'dual-clock records document UTC observation and source rate');
      check(all.every(x=>!('delta' in x) && !('transcript' in x) && !('arguments' in x)),'latency diagnostics contain no audio/transcript/tool payloads');
      await end();
    }
  } finally {await end();window.fetch=originalFetch;selector.value='s2';selector.onchange?.();}
});

await section('fixture_latency', async () => {
  await end();
  const originalMedia=navigator.mediaDevices.getUserMedia;
  const originalSetTimeout=window.setTimeout,originalClearTimeout=window.clearTimeout;
  const wait=ms=>new Promise(resolve=>__nativeSetTimeout(resolve,ms));
  const waitFor=async predicate=>{
    for(let i=0;i<150;i++){if(predicate())return;await wait(10);}
    throw Error('native_audio_observation_timeout');
  };
  let context,player;
  try {
    window.setTimeout=__nativeSetTimeout;window.clearTimeout=__nativeClearTimeout;
    (0,eval)(__fixtureScript);
    const fixture=window.__s1Fixture;
    let rejected=false;try{await navigator.mediaDevices.getUserMedia({audio:true});}catch(_){rejected=true;}
    check(rejected && !fixture.ctx && !fixture.dest,'fixture refuses unbound context without creating another clock');
    context=new __nativeAudioContext({sampleRate:48000});
    const origin='native_fixture_'+crypto.randomUUID();fixture.bindContext(context,origin);
    rejected=false;try{fixture.bindContext(context,origin);}catch(_){rejected=true;}
    check(rejected,'fixture forbids context rebinding');
    const media=await navigator.mediaDevices.getUserMedia({audio:true});
    check(fixture.ctx===context && media===fixture.dest.stream,'fixture borrows supplied real AudioContext');
    await context.audioWorklet.addModule(__nativeWorkletUrl);
    const output=new __nativeAudioWorkletNode(context,'sophon-output',{numberOfInputs:0,numberOfOutputs:1,outputChannelCount:[1]});
    player=new SophonPlayback(context,output,()=>{},()=>{}, {contextOrigin:origin,performanceOrigin:browserClockOrigin,onLatency:SophonPlayback.recordLatency});
    const s1=new SophonS1Playback(player,()=>{},()=>{});s1.created({id:'sess_native_fixture'});
    const raw=b64(new Uint8Array(4800));
    const before=__sophonLatencyEvents.length;
    await fixture.play(raw,{scenario_turn:1,fixture_id:'zero_fixture',speech_end_sample:1200,annotation_kind:'reviewed_synthetic'});
    const scheduled=__sophonLatencyEvents.at(-1);
    check(scheduled.event==='fixture_source_scheduled' && scheduled.render_frame < scheduled.scheduled_source_start_frame,'schedule is future, not falsely observed completion');
    check(!__sophonLatencyEvents.slice(before).some(x=>x.event==='fixture_source_completed'),'no future completion event at schedule time');
    check(scheduled.scheduled_source_end_frame-scheduled.scheduled_source_start_frame===4800 && scheduled.annotated_speech_end_frame-scheduled.scheduled_source_start_frame===2400,'known source samples map to exact shared-context frames');
    check(scheduled.sample_end===2400 && scheduled.speech_end_sample===1200 && scheduled.annotation_kind==='reviewed_synthetic','WAV EOF and reviewed speech endpoint remain distinct');
    s1.event({type:'response.output_audio.delta',response_id:'resp_native_fixture',item_id:'item_native_fixture',delta:raw});
    s1.event({type:'response.output_audio.done',response_id:'resp_native_fixture',item_id:'item_native_fixture'});
    await waitFor(()=>!fixture.active && !![...player.records.values()][0]?.final);
    const completed=__sophonLatencyEvents.find(x=>x.event==='fixture_source_completed' && x.source_id===scheduled.source_id);
    const rendered=__sophonLatencyEvents.find(x=>x.event==='browser_first_source_render' && x.session_id==='sess_native_fixture');
    check(!!completed && completed.boundary==='page_observed_source_onended' && completed.render_frame>=completed.scheduled_source_end_frame,'native source completion is actually observed after scheduled EOF');
    check(!!rendered && rendered.clock_origin===completed.clock_origin && rendered.render_sample_rate_hz===completed.render_sample_rate_hz,'native worklet first render and fixture source share the identical context clock');
    check(rendered?.source_sample===0 && rendered.consumed_samples===0 && rendered.sample_end===0,'zero-valued native source assignment is valid render before integer prefix advance');
    check([...player.records.values()][0].final.end_sample===2400,'native worklet retains exact completed PCM prefix');
    await fixture.play(raw);const legacy=__sophonLatencyEvents.at(-1);
    check(legacy.annotated_speech_end_frame===null && legacy.speech_end_sample===null && legacy.annotation_kind===null,'raw-only caller keeps unknown speech end; no last-nonzero guess');
    await waitFor(()=>!fixture.active);
    check(__sophonLatencyEvents.some(x=>x.event==='fixture_source_completed' && x.source_id===legacy.source_id),'legacy source still completes normally');
    const snapshot=__sophonLatencyEvents.length;
    for(const metadata of [{speech_end_sample:2401,annotation_kind:'reviewed'}, {speech_end_sample:12}, {annotation_kind:'reviewed'}, {speech_end_sample:0.5,annotation_kind:'reviewed'}, {scenario_turn:0}, {fixture_id:'bad payload'}, {private_payload:'no'}]) {
      rejected=false;try{await fixture.play(raw,metadata);}catch(_){rejected=true;}
      check(rejected && !fixture.active && __sophonLatencyEvents.length===snapshot,'invalid fixture annotation rejected before source/event mutation');
    }
    for(const rawBad of ['', 'AA==','!']) {
      rejected=false;try{await fixture.play(rawBad);}catch(_){rejected=true;}
      check(rejected && !fixture.active && __sophonLatencyEvents.length===snapshot,'invalid PCM rejected without scheduling');
    }
    const seed=__sophonLatencyEvents.at(-1);
    for(let i=0;i<1050;i++)SophonPlayback.recordLatency({...seed,test_sequence:i});
    check(__sophonLatencyEvents.length===1024 && __sophonLatencyEvents[0].test_sequence===26 && __sophonLatencyEvents.at(-1).test_sequence===1049,'diagnostic ring evicts oldest records at 1024');
    check(Object.isFrozen(__sophonLatencyEvents.at(-1)),'diagnostic records are immutable snapshots');
    await fixture.play(raw,{scenario_turn:2,fixture_id:'cancelled_fixture',speech_end_sample:0,annotation_kind:'explicit_zero'});
    const cancelledId=__sophonLatencyEvents.at(-1).source_id;
    check(fixture.cancel() && !fixture.active,'cancel revokes active source synchronously');
    check(__sophonLatencyEvents.length===1024 && Object.isFrozen(__sophonLatencyEvents.at(-1)),'fixture writer preserves the same bounded immutable ring');
    await wait(180);
    check(__sophonLatencyEvents.some(x=>x.event==='fixture_source_cancelled' && x.source_id===cancelledId && x.completion_eligible===false) && !__sophonLatencyEvents.some(x=>x.event==='fixture_source_completed' && x.source_id===cancelledId),'cancelled onended never masquerades as natural completion');
    await fixture.play(raw);const closeId=__sophonLatencyEvents.at(-1).source_id;
    check(await fixture.close() && await fixture.close(),'fixture close is repeatable');
    check(context.state!=='closed' && media.getTracks().every(t=>t.readyState==='ended'),'fixture closes its nodes/tracks, never borrowed context');
    check(__sophonLatencyEvents.some(x=>x.event==='fixture_source_cancelled' && x.source_id===closeId),'close invalidates unfinished schedule');
    rejected=false;try{await fixture.play(raw);}catch(_){rejected=true;}
    check(rejected,'closed fixture cannot schedule new source');
    check(window.__s1Video.close() && window.__s1Video.close(),'unused recording cleanup remains repeatable');
  } finally {
    await window.__s1Fixture?.close();
    if(player)await player.close();
    if(context && context.state!=='closed')await context.close();
    check(!context || context.state==='closed','context is closed only by its owner');
    delete window.__s1Fixture;delete window.__s1Video;
    navigator.mediaDevices.getUserMedia=originalMedia;
    window.setTimeout=originalSetTimeout;window.clearTimeout=originalClearTimeout;
  }
});

return results;
})()
