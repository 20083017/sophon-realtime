"""Opt-in source controls, not installed native/drain/device proof."""
from native_lifecycle_support import NativeCase, bindings


class NativeSpeechControlTests(NativeCase):
    async def test_default_off_has_no_control_capability(self):
        tag = self.case.tag()
        self.safe(hasattr(tag.plugin, '_speech_control'), 'v10_versioned_capability_boundary_required')
        code, receipt = tag.plugin._speech_control(tag.session)
        self.assertEqual(code, 404)
        self.assertEqual(receipt['status'], 'unsupported')

    async def test_claim_requires_actual_native_session_binding(self):
        tag = self.case.tag()
        self.safe(hasattr(tag.plugin, '_speech_control'), 'v10_native_session_binding_required')
        code, receipt = tag.plugin._speech_control(tag.session, {'op': 'claim'})
        self.assertNotEqual(code, 200)
        self.assertEqual(receipt['status'], 'unsupported')

    async def test_adapter_has_negotiated_not_legacy200_control_path(self):
        self.safe(getattr(bindings(), 'speech', None) is not None, 'v10_adapter_explicit_negotiation_required')
        self.assertTrue(callable(bindings().speech.adapter.speech_say))
        self.assertTrue(callable(bindings().speech.adapter.speech_control))

    async def test_new_http_parser_is_separate_and_bounded(self):
        self.safe(getattr(bindings(), 'speech', None) is not None, 'v10_bounded_new_http_parser_required')
        self.assertTrue(callable(bindings().speech.bridge._control_http))


import asyncio
import base64
import io
from email.message import Message
import json
from types import SimpleNamespace as NS
from native_lifecycle_support import (
    ADAPTER_METHODS, BRIDGE_METHODS, BUFFER_METHODS, CURRENT, Samples, inert,
)


class PCM(Samples):
    """Only sample counts; no audio contents, computation or model import."""
    def tobytes(self): return b''
    def copy(self): return PCM(self.size)
    def reshape(self, *shape): return self
    def __getitem__(self, key): return PCM(super().__getitem__(key).size)


NUMERICAL = NS(zeros=lambda n, dtype=None: PCM(n), float32='metadata',
               frombuffer=lambda *a, **k: PCM(0),
               asarray=lambda value, **k: PCM(value.size),
               concatenate=lambda values: PCM(sum(v.size for v in values)),
               empty=lambda n, dtype=None: PCM(n))


class Connection:
    def __init__(self): self.timeout = None; self.changes = []
    def gettimeout(self): return self.timeout
    def settimeout(self, value): self.timeout = value; self.changes.append(value)


class Handler:
    def __init__(self, key, method='GET', raw=b'', headers=None):
        self.path, self.command = '/bridge/'+key+'/speech-control', method
        self.rfile, self.connection = io.BytesIO(raw), Connection()
        self.headers = Message()
        for name, value in (headers if headers is not None else {'Content-Type': 'application/json', 'Content-Length': str(len(raw))}).items():
            self.headers[name] = value
        self.result = None
    def _send(self, code, obj): self.result = code, obj


class Content:
    def __init__(self, body): self.body = body
    async def readexactly(self, size):
        if len(self.body) < size: raise asyncio.IncompleteReadError(self.body, size)
        return self.body[:size]


class Response:
    def __init__(self, code, obj):
        self.status, self.content = code, Content(json.dumps(obj).encode())
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False


class HTTP:
    """External transport fake routes through the actual bridge parser/callback."""
    def __init__(self, bridge, key):
        self.bridge, self.key, self.calls, self.closed = bridge, key, [], 0
        self.override = None
    def request(self, method, url, *, json=None, timeout=None):
        if len(self.calls) >= 32: raise RuntimeError('transport fixture cap')
        self.calls.append(method)
        if self.override is not None: return Response(200, self.override)
        raw = globals()['json'].dumps(json).encode() if json is not None else b''
        handler = Handler(self.key, method, raw)
        self.bridge._control_http(handler)
        return Response(*handler.result)
    async def close(self): self.closed += 1


