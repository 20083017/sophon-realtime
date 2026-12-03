#!/usr/bin/env python3
"""Offline real-browser assertions, stdlib only; no product imports or real data.

Use exact windows-test Python. Optional environment inputs:
DIAGNOSTIC_VIEWER_ARTIFACT_ROOT: owned directory under local Sophon/diagnostic-viewer.
DIAGNOSTIC_VIEWER_BROWSER: installed Edge/Chrome executable. Nothing is installed.
"""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / 'live' / 'diagnostic_viewer.html'


class DevTools:
    """Bounded RFC6455 client for task-owned debugging, not viewer transport."""

    def __init__(self, url, allowed_url):
        parsed = urlsplit(url)
        if parsed.hostname != '127.0.0.1' or parsed.scheme != 'ws':
            raise ValueError('debugging endpoint is not task-local')
        self.sock = socket.create_connection((parsed.hostname, parsed.port), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode('ascii')
        self.sock.sendall((f'GET {parsed.path} HTTP/1.1\r\nHost: 127.0.0.1:{parsed.port}\r\n'
                           f'Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n'
                           'Sec-WebSocket-Version: 13\r\n\r\n').encode('ascii'))
        header = bytearray()
        while not header.endswith(b'\r\n\r\n'):
            header.extend(self._read(1))
            if len(header) > 16384:
                raise RuntimeError('oversize debug handshake')
        expected = base64.b64encode(hashlib.sha1(
            (key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode('ascii')).digest())
        if b' 101 ' not in header.split(b'\r\n')[0] or expected not in header:
            raise RuntimeError('invalid debug handshake')
        self.serial = 0
        self.session = None
        self.allowed_url = allowed_url
        self.unexpected = []
        self.errors = []
        self.deadline = time.monotonic() + 45

    def _read(self, count):
        result = bytearray()
        while len(result) < count:
            part = self.sock.recv(count - len(result))
            if not part:
                raise EOFError('browser closed debugging')
            result.extend(part)
        return bytes(result)

    def _send(self, message):
        data = json.dumps(message).encode('utf-8')
        mask, length = os.urandom(4), len(data)
        header = bytes((0x81, 0x80 | length)) if length < 126 else (
            bytes((0x81, 0x80 | 126)) + struct.pack('!H', length) if length < 65536
            else bytes((0x81, 0x80 | 127)) + struct.pack('!Q', length))
        self.sock.sendall(header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _receive(self):
        if time.monotonic() >= self.deadline:
            raise TimeoutError('browser exceeded bounded invocation budget')
        first, second = self._read(2)
        if first != 0x81 or second & 0x80:
            raise RuntimeError('unexpected debug websocket frame')
        length = second & 127
        if length == 126:
            length = struct.unpack('!H', self._read(2))[0]
        elif length == 127:
            length = struct.unpack('!Q', self._read(8))[0]
        if length > 4 * 1024 * 1024:
            raise RuntimeError('oversize debug response')
        return json.loads(self._read(length))

    def command(self, method, params=None, *, page=True):
        self.serial += 1
        ident = self.serial
        message = dict(id=ident, method=method, params=params or {})
        if page and self.session:
            message['sessionId'] = self.session
        self._send(message)
        while True:
            event = self._receive()
            if event.get('id') == ident:
                if 'error' in event:
                    raise RuntimeError(f'debug command {method}: {event["error"]}')
                return event.get('result', {})
            self._event(event)

    def _event(self, event):
        method, params = event.get('method'), event.get('params', {})
        if method == 'Fetch.requestPaused':
            allowed = params['request']['url'] == self.allowed_url
            if not allowed:
                self.unexpected.append('unexpected page request')
            self.serial += 1
            self._send(dict(id=self.serial, sessionId=self.session,
                            method='Fetch.continueRequest' if allowed else 'Fetch.failRequest',
                            params=dict(requestId=params['requestId'], **(
                                {} if allowed else {'errorReason': 'BlockedByClient'}))))
        elif method == 'Network.requestWillBeSent':
            if params['request']['url'] != self.allowed_url:
                self.unexpected.append('unexpected page request')
        elif method in ('Network.webSocketCreated', 'Network.webTransportCreated'):
            self.unexpected.append('unexpected page transport')
        elif method == 'Runtime.exceptionThrown':
            self.errors.append('uncaught page exception')

    def evaluate(self, expression):
        result = self.command('Runtime.evaluate', dict(expression=expression,
                              awaitPromise=True, returnByValue=True, timeout=35000))
        if 'exceptionDetails' in result:
            raise AssertionError('browser assertion exception: ' +
                                 result['exceptionDetails'].get('text', 'unknown'))
        return result.get('result', {}).get('value')

    def close(self):
        self.sock.close()


def resolve_inside(path, root):
    resolved = Path(path).resolve(strict=True)
    if not resolved.is_relative_to(Path(root).resolve(strict=True)):
        raise ValueError('artifact path escapes its authorized root')
    return resolved


def artifact_base():
    local = Path(os.environ['LOCALAPPDATA']).resolve(strict=True)
    base = local / 'Sophon/diagnostic-viewer'
    if base.resolve() != base:
        raise ValueError('linked local artifact-root escape')
    base.mkdir(parents=True, exist_ok=True)
    return base


def owned_directory():
    base = artifact_base()
    requested = resolve_inside(os.environ.get('DIAGNOSTIC_VIEWER_ARTIFACT_ROOT', str(base)), base)
    return Path(tempfile.mkdtemp(prefix='browser-', dir=requested)).resolve()


def remove_owned(directory):
    base = artifact_base()
    if not directory.is_relative_to(base) or not directory.name.startswith('browser-'):
        raise ValueError('refusing unowned cleanup')
    for child in directory.rglob('*'):
        if child.is_symlink() or child.is_junction() or not child.resolve().is_relative_to(directory):
            raise ValueError('refusing linked artifact cleanup')
    shutil.rmtree(directory)


def find_browser():
    explicit = os.environ.get('DIAGNOSTIC_VIEWER_BROWSER')
    choices = [Path(explicit)] if explicit else [
        Path(os.environ.get('PROGRAMFILES(X86)', 'C:/Program Files (x86)')) /
        'Microsoft/Edge/Application/msedge.exe',
        Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) /
        'Google/Chrome/Application/chrome.exe']
    for path in choices:
        if path.is_file() and path.suffix.lower() == '.exe':
            return path.resolve(strict=True)
    raise RuntimeError('installed Edge/Chrome unavailable; set DIAGNOSTIC_VIEWER_BROWSER')


def run_browser():
    resolve_inside(PAGE, ROOT)
    directory = owned_directory()
    profile = directory / 'profile'
    environment = dict(os.environ, TEMP=str(directory), TMP=str(directory), TMPDIR=str(directory),
                       PYTHONDONTWRITEBYTECODE='1', PYTHONPYCACHEPREFIX=str(directory / 'pycache'))
    args = [str(find_browser()), '--headless=new', '--remote-debugging-port=0',
            '--remote-debugging-address=127.0.0.1', f'--user-data-dir={profile}',
            '--disable-background-networking', '--disable-component-update', '--disable-sync',
            '--no-first-run', '--no-default-browser-check', '--disable-extensions',
            '--disable-default-apps', '--metrics-recording-only', '--disable-breakpad',
            '--disable-features=MediaRouter,OptimizationHints,AutofillServerCommunication',
            '--password-store=basic', 'about:blank']
    process = transport = watchdog = None
    watchdog_errors = []
    start = time.monotonic()
    try:
        process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, cwd=directory, env=environment)
        def expire():
            if process.poll() is None:
                watchdog_errors.append('browser reached 50-second process budget')
                try:
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                   check=True, capture_output=True, timeout=5, env=environment)
                except (OSError, subprocess.SubprocessError):
                    process.terminate()
        watchdog = threading.Timer(50, expire)
        watchdog.daemon = True
        watchdog.start()
        port_file = profile / 'DevToolsActivePort'
        while time.monotonic() - start < 10:
            if process.poll() is not None:
                raise RuntimeError('browser exited before debugging was ready')
            try:
                lines = port_file.read_text(encoding='utf-8').splitlines()
                if len(lines) == 2 and lines[0].isdigit() and lines[1].startswith('/devtools/browser/'):
                    port = int(lines[0])
                    if 0 < port < 65536:
                        break
            except (FileNotFoundError, PermissionError):
                # On Windows Chromium can hold this owned readiness file open
                # briefly after creating it. Wait for a complete readable record.
                pass
            time.sleep(0.05)
        else:
            raise TimeoutError('browser debug readiness file unavailable within 10 seconds')
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            connection.request('GET', '/json/version')
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError('task-owned debug discovery failed')
            version = json.loads(response.read())
        finally:
            connection.close()
        transport = DevTools(version['webSocketDebuggerUrl'], PAGE.as_uri())
        print('Browser:', version['Browser'], '; sandbox retained; synthetic local page', flush=True)
        target = transport.command('Target.createTarget', {'url': 'about:blank'}, page=False)['targetId']
        transport.session = transport.command('Target.attachToTarget',
            dict(targetId=target, flatten=True), page=False)['sessionId']
        for method in ('Page.enable', 'Runtime.enable', 'Network.enable'):
            transport.command(method)
        transport.command('Fetch.enable', {'patterns': [{'urlPattern': '*'}]})
        transport.command('Page.addScriptToEvaluateOnNewDocument', {'source':
            'window.__pageErrors=[];window.__policy=[];'
            'addEventListener("error",()=>__pageErrors.push("error"));'
            'addEventListener("unhandledrejection",()=>__pageErrors.push("rejection"));'
            'addEventListener("securitypolicyviolation",e=>__policy.push(e.violatedDirective));'})
        transport.command('Page.navigate', {'url': PAGE.as_uri()})
        for _ in range(80):
            if transport.evaluate('document.readyState === "complete" && !!document.getElementById("files")'):
                break
            time.sleep(0.025)
        else:
            raise AssertionError('actual viewer failed to load')
        results = transport.evaluate(BROWSER_CASES)
        health = transport.evaluate('({errors:__pageErrors,policy:__policy})')
        results['passive']['failures'].extend(transport.errors + transport.unexpected +
                                              health['errors'] + health['policy'] + watchdog_errors)
        print('Browser assertions:', sum(r['checks'] for r in results.values()), flush=True)
        transport.command('Browser.close', page=False)
        browser_exit = process.wait(timeout=5)
        if browser_exit != 0:
            raise RuntimeError('headless browser exited with code '+str(browser_exit))
        print(f'Browser batch finished in {time.monotonic() - start:.2f}s', flush=True)
        return results
    finally:
        if watchdog:
            watchdog.cancel()
            watchdog.join(timeout=6)
        if transport:
            transport.close()
        if process is not None and process.poll() is None:
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], check=True,
                           capture_output=True, timeout=8, env=environment)
            process.wait(timeout=5)
        remove_owned(directory)
        print('Owned browser profile/temporary artifacts removed', flush=True)


