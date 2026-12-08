/* Test-only source and page recording; injected by the existing owned CDP driver. */
(() => {
  const bounded = (promise, ms=1500) => new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('media_timeout')),ms);
    Promise.resolve(promise).then(v=>{clearTimeout(timer);resolve(v);},
      e=>{clearTimeout(timer);reject(e);});
  });
  const state = window.__s1Fixture = {ctx:null,dest:null,active:null,closed:false,serial:0};
  const token = value => typeof value === 'string' && /^[\w-]{1,128}$/.test(value);
  const emit = (event, record, boundary) => {
    const frame = Math.floor(state.ctx.currentTime * state.ctx.sampleRate);
    const events = window.__sophonLatencyEvents ||= [];
    if (events.length >= 1024) events.splice(0, events.length - 1023);
    events.push(Object.freeze({schema:'sophon.s1.browser-latency.v1',event,
      ts_utc:new Date().toISOString(),utc_observation_boundary:boundary,boundary,
      clock_domain:'browser_audiocontext',clock_origin:state.contextOrigin,
      render_frame:frame,render_sample_rate_hz:state.ctx.sampleRate,
      render_clock_ms:Number((frame * 1000 / state.ctx.sampleRate).toFixed(3)),
      response_id:null,turn_id:null,generation_id:null,delivery_id:null,
      speculative_release:'unknown',trace_complete:false,
      ...record}));
  };
  state.bindContext = (ctx, contextOrigin) => {
    if (state.closed || state.ctx || !ctx || ctx.state === 'closed' || !token(contextOrigin))
      throw Error('fixture_context_bound');
    state.ctx=ctx;state.contextOrigin=contextOrigin;
    return true; // Borrowed. Only the page may close this context.
  };
  navigator.mediaDevices.getUserMedia = async constraints => {
    if (!constraints.audio || constraints.video || state.closed || !state.ctx || state.dest)
      throw Error('fixture_media_bound');
    state.dest = state.ctx.createMediaStreamDestination();
    await state.ctx.resume();
    return state.dest.stream;
  };
  state.play = async (raw, metadata = {}) => {
    if (state.closed || !state.ctx || !state.dest || state.ctx.state === 'closed' || state.active)
      throw Error('fixture_source_bound');
    if (typeof raw !== 'string' || raw.length > 682668) throw Error('fixture_size_bound');
    const bytes=Uint8Array.from(atob(raw), c=>c.charCodeAt(0));
    if (!bytes.length || bytes.length>512000 || bytes.length%2)
      throw Error('fixture_size_bound');
    const view=new DataView(bytes.buffer), n=bytes.length/2;
    if (!metadata || typeof metadata !== 'object' || Array.isArray(metadata) ||
        Object.keys(metadata).some(k=>!['scenario_turn','fixture_id','speech_end_sample','annotation_kind'].includes(k)) ||
        metadata.scenario_turn !== undefined && (!Number.isSafeInteger(metadata.scenario_turn) || metadata.scenario_turn < 1) ||
        metadata.fixture_id !== undefined && !token(metadata.fixture_id) ||
        metadata.speech_end_sample !== undefined && metadata.speech_end_sample !== null &&
          (!Number.isSafeInteger(metadata.speech_end_sample) || metadata.speech_end_sample < 0 || metadata.speech_end_sample > n) ||
        metadata.annotation_kind !== undefined && metadata.annotation_kind !== null && !token(metadata.annotation_kind) ||
        (metadata.speech_end_sample != null) !== (metadata.annotation_kind != null))
      throw Error('fixture_annotation_bound');
    const buffer=state.ctx.createBuffer(1,n,24000), channel=buffer.getChannelData(0);
    for(let i=0;i<n;i++)channel[i]=view.getInt16(i*2,true)/32768;
    const source=state.ctx.createBufferSource(); source.buffer=buffer; source.connect(state.dest);
    // Future integer context frame; no second AudioContext and no wall-clock arithmetic.
    const rate=state.ctx.sampleRate, start=Math.ceil(state.ctx.currentTime*rate)+Math.ceil(rate/20);
    const record={source_id:'fixture_source_'+(++state.serial),fixture_id:metadata.fixture_id ?? null,
      scenario_turn:metadata.scenario_turn ?? null,annotation_kind:metadata.annotation_kind ?? null,
      speech_end_sample:metadata.speech_end_sample ?? null,
      sample_start:0,sample_end:n,consumed_samples:0,sample_rate_hz:24000,sample_domain:'fixture_source_pcm',
      scheduled_source_start_frame:start,scheduled_source_end_frame:start+Math.ceil(n*rate/24000),
      annotated_speech_end_frame:metadata.speech_end_sample == null ? null : start+Math.ceil(metadata.speech_end_sample*rate/24000),
      endpoint_frame_mapping:'first_context_frame_at_or_after_source_endpoint',completion_eligible:true};
    state.active={source,record};
    source.onended=()=>{
      if(state.active?.source!==source)return;
      source.disconnect();state.active=null;
      emit('fixture_source_completed',{...record,consumed_samples:n},'page_observed_source_onended');
    };
    try { source.start(start/rate); }
    catch (e) { source.onended=null;source.disconnect();state.active=null;throw e; }
    emit('fixture_source_scheduled',record,'page_scheduled_future_source');
    return true;
  };
  state.cancel = () => {
    const active=state.active;
    if(!active)return false;
    // Invalidate before stop: onended also fires on cancellation, not completion.
    state.active=null;active.source.onended=null;active.source.stop();active.source.disconnect();
    emit('fixture_source_cancelled',{...active.record,completion_eligible:false},'page_cancelled_source');
    return true;
  };
  state.close = async () => {
    state.closed=true;state.cancel();
    state.dest?.stream.getTracks().forEach(t=>t.stop());
    return !state.active && (!state.dest || state.dest.stream.getTracks().every(t=>t.readyState==='ended'));
  };
  const video=window.__s1Video={frames:0,bytes:0,chunks:[],failed:false,rec:null,urls:[],closed:false};
  video.start=async()=>{
    if(video.rec || !current?.output)throw Error('recording_bound');
    const mime=['video/webm;codecs=vp8,opus','video/webm;codecs=vp9,opus'].find(t=>MediaRecorder.isTypeSupported(t));
    if(!mime)throw Error('webm_encoder_unavailable');
    video.mime=mime; video.canvas=document.createElement('canvas');
    video.canvas.width=960;video.canvas.height=720;video.draw=video.canvas.getContext('2d');
    video.stream=video.canvas.captureStream(5);video.audio=current.ctx.createMediaStreamDestination();
    current.output.connect(video.audio);video.output=current.output;
    video.stream.addTrack(video.audio.stream.getAudioTracks()[0]);
    video.rec=new MediaRecorder(video.stream,{mimeType:mime,videoBitsPerSecond:600000,audioBitsPerSecond:64000});
    video.rec.onerror=()=>{video.failed=true;};
    video.rec.ondataavailable=e=>{
      if(video.closed || !e.data.size)return;
      video.bytes+=e.data.size;
      if(video.bytes>33554432 || video.chunks.length>=256){video.failed=true;if(video.rec.state==='recording')video.rec.stop();return;}
      video.chunks.push(e.data);
    };
    video.rec.start(1000);return {mime,tracks:video.stream.getTracks().length};
  };
  video.frame=async raw=>{
    if(video.closed || video.failed || ++video.frames>1200)throw Error('frame_bound');
    const image=new Image();image.src='data:image/jpeg;base64,'+raw;
    await bounded(image.decode());video.draw.drawImage(image,0,0,960,720);return true;
  };
  video.finish=async()=>{
    if(!video.rec || video.rec.state!=='recording' || video.failed)throw Error('recording_failed');
    await bounded(new Promise(resolve=>{video.rec.onstop=resolve;video.rec.stop();}));
    video.blob=new Blob(video.chunks,{type:video.mime});video.chunks=[];
    if(video.blob.size>33554432 || video.frames<2)throw Error('recording_incomplete');
    const element=document.createElement('video');element.muted=true;video.element=element;
    const url=URL.createObjectURL(video.blob);video.urls.push(url);element.src=url;
    await bounded(new Promise((resolve,reject)=>{element.onloadeddata=resolve;element.onerror=reject;}));
    await bounded(element.play());
    await bounded(new Promise(resolve=>element.requestVideoFrameCallback(resolve)));
    element.pause();
    const decoded=await bounded(current.ctx.decodeAudioData(await video.blob.arrayBuffer()));
    let nonzero=0,peak=0;
    for(let c=0;c<decoded.numberOfChannels;c++){
      const samples=decoded.getChannelData(c);
      for(let i=0;i<samples.length;i++){const v=Math.abs(samples[i]);if(v>0.00001)nonzero++;peak=Math.max(peak,v);}
    }
    if(!element.videoWidth || !element.videoHeight || !nonzero)throw Error('recording_tracks_unqualified');
    return {mime:video.mime,bytes:video.blob.size,frames:video.frames,width:element.videoWidth,
      height:element.videoHeight,decoded_audio_samples:decoded.length,nonzero_audio_samples:nonzero,
      decoded_audio_rate_hz:decoded.sampleRate,audio_peak:peak,playable:true};
  };
  video.chunk=async offset=>{
    if(!video.blob || offset<0 || offset>=video.blob.size)throw Error('recording_read_bound');
    const data=new Uint8Array(await video.blob.slice(offset,offset+196608).arrayBuffer());
    let raw='';for(let i=0;i<data.length;i+=32768)raw+=String.fromCharCode(...data.subarray(i,i+32768));
    return btoa(raw);
  };
  video.close=()=>{
    video.closed=true;
    if(video.rec?.state==='recording')video.rec.stop();
    try{video.output?.disconnect(video.audio);}catch(_){}
    video.stream?.getTracks().forEach(t=>t.stop());video.audio?.stream.getTracks().forEach(t=>t.stop());
    video.element?.pause();if(video.element){video.element.removeAttribute('src');video.element.load();}
    video.urls.forEach(u=>URL.revokeObjectURL(u));video.urls=[];video.chunks=[];video.blob=null;
    return (!video.stream || video.stream.getTracks().every(t=>t.readyState==='ended'))
      && video.chunks.length===0 && video.urls.length===0 && video.blob===null;
  };
})();
