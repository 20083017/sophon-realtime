// Deterministic boundaries; no microphone/network. Actual renderer is preloaded.
window.__clock = 0; window.__timerId = 0; window.__timers = new Map();
window.__sockets = []; window.__nodes = []; window.__contexts = []; window.__tracks = [];
window.__commands = []; window.__renderMessages = []; window.__fetches = [];
window.__errors = [];
addEventListener('error', () => __errors.push('uncaught page error'));
addEventListener('unhandledrejection', () => __errors.push('unhandled rejection'));
window.setTimeout = (fn, ms = 0) => { const id = ++__timerId; __timers.set(id, {fn, at: __clock + ms}); return id; };
window.clearTimeout = id => __timers.delete(id);
window.__advance = ms => {
  // Advance the synthetic render clock too, without consuming any PCM.
  currentFrame += Math.round(ms * sampleRate / 1000);
  const end = __clock + ms;
  for (let n = 0; n < 10000; n++) {
    const due = [...__timers].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at || a[0] - b[0])[0];
    if (!due) { __clock = end; return; }
    __clock = due[1].at; __timers.delete(due[0]); due[1].fn();
  }
  throw Error('unbounded timer loop');
};
Object.defineProperty(performance, 'now', {value: () => __clock});
window.sampleRate = 48000; window.currentFrame = 0; window.__processors = {};
window.AudioWorkletProcessor = class { constructor() { this.port = {postMessage: m => __renderMessages.push({node: this.__node, m})}; } };
window.registerProcessor = (name, cls) => __processors[name] = cls;
window.AudioWorkletNode = class {
  constructor(ctx, name) {
    this.name = name; this.ctx = ctx; this.disconnected = false;
    this.port = {onmessage: null, postMessage: m => __commands.push({node: this, m})};
    if (name === 'sophon-output') { this.processor = new __processors[name](); this.processor.__node = this; }
    __nodes.push(this);
  }
  connect() {}
  disconnect() { this.disconnected = true; }
};
window.__command = item => item.node.processor.port.onmessage({data: item.m});
window.__report = item => item.node.port.onmessage?.({data: item.m});
window.__pump = () => {
  for (let n = 0; n < 10000; n++) {
    if (__commands.length) __command(__commands.shift());
    else if (__renderMessages.length) __report(__renderMessages.shift());
    else return;
  }
  throw Error('unbounded output message loop');
};
window.__render = (n, node = __nodes.filter(n => n.name === 'sophon-output').at(-1)) => {
  const out = new Float32Array(n); node.processor.process([], [[out]]);
  currentFrame += n; return [...out];
};
window.AudioContext = class {
  constructor() {
    this.sampleRate = 48000; this.destination = {}; this.closed = false;
    this.audioWorklet = {addModule: async () => {}}; __contexts.push(this);
  }
  createMediaStreamSource() { return {connect() {}, disconnect() { this.disconnected = true; }}; }
  async close() { this.closed = true; }
};
Object.defineProperty(navigator, 'mediaDevices', {value: {getUserMedia: async () => {
  const track = {stopped: false, stop() { this.stopped = true; }}; __tracks.push(track);
  return {getTracks: () => [track]};
}}});
window.WebSocket = class {
  constructor(url) { this.url = url; this.readyState = 0; this.sent = []; __sockets.push(this); }
  open() { this.readyState = 1; this.onopen?.(); }
  receive(ev) { this.onmessage?.({data: JSON.stringify(ev)}); }
  send(raw) { const ev = JSON.parse(raw); this.sent.push(ev); window.__sendHook?.(ev); }
  close() { this.readyState = 3; }
};
window.fetch = (url, options) => new Promise((resolve, reject) => {
  __fetches.push({url, signal: options?.signal, resolve, reject});
  options?.signal?.addEventListener('abort', () => reject(new DOMException('cancelled', 'AbortError')), {once: true});
});