BROWSER_CASES = r'''(async () => {
const output = {}; let group;
function check(value, message) { group.checks++; if (!value) group.failures.push(message); }
async function section(name, run) {
 group = output[name] = {checks:0, failures:[]};
 try { await run(); } catch (e) { group.failures.push('case exception: '+e.name+': '+e.message); }
}
const wait = () => new Promise(resolve => setTimeout(resolve, 12));
const $ = q => document.querySelector(q);
const text = () => $('#reports').textContent;
const report = changes => Object.assign({schema:'sophon-s2-model-diagnostic-v18',protocol:'live',
 status:'observed-mock-roundtrip',diagnostic_only:true,mario_mode:'mock',public_session_id:'sess_A',
 handshake_validated:true,query_validated:true,public_delegation_observed:true,
 mock_http_completed:true,terminal_sent:true,gateway_ack:true,post_ack_known_fact_answer:true,
 native_attachment:'UNVERIFIED',semantic_commit:'UNVERIFIED',device_playback:'UNVERIFIED',
 first_unverified_boundary:'native-attachment',cleanup_pending:0,output_audio_bytes:480,
 fixture:{sha256:'a'.repeat(64)},contract_sha256:'b'.repeat(64),timeline:[
 {type:'session.started',session_id:'sess_A',event_id:'event_start',elapsed_s:0,direction:'incoming',disposition:'handshake-capability-validated'},
 {type:'session.delegation.created',session_id:'sess_A',delegation_id:'deleg_A',event_id:'event_deleg',elapsed_s:1,direction:'incoming',disposition:'validated-query-and-bound-delegation'},
 {type:'session.commentary.append',session_id:'sess_A',delegation_id:'deleg_A',event_id:'send_A',elapsed_s:2,direction:'outgoing',disposition:'sent'},
 {type:'session.commentary.appended',session_id:'sess_A',delegation_id:'deleg_A',event_id:'ack_A',client_event_id:'send_A',elapsed_s:2.5,direction:'incoming',disposition:'matched-gateway-ack-only'},
 {type:'session.output_audio.delta',session_id:'sess_A',event_id:'audio_A',elapsed_s:3,direction:'incoming',disposition:'audio-delivery-not-playback'}]},changes);
async function select(objects) {
 const transfer = new DataTransfer();
 for (let i=0;i<objects.length;i++) {
  const raw=typeof objects[i]==='string'?objects[i]:JSON.stringify(objects[i]);
  transfer.items.add(new File([raw],`synthetic_${i}.json`,{type:'application/json'}));
 }
 $('#files').files=transfer.files; $('#files').dispatchEvent(new Event('change'));
 for(let i=0;i<100;i++) { await wait(); if($('#notice').dataset.busy!=='true') return; }
 throw new Error('import did not settle');
}
function cards() {return [...document.querySelectorAll('.report')];}
function stage(name) {return $(`[data-stage="${name}"]`);}
await section('trace', async()=>{
 await select([report()]);
 check(cards().length===1,'one card after real FileReader import');
 const order=[...document.querySelectorAll('[data-stage]')].map(n=>n.dataset.stage);
 check(order.join(',')==='handshake,input,public,mock,send,receipt,attachment,answer,playback','whole handshake-to-playback visual chain in order');
 check(stage('receipt')?.dataset.state==='observed','matched ACK is receipt only');
 check(stage('attachment')?.dataset.state==='missing' && stage('playback')?.dataset.state==='missing','ACK/fact/audio not attachment/playback');
 check(!!$('.business-track') && !!$('.speech-track'),'independent business/speech tracks');
 check(getComputedStyle($('.chain')).display==='grid' && getComputedStyle(stage('attachment')).borderLeftStyle==='dashed','visible ordered grid and dashed missing stage');
 check(getComputedStyle(stage('receipt')).borderTopColor!==getComputedStyle(stage('attachment')).borderTopColor,'observed vs missing visually distinct');
 check(text().includes('Source claims') && text().includes('MOCK'),'claims and mock prominent');
 check(text().includes('Reported boundary: native-attachment') && text().includes('Viewer hint:'),'reported boundary separate from hint');
 check(!!stage('receipt')?.querySelector('button[data-evidence]'),'stage selects evidence');
 stage('receipt')?.querySelector('button[data-evidence]')?.click();
 check(!!$('.event.selected'),'supporting event selected');
 check(text().includes('0.5 s') && text().includes('timeline'),'same-clock identity-backed interval');
});
await section('formats',async()=>{
 await select([{schema:'sophon-model-diagnostic-v30',status:'completed-mock',mario_mode:'mock',continuation_completed:true,fixture_sha256:'a'.repeat(64),correlation:{call_id_sha256:'c'.repeat(64)}}]);
 check(cards().length===1 && text().includes('S1 process'),'known S1 summary');
 check(text().includes('Summary-only') && document.querySelectorAll('.event').length===0,'no fake S1 timeline');
 check(stage('playback')?.dataset.state==='missing','continuation not playback');
 check(stage('mock')?.dataset.state==='observed' && text().includes('not authoritative business effects'),'S1 completed-mock remains a diagnostic source claim');
 await select([{schema:'sophon-dual-path-diagnostic-v1',protocol:'s2',status:'observed-mock-roundtrip',handshake_validated:true,result_received:true,websocket_closed:true,events:report().timeline}]);
 check(text().includes('frontend') && text().includes('gateway-origin'),'frontend relay clock provenance');
 check(stage('attachment')?.dataset.state==='missing','client cleanup not attachment');
 await select([Object.assign(report(),{transport_schema:'sophon-dual-path-diagnostic-v1',protocol:'s2',transport_timeline:report().timeline})]);
 check(text().includes('gateway') && text().includes('transport_timeline'),'merged gateway engine schema');
 await select([{schema:'sophon-model-diagnostic-v30',transport_schema:'sophon-dual-path-diagnostic-v1',protocol:'s1',status:'failed',transport_timeline:[]}]);
 check(text().includes('S1 gateway'),'S1 gateway recognized');
 await select([{schema:'sophon-dual-path-diagnostic-v1',protocol:'s1',status:'offline'}]);
 check(text().includes('transport summary'),'transport summary no fabricated source');
 await select([{schema:'sophon-dual-path-diagnostic-v1',status:'offline',network_connections:0}]);
 check(cards().length===1 && text().includes('UNKNOWN transport summary'),'actual offline summary without protocol stays unknown');
 await select([{transport_schema:'sophon-dual-path-diagnostic-v1',protocol:'s2',status:'failed',transport_timeline:[]}]);
 check(cards().length===1 && text().includes('engine schema unavailable'),'actual gateway early failure without engine schema readable');
 for(const bad of [{schema:'sophon-s2-model-diagnostic-v999'},report({protocol:'s1'}),{schema:'sophon-model-diagnostic-v30',protocol:'s2'},report({transport_schema:'bad'}),{schema:'sophon-dual-path-diagnostic-v1',protocol:'live',events:[]},report({events:[]}),report({source:'frontend'})]) {
  await select([bad]); check(cards().length===0 && $('#notice').textContent.includes('Rejected'),'unsupported/contradictory rejected');
 }
});
await section('alignment',async()=>{
 await select([report({gateway_ack:'true',new_extension:{payload:'OMIT_PRIVATE'},original_asr:'OMIT_PRIVATE',model_counts:{requests:'wrong'},fixture:{sha256:42}})]);
 check(text().includes('Current report alignment') && text().includes('Supported report versions'),'current alignment explicit');
 check(text().includes('gateway_ack') && text().includes('expected boolean'),'flag type deviation');
 check(text().includes('new_extension') && text().includes('unknown field'),'unknown safe names');
 check(text().includes('model_counts.requests') && text().includes('fixture.sha256'),'nested type deviations');
 check(!text().includes('OMIT_PRIVATE'),'unknown/private values omitted');
 check(text().includes('v21 integration evidence gaps') && text().includes('not a negotiated JSON schema'),'v21 not formal schema');
 for(const gap of ['Input / turn commitment','Native / public mapping','Operation / revisions','Output generation','Consumed playback ranges']) check(text().includes(gap),'visible target gap '+gap);
 check(text().includes('Integration §2') && text().includes('Protocol §') && text().includes('Candidate requirement'),'target citations/candidate status');
 check(stage('receipt')?.dataset.state!=='observed','wrong-type flag not promoted');
 await select([{schema:'sophon-model-diagnostic-v30',status:'completed-mock',gateway_ack:true}]);
 check(text().includes('gateway_ack') && text().includes('field not in current S1 process shape'),'source-specific schema deviation visible');
 check(stage('receipt')?.dataset.state!=='observed','foreign-source flag not evidence');
 await select([report({original_asr:42,observed_tasks:{bad:true},cleanup_pending:0.5})]);
 check(text().includes('original_asr') && text().includes('expected string') && text().includes('observed_tasks') && text().includes('expected array'),'private field structure validated without values');
 check(text().includes('cleanup_pending') && text().includes('expected integer'),'count integer contract');
 await select([report({timeline:[{type:'session.started',elapsed_s:'1',session_id:7,clock:{unit:5},unknown_event_key:'OMIT_PRIVATE'}]})]);
 for(const key of ['elapsed_s','session_id','clock.unit','unknown_event_key']) check(text().includes(key),'event deviation '+key);
 check(text().includes('missing required field') && text().includes('direction'),'event missing fields visible');
});
await section('evidence',async()=>{
 const base=report(); base.timeline[3].client_event_id='other';await select([base]);
 check(stage('receipt')?.dataset.state==='conflict','mismatched ACK divergent');
 check(stage('attachment')?.dataset.state==='missing','unmatched ACK not attached');
 await select([report({handshake_validated:false,query_validated:false,gateway_ack:false,error:'timeout'})]);
 check(stage('handshake')?.dataset.state==='conflict','negative summary vs positive event conflict');
 check(stage('input')?.dataset.state==='negative','explicit false reported negative');
 check(text().includes('No stall/drop inferred'),'no failure inferred from absence');
 await select([report({handshake_validated:false,timeline:[]})]);check(stage('handshake')?.dataset.state==='negative','negative distinct from missing');
 await select([report({handshake_validated:false,timeline:[{type:'session.started',direction:'incoming',elapsed_s:0,disposition:'handshake-rejected-no-audio'}]})]);
 check(stage('handshake')?.dataset.state==='negative' && text().includes('handshake-rejected-no-audio'),'actual reported rejection retained as negative');
 check(getComputedStyle(stage('handshake')).borderTopColor!==getComputedStyle(stage('attachment')).borderTopColor,'reported-negative and missing visually distinct');
 await select([report({handshake_validated:undefined,gateway_ack:undefined,timeline:[]})]);check(stage('handshake')?.dataset.state==='missing','absent flag missing');
 await select([report({native_attachment:'VERIFIED',device_playback:'VERIFIED'})]);
 check(stage('attachment')?.dataset.state==='missing' && stage('playback')?.dataset.state==='missing','unsupported qualifications not trusted');
 check(text().includes('unsupported claim'),'unsupported claim flagged');
 await select([report({first_unverified_boundary:'session.started/capability'})]);check(text().includes('Reported boundary: session.started/capability'),'actual slash-containing producer boundary retained');
 const mixed=report();mixed.timeline[3].session_id='sess_B';await select([mixed]);check(stage('receipt')?.dataset.state==='conflict','wrong session not joined');
 const noid=report();delete noid.timeline[2].event_id;await select([noid]);check(text().includes('ACK identity unverified'),'missing ACK endpoint IDs');
 const query=report({query_validated:undefined});query.timeline[1].query_evidence_present=true;await select([query]);
 check(stage('input')?.dataset.state==='missing' && !!stage('input')?.querySelector('button[data-evidence]'),'query metadata visible without fabricated validation');
 check(text().includes('raw query metadata present'),'missing binding vs present metadata separated');
});
await section('duplicates',async()=>{
 const r=report();r.timeline.push({...r.timeline[3]});r.timeline.push({...r.timeline[3],client_event_id:'conflicting_send',elapsed_s:1.2});await select([r]);
 check(text().includes('Exact duplicates: 1') && text().includes('Conflicting identity reuse: 1'),'exact vs conflicts');
 check(stage('receipt')?.dataset.state==='conflict','duplicate receipt divergent');
 check(text().includes('out-of-order'),'arrival ordering warning');
 check([...document.querySelectorAll('.event')].some(n=>n.textContent.includes('1.2')),'conflicting record retained');
 await select([report(),report()]);check(cards().length===2 && document.querySelectorAll('[data-stage="handshake"]').length===2,'no cross-file merging');
 check($('#comparison').textContent.includes('not merged'),'comparison separate sources');
});
await section('timing',async()=>{
 await select([report(),report({fixture:{sha256:'d'.repeat(64)},contract_sha256:'e'.repeat(64)})]);
 check($('#comparison').textContent.includes('fixture: mismatch'),'fixture mismatch warning');
 for(const field of ['backend','model','adapter','build','configuration']) check($('#comparison').textContent.includes(field+': missing'),'missing comparison '+field);
 const mixed=report();mixed.timeline[3].clock={unit:'ns',input_domain:'other'};await select([mixed]);check(!text().includes('0.5 s') && text().includes('interval unavailable'),'mixed-clock refused');
 const bad=report();bad.timeline[3].elapsed_s=-1;await select([bad]);check(text().includes('elapsed_s') && !text().includes('0.5 s'),'invalid time excluded');
 const unknown=report();delete unknown.timeline[2].session_id;await select([unknown]);check(!text().includes('0.5 s'),'unknown identity interval refused');
 await select([report({elapsed_s:19})]);check(text().includes('Report duration claim: 19 s'),'duration claim labelled');
 check(!/p95\s*[:=]\s*\d|winner\s*[:=]/i.test(document.body.textContent),'no percentile/winner invented');
});
await section('bounds',async()=>{
 const exact=JSON.stringify(report());await select([exact+' '.repeat(8*1024*1024-exact.length)]);
 check(cards().length===1,'exact 8 MiB report accepted');
 await select([]);check(cards().length===0 && $('#notice').textContent.includes('Rejected'),'empty selection rejected');
 for(const raw of ['{bad','[]','null',' '.repeat(8*1024*1024+1)]) {await select([raw]);check(cards().length===0 && $('#notice').textContent.includes('Rejected'),'malformed/oversize rejected');}
 await select([report(),report(),report()]);check(cards().length===0 && $('#notice').textContent.includes('at most 2'),'file count limit');
 await select([report({timeline:Array.from({length:4097},()=>({type:'session.started'}))})]);check(cards().length===0 && $('#notice').textContent.includes('4096'),'entry limit');
 await select([report({timeline:{type:'bad'}})]);check(cards().length===0 && $('#notice').textContent.includes('array'),'timeline type rejected');
 const events=Array.from({length:4096},(_,i)=>({type:'session.output_audio.delta',event_id:'evt_'+i,elapsed_s:i,direction:'incoming',disposition:'audio-delivery-not-playback'}));
 await select([report({timeline:events,transport_schema:'sophon-dual-path-diagnostic-v1',protocol:'s2',transport_timeline:events})]);
 check(cards().length===1 && text().includes('8192'),'gateway combined 8192 accepted');check(document.querySelectorAll('.event').length<=200,'each array page cap');
 await select([report({timeline:events})]);check(document.querySelectorAll('.event').length===100,'100-row DOM cap');$('button.next')?.click();check(document.querySelectorAll('.event').length===100 && text().includes('evt_100'),'next replaces rows');
 const hostile=report({public_session_id:'<img src=x onerror=alert(1)>',status:'x'.repeat(20000),original_asr:'PRIVATE_PAYLOAD',proposed_task:'PRIVATE_PAYLOAD',secret_url:'PRIVATE_PAYLOAD',correlation:{call_id_sha256:'bad',original_asr_sha256:'PRIVATE_PAYLOAD'}});
 hostile.timeline[0].arguments='PRIVATE_PAYLOAD';hostile.timeline[0].type='<script>window.__injected=1</script>';await select([hostile]);
 check(!$('#reports').querySelector('img,script,iframe,audio,video') && !window.__injected,'HTML metadata inert');check(!text().includes('PRIVATE_PAYLOAD') && text().length<20000,'private omitted/strings capped');check(text().includes('public_session_id') && text().includes('invalid metadata'),'unsafe identity omission visible');
});
await section('lifetime',async()=>{
 const transfer=new DataTransfer();transfer.items.add(new File([JSON.stringify(report()),' '.repeat(7*1024*1024)],'A.json'));
 $('#files').files=transfer.files;$('#files').dispatchEvent(new Event('change'));
 const b=report({public_session_id:'sess_B'});for(const e of b.timeline)e.session_id='sess_B';
 await select([b]);await wait();await wait();
 check(cards().length===1 && text().includes('sess_B') && !text().includes('sess_A'),'late A cannot overwrite B');
 $('#clear').click();check(cards().length===0 && $('#comparison').textContent==='' && $('#files').value==='','clear releases DOM/data/input');
 await select([report()]);check(cards().length===1,'reimport after clear');
 $('#files').files=transfer.files;$('#files').dispatchEvent(new Event('change'));$('#clear').click();await wait();await wait();check(cards().length===0,'clear fences pending read');
});
await section('passive',async()=>{
 const policy=$('meta[http-equiv="Content-Security-Policy"]').content;
 for(const directive of ["connect-src 'none'","media-src 'none'","object-src 'none'","form-action 'none'","base-uri 'none'"]) check(policy.includes(directive),'CSP '+directive);
 check(document.querySelectorAll('script[src],link[href],audio,video,iframe,form').length===0,'no external assets/audio/forms');check(!document.querySelector('button[data-business],a[download]'),'no business/export');check(performance.getEntriesByType('resource').length===0,'no subresources requested');
});
return output;
})()'''