class ControlTests(NativeCase):
    def setUp(self):
        super().setUp()
        self.saved, self.adapters = [], []

    def setting(self, mapping, name, value):
        self.saved.append((mapping, name, name in mapping, mapping.get(name)))
        mapping[name] = value

    def native(self, key=None):
        tag = self.case.tag()
        speech = bindings().speech
        tag.plugin._bufs = {id(tag.buf): tag.buf}  # actual create_session_state identity, not legacy fixture alias
        for name in BUFFER_METHODS:
            setattr(tag.buf, name, getattr(speech.buffer, name).__get__(tag.buf))
        tag.plane._speech_terminal = set()
        tag.plugin.data_plane = tag.plane
        tag.buf.rem, tag.buf.pre, tag.buf.utt = PCM(0), bytearray(), bytearray()
        tag.buf.retry, tag.buf.need_bind = None, False
        tag.buf.check_inflight, tag.buf.decision = False, None
        tag.buf.frame_t, tag.buf.frame = 0.0, None
        tag.buf.spec_id = None
        tag.buf.max_pf, tag.buf.last_pb, tag.buf.t_sil = 0.0, 0.0, 1000.0
        tag.buf.pending_reply, tag.buf.resume_pending = False, False
        tag.buf.pc_hit, tag.buf.decision_ready = False, False
        for fn in (tag.plugin._speech_control, tag.plane.project, tag.buf._speech_append):
            self.setting(fn.__func__.__globals__, 'NATIVE_SPEECH_CONTROL_V1', True)
        self.setting(tag.plane._project_speech.__func__.__globals__, 'np', NUMERICAL)
        self.setting(tag.buf._speech_append.__func__.__globals__, 'np', NUMERICAL)
        self.setting(tag.buf._speech_append.__func__.__globals__, 'base64', base64)
        self.setting(tag.plugin._plan_append.__func__.__globals__, 'np', NUMERICAL)
        self.setting(tag.plugin._plan_append.__func__.__globals__, 'StructuredOutputsParams', lambda **kw: NS(**kw))
        if key is not None:
            tag.buf.bridge_key = key; tag.plugin._keys = {key: tag.buf}
        config = dict(native_speech_control={'version': 1, 'session_id': 'syn_control_session'},
                      bridge_key=tag.buf.bridge_key, tool_mode='client', lang='en')
        fence = NS(session_id='syn_native_session', turn_id=1)
        tag.plugin._speech_bind(tag.buf, config, fence)
        tag.config, tag.fence = config, fence
        tag.plane.encode_audio = lambda *args: 'SYNTHETIC_ENCODED_METADATA'
        return tag

    def command(self, tag, op, **values):
        sc = tag.buf.speech_control
        self.case.next_id += 1
        return dict(version=1, session_id=sc['session_id'], native_session_id=sc['native_session_id'],
                    control_id='syn_control_'+str(self.case.next_id), generation=sc['generation'],
                    current_owner=sc['owner'], op=op, **values)

    def control(self, tag, op, **values):
        command = self.command(tag, op, **values)
        return tag.plugin._speech_control(tag.buf.bridge_key, command)

    def claim(self, tag, owner='syn_owner'):
        code, receipt = self.control(tag, 'claim', owner=owner, lease_ms=30000)
        self.assertEqual(code, 200)
        self.assertEqual(receipt['status'], 'accepted')
        return receipt

    def plan(self, tag, rid='syn_request'):
        reservation = tag.buf._speech_append('syn_append', True)
        self.assertIsNotNone(reservation)
        payload = reservation.payload; reservation.commit()
        tag.plugin.plan_append(request_id=rid, fence=tag.fence, session_config=NS(), runtime_config=tag.config,
                               seq=1, turn_seq=1, payload=dict(payload, audio='AA=='), final=False, sampling_params=[NS()])
        return tag.plugin._reqs[rid]

    def projection(self, tag, text='SYNTHETIC_APPROVED', rid='syn_request', stage=0, finished=True, audio=None):
        mm = {'audio': audio, 'sr': 24000} if audio is not None else {}
        output = NS(request_id=rid, stage_id=stage, finished=finished,
                    outputs=[NS(text=text, multimodal_output=mm)], multimodal_output=mm)
        return list(tag.plane.project({'data_plane_outputs': [output]}, context={'turn_id': 1}))

    def adapter(self):
        scope = bindings().speech.adapter
        self.setting(scope.__init__.__globals__['os'].environ, 'SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1', '1')
        adapter = inert(scope, ADAPTER_METHODS)
        adapter.__init__('ws://syn.invalid', 'http://syn.invalid')
        tag = self.native(adapter.key)
        adapter._control_session = tag.buf.speech_control['session_id']
        adapter._native_session_id = tag.fence.session_id
        bridge = inert(bindings().speech.bridge, BRIDGE_METHODS)
        bridge.__init__(None, on_control=tag.plugin._speech_control)
        adapter._http = HTTP(bridge, adapter.key)
        self.adapters.append(adapter)
        return adapter, tag

    async def asyncTearDown(self):
        for adapter in self.adapters:
            await adapter.close()
        await super().asyncTearDown()

    def tearDown(self):
        for mapping, name, existed, value in reversed(self.saved):
            if existed: mapping[name] = value
            else: mapping.pop(name, None)
        super().tearDown()

    async def test_capabilities_match_exact_config_and_native_fence(self):
        tag = self.native()
        code, cap = tag.plugin._speech_control(tag.session)
        self.assertEqual(code, 200)
        self.assertEqual((cap['version'], cap['session_id'], cap['native_session_id'], cap['bridge_key']),
                         (1, 'syn_control_session', 'syn_native_session', tag.session))
        self.assertEqual(cap['native_stop'], 'unverified')
        self.assertEqual(cap['native_drain'], 'unsupported')

    async def test_binding_requires_fence_and_rejects_rebinding(self):
        tag = self.native()
        with self.assertRaises(ValueError): tag.plugin._speech_bind(tag.buf, tag.config, None)
        config = dict(tag.config, native_speech_control={'version': 1, 'session_id': 'syn_foreign'})
        with self.assertRaises(ValueError): tag.plugin._speech_bind(tag.buf, config, tag.fence)

    async def test_control_rejects_foreign_identity_version_and_fields(self):
        tag = self.native()
        for field, value in [('session_id', 'syn_foreign'), ('native_session_id', 'syn_other'),
                             ('version', True), ('version', 2), ('control_id', '；'), ('extra', 1)]:
            command = self.command(tag, 'claim', owner='syn_owner', lease_ms=30000)
            command[field] = value
            self.assertNotEqual(tag.plugin._speech_control(tag.session, command)[0], 200)
        self.assertIsNone(tag.buf.speech_control['owner'])

    async def test_lease_type_and_bounds_fail_closed(self):
        tag = self.native()
        for lease in [True, 0, 999, 30001, 1.0, '30000']:
            self.assertNotEqual(self.control(tag, 'claim', owner='syn_owner', lease_ms=lease)[0], 200)
        self.assertEqual(tag.buf.speech_control['generation'], 0)

    async def test_generation_and_current_owner_are_compare_and_swap(self):
        tag = self.native(); old = self.command(tag, 'claim', owner='syn_owner', lease_ms=30000)
        self.claim(tag)
        self.assertEqual(tag.plugin._speech_control(tag.session, old)[0], 409)
        command = self.command(tag, 'release'); command['current_owner'] = 'syn_foreign'
        self.assertEqual(tag.plugin._speech_control(tag.session, command)[0], 409)
        self.assertEqual(tag.buf.speech_control['owner'], 'syn_owner')

    async def test_identical_control_replays_without_second_generation(self):
        tag = self.native(); command = self.command(tag, 'claim', owner='syn_owner', lease_ms=30000)
        first = tag.plugin._speech_control(tag.session, command)[1]
        second = tag.plugin._speech_control(tag.session, dict(command))[1]
        self.assertTrue(second['replayed'])
        self.assertEqual(first['generation'], second['generation'])
        self.assertEqual(tag.buf.speech_control['generation'], 1)

    async def test_conflicting_control_id_cannot_replace_owner(self):
        tag = self.native(); command = self.command(tag, 'claim', owner='syn_owner', lease_ms=30000)
        tag.plugin._speech_control(tag.session, command)
        self.assertEqual(tag.plugin._speech_control(tag.session, dict(command, owner='syn_foreign'))[0], 409)
        self.assertEqual(tag.buf.speech_control['owner'], 'syn_owner')

    async def test_idempotency_capacity_never_evicts_old_control(self):
        tag = self.native(); self.claim(tag)
        sc = tag.buf.speech_control; first = next(iter(sc['receipts'].values()))
        for n in range(127): sc['receipts']['syn_seed_'+str(n)] = first
        self.assertEqual(self.control(tag, 'release')[0], 429)
        self.assertEqual(len(sc['receipts']), 128)
        self.assertEqual(sc['owner'], 'syn_owner')

    async def test_say_one_queue_slot_replay_and_conflict(self):
        tag = self.native(); self.claim(tag)
        command = self.command(tag, 'say', text='SYNTHETIC_APPROVED')
        self.assertEqual(tag.plugin._speech_control(tag.session, command)[0], 200)
        self.assertEqual(tag.plugin._speech_control(tag.session, command)[0], 200)
        self.assertEqual(self.control(tag, 'say', text='SYNTHETIC_OTHER')[0], 409)
        self.assertEqual(tag.buf.speech_control['pending']['text'], 'SYNTHETIC_APPROVED')

    async def test_say_rejects_empty_large_and_nonstring(self):
        tag = self.native(); self.claim(tag)
        for text in ['', ' ', None, 5, 'x'*2049]:
            self.assertNotEqual(self.control(tag, 'say', text=text)[0], 200)
        self.assertIsNone(tag.buf.speech_control['pending'])

    async def test_actual_append_waits_for_listening_and_preserves_input(self):
        tag = self.native(); self.claim(tag); self.control(tag, 'say', text='SYNTHETIC_APPROVED')
        tag.buf.speech_ms = 200; tag.buf.utt.extend(b'synthetic')
        self.assertIsNone(tag.buf._speech_append('syn_op', True))
        self.assertEqual(tag.buf.utt, b'synthetic')
        tag.buf.speech_ms = 0
        self.assertIsNone(tag.buf._speech_append('syn_op', False))
        reservation = tag.buf._speech_append('syn_op', True)
        self.assertEqual(reservation.payload['say'], 'SYNTHETIC_APPROVED')
        self.assertEqual(reservation.payload['speech_control']['owner'], 'syn_owner')
        self.assertIsNone(tag.buf.speech_control['pending'])
        reservation.commit()

    async def test_prepare_append_and_commit_suppress_auto_under_lease(self):
        tag = self.native(); self.claim(tag)
        tag.buf.tool_followup = True
        payload = {'format': 'pcm_f32le', 'sample_rate_hz': 16000, 'audio': ''}
        self.assertIsNone(tag.buf.prepare_append(payload, operation_id='syn_op', chunk_period_ms=100, allow_emit=True))
        reservation = tag.buf.prepare_commit(operation_id='syn_commit', chunk_period_ms=100)
        self.assertIsNone(reservation.payload)
        reservation.commit()
        self.assertTrue(tag.buf.tool_followup)

    async def test_owner_plan_projection_and_history_are_projected_not_heard(self):
        tag = self.native(); self.claim(tag); self.control(tag, 'say', text='SYNTHETIC_APPROVED')
        self.plan(tag)
        self.assertEqual(self.projection(tag)[0]['text'], 'SYNTHETIC_APPROVED')
        event = self.projection(tag, '', stage=2, audio=PCM(2400))[0]
        self.assertTrue(event['audio_data'])
        self.assertEqual(tag.buf.history[-1]['speech_source'], 'projected_not_heard')
        self.assertIsNone(tag.buf.last_play)
        self.assertIsNone(tag.buf.history[-1]['a_audio'])

    async def test_replacement_fences_old_request_and_preserves_business_receipts(self):
        tag = self.native(); self.claim(tag); self.control(tag, 'say', text='SYNTHETIC_APPROVED')
        info = self.plan(tag)
        tag.buf.call_state['syn_call'] = {'output': 'SYNTHETIC_RECEIPT'}
        self.claim(tag, 'syn_replacement')
        self.assertEqual(self.projection(tag), [])
        self.assertTrue(info['speech_fenced'])
        self.assertEqual(tag.buf.call_state['syn_call']['output'], 'SYNTHETIC_RECEIPT')
        self.assertEqual(tag.buf.history, [])

    async def test_cancel_fences_but_never_claims_native_or_device_drain(self):
        tag = self.native(); self.claim(tag); self.control(tag, 'say', text='SYNTHETIC_APPROVED'); self.plan(tag)
        code, receipt = self.control(tag, 'cancel', target_rid='syn_request')
        self.assertEqual((code, receipt['status']), (200, 'fenced'))
        self.assertEqual((receipt['native_stop'], receipt['native_drain'], receipt['device_playback']),
                         ('unsupported', 'unsupported', 'unknown'))
        self.assertEqual(self.projection(tag), [])

    async def test_truncate_position_is_client_claimed_not_history_ack(self):
        tag = self.native(); self.claim(tag); self.control(tag, 'say', text='SYNTHETIC_APPROVED'); self.plan(tag)
        receipt = self.control(tag, 'truncate', target_rid='syn_request', audio_end_ms=120, content_index=0)[1]
        self.assertEqual((receipt['status'], receipt['history'], receipt['position_source']),
                         ('fenced', 'unsupported', 'client_claimed'))
        self.assertEqual(tag.buf.history, [])

    async def test_truncate_bad_position_or_foreign_target_has_no_fence_effect(self):
        tag = self.native(); self.claim(tag)
        for values in [dict(audio_end_ms=True, content_index=0), dict(audio_end_ms=-1, content_index=0),
                       dict(audio_end_ms=1, content_index=True), dict(audio_end_ms=1, content_index=1)]:
            self.assertNotEqual(self.control(tag, 'truncate', target_rid=None, **values)[0], 200)
        self.assertEqual(self.control(tag, 'cancel', target_rid='syn_foreign')[0], 409)
        self.assertFalse(tag.buf.speech_control['fenced'])

    async def test_expiry_recovers_future_policy_without_reviving_old_queue(self):
        tag = self.native()
        targets = []
        class Thread:
            def __init__(self, *, target, **kwargs): targets.append(target)
            def start(self): pass
        env = tag.buf._start_check.__func__.__globals__
        self.setting(env, 'threading', NS(Thread=Thread))
        self.setting(env, 'turn_prob_http', lambda *args: (1.0, 0.0))
        tag.buf.pending_reply = True; tag.buf.resume_pending = True
        tag.buf.decision = (True, 1000.0)
        tag.buf._start_check(0.5, 1)
        self.claim(tag)
        self.safe(not tag.buf.pending_reply and not tag.buf.resume_pending and tag.buf.decision is None,
                  'v10_lease_fences_queued_automatic_decisions')
        self.control(tag, 'say', text='SYNTHETIC_APPROVED')
        self.case.clock.advance(31)
        with tag.buf.lock: self.assertFalse(tag.buf._speech_expire())
        sc = tag.buf.speech_control
        self.assertIsNone(sc['owner']); self.assertIsNone(sc['pending'])
        targets[0]()
        stale_check = dict(buf=tag.buf, speech_generation=0)
        tag.plugin._finish_check('syn_old_check', stale_check)
        self.assertTrue(stale_check['done'])
        self.assertIsNone(tag.buf.decision)
        self.safe(not tag.buf.pending_reply, 'v10_late_turn_check_cannot_cross_lease_generation')
        tag.buf._start_check(0.5, 1); targets[1]()
        self.assertTrue(tag.buf.pending_reply)  # fresh future policy still works
        self.claim(tag, 'syn_next_owner')
        self.assertEqual(sc['owner'], 'syn_next_owner')

    async def test_barge_in_fences_utterance_without_disabling_listening(self):
        tag = self.native(); self.claim(tag); self.control(tag, 'say', text='SYNTHETIC_APPROVED'); self.plan(tag)
        tag.buf.utt.extend(b'synthetic_user')
        with tag.buf.lock: self.assertTrue(tag.buf._speech_expire(barge_in=True))
        self.assertEqual(self.projection(tag), [])
        self.assertEqual(tag.buf.utt, b'synthetic_user')
        self.assertIsNotNone(tag.buf.speech_control['owner'])
        self.claim(tag, 'syn_recovery')

    async def test_close_is_exact_session_idempotent_and_keeps_factual_receipt(self):
        tag = self.native(); self.claim(tag)
        tag.buf.call_state['syn_call'] = {'output': 'SYNTHETIC_RECEIPT'}
        tag.plugin._speech_close('syn_foreign')
        self.assertIsNotNone(tag.buf.speech_control)
        tag.plane.close_session(tag.fence.session_id)
        tag.plane.close_session(tag.fence.session_id)
        self.assertIsNone(tag.buf.speech_control)
        self.assertNotIn(tag.session, tag.plugin._keys)
        self.assertEqual(tag.buf.call_state['syn_call']['output'], 'SYNTHETIC_RECEIPT')

    async def test_http_off_is_404_without_reading_body(self):
        bridge = inert(bindings().speech.bridge, BRIDGE_METHODS); bridge.__init__(None)
        handler = Handler('syn_key', 'POST', b'bad')
        bridge._control_http(handler)
        self.assertEqual(handler.result[0], 404)
        self.assertEqual(handler.rfile.tell(), 0)

    async def test_http_legacy_paths_are_not_reparsed(self):
        bridge = inert(bindings().speech.bridge, BRIDGE_METHODS); bridge.__init__(None)
        handler = Handler('syn_key', 'POST', b'bad'); handler.path = '/bridge/syn_key/say'
        self.assertFalse(bridge._control_http(handler))
        self.assertIsNone(handler.result)
        self.assertEqual(handler.rfile.tell(), 0)

    async def test_http_explicit_capabilities_and_timeout_restored(self):
        adapter, tag = self.adapter()
        handler = Handler(adapter.key)
        adapter._http.bridge._control_http(handler)
        self.assertEqual(handler.result[0], 200)
        raw = json.dumps(self.command(tag, 'claim', owner='syn_owner', lease_ms=30000)).encode()
        handler = Handler(adapter.key, 'POST', raw)
        adapter._http.bridge._control_http(handler)
        self.assertEqual(handler.result[0], 200)
        self.assertEqual(handler.connection.changes, [2.0, None])

    async def test_http_rejects_large_without_body_read(self):
        adapter, tag = self.adapter()
        handler = Handler(adapter.key, 'POST', headers={'Content-Type': 'application/json', 'Content-Length': '4097'})
        adapter._http.bridge._control_http(handler)
        self.assertEqual(handler.result[0], 413)
        self.assertEqual(handler.rfile.tell(), 0)

    async def test_http_rejects_invalid_length_type_and_transfer_encoding(self):
        adapter, tag = self.adapter()
        for headers in [{'Content-Length': '-1', 'Content-Type': 'application/json'},
                        {'Content-Length': '５', 'Content-Type': 'application/json'},
                        {'Content-Length': '2', 'Content-Type': 'text/plain'},
                        {'Content-Length': '2', 'Content-Type': 'application/json', 'Transfer-Encoding': 'chunked'}]:
            handler = Handler(adapter.key, 'POST', b'{}', headers)
            adapter._http.bridge._control_http(handler)
            self.assertEqual(handler.result[0], 400)
            self.assertEqual(handler.rfile.tell(), 0)

    async def test_http_rejects_duplicate_fields_and_nonfinite(self):
        adapter, tag = self.adapter()
        for raw in [b'{"op":"claim","op":"say"}', b'{"n":NaN}', b'{"n":Infinity}']:
            handler = Handler(adapter.key, 'POST', raw)
            adapter._http.bridge._control_http(handler)
            self.assertEqual(handler.result[0], 400)
        self.assertIsNone(tag.buf.speech_control['owner'])

    async def test_http_rejects_nonobject_invalid_utf8_and_short_body(self):
        adapter, tag = self.adapter()
        for raw in [b'[]', b'null', b'\xff', b'{']:
            handler = Handler(adapter.key, 'POST', raw)
            adapter._http.bridge._control_http(handler)
            self.assertEqual(handler.result[0], 400)
        handler = Handler(adapter.key, 'POST', b'{}', {'Content-Type': 'application/json', 'Content-Length': '3'})
        adapter._http.bridge._control_http(handler)
        self.assertEqual(handler.result[0], 400)

    async def test_http_read_timeout_is_bounded_and_no_callback(self):
        adapter, tag = self.adapter()
        handler = Handler(adapter.key, 'POST', b'{}')
        class TimedOut:
            def read1(self, size): raise TimeoutError('synthetic timeout')
        handler.rfile = TimedOut()
        adapter._http.bridge._control_http(handler)
        self.assertEqual(handler.result[0], 408)
        self.assertEqual(handler.connection.changes, [2.0, None])
        self.assertIsNone(tag.buf.speech_control['owner'])
        clock = self.case.clock
        class SlowBytes:
            def read1(self, size):
                clock.advance(1.1); return b'x'
        handler = Handler(adapter.key, 'POST', b'xxx'); handler.rfile = SlowBytes()
        adapter._http.bridge._control_http(handler)
        self.assertEqual(handler.result[0], 408)
        self.assertIsNone(handler.connection.timeout)
        self.assertIsNone(tag.buf.speech_control['owner'])

    async def test_http_key_and_query_cannot_enable_control(self):
        adapter, tag = self.adapter()
        for path in ['/bridge/；/speech-control', '/bridge/'+adapter.key+'/speech-control?enable=1']:
            handler = Handler(adapter.key); handler.path = path
            adapter._http.bridge._control_http(handler)
            self.assertEqual(handler.result[0], 404)

    async def test_owner_scoped_identity_same_info_once_distinct_info_independent(self):
        from test_native_tool_lifecycle import CALL
        tag = self.case.tag()
        first, second = {'buf': tag.buf, 'raw': CALL}, {'buf': tag.buf, 'raw': CALL}
        tag.plugin._announce(first); tag.plugin._announce(first); tag.plugin._announce(second)
        self.assertEqual(len(tag.plugin.bridge.events), 2)
        self.assertNotEqual(first['calls'][0]['id'], second['calls'][0]['id'])
        self.assertEqual(first['calls'][0]['arguments'], second['calls'][0]['arguments'])

    async def test_adapter_off_has_zero_negotiation_and_control_requests(self):
        scope = bindings().speech.adapter
        adapter = inert(scope, ADAPTER_METHODS); adapter.__init__('ws://syn.invalid', 'http://syn.invalid')
        self.adapters.append(adapter)
        self.assertFalse(adapter._speech_enabled)
        self.assertEqual((await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner'))['status'], 'unsupported')
        self.assertIsNone(adapter._http)
        self.assertIsNone(adapter._control_lock)
        self.assertIsNone(adapter._controls)

    async def test_adapter_legacy200_never_causes_speculative_post(self):
        adapter, tag = self.adapter(); adapter._http.override = {'ok': True}
        receipt = await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner')
        self.assertEqual(receipt['status'], 'unsupported')
        self.assertEqual(adapter._http.calls, ['GET'])
        self.assertIsNone(tag.buf.speech_control['owner'])

    async def test_adapter_unknown_native_session_has_zero_requests(self):
        adapter, tag = self.adapter(); adapter._native_session_id = None
        self.assertEqual((await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner'))['status'], 'unsupported')
        self.assertEqual(adapter._http.calls, [])

    async def test_adapter_rejects_foreign_version_session_and_bridge_capability(self):
        adapter, tag = self.adapter()
        base = tag.plugin._speech_control(adapter.key)[1]
        for field, value in [('version', 2), ('session_id', 'syn_foreign'), ('native_session_id', 'syn_other'),
                             ('bridge_key', 'syn_foreign'), ('projection_fencing', False)]:
            adapter._http.override = dict(base, **{field: value})
            self.assertIsNone(await adapter._speech_capabilities())
        self.assertNotIn('POST', adapter._http.calls)

    async def test_adapter_actual_claim_say_acceptance_is_not_drained(self):
        adapter, tag = self.adapter()
        receipt = await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner')
        self.assertEqual(receipt['status'], 'accepted')
        self.assertEqual(receipt['native_drain'], 'unsupported')
        self.assertEqual(receipt['device_playback'], 'unknown')
        self.assertEqual(adapter._http.calls[:3], ['GET', 'POST', 'POST'])
        self.assertEqual(tag.buf.speech_control['pending']['text'], 'SYNTHETIC_APPROVED')

    async def test_adapter_exact_request_owner_generation_gate_and_old_rid(self):
        adapter, tag = self.adapter()
        await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner'); self.plan(tag)
        event = await adapter._speech_event({'t': 'text', 'rid': 'syn_request', 'delta': 'SYNTHETIC_APPROVED'})
        self.assertEqual((event['speech_owner'], event['speech_generation']), ('syn_owner', 1))
        self.assertIsNone(await adapter._speech_event({'t': 'text', 'rid': 'syn_foreign'}))
        await adapter.speech_say('SYNTHETIC_OTHER', 'syn_replacement')
        self.assertIsNone(await adapter._speech_event({'t': 'text', 'rid': 'syn_request'}))

    async def test_adapter_cancel_and_truncate_have_honest_fencing_receipts(self):
        adapter, tag = self.adapter()
        await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner'); self.plan(tag)
        receipt = await adapter.speech_control('truncate', 'syn_owner', target_rid='syn_request', audio_end_ms=0)
        self.assertEqual((receipt['status'], receipt['position_source']), ('fenced', 'client_claimed'))
        self.assertEqual(receipt['history'], 'unsupported')
        self.assertEqual(self.projection(tag), [])
        self.assertEqual((await adapter.speech_control('cancel', 'syn_foreign'))['status'], 'unsupported')

    async def test_adapter_output_registry_capacity_does_not_evict(self):
        adapter, tag = self.adapter()
        await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner'); self.plan(tag)
        adapter._speech_rids.update({'syn_old_'+str(n): (0, None) for n in range(256)})
        self.assertIsNone(await adapter._speech_event({'t': 'text', 'rid': 'syn_request'}))
        self.assertEqual(len(adapter._speech_rids), 256)

    async def test_adapter_close_drains_receive_control_acks_and_http_once(self):
        adapter, tag = self.adapter()
        await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner')
        gate, entered = asyncio.Event(), asyncio.Event()
        async def external_wait():
            entered.set(); await gate.wait()
        task = self.case.spawn(external_wait()); adapter._tasks.append(task)
        await self.case.barrier(entered)
        ack = self.case.future(); adapter._acks['syn_ack'] = ack
        await asyncio.gather(adapter.close(), adapter.close())
        self.assertTrue(task.done()); self.assertTrue(ack.cancelled())
        self.assertEqual(adapter._http.closed, 1)
        self.assertIsNone(tag.buf.speech_control['owner'])
        self.assertEqual(adapter._controls, set())
        self.assertEqual(adapter._acks, {})
        bad, _ = self.adapter()
        close_resource = bad._http.close
        async def closed_with_error():
            await close_resource()
            raise OSError('synthetic close receipt unavailable')
        bad._http.close = closed_with_error
        with self.assertRaises(OSError): await bad.close()
        with self.assertRaises(RuntimeError): await bad.close()
        self.assertEqual(bad._http.closed, 1)
        self.assertIsNotNone(bad._close_failure)
        self.adapters.remove(bad)  # external fake is already closed; expected failure stays asserted

    async def test_adapter_control_payload_bounds_and_types_precede_io(self):
        adapter, tag = self.adapter()
        for text, owner in [('x'*2049, 'syn_owner'), ('SYNTHETIC', '；'), (None, 'syn_owner')]:
            self.assertEqual((await adapter.speech_say(text, owner))['status'], 'unsupported')
        self.assertEqual((await adapter.speech_control('truncate', 'syn_owner', audio_end_ms=True))['status'], 'unsupported')
        self.assertEqual(adapter._http.calls, [])

    def realtime(self):
        from native_lifecycle_support import MemoryQueue
        adapter, tag = self.adapter()
        self.setting(bindings().realtime.__init__.__globals__['os'].environ, 'SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1', '1')
        session = self.case.realtime()
        session.engine = adapter
        adapter.q = MemoryQueue(self.case, session.ws.session)
        return session, tag

    async def pump(self, session, event):
        queue = session.engine.q
        if not getattr(session, '_synthetic_pump_started', False):
            self.case.spawn(session._engine_events())
            session._synthetic_pump_started = True
            await self.case.barrier(queue.idle)
        queue.idle.clear()
        await queue.put(event)
        await self.case.barrier(queue.idle)

    async def test_public_say_uses_versioned_native_control_without_audio_hold(self):
        session, tag = self.realtime()
        await session._say({'response': {'say': 'SYNTHETIC_APPROVED'}})
        response = session.resp
        self.assertEqual(response['native_control']['status'], 'accepted')
        self.assertIsNone(session.hold)
        self.assertEqual(session.held, [])
        self.plan(tag)
        event = await session.engine._speech_event({'t': 'text', 'rid': 'syn_request', 'delta': 'SYNTHETIC_APPROVED'})
        await self.pump(session, event)
        self.assertEqual(response['text'], 'SYNTHETIC_APPROVED')
        self.assertEqual(response['erid'], 'syn_request')

    async def test_public_noninterruptible_v1_rejected_without_holding_microphone(self):
        session, tag = self.realtime()
        await session._say({'response': {'say': 'SYNTHETIC_APPROVED', 'interruptible': False}})
        self.assertIsNone(session.hold)
        self.assertIsNone(session.resp)
        self.assertEqual(session.engine._http.calls, [])
        self.assertEqual(session.ws.events[-1]['error']['code'], 'unsupported')

    async def test_public_cancel_fences_and_reports_unsupported_native_stop(self):
        session, tag = self.realtime()
        await session._say({'response': {'say': 'SYNTHETIC_APPROVED'}})
        response = session.resp; self.plan(tag)
        await session.on_event({'type': 'response.cancel'})
        self.assertTrue(response['done']); self.assertTrue(response['speech_fenced'])
        self.assertEqual(response['native_control']['status'], 'fenced')
        self.assertEqual(response['native_control']['native_stop'], 'unsupported')
        self.assertEqual(session.ws.events[-1]['error']['code'], 'unsupported')
        self.assertEqual(self.projection(tag), [])

    async def test_public_truncate_has_no_fake_truncated_ack_or_elapsed_history(self):
        session, tag = self.realtime()
        await session._say({'response': {'say': 'SYNTHETIC_APPROVED'}})
        response = session.resp; self.plan(tag)
        await session.on_event({'type': 'conversation.item.truncate', 'item_id': response['item_id'], 'audio_end_ms': 120})
        self.assertFalse(any(e['type'] == 'conversation.item.truncated' for e in session.ws.events))
        self.assertEqual(response['native_control']['position_source'], 'client_claimed')
        self.assertEqual(response['native_control']['history'], 'unsupported')
        self.assertEqual(tag.buf.history, [])

    async def test_public_foreign_target_and_bad_position_do_not_fence(self):
        session, tag = self.realtime()
        await session._say({'response': {'say': 'SYNTHETIC_APPROVED'}})
        response = session.resp
        await session.on_event({'type': 'response.cancel', 'response_id': 'syn_foreign'})
        await session.on_event({'type': 'conversation.item.truncate', 'item_id': response['item_id'], 'audio_end_ms': True})
        self.assertFalse(response['done']); self.assertFalse(response.get('speech_fenced', False))
        self.assertEqual(tag.buf.speech_control['generation'], 1)

    async def test_public_old_rid_and_generation_cannot_bind_replacement_response(self):
        session, tag = self.realtime()
        await session._say({'response': {'say': 'SYNTHETIC_APPROVED'}})
        old = session.resp; self.plan(tag)
        old_event = await session.engine._speech_event({'t': 'text', 'rid': 'syn_request', 'delta': 'SYNTHETIC_OLD'})
        await session._say({'response': {'say': 'SYNTHETIC_OTHER'}})
        current = session.resp
        await self.pump(session, old_event)
        self.assertTrue(old['done'])
        self.assertEqual(current['text'], '')
        self.assertIsNone(current['erid'])

    async def test_public_missing_owner_metadata_fails_closed_not_say_binding(self):
        session, tag = self.realtime()
        await session._say({'response': {'say': 'SYNTHETIC_APPROVED'}})
        response = session.resp
        await self.pump(session, {'t': 'text', 'rid': 'syn_unknown', 'delta': 'SYNTHETIC_BAD'})
        self.assertEqual(response['text'], '')
        self.assertIsNone(response['erid'])

    async def test_public_unsupported_negotiation_does_not_fallback_to_legacy_say(self):
        session, tag = self.realtime(); session.engine._http.override = {'ok': True}
        await session._say({'response': {'say': 'SYNTHETIC_APPROVED'}})
        self.assertIsNone(session.resp)
        self.assertEqual(session.engine._http.calls, ['GET'])
        self.assertEqual(session.ws.events[-1]['error']['code'], 'unsupported')
        self.assertEqual(tag.buf.say_q, [])

    async def test_delayed_prelease_append_cannot_revive_after_release(self):
        tag = self.native()
        reservation = tag.buf._res('syn_old_append', {'audio': 'AA==', 'sophon_kind': 'reply', 'sophon_buf': id(tag.buf)})
        old_payload = dict(reservation.payload)
        reservation.commit()
        self.claim(tag); self.control(tag, 'release')
        with self.assertRaises(ValueError):
            tag.plugin.plan_append(request_id='syn_late', fence=tag.fence, session_config=NS(),
                runtime_config=tag.config, seq=1, turn_seq=1, payload=old_payload, final=False, sampling_params=[NS()])
        self.assertNotIn('syn_late', tag.plugin._reqs)

    async def test_close_tombstone_blocks_late_native_output_and_alias(self):
        tag = self.native(); self.claim(tag); self.control(tag, 'say', text='SYNTHETIC_APPROVED'); self.plan(tag)
        tag.plane.close_session(tag.fence.session_id)
        self.assertEqual(self.projection(tag), [])
        self.assertEqual(self.projection(tag, rid='syn_request.stage2'), [])
        self.assertEqual(len(tag.plane._speech_terminal), 1)
        self.assertEqual(tag.plugin._bufs, {})

    async def test_fence_retains_already_published_call_and_result_exactly_once(self):
        from test_native_tool_lifecycle import CALL
        tag = self.native()
        info = dict(kind='reply', buf=tag.buf, raw=CALL, a_text='', a_audio=[], held=[],
                    speech_generation=0, speech_owner=None, released=True, spec=False)
        tag.plugin._reqs['syn_business'] = info
        tag.plugin._announce(info)
        call_id = info['calls'][0]['id']
        self.claim(tag)
        self.assertIn(call_id, tag.buf.call_entry)
        self.assertTrue(tag.plugin._bridge_result(tag.session, call_id, 'SYNTHETIC_RECEIPT', False))
        self.assertTrue(tag.plugin._bridge_result(tag.session, call_id, 'SYNTHETIC_RECEIPT', False))
        self.assertEqual(len(tag.buf.call_entry[call_id]['chain']), 1)
        self.assertEqual(len(tag.plugin.bridge.events), 1)
        self.assertEqual(tag.buf.call_state[call_id]['output'], 'SYNTHETIC_RECEIPT')

    async def test_surrogate_text_fails_closed_in_native_and_adapter(self):
        adapter, tag = self.adapter(); self.claim(tag)
        self.assertEqual(self.control(tag, 'say', text='\ud800')[0], 400)
        self.assertEqual((await adapter.speech_say('\ud800', 'syn_owner'))['status'], 'unsupported')
        self.assertIsNone(tag.buf.speech_control['pending'])
        self.assertEqual(adapter._http.calls, [])

    async def test_public_surrogate_text_reports_error_without_control_io(self):
        session, tag = self.realtime()
        await session._say({'response': {'say': '\ud800'}})
        self.assertEqual(session.ws.events[-1]['error']['code'], 'unsupported')
        self.assertEqual(session.engine._http.calls, [])
        self.assertIsNone(session.hold)

    async def test_public_fence_precedes_blocked_external_control_ack(self):
        session, tag = self.realtime()
        await session._say({'response': {'say': 'SYNTHETIC_APPROVED'}})
        response = session.resp; self.plan(tag)
        entered, release = asyncio.Event(), asyncio.Event()
        original = session.engine._http.request
        class Blocked(Response):
            async def __aenter__(self):
                entered.set(); await release.wait(); return self
        def request(method, url, **kwargs):
            result = original(method, url, **kwargs)
            if method == 'GET':
                result.__class__ = Blocked
            return result
        session.engine._http.request = request
        task = self.case.spawn(session.on_event({'type': 'response.cancel'}))
        await self.case.barrier(entered)
        self.assertTrue(response['speech_fenced'])
        self.assertFalse(response['done'])
        self.assertIsNone(session._native_responses.get(response.get('erid')))
        release.set(); await task
        self.assertTrue(response['done'])

    async def test_http_duplicate_content_length_is_rejected_before_read(self):
        adapter, tag = self.adapter()
        handler = Handler(adapter.key, 'POST', b'{}')
        handler.headers['Content-Length'] = '2'
        adapter._http.bridge._control_http(handler)
        self.assertEqual(handler.result[0], 400)
        self.assertEqual(handler.rfile.tell(), 0)
        self.assertTrue(handler.close_connection)

    async def test_native_retirement_capacity_fails_closed_without_eviction(self):
        tag = self.native()
        tag.plane._speech_terminal.update('syn_closed_'+str(n) for n in range(256))
        self.assertEqual(self.control(tag, 'claim', owner='syn_owner', lease_ms=30000)[0], 429)
        self.assertIsNone(tag.buf.speech_control['owner'])
        self.assertEqual(len(tag.plane._speech_terminal), 256)

    async def test_actual_adapter_start_receive_and_close_use_exact_native_binding(self):
        adapter, tag = self.adapter()
        http = adapter._http
        poll_entered = asyncio.Event()
        class Poll:
            async def __aenter__(self):
                poll_entered.set(); await asyncio.Event().wait()
            async def __aexit__(self, *args): return False
        http.get = lambda *a, **kw: Poll()
        class Socket:
            def __init__(self): self.events = asyncio.Queue(); self.sent = []; self.closed = 0
            async def send(self, raw): self.sent.append(json.loads(raw))
            async def recv(self): return await self.events.get()
            def __aiter__(self): return self
            async def __anext__(self): return await self.events.get()
            async def close(self): self.closed += 1
        socket = Socket()
        socket.events.put_nowait(json.dumps({'type': 'session.created', 'session': {'id': tag.fence.session_id}}))
        async def connect(*args, **kwargs): return socket
        env = adapter.start.__func__.__globals__
        self.setting(env['websockets'].__dict__, 'connect', connect)
        self.setting(env['aiohttp'].__dict__, 'ClientSession', lambda: http)
        await adapter.start(instructions='', voice='synthetic', lang='en', tools=[], history=[])
        self.assertEqual(socket.sent[0]['session']['extra_body']['native_speech_control'],
                         {'version': 1, 'session_id': adapter._control_session})
        self.assertEqual(adapter._native_session_id, tag.fence.session_id)
        await self.case.barrier(poll_entered)
        await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner'); self.plan(tag)
        socket.events.put_nowait(json.dumps({'type': 'response.output_text.delta', 'response_id': 'syn_request', 'delta': 'SYNTHETIC_APPROVED'}))
        event = await asyncio.wait_for(adapter.q.get(), 3)
        self.assertEqual((event['speech_owner'], event['speech_generation'], event['rid']), ('syn_owner', 1, 'syn_request'))
        tasks = list(adapter._tasks)
        await adapter.close()
        self.assertTrue(all(task.done() for task in tasks))
        self.assertEqual((http.closed, socket.closed), (1, 1))

    async def test_gateway_on_native_off_never_enables_or_posts_controls(self):
        adapter, tag = self.adapter()
        self.setting(tag.plugin._speech_control.__func__.__globals__, 'NATIVE_SPEECH_CONTROL_V1', False)
        receipt = await adapter.speech_say('SYNTHETIC_APPROVED', 'syn_owner')
        self.assertEqual(receipt['status'], 'unsupported')
        self.assertEqual(adapter._http.calls, ['GET'])
        self.assertIsNone(tag.buf.speech_control['owner'])
