/* Test-only source and page recording; injected by the existing owned CDP driver. */
(() => {
  const bounded = (promise, ms=1500) => new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('media_timeout')),ms);
    Promise.resolve(promise).then(v=>{clearTimeout(timer);resolve(v);},
      e=>{clearTimeout(timer);reject(e);});
  });
  const state = window.__s1Fixture = {ctx:null,dest:null,active:null,closed:false};
  navigator.mediaDevices.getUserMedia = async constraints => {
    if (!constraints.audio || constraints.video || state.ctx) throw Error('fixture_media_bound');
    state.ctx = new AudioContext({sampleRate:24000});
    state.dest = state.ctx.createMediaStreamDestination();
    await state.ctx.resume();
    return state.dest.stream;
  };
  state.play = async raw => {
    if (state.closed || !state.ctx || state.active) throw Error('fixture_source_bound');
    const bytes=Uint8Array.from(atob(raw), c=>c.charCodeAt(0));
    if (bytes.length>512000 || bytes.length%2) throw Error('fixture_size_bound');
    const view=new DataView(bytes.buffer), n=bytes.length/2;
    const buffer=state.ctx.createBuffer(1,n,24000), channel=buffer.getChannelData(0);
    for(let i=0;i<n;i++)channel[i]=view.getInt16(i*2,true)/32768;
    const source=state.ctx.createBufferSource(); source.buffer=buffer; source.connect(state.dest);
    state.active=source; source.onended=()=>{source.disconnect();state.active=null;}; source.start();
    return true;
  };
  state.close = async () => {
    state.closed=true;
    if(state.active){state.active.stop();state.active.disconnect();state.active=null;}
    state.dest?.stream.getTracks().forEach(t=>t.stop());
    if(state.ctx && state.ctx.state!=='closed')await state.ctx.close();
    return (!state.ctx || state.ctx.state==='closed') && !state.active
      && (!state.dest || state.dest.stream.getTracks().every(t=>t.readyState==='ended'));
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