class ArtifactBoundaryTests(unittest.TestCase):
    def test_resolved_paths_and_linked_escape(self):
        directory = owned_directory()
        allowed, outside = directory / 'allowed', directory / 'outside'
        allowed.mkdir()
        outside.mkdir()
        link = allowed / 'linked'
        environment = dict(os.environ, TEMP=str(directory), TMP=str(directory),
                           TMPDIR=str(directory), PYTHONDONTWRITEBYTECODE='1')
        try:
            self.assertEqual(resolve_inside(allowed, directory), allowed)
            with self.assertRaises(ValueError):
                resolve_inside(allowed / '..' / 'outside', allowed)
            subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(link), str(outside)],
                           check=True, capture_output=True, timeout=5, env=environment,
                           cwd=directory)
            self.assertTrue(link.is_junction())
            with self.assertRaises(ValueError):
                resolve_inside(link, allowed)
            with self.assertRaises(ValueError):
                remove_owned(directory)
        finally:
            if link.exists():
                if not link.is_junction() or link.resolve() != outside:
                    raise ValueError('unexpected link fixture identity; cleanup refused')
                link.rmdir()
            remove_owned(directory)


class DiagnosticViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        binding = json.loads((Path(os.environ['LOCALAPPDATA']) /
                              'Sophon/python-test-session.json').read_text(encoding='utf-8'))
        if not Path(sys.executable).samefile(binding['venv_python']):
            raise AssertionError('use exact registered windows-test executable')
        if sys.version_info[:2] != (3, 12) or sys.platform != 'win32':
            raise AssertionError('acceptance requires windows-test Python 3.12')
        cls.results = run_browser()

    def verify(self, category):
        result = self.results[category]
        self.assertGreater(result['checks'], 0, category + ' had no assertions')
        self.assertEqual(result['failures'], [], '\n'.join(result['failures']))

    def test_01_end_to_end_trace(self):
        self.verify('trace')

    def test_02_source_variants(self):
        self.verify('formats')

    def test_03_schema_and_target_gaps(self):
        self.verify('alignment')

    def test_04_negative_missing_divergent(self):
        self.verify('evidence')

    def test_05_duplicates_and_separate_sources(self):
        self.verify('duplicates')

    def test_06_truthful_timing_and_comparison(self):
        self.verify('timing')

    def test_07_input_and_render_bounds(self):
        self.verify('bounds')

    def test_08_import_lifetime(self):
        self.verify('lifetime')

    def test_09_passive_offline_page(self):
        self.verify('passive')
        source = PAGE.read_text(encoding='utf-8')
        for forbidden in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'fetch(',
                          'XMLHttpRequest', 'WebSocket(', 'EventSource(', 'sendBeacon(',
                          'localStorage', 'sessionStorage', 'indexedDB', 'getUserMedia',
                          'AudioContext', 'serviceWorker', 'import(', 'eval('):
            self.assertNotIn(forbidden, source)


if __name__ == '__main__':
    unittest.main()
