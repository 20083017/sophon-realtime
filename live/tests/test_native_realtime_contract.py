"""Source-bound Realtime/Live witnesses; no listeners, model or ASR imports."""
import asyncio
import json

from native_lifecycle_support import NativeCase, Samples, bindings

QUERY = 'My fictional vehicle is a blue comet.'
CORRECTION = 'Correction: my fictional vehicle is a green kite.'
TASK = 'Inspect the fictional warranty record.'


def call(name='lookup', args=None, cid='syn_call1'):
    return {'t': 'tool_call', 'name': name, 'call_id': cid,
            'arguments': {'vehicle': 'comet'} if args is None else args}


def output(cid, text='SYNTHETIC_RECEIPT'):
    return {'type': 'conversation.item.create',
            'item': {'type': 'function_call_output', 'call_id': cid, 'output': text}}


async def pump(test, session, *events):
    for event in events:
        session.engine.q.put_nowait(event)
    task = test.case.spawn(session._engine_events())
    await test.case.barrier(session.engine.q.received)
    return task


class NativeRealtimeContractTests(NativeCase):
    async def test_H08_first_forbidden_name_is_rejected(self):
        s = self.case.realtime()
        self.assertTrue(await s._guard(call(name='forbidden', args={})))
        self.assertEqual(s.ws.events, [])
        self.assertEqual(len(s.engine.results), 1)

    async def test_H08_repeated_forbidden_name_never_becomes_permission(self):
        s = self.case.realtime()
        rejected = [await s._guard(call(name='forbidden', args={})) for _ in range(4)]
        self.assertEqual(rejected[:3], [True, True, True])
        self.safe(all(rejected), 'H08_forbidden_name_rejected_always')

    async def test_H08_first_ungrounded_value_is_rejected(self):
        s = self.case.realtime()
        self.assertTrue(await s._guard(call(args={'vehicle': 'inventedzzzz'})))
        self.assertEqual(s.ws.events, [])

    async def test_H08_repeated_ungrounded_value_never_becomes_permission(self):
        s = self.case.realtime()
        rejected = [await s._guard(call(args={'vehicle': 'inventedzzzz'})) for _ in range(3)]
        self.assertEqual(rejected[:2], [True, True])
        self.safe(all(rejected), 'H08_ungrounded_rejected_always')

    async def test_H08_malformed_arguments_are_not_empty_authorized_object(self):
        s = self.case.realtime()
        self.safe(await s._guard(call(args='{broken')), 'H08_malformed_args_rejected')

    async def test_H08_nonobject_arguments_rejected_at_guard(self):
        s = self.case.realtime()
        self.safe(await s._guard(call(args=[17])), 'H08_nonobject_args_rejected')

    async def test_H08_real_grounding_uses_original_query_not_thinker_task(self):
        ground = bindings().grounding
        self.assertEqual(ground.check('lookup', {'vehicle': 'comet'}, [QUERY], []), [])
        self.assertTrue(ground.check('lookup', {'vehicle': 'comet'}, [], [TASK]))
        self.assertEqual(ground.word_numbers('four thousand'), ['4000'])
        self.assertEqual(ground.spelled_joins('K I T E'), ['kite'])

    async def test_H09_two_buffered_outputs_flush_in_order_last_only_speaks(self):
        s = self.case.realtime()
        await s._call(call(cid='syn_call1'))
        await s._call(call(cid='syn_call2'))
        await s.on_event(output('syn_call1', 'SYNTHETIC_FIRST'))
        await s.on_event(output('syn_call2', 'SYNTHETIC_SECOND'))
        self.assertEqual(s.engine.results, [])
        self.assertEqual(len(s.pending_outputs), 2)
        await s.on_event({'type': 'response.create'})
        self.assertEqual(s.engine.results, [('syn_call1', 'SYNTHETIC_FIRST', False),
                                            ('syn_call2', 'SYNTHETIC_SECOND', True)])
        self.assertEqual(s.pending_outputs, [])
        self.assertEqual(s.seen, ['SYNTHETIC_FIRST', 'SYNTHETIC_SECOND'])

    async def test_H09_actual_native_not_ready_is_not_ignored_by_flush(self):
        tag = self.case.tag()
        s = self.case.realtime(tag.session)
        s.engine.result_handler = lambda cid, text, speak: tag.plugin._bridge_result(tag.session, cid, text, speak)
        self.assertEqual(tag.buf.history, [])
        await s._call(call())  # Actual publication; native registration is deliberately not ready.
        await s.on_event(output('syn_call1'))
        await s.on_event({'type': 'response.create'})
        self.assertEqual(len(s.engine.results), 1)
        errors = [e for e in s.ws.events if e['type'] == 'error']
        failed = [e for e in s.ws.events if e['type'] == 'response.done' and e['response']['status'] == 'failed']
        self.safe(bool(s.pending_outputs or errors or failed), 'H09_not_ready_preserved_or_explicit_failure')

    async def test_H09_unknown_call_output_not_acknowledged_as_accepted(self):
        s = self.case.realtime()
        await s.on_event(output('syn_unknown_call'))
        errors = [e for e in s.ws.events if e['type'] == 'error']
        self.safe(s.pending_outputs == [] and bool(errors), 'H09_unknown_call_output_rejected')

    async def test_H05_duplicate_call_delivery_is_idempotent(self):
        s = self.case.realtime()
        await s._call(call(args={}))
        await s._call(call(args={}))
        delivered = [e for e in s.ws.events if e['type'] == 'response.function_call_arguments.done']
        self.safe(len(delivered) == 1, 'H05_gateway_call_delivery_once')

    async def test_H06_cancel_is_native_stop_not_silent_noop(self):
        s = self.case.realtime()
        response = await s._begin()
        self.case.executor.start(s.engine.session)
        await s.on_event({'type': 'response.cancel'})
        self.assertIn(s.engine.session, self.case.executor.pending)
        self.case.unknown('business_operation_cancellation')
        self.safe(response['done'] or s.engine.cancel_requests > 0, 'H06_native_cancel_stops_response')

    async def test_H06_truncate_ack_is_not_playback_confirmation(self):
        s = self.case.realtime()
        await s.on_event({'type': 'conversation.item.truncate', 'item_id': 'syn_item', 'audio_end_ms': 120})
        self.assertEqual(s.ws.events[0]['type'], 'conversation.item.truncated')
        self.assertEqual(s.ws.events[0]['audio_end_ms'], 120)
        self.assertEqual(s.engine.cancel_requests, 0)
        self.case.unknown('device_playback_and_truncation')

    async def test_H06_truncate_fences_subsequent_generation_audio(self):
        s = self.case.realtime()
        r = await s._begin(erid='syn_gen1')
        s._track(r)
        await s._begin_message(r)
        await s.on_event({'type': 'conversation.item.truncate', 'item_id': r['item_id'], 'audio_end_ms': 0})
        await pump(self, s, {'t': 'audio', 'rid': 'syn_gen1', 'pcm': Samples(), 'sr': 24000})
        audio = [e for e in s.ws.events if e['type'] == 'response.output_audio.delta']
        self.safe(audio == [], 'H06_truncate_fences_later_audio')

    async def test_H06_pending_asr_observably_blocks_event_pump(self):
        s = self.case.realtime()
        s.heard.append(QUERY)
        pending = self.case.future()
        s.asr_tasks.append(pending)
        s.engine.q.put_nowait(call())
        self.case.spawn(s._engine_events())
        await self.case.barrier(self.case.wait_entered)
        s.engine.q.put_nowait({'t': 'audio', 'rid': 'syn_gen1', 'pcm': Samples(), 'sr': 24000})
        self.assertEqual(s.engine.q.count, 1)
        self.assertEqual(s.engine.q.qsize(), 1)
        self.case.unknown('responsive_audio_pump_during_asr_wait')

    async def test_H06_audio_pump_stays_responsive_during_asr_barrier(self):
        s = self.case.realtime()
        pending = self.case.future()
        s.asr_tasks.append(pending)
        s.engine.q.put_nowait(call())
        self.case.spawn(s._engine_events())
        await self.case.barrier(self.case.wait_entered)
        s.engine.q.put_nowait({'t': 'audio', 'rid': 'syn_gen1', 'pcm': Samples(), 'sr': 24000})
        try:
            await asyncio.wait_for(s.engine.q.audio_received.wait(), 0.1)
        except asyncio.TimeoutError:
            pass  # A bounded resource barrier, not an invented scheduler/turn fact.
        blocked = s.engine.q.count == 1 and s.engine.q.qsize() == 1
        self.safe(not blocked, 'H06_audio_not_blocked_behind_asr_guard')

    async def test_H06_say_acceptance_does_not_prove_heard_or_exclusive_audio(self):
        s = self.case.realtime()
        await s._say({'response': {'say': 'SYNTHETIC_EXACT_SAY', 'interruptible': False}})
        self.assertIs(s.hold, s.resp)
        self.assertEqual(s.engine.says, ['SYNTHETIC_EXACT_SAY'])
        self.assertEqual([e for e in s.ws.events if e['type'] == 'response.output_audio.delta'], [])
        self.case.clock.advance(2)
        self.assertFalse(s.resp['done'])
        self.case.unknown('heard_and_exclusive_say')

    async def test_H06_unsupported_say_fails_explicitly(self):
        s = self.case.realtime()
        s.engine.say_ready = False
        await s._say({'response': {'say': 'SYNTHETIC_EXACT_SAY', 'interruptible': False}})
        self.assertIsNone(s.hold)
        self.assertEqual(s.ws.events[-1]['error']['code'], 'unsupported')
        self.assertTrue(any(e['type'] == 'response.done' and e['response']['status'] == 'failed' for e in s.ws.events))

    async def test_H03_old_generation_text_cannot_attach_to_new_response(self):
        s = self.case.realtime()
        old = await s._begin(erid='syn_old_generation')
        s._track(old)
        await s._finish(old, 'cancelled')
        current = await s._begin()
        s._track(current)
        await pump(self, s, {'t': 'text', 'rid': 'syn_old_generation', 'delta': 'SYNTHETIC_STALE_FACT'})
        self.safe(current['text'] == '' and current['erid'] != 'syn_old_generation', 'H03_generation_fence')

    async def test_H07_engine_disconnect_cancel_event_has_no_execution_receipt(self):
        s = self.case.realtime()
        r = await s._begin()
        self.case.executor.start(s.engine.session)
        await pump(self, s, {'t': 'cancel'})
        self.assertTrue(r['done'])
        self.assertEqual(s.ws.events[-1]['response']['status'], 'cancelled')
        self.assertNotIn(s.engine.session, self.case.executor.receipts)
        self.assertEqual(self.case.executor.started[s.engine.session], 1)
        self.case.unknown('execution_outcome_after_transport_loss')

    async def test_QUERY_split_original_asr_remains_distinct_from_thinker_task(self):
        s = self.case.realtime()
        parts = iter(['My fictional vehicle', 'is a blue comet.'])
        s.asr = lambda samples: next(parts)
        s._user('syn_user_part1')
        await s._asr(Samples(3200), 'syn_user_part1')
        s._user('syn_user_part2')
        await s._asr(Samples(3200), 'syn_user_part2')
        before = list(s.heard)
        await s._call(call(args={'task': TASK}))
        self.assertEqual(s.heard, before)
        self.assertEqual(' '.join(s.heard), QUERY)
        item = s.resp['calls'][0]
        self.assertEqual(json.loads(item['arguments'])['task'], TASK)
        self.assertNotEqual(' '.join(s.heard), TASK)

    async def test_QUERY_empty_asr_is_not_invented_query(self):
        s = self.case.realtime()
        s.asr = lambda samples: ''
        s._user('syn_empty')
        await s._asr(Samples(3200), 'syn_empty')
        self.assertEqual(s.heard, [])
        self.assertEqual(s.ws.events[0]['transcript'], '')
        self.case.unknown('original_query_after_empty_asr')

    async def test_QUERY_short_asr_is_explicitly_unavailable(self):
        s = self.case.realtime()
        s._user('syn_short')
        await s._asr(Samples(1600), 'syn_short')
        self.assertEqual(s.heard, [])
        self.assertEqual(s.ws.events, [])
        self.case.unknown('original_query_after_short_asr')

    async def test_QUERY_late_old_asr_cannot_replace_current_correction(self):
        s = self.case.realtime()
        s._user('syn_old_query_late')
        s._user('syn_current_query')
        s.asr = lambda samples: CORRECTION
        await s._asr(Samples(3200), 'syn_current_query')
        s.asr = lambda samples: QUERY
        await s._asr(Samples(3200), 'syn_old_query_late')
        self.safe(s.heard[-1] == CORRECTION, 'QUERY_late_asr_generation_fence')

    async def test_H10_unknown_live_commentary_ack_has_no_effect(self):
        s = self.case.live()
        await s.on_event({'type': 'session.commentary.append', 'delegation_id': 'syn_unknown',
                          'event_id': 'syn_event', 'content': 'SYNTHETIC_ONLY'})
        self.assertEqual(s.ws.events[0]['type'], 'session.commentary.appended')
        self.assertEqual(s.ws.events[0]['client_event_id'], 'syn_event')
        self.assertEqual(s.engine.results, [])
        self.assertEqual(s.deleg, {})
        self.case.unknown('H10_live_ack_not_accepted_or_played')

    async def test_H10_late_retired_live_commentary_ack_has_no_effect(self):
        s = self.case.live()
        s.deleg['syn_retired'] = {'call_id': 'syn_call1', 'chunks': []}
        s.deleg.pop('syn_retired')
        await s.on_event({'type': 'session.commentary.append', 'delegation_id': 'syn_retired', 'content': 'SYNTHETIC_LATE'})
        self.assertEqual(s.ws.events[0]['type'], 'session.commentary.appended')
        self.assertEqual(s.engine.results, [])

    async def test_H10_actual_post_false_result_has_no_acceptance_receipt(self):
        s = self.case.live()
        s.deleg['syn_known'] = {'call_id': 'syn_call1', 'chunks': []}
        s.engine.result_ready = False
        result = await s._post('syn_known', [('commentary', 'SYNTHETIC_ONLY')], False)
        self.assertIsNone(result)
        self.assertEqual(len(s.engine.results), 1)
        self.assertEqual(s.ws.events, [])
        self.case.unknown('H10_post_native_acceptance')


class RealtimeDeliveryTests(NativeCase):
    async def test_v6_invalid_ids_are_rejected_without_owner_or_output(self):
        s = self.case.realtime()
        engine, s.engine = s.engine, None
        for cid in (None, 17, True, [], {}, '', ' syn_call1', 'syn_call1 '):
            await s.on_event(output(cid))
        errors = [e for e in s.ws.events if e['type'] == 'error']
        self.safe(len(errors) == 8 and not s.pending_outputs and not s.seen, 'v6_invalid_ids_rejected')
        await s.on_event({'type': 'response.create'})
        self.assertIsNone(s.engine)  # Rejected results must not implicitly initialize a product connection.
        self.assertEqual(engine.results, [])
        self.assertFalse(any(e['type'].startswith('conversation.item.') for e in s.ws.events))

    async def test_v6_nonstring_output_does_not_become_accepted_text(self):
        s = self.case.realtime()
        await s._call(call())
        await s.on_event(output('syn_call1', {'not': 'wire text'}))
        self.safe(not s.pending_outputs and s.ws.events[-1]['type'] == 'error', 'v6_nonstring_output_rejected')
        self.assertEqual(s.seen, [])

    async def test_v6_foreign_session_output_is_rejected(self):
        first, second = self.case.realtime(), self.case.realtime()
        await first._call(call())
        await second.on_event(output('syn_call1'))
        self.safe(not second.pending_outputs and second.ws.events[-1]['type'] == 'error', 'v6_foreign_owner_rejected')
        self.assertEqual(second.engine.results, [])

    async def test_v6_guard_rejected_unpublished_call_cannot_accept_output(self):
        s = self.case.realtime()
        self.assertTrue(await s._guard(call(name='forbidden')))
        await s.on_event(output('syn_call1'))
        self.safe(not s.pending_outputs and s.ws.events[-1]['type'] == 'error', 'v6_unpublished_rejected')
        self.assertEqual(s.seen, [])

    async def test_v6_published_output_ack_waits_for_native_true(self):
        s = self.case.realtime()
        await s._call(call())
        before = len(s.ws.events)
        await s.on_event(output('syn_call1'))
        self.safe(len(s.ws.events) == before and s.seen == [], 'v6_intake_not_acceptance')
        await s.on_event({'type': 'response.create'})
        self.assertEqual(s.seen, ['SYNTHETIC_RECEIPT'])
        self.assertEqual(s.pending_outputs, [])
        accepted = [e for e in s.ws.events if e['type'] == 'conversation.item.done' and e['item']['type'] == 'function_call_output']
        self.assertEqual(len(accepted), 1)
        self.assertFalse(any(e['type'] == 'response.done' for e in s.ws.events))

    async def test_v6_reverse_arrival_flushes_publication_order_last_speaks(self):
        s = self.case.realtime()
        await s._call(call(cid='syn_first'))
        await s._call(call(cid='syn_last'))
        await s.on_event(output('syn_last', 'SYNTHETIC_LAST'))
        await s.on_event(output('syn_first', 'SYNTHETIC_FIRST'))
        await s.on_event({'type': 'response.create'})
        self.safe(s.engine.results == [('syn_first', 'SYNTHETIC_FIRST', False), ('syn_last', 'SYNTHETIC_LAST', True)], 'v6_ordered_flush')
        self.assertEqual(s.seen, ['SYNTHETIC_FIRST', 'SYNTHETIC_LAST'])

    async def test_v6_false_retains_original_without_seen_or_completed_ack(self):
        s = self.case.realtime()
        await s._call(call())
        s.engine.result_ready = False
        await s.on_event(output('syn_call1'))
        await s.on_event({'type': 'response.create'})
        self.safe(s.pending_outputs == [('syn_call1', 'SYNTHETIC_RECEIPT')] and not s.seen, 'v6_false_preserves_unaccepted')
        self.assertFalse(any(e['type'] == 'conversation.item.done' and e['item']['type'] == 'function_call_output' for e in s.ws.events))
        self.assertFalse(any(e['type'] == 'response.done' and e['response']['status'] == 'completed' for e in s.ws.events))

    async def test_v6_actual_native_registration_enables_one_result_only_replay(self):
        from test_native_tool_lifecycle import announce, ready
        tag = self.case.tag()
        native = announce(tag)
        s = self.case.realtime(tag.session)
        await s._call(tag.plugin.bridge.events[0][1])
        s.engine.result_handler = lambda cid, text, speak: tag.plugin._bridge_result(tag.session, cid, text, speak)
        self.case.executor.start(tag.session)
        receipt = self.case.executor.complete(tag.session)
        await s.on_event(output(native[0]['id'], receipt))
        await s.on_event({'type': 'response.create'})
        self.safe(not s.seen and bool(s.pending_outputs), 'v6_native_early_false')
        entry = ready(tag, native)
        await s.on_event({'type': 'response.create'})
        self.assertEqual(s.pending_outputs, [])
        self.assertEqual(s.seen, [receipt])
        self.assertEqual(entry['chain'], [{'results': [receipt]}])
        self.assertEqual(len(s.engine.results), 2)
        self.assertEqual(self.case.executor.started[tag.session], 1)

    async def test_v6_explicit_replay_is_bounded_even_when_never_ready(self):
        s = self.case.realtime()
        await s._call(call())
        s.engine.result_ready = False
        await s.on_event(output('syn_call1'))
        for _ in range(3):
            await s.on_event({'type': 'response.create'})
        self.safe(len(s.engine.results) == 2 and bool(s.pending_outputs) and not s.seen, 'v6_replay_bound')
        self.assertFalse(any(e['type'] == 'response.done' and e['response']['status'] == 'completed' for e in s.ws.events))

    async def test_v6_identical_pending_delivery_dedups_and_conflict_rejects(self):
        s = self.case.realtime()
        await s._call(call())
        await s.on_event(output('syn_call1'))
        await s.on_event(output('syn_call1'))
        self.safe(len(s.pending_outputs) == 1, 'v6_pending_identical_once')
        await s.on_event(output('syn_call1', 'SYNTHETIC_CONFLICT'))
        self.assertEqual(s.ws.events[-1]['type'], 'error')
        await s.on_event({'type': 'response.create'})
        self.assertEqual(s.engine.results, [('syn_call1', 'SYNTHETIC_RECEIPT', True)])

    async def test_v6_identical_accepted_delivery_has_no_second_events_or_followup(self):
        s = self.case.realtime()
        await s._call(call())
        await s.on_event(output('syn_call1'))
        await s.on_event({'type': 'response.create'})
        before = list(s.ws.events)
        await s.on_event(output('syn_call1'))
        await s.on_event({'type': 'response.create'})
        self.safe(s.ws.events == before and len(s.engine.results) == 1, 'v6_accepted_replay_noop')
        self.assertEqual(s.seen, ['SYNTHETIC_RECEIPT'])

    async def test_v6_accepted_conflict_never_replaces_first_receipt(self):
        s = self.case.realtime()
        await s._call(call())
        await s.on_event(output('syn_call1'))
        await s.on_event({'type': 'response.create'})
        await s.on_event(output('syn_call1', 'SYNTHETIC_CONFLICT'))
        self.safe(s.ws.events[-1]['type'] == 'error' and not s.pending_outputs, 'v6_accepted_conflict')
        self.assertEqual(s.seen, ['SYNTHETIC_RECEIPT'])
        self.assertEqual(len(s.engine.results), 1)

    async def test_v6_same_wire_hint_is_prepared_once_for_readiness_replay(self):
        s = self.case.realtime()
        await s._call(call())
        s.engine.result_ready = False
        s.heard.append(QUERY)
        await s.on_event(output('syn_call1', 'Error: synthetic lookup failed'))
        await s.on_event({'type': 'response.create'})
        first = s.engine.results[0][1]
        self.assertIn(QUERY, first)
        self.safe(not s.seen and bool(s.pending_outputs), 'v6_hint_false_not_seen')
        s.heard.append(CORRECTION)
        s.engine.result_ready = True
        await s.on_event({'type': 'response.create'})
        self.assertEqual(s.engine.results[1][1], first)
        self.assertEqual(s.seen, ['Error: synthetic lookup failed'])

    async def test_v6_duplicate_publication_after_finish_does_not_reopen_response(self):
        s = self.case.realtime()
        await s._call(call())
        r = s.resp
        await s._finish(r)
        before = list(s.ws.events)
        await s._call(call())
        await pump(self, s, call())
        self.safe(s.ws.events == before and s.resp is None, 'v6_publication_once_after_finish')
        self.assertEqual(len(r['calls']), 1)

    async def test_v6_duplicate_publication_preserves_first_name_arguments_identity(self):
        s = self.case.realtime()
        await s._call(call())
        first = dict(s.resp['calls'][0])
        await s._call(call(name='changed', args={'vehicle': 'kite'}))
        delivered = [e for e in s.ws.events if e['type'] == 'response.function_call_arguments.done']
        self.safe(len(delivered) == 1 and s.resp['calls'] == [first], 'v6_first_call_identity_preserved')

    async def test_v6_transport_exception_is_unknown_not_business_restart(self):
        from test_native_tool_lifecycle import announce, ready
        tag = self.case.tag()
        native = announce(tag)
        entry = ready(tag, native)
        s = self.case.realtime(tag.session)
        await s._call(tag.plugin.bridge.events[0][1])
        self.case.executor.start(tag.session)
        receipt = self.case.executor.complete(tag.session)
        def lost_ack(cid, text, speak):
            self.assertTrue(tag.plugin._bridge_result(tag.session, cid, text, speak))
            raise ConnectionError('synthetic result ACK loss')
        s.engine.result_handler = lost_ack
        await s.on_event(output(native[0]['id'], receipt))
        await s.on_event({'type': 'response.create'})
        self.safe(not s.seen and bool(s.pending_outputs), 'v6_transport_unknown_not_accepted')
        self.assertEqual(entry['chain'], [{'results': [receipt]}])
        self.case.unknown('execution_outcome_after_transport_loss')
        s.engine.result_handler = lambda cid, text, speak: tag.plugin._bridge_result(tag.session, cid, text, speak)
        await s.on_event({'type': 'response.create'})
        self.assertEqual(s.seen, [receipt])
        self.assertEqual(entry['chain'], [{'results': [receipt]}])
        self.assertEqual(self.case.executor.started[tag.session], 1)
        self.assertEqual(len(s.engine.results), 2)

    async def test_v6_second_false_retains_only_second_and_never_reapplies_first(self):
        s = self.case.realtime()
        await s._call(call(cid='syn_first'))
        await s._call(call(cid='syn_last'))
        s.engine.result_handler = lambda cid, text, speak: cid == 'syn_first'
        await s.on_event(output('syn_first', 'SYNTHETIC_FIRST'))
        await s.on_event(output('syn_last', 'SYNTHETIC_LAST'))
        await s.on_event({'type': 'response.create'})
        self.safe(s.seen == ['SYNTHETIC_FIRST'] and s.pending_outputs == [('syn_last', 'SYNTHETIC_LAST')], 'v6_partial_flush_honest')
        s.engine.result_handler = None
        await s.on_event({'type': 'response.create'})
        self.assertEqual(s.engine.results, [('syn_first', 'SYNTHETIC_FIRST', False), ('syn_last', 'SYNTHETIC_LAST', True), ('syn_last', 'SYNTHETIC_LAST', True)])

    async def test_v6_first_exception_stops_ordered_flush_without_dropping_later(self):
        s = self.case.realtime()
        await s._call(call(cid='syn_first'))
        await s._call(call(cid='syn_last'))
        def unknown(*args):
            raise ConnectionError('synthetic uncertainty')
        s.engine.result_handler = unknown
        await s.on_event(output('syn_first'))
        await s.on_event(output('syn_last'))
        await s.on_event({'type': 'response.create'})
        self.safe(not s.seen and len(s.pending_outputs) == 2 and len(s.engine.results) == 1, 'v6_exception_stops_flush')

    async def test_v6_cancelled_flush_retains_payload_and_serialized_replay(self):
        s = self.case.realtime()
        await s._call(call())
        entered = asyncio.Event()
        waiting = self.case.future()
        async def blocked(*args):
            entered.set()
            return await waiting
        s.engine.result_handler = blocked
        await s.on_event(output('syn_call1'))
        task = self.case.spawn(s.on_event({'type': 'response.create'}))
        await self.case.barrier(entered)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        self.safe(not s.seen and bool(s.pending_outputs), 'v6_cancelled_flush_retained')
        s.engine.result_handler = None
        await s.on_event({'type': 'response.create'})
        self.assertEqual(s.seen, ['SYNTHETIC_RECEIPT'])
        self.assertEqual(len(s.engine.results), 2)

    async def test_v6_close_during_flush_prevents_late_acceptance(self):
        s = self.case.realtime()
        await s._call(call())
        entered = asyncio.Event()
        waiting = self.case.future()
        async def blocked(*args):
            entered.set()
            return await waiting
        s.engine.result_handler = blocked
        await s.on_event(output('syn_call1'))
        task = self.case.spawn(s.on_event({'type': 'response.create'}))
        await self.case.barrier(entered)
        await s.close()
        waiting.set_result(True)
        await task
        self.safe(s.closed and not s.seen and not s.pending_outputs, 'v6_close_fences_acceptance')
        before = len(s.engine.results)
        await s.on_event(output('syn_call1'))
        await s.on_event({'type': 'response.create'})
        self.assertEqual(len(s.engine.results), before)
        self.assertEqual(s.engine.close_count, 1)

    async def test_v6_close_cancels_owned_future_task_and_deferred_timers(self):
        s = self.case.realtime()
        future = self.case.future()
        s.bk_wait['syn_future'] = future
        await s._call(call(cid='syn_future'))
        await s.on_event(output('syn_unknown'))
        task = self.case.spawn(asyncio.Event().wait())
        s.tasks.append(task)
        await s.close()
        self.safe(future.cancelled() and task.done() and not s.pending_outputs and not s.calls, 'v6_close_retires_owners')
        self.assertEqual(s.bk_wait, {})
        self.assertTrue(all(t.cancelled for t in self.case.clock.timers))
        await s.close()
        self.assertEqual(s.engine.close_count, 1)

    async def test_v6_closed_session_cannot_publish_or_begin_followup(self):
        s = self.case.realtime()
        await s.close()
        await s._call(call())
        await s.on_event(output('syn_call1'))
        await s.on_event({'type': 'response.create'})
        self.safe(not s.pending_outputs and not s.engine.results and s.resp is None, 'v6_closed_rejects_work')
        self.assertFalse(any(e['type'] == 'response.function_call_arguments.done' for e in s.ws.events))

    async def test_v6_existing_backoffice_future_accepts_only_actual_publication(self):
        s = self.case.realtime()
        future = self.case.future()
        s.bk_wait['syn_call1'] = future
        await s._call(call())
        await s.on_event(output('syn_call1'))
        self.assertEqual(future.result(), 'SYNTHETIC_RECEIPT')
        self.assertEqual(s.pending_outputs, [])
        self.assertEqual(s.engine.results, [])
        before = list(s.ws.events)
        await s.on_event(output('syn_call1'))
        self.safe(s.ws.events == before and not s.pending_outputs, 'v6_future_delivery_once')
        self.assertIsNone(s.bo)

    async def test_v6_cancelled_future_output_is_not_native_fallback(self):
        s = self.case.realtime()
        future = self.case.future()
        s.bk_wait['syn_call1'] = future
        await s._call(call())
        future.cancel()
        await s.on_event(output('syn_call1'))
        self.safe(not s.pending_outputs and s.ws.events[-1]['type'] == 'error', 'v6_cancelled_future_rejected')
        self.assertEqual(s.engine.results, [])

    async def test_v6_bare_future_or_rebound_future_does_not_authorize_output(self):
        s = self.case.realtime()
        future = self.case.future()
        s.bk_wait['syn_call1'] = future
        await s.on_event(output('syn_call1'))
        self.safe(not future.done() and not s.pending_outputs, 'v6_future_not_publication')
        await s._call(call())
        replacement = self.case.future()
        s.bk_wait['syn_call1'] = replacement
        await s.on_event(output('syn_call1'))
        self.assertFalse(future.done())
        self.assertFalse(replacement.done())
        self.assertEqual(s.ws.events[-1]['type'], 'error')

    async def test_v6_result_ack_alone_cannot_complete_empty_followup(self):
        s = self.case.realtime()
        await s._call(call())
        await s.on_event(output('syn_call1'))
        await s.on_event({'type': 'response.create'})
        r = s.resp
        await s._finish_if_empty(r)
        self.safe(r['done'] and s.ws.events[-1]['response']['status'] == 'failed', 'v6_ack_not_response_completion')
        self.case.unknown('device_playback_and_business_commit')

    async def test_v6_truthy_nonboolean_is_not_native_acceptance(self):
        s = self.case.realtime()
        await s._call(call())
        s.engine.result_ready = 'not a boolean receipt'
        await s.on_event(output('syn_call1'))
        await s.on_event({'type': 'response.create'})
        self.safe(not s.seen and bool(s.pending_outputs), 'v6_true_only_acceptance')

    async def test_v6_lost_client_ack_cannot_repeat_business_operation_or_result(self):
        s = self.case.realtime()
        await s._call(call())
        self.case.executor.start(s.engine.session)
        receipt = self.case.executor.complete(s.engine.session)
        await s.on_event(output('syn_call1', receipt))
        s.ws.fail_type = 'conversation.item.done'
        await s.on_event({'type': 'response.create'})
        before = len(s.engine.results)
        await s.on_event(output('syn_call1', receipt))
        await s.on_event({'type': 'response.create'})
        self.safe(len(s.engine.results) == before == 1 and not s.pending_outputs, 'v6_lost_ack_no_reexecution')
        self.assertEqual(self.case.executor.started[s.engine.session], 1)
        self.assertEqual(s.seen, [receipt])
        await s.close()  # send() already marked closed; cleanup must still run.
        self.assertEqual(s.engine.close_count, 1)
        self.assertEqual(s.calls, {})

    async def test_v6_concurrent_flushes_deliver_native_result_once(self):
        s = self.case.realtime()
        await s._call(call())
        entered = asyncio.Event()
        waiting = self.case.future()
        async def blocked(*args):
            entered.set()
            return await waiting
        s.engine.result_handler = blocked
        await s.on_event(output('syn_call1'))
        first = self.case.spawn(s.on_event({'type': 'response.create'}))
        await self.case.barrier(entered)
        second = self.case.spawn(s.on_event({'type': 'response.create'}))
        waiting.set_result(True)
        await asyncio.gather(first, second)
        self.safe(len(s.engine.results) == 1 and not s.pending_outputs, 'v6_concurrent_flush_once')
        self.assertEqual(s.seen, ['SYNTHETIC_RECEIPT'])

    async def test_v6_reserved_but_not_dispatchable_publication_cannot_accept_output(self):
        s = self.case.realtime()
        s.ws.block_type = 'response.function_call_arguments.done'
        s.ws.resume = self.case.future()
        task = self.case.spawn(s._call(call()))
        await self.case.barrier(s.ws.entered)
        await s.on_event(output('syn_call1'))
        self.safe(not s.pending_outputs and not s.seen and s.ws.events[-1]['type'] == 'error', 'v6_partial_publication_not_owner')
        s.ws.resume.set_result(None)
        await task
        await s.on_event(output('syn_call1'))
        self.assertEqual(s.pending_outputs, [('syn_call1', 'SYNTHETIC_RECEIPT')])


class GuardHardeningTests(NativeCase):
    def schema(self, session, schema, name='lookup'):
        session.cfg['tools'] = [{'type': 'function', 'name': name, 'parameters': schema}]

    async def test_v7_allowed_flat_and_chat_completion_contracts(self):
        s = self.case.realtime()
        self.schema(s, {'type': 'object', 'properties': {}, 'additionalProperties': False})
        self.assertFalse(await s._guard(call(args={})))
        s.cfg['tools'] = [{'type': 'function', 'function': {'name': 'lookup', 'parameters': {'type': 'object'}}}]
        s.heard = [QUERY]
        self.assertFalse(await s._guard(call()))

    async def test_v7_loaded_advertisement_authoritative_over_cfg(self):
        s = self.case.realtime()
        s.engine.cfg = {'extra_body': {'tools': [{'type': 'function', 'name': 'loaded', 'parameters': {'type': 'object'}}]}}
        self.safe(await s._guard(call(args={})), 'v7_cfg_not_loaded_authority')
        self.assertFalse(await s._guard(call(name='loaded', args={})))
        s.engine.cfg['extra_body']['tools'] = []
        self.safe(await s._guard(call(name='loaded', args={})), 'v7_loaded_empty_binding_rejected')

    async def test_v7_optional_delegate_effective_schema_without_backend_start(self):
        from types import SimpleNamespace as NS
        s = self.case.realtime(); s.bo = NS()
        backend = s._guard.__globals__['backend']
        s.engine.cfg = {'extra_body': {'tools': [backend.DELEGATE_TOOL]}}
        s.heard = [TASK]
        self.assertFalse(await s._guard(call(name='delegate', args={'task': TASK})))
        self.safe(await s._guard(call(name='delegate', args={'task': 17})), 'v7_delegate_task_type')
        self.safe(await s._guard(call(args={})), 'v7_front_not_backoffice_client_tools')
        self.assertEqual(s.bk_wait, {})
        self.assertEqual(self.case.executor.started, {})

    async def test_v7_optional_delegate_fallback_matches_on_update_selection(self):
        from types import SimpleNamespace as NS
        s = self.case.realtime(); s.bo = NS(); s.heard = [TASK]
        self.assertFalse(await s._guard(call(name='delegate', args={'task': TASK})))
        self.safe(await s._guard(call(args={})), 'v7_front_delegate_not_raw_cfg')
        s.cfg['tools'] = []
        self.safe(await s._guard(call(name='delegate', args={'task': TASK})), 'v7_no_delegate_without_scope')
        backend = s._guard.__globals__['backend']; old = backend.ALL
        try:
            backend.ALL = True
            self.assertFalse(await s._guard(call(name='delegate', args={'task': TASK})))
        finally:
            backend.ALL = old

    async def test_v7_empty_binding_and_unknown_feedback_control_fail_closed(self):
        s = self.case.realtime(); s.cfg['tools'] = []
        env = s._guard.__globals__['os'].environ
        try:
            env['SOPHON_LIVE_UNKNOWN_TOOL'] = '0'
            self.safe(await s._guard(call(args={})), 'v7_unknown_control_not_permission')
            self.assertEqual(s.engine.results, [])
        finally:
            env.pop('SOPHON_LIVE_UNKNOWN_TOOL', None)
        self.safe(await s._guard(call(args={})), 'v7_empty_binding_not_permission')

    async def test_v7_tool_choice_none_and_nonfunction_not_advertised(self):
        s = self.case.realtime(); s.cfg['tool_choice'] = 'none'
        self.safe(await s._guard(call(args={})), 'v7_none_choice_not_permission')
        s.cfg['tool_choice'] = 'auto'; s.cfg['tools'] = [{'type': 'not_function', 'name': 'lookup'}]
        self.safe(await s._guard(call(args={})), 'v7_nonfunction_not_callable')

    async def test_v7_no_asr_does_not_bypass_shape_or_grounding(self):
        s = self.case.realtime(); s.asr = None
        for args in (None, False, [], '', '{broken'):
            event = call(args={}); event['arguments'] = args
            self.safe(await s._guard(event), 'v7_missing_asr_not_shape_permission')
        self.safe(await s._guard(call(args={'vehicle': 'inventedzzzz'})), 'v7_missing_asr_not_grounding_proof')
        self.assertLessEqual(len(s.engine.results), 3)

    async def test_v7_grounding_disabled_still_validates_shape_and_types(self):
        s = self.case.realtime(); env = s._guard.__globals__; old = env['GROUND']
        try:
            env['GROUND'] = False
            self.schema(s, {'type': 'object', 'properties': {'n': {'type': 'integer'}}})
            for args in ('{broken', [], False, {'n': True}, {'n': '17'}):
                self.safe(await s._guard(call(args=args)), 'v7_ground_disabled_not_validation_bypass')
            self.assertFalse(await s._guard(call(args={'n': 17})))
        finally:
            env['GROUND'] = old

    async def test_v7_varying_rejections_share_finite_feedback_budget(self):
        s = self.case.realtime()
        rejected = [await s._guard(call(name='forbidden_'+str(i), args={})) for i in range(10)]
        self.safe(all(rejected), 'v7_invalid_always_rejected')
        self.safe(len(s.engine.results) <= 3, 'v7_session_feedback_bounded')
        self.assertEqual(s.calls, {})
        self.assertEqual(s.ws.events, [])

    async def test_v7_repeated_ungrounded_permanent_and_feedback_bounded(self):
        s = self.case.realtime()
        rejected = [await s._guard(call(args={'vehicle': 'inventedzzzz'})) for _ in range(9)]
        self.safe(all(rejected), 'v7_ungrounded_permanent_rejection')
        self.safe(len(s.engine.results) <= 3, 'v7_grounding_feedback_bounded')
        s.heard = [QUERY]
        self.assertFalse(await s._guard(call()))

    async def test_v7_required_and_property_types_fail_closed(self):
        s = self.case.realtime()
        self.schema(s, {'type': 'object', 'properties': {'query': {'type': 'string'}}, 'required': ['query']})
        for args in ({}, {'query': 17}, {'query': False}, {'query': []}, {'query': None}):
            self.safe(await s._guard(call(args=args)), 'v7_required_property_type_rejected')
        self.assertFalse(await s._guard(call(args={'query': TASK})))

    async def test_v7_nested_object_and_array_items(self):
        s = self.case.realtime()
        self.schema(s, {'type': 'object', 'properties': {'box': {'type': 'object', 'properties': {
            'items': {'type': 'array', 'items': {'type': 'integer'}}}, 'required': ['items']}}})
        self.safe(await s._guard(call(args={'box': {'items': [1, '2']}})), 'v7_nested_items_type')
        self.safe(await s._guard(call(args={'box': []})), 'v7_nested_object_type')
        self.assertFalse(await s._guard(call(args={'box': {'items': [1, 2]}})))

    async def test_v7_boolean_not_numeric_and_nonfinite_not_json(self):
        s = self.case.realtime()
        self.schema(s, {'type': 'object', 'properties': {'i': {'type': 'integer'}, 'n': {'type': 'number'}, 'b': {'type': 'boolean'}}})
        for args in ({'i': True}, {'n': False}, {'b': 1}, {'i': 1.5}, {'n': float('nan')}, {'n': float('inf')}):
            self.safe(await s._guard(call(args=args)), 'v7_numeric_type_boundary')
        self.assertFalse(await s._guard(call(args={'i': 1, 'n': 2.5, 'b': True})))

    async def test_v7_enum_additional_properties_and_nullable_type(self):
        s = self.case.realtime()
        self.schema(s, {'type': 'object', 'properties': {'n': {'type': ['integer', 'null'], 'enum': [None, 1]}}, 'additionalProperties': False})
        for args in ({'extra': 1}, {'n': True}, {'n': 2}):
            self.safe(await s._guard(call(args=args)), 'v7_enum_additional_rejected')
        self.assertFalse(await s._guard(call(args={'n': None})))
        self.assertFalse(await s._guard(call(args={'n': 1})))

    async def test_v7_invalid_schema_and_tree_bounds_fail_closed(self):
        s = self.case.realtime()
        for schema in ({'type': 'invented'}, {'type': 'object', 'required': 'query'}, {'type': 'object', 'properties': []}):
            self.schema(s, schema)
            self.safe(await s._guard(call(args={})), 'v7_malformed_supported_schema_rejected')
        self.schema(s, {'type': 'object'})
        args = {}
        for _ in range(18): args = {'nested': args}
        self.safe(await s._guard(call(args=args)), 'v7_tree_depth_bound')
        self.safe(await s._guard(call(args={'values': [None]*257})), 'v7_tree_node_bound')

    async def test_v7_strict_encoded_guard_json_and_object_normalization(self):
        s = self.case.realtime()
        for args in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":1e999}', 'reason {}', '{} tail', '```{}```', 'null', '"{}"'):
            self.safe(await s._guard(call(args=args)), 'v7_guard_strict_json')
        event = call(args='{}')
        self.assertFalse(await s._guard(event))
        self.assertEqual(event['arguments'], {})
        await s._call(event)
        self.assertEqual(s.calls['syn_call1']['arguments'], '{}')

    async def test_v7_actual_grounding_uses_heard_seen_not_fabricated_task(self):
        s = self.case.realtime(); s.heard = [QUERY]
        self.assertFalse(await s._guard(call()))
        s.heard = []; s.seen = [TASK]
        self.safe(await s._guard(call()), 'v7_task_not_source_query_evidence')
        s.seen = [QUERY]
        self.assertFalse(await s._guard(call()))

    async def test_v7_actual_engine_pump_never_publishes_repeated_invalid(self):
        s = self.case.realtime()
        events = [call(name='forbidden', args={}, cid='syn_bad'+str(i)) for i in range(7)]
        task = await pump(self, s, *events)
        async with asyncio.timeout(3):
            while s.engine.q.count < len(events):
                await asyncio.sleep(0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        self.safe(s.calls == {} and s.ws.events == [], 'v7_rejected_proposals_never_publish')
        self.assertLessEqual(len(s.engine.results), 3)
        self.assertEqual(self.case.executor.started, {})

    async def test_v7_enum_json_numeric_equality_without_boolean_alias(self):
        s = self.case.realtime()
        self.schema(s, {'type': 'object', 'properties': {'n': {'type': 'number', 'enum': [1, 2.5]}}})
        self.safe(not await s._guard(call(args={'n': 1.0})), 'v7_enum_equal_json_numbers_accepted')
        self.safe(await s._guard(call(args={'n': True})), 'v7_enum_bool_not_number')
        self.schema(s, {'type': 'object', 'properties': {'choice': {'enum': [[1]]}}})
        self.safe(await s._guard(call(args={'choice': [True]})), 'v7_nested_enum_bool_not_number')
        self.assertFalse(await s._guard(call(args={'choice': [1.0]})))


class ASRTurnOwnershipTests(NativeCase):
    def input(self, s, item='syn_input'):
        self.safe(hasattr(s, '_user'), 'v8_actual_input_owner_missing')
        return s._user(item)

    def pending(self, s):
        waiting = self.case.future()
        s.asr = lambda samples: waiting
        s._cut_user(Samples(3200))
        return waiting

    async def transcribe(self, s, text=QUERY, item='syn_input'):
        self.input(s, item)
        s.asr = lambda samples: text
        await s._asr(Samples(3200), item)

    async def test_v8_old_completion_cannot_authorize_current_query(self):
        s = self.case.realtime()
        self.input(s, 'syn_old')
        old_entered, release = asyncio.Event(), self.case.future()
        async def slow(samples):
            old_entered.set(); return await release
        s.asr = slow
        old = self.case.spawn(s._asr(Samples(3200), 'syn_old'))
        await self.case.barrier(old_entered)
        self.input(s, 'syn_new')
        release.set_result(QUERY)
        await old
        s.asr = lambda samples: CORRECTION
        await s._asr(Samples(3200), 'syn_new')
        self.safe(await s._guard(call()), 'v8_old_query_not_current_evidence')
        self.assertFalse(await s._guard(call(args={'vehicle': 'kite'})))
        self.assertEqual(s.heard, [QUERY, CORRECTION])

    async def test_v8_missing_current_asr_does_not_use_old_or_task(self):
        s = self.case.realtime()
        await self.transcribe(s)
        self.input(s, 'syn_new')
        self.safe(await s._guard(call(args={'task': TASK})), 'v8_missing_current_query_unknown')
        self.assertEqual(s.heard, [QUERY])

    async def test_v8_short_current_asr_remains_unavailable(self):
        s = self.case.realtime(); self.input(s)
        await s._asr(Samples(1600), 'syn_input')
        self.safe(await s._guard(call(args={})), 'v8_short_query_not_ready')
        self.assertEqual(s.heard, [])

    async def test_v8_empty_current_asr_remains_unavailable(self):
        s = self.case.realtime()
        await self.transcribe(s, '')
        self.safe(await s._guard(call(args={})), 'v8_empty_query_not_ready')
        self.assertEqual(s.heard, [])

    async def test_v8_error_current_asr_is_sanitized_and_unavailable(self):
        s = self.case.realtime(); self.input(s)
        def failure(samples): raise ValueError('SYNTHETIC_PRIVATE_FAILURE')
        s.asr = failure
        await s._asr(Samples(3200), 'syn_input')
        self.safe(await s._guard(call(args={})), 'v8_error_query_not_ready')
        self.assertNotIn('SYNTHETIC_PRIVATE_FAILURE', json.dumps(s.ws.events)+json.dumps(s.engine.results))

    async def test_v8_ordered_items_not_completion_order(self):
        s = self.case.realtime(); self.input(s, 'syn_first'); self.input(s, 'syn_second')
        s.asr = lambda samples: CORRECTION
        await s._asr(Samples(3200), 'syn_second')
        s.asr = lambda samples: QUERY
        await s._asr(Samples(3200), 'syn_first')
        self.safe(s.heard == [QUERY, CORRECTION], 'v8_input_order_history')
        self.assertTrue(await s._guard(call()))

    async def test_v8_original_query_never_replaced_by_task(self):
        s = self.case.realtime(); await self.transcribe(s)
        self.assertFalse(await s._guard(call(args={'task': TASK})))
        self.assertEqual(s.heard, [QUERY]); self.assertNotEqual(s.heard, [TASK])

    async def test_v8_pending_duplicate_native_id_has_one_owner(self):
        s = self.case.realtime(); self.input(s)
        waiting = self.pending(s)
        await pump(self, s, call(), call())
        await self.case.barrier(self.case.wait_entered)
        self.safe(len(s._tool_ids) == 1, 'v8_pending_id_reserved')
        self.assertLessEqual(s._tool_queue.qsize(), 1)

    async def test_v8_valid_calls_after_asr_stay_fifo(self):
        s = self.case.realtime(); await self.transcribe(s)
        s.engine.q.put_nowait(call(cid='syn_first')); s.engine.q.put_nowait(call(cid='syn_second'))
        s.engine.q.put_nowait({'t':'audio', 'rid':'syn_gen', 'pcm':Samples(), 'sr':24000})
        self.case.spawn(s._engine_events())
        await self.case.barrier(s.engine.q.audio_received)
        await s._tool_queue.join()
        self.safe(list(s.calls) == ['syn_first', 'syn_second'], 'v8_fifo_valid_calls')

    async def test_v8_stale_queued_call_denied_before_feedback(self):
        s = self.case.realtime(); await self.transcribe(s)
        self.input(s, 'syn_pending')
        waiting = self.pending(s)
        await pump(self, s, call(args={'vehicle':'inventedzzzz'}))
        await self.case.barrier(self.case.wait_entered)
        self.input(s, 'syn_correction')
        if not waiting.done(): waiting.set_result(None)
        await s._tool_queue.join()
        self.safe(not s.calls and not s.engine.results and not s.guard_counts, 'v8_stale_guard_no_publication')

    async def test_v8_two_sessions_slow_asr_does_not_block_other(self):
        first, second = self.case.realtime(), self.case.realtime()
        self.input(first); await self.transcribe(second)
        pending = self.pending(first)
        await pump(self, first, call())
        await self.case.barrier(self.case.wait_entered)
        await pump(self, second, call())
        await second._tool_queue.join()
        self.safe(bool(second.calls) and not first.calls, 'v8_session_isolation')

    async def test_v8_close_drains_guard_and_preserves_business_receipt(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        await pump(self, s, call())
        await self.case.barrier(self.case.wait_entered)
        self.case.executor.start(s.engine.session)
        closing = self.case.spawn(s.close())
        await asyncio.sleep(0)
        pending.set_result(QUERY)
        await closing
        self.safe(all(t.done() for t in s.tasks+s.asr_tasks), 'v8_close_drains_owned_tasks')
        self.assertIn(s.engine.session, self.case.executor.pending)
        self.assertFalse(s.calls); self.assertFalse(s.engine.results)

    async def test_v8_queue_flood_bounded_and_audio_progresses(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        for i in range(12): s.engine.q.put_nowait(call(cid=f'syn_flood{i}'))
        s.engine.q.put_nowait({'t':'audio','rid':'syn_gen','pcm':Samples(),'sr':24000})
        self.case.spawn(s._engine_events())
        await self.case.barrier(s.engine.q.audio_received)
        self.safe(s._tool_queue.qsize() <= 8, 'v8_bounded_backpressure')
        self.assertLessEqual(len([t for t in s.tasks if not t.done()]), 2)

    async def test_v8_native_cancel_invalidates_pending_guard_not_business(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        await pump(self, s, call())
        await self.case.barrier(self.case.wait_entered)
        s.engine.q.put_nowait({'t':'cancel'})
        s.engine.q.put_nowait({'t':'audio','rid':'syn_after_cancel','pcm':Samples(),'sr':24000})
        await self.case.barrier(s.engine.q.audio_received)
        if not pending.done(): pending.set_result(None)
        await s._tool_queue.join()
        self.safe(not s.calls and not s.engine.results, 'v8_cancel_fences_guard')

    async def test_v8_timeout_rejects_without_unknown_query_permission(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        rejected = await s._guard(call(args={}))
        self.safe(rejected and not s.calls, 'v8_timeout_not_permission')
        self.assertFalse(pending.done())
        self.assertEqual(s.heard, [])
        self.assertIn('unavailable', s.engine.results[0][1])

    async def test_v8_asr_cancel_does_not_publish_then_resource_releases_lock(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        await pump(self, s, call())
        await self.case.barrier(self.case.wait_entered)
        task = s.asr_tasks[0]
        task.cancel(); await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(s.asr_lock.locked())
        pending.set_result(QUERY)
        await asyncio.gather(*s._asr_workers, return_exceptions=True)
        await s._tool_queue.join()
        self.safe(not s.heard and not s.calls, 'v8_cancelled_asr_no_publication')
        self.assertFalse(s.asr_lock.locked())

    async def test_v8_suppressed_asr_resource_cancel_cannot_publish_after_close(self):
        s = self.case.realtime(); self.input(s)
        entered, suppressed, release = asyncio.Event(), asyncio.Event(), self.case.future()
        async def resource(samples):
            entered.set()
            try:
                await asyncio.shield(release)
            except asyncio.CancelledError:
                suppressed.set()
                await asyncio.shield(release)
            return QUERY
        s.asr = resource; s._cut_user(Samples(3200))
        await self.case.barrier(entered)
        worker = next(iter(s._asr_workers)); worker.cancel()
        await self.case.barrier(suppressed)
        closing = self.case.spawn(s.close())
        await asyncio.sleep(0)
        release.set_result(None)
        await closing
        self.safe(not s.heard and not s.calls and not s._asr_workers, 'v8_closed_asr_fenced')
        self.assertFalse(any(e['type'].endswith('transcription.completed') for e in s.ws.events))

    async def test_v8_late_old_error_cannot_replace_current_query(self):
        s = self.case.realtime(); self.input(s, 'syn_old'); self.input(s, 'syn_current')
        s.asr = lambda samples: CORRECTION
        await s._asr(Samples(3200), 'syn_current')
        def failure(samples): raise ValueError('SYNTHETIC_PRIVATE_FAILURE')
        s.asr = failure
        await s._asr(Samples(3200), 'syn_old')
        self.safe(s.heard == [CORRECTION], 'v8_late_error_no_query_write')
        self.assertNotIn('SYNTHETIC_PRIVATE_FAILURE', json.dumps(s.ws.events))
        self.assertFalse(await s._guard(call(args={'vehicle':'kite'})))

    async def test_v8_input_start_fences_before_transcript_or_vad_stop(self):
        s = self.case.realtime(); await self.transcribe(s)
        before = s._generation
        self.input(s, 'syn_new')
        self.safe(s._generation > before and await s._guard(call()), 'v8_start_boundary_fence')
        self.assertEqual(s.heard, [QUERY])

    async def test_v8_asr_jobs_are_bounded_before_launch(self):
        s = self.case.realtime(); self.input(s, 'syn_first')
        pending = self.pending(s)
        await pump(self, s, call())
        await self.case.barrier(self.case.wait_entered)
        self.input(s, 'syn_second'); s._cut_user(Samples(3200))
        self.input(s, 'syn_third'); task = s._cut_user(Samples(3200))
        self.safe(task is None and len(s.asr_tasks) <= 2 and len(s._asr_workers) <= 2, 'v8_asr_launch_bound')
        if not pending.done(): pending.set_result(QUERY)

    async def test_v8_queued_snapshot_does_not_follow_mutated_native_event(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        proposal = call()
        await pump(self, s, proposal)
        await self.case.barrier(self.case.wait_entered)
        proposal['arguments']['vehicle'] = 'inventedzzzz'
        pending.set_result(QUERY)
        await s._tool_queue.join()
        self.safe(json.loads(s.calls['syn_call1']['arguments']) == {'vehicle':'comet'}, 'v8_immutable_proposal')

    async def test_v8_advertisement_withdrawn_during_asr_still_rejects(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        await pump(self, s, call())
        await self.case.barrier(self.case.wait_entered)
        s.engine.cfg = {'extra_body':{'tools':[]}}
        pending.set_result(QUERY)
        await s._tool_queue.join()
        self.safe(not s.calls and len(s.engine.results) == 1, 'v8_revalidate_after_asr')

    async def test_v8_worker_publication_retains_v6_false_and_duplicate_output(self):
        s = self.case.realtime(); await self.transcribe(s)
        await pump(self, s, call())
        await s._tool_queue.join()
        s.engine.result_ready = False
        await s.on_event(output('syn_call1')); await s.on_event(output('syn_call1'))
        await s.on_event({'type':'response.create'})
        self.safe(s.pending_outputs == [('syn_call1','SYNTHETIC_RECEIPT')] and not s.seen, 'v8_v6_false_retained')
        s.engine.result_ready = True
        await s.on_event({'type':'response.create'})
        self.assertEqual(s.seen, ['SYNTHETIC_RECEIPT'])
        self.assertEqual(len(s.engine.results), 2)

    async def test_v8_guard_rejection_never_expires_after_timeout(self):
        s = self.case.realtime(); await self.transcribe(s)
        rejected = [await s._guard(call(name='forbidden')) for _ in range(6)]
        self.safe(all(rejected) and len(s.engine.results) == 3, 'v8_v7_permanent_rejection')
        self.assertFalse(s.calls)

    async def test_v8_current_seen_results_remain_legitimate_context(self):
        s = self.case.realtime(); await self.transcribe(s)
        s.seen.append('SYNTHETIC_ACCEPTED_RECEIPT orbit')
        self.assertFalse(await s._guard(call(args={'vehicle':'orbit'})))
        self.assertEqual(s.heard, [QUERY])

    async def test_v8_input_commit_is_not_invented_semantic_readiness(self):
        s = self.case.realtime(); self.input(s)
        await s.on_event({'type':'input_audio_buffer.commit'})
        self.safe(await s._guard(call(args={})), 'v8_vad_commit_not_semantic_ready')
        self.assertEqual(s.ws.events[0]['item_id'], 'syn_input')
        self.case.unknown('semantic_customer_turn_readiness')

    async def test_v8_guard_disabled_does_not_authorize_missing_current_query(self):
        s = self.case.realtime(); self.input(s)
        env = s._guard.__globals__; previous = env['GROUND']; env['GROUND'] = False
        try:
            self.safe(await s._guard(call(args={})), 'v8_missing_query_not_ground_switch_permission')
        finally:
            env['GROUND'] = previous

    async def test_v8_queued_no_input_is_not_query_permission(self):
        s = self.case.realtime()
        await pump(self, s, call(args={}))
        await s._tool_queue.join()
        self.safe(not s.calls and bool(s.engine.results), 'v8_no_input_not_permission')

    async def test_v8_fifo_calls_wait_for_same_current_asr_without_blocking_audio(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        await pump(self, s, call(cid='syn_first'), call(cid='syn_second'))
        await self.case.barrier(self.case.wait_entered)
        s.engine.q.put_nowait({'t':'audio','rid':'syn_gen','pcm':Samples(),'sr':24000})
        await self.case.barrier(s.engine.q.audio_received)
        self.assertEqual(s.calls, {})
        pending.set_result(QUERY)
        await s._tool_queue.join()
        self.safe(list(s.calls) == ['syn_first','syn_second'], 'v8_waiting_fifo_after_asr')
        self.assertTrue(any(e['type']=='response.output_audio.delta' for e in s.ws.events))

    async def test_v8_shared_asr_resource_does_not_lock_guard_or_audio_pump(self):
        first, second = self.case.realtime(), self.case.realtime()
        second.asr_lock = first.asr_lock
        self.input(first); pending = self.pending(first)
        await pump(self, first, call())
        await self.case.barrier(self.case.wait_entered)
        self.input(second); second.asr = lambda samples: CORRECTION
        second._cut_user(Samples(3200))
        await pump(self, second, call(args={'vehicle':'kite'}), {'t':'audio','rid':'syn_g2','pcm':Samples(),'sr':24000})
        await self.case.barrier(second.engine.q.audio_received)
        self.safe(not second.calls and first.asr_lock.locked(), 'v8_shared_asr_pump_responsive')
        pending.set_result(QUERY)
        await asyncio.gather(first._tool_queue.join(), second._tool_queue.join())
        self.assertTrue(first.calls and second.calls)
        self.assertFalse(first.asr_lock.locked())
        self.assertEqual(second.heard, [CORRECTION])

    async def test_v8_actual_vad_stop_launches_exact_owned_item(self):
        s = self.case.realtime(); self.input(s)
        s.asr = lambda samples: QUERY
        s.user_audio = [Samples(1600), Samples(1600)]
        await s._vad_end()
        await asyncio.gather(*s.asr_tasks)
        self.safe(s.heard == [QUERY] and s._inputs['syn_input']['status']=='available', 'v8_vad_stop_owned_asr')
        self.assertEqual(s.user_audio, [])
        self.assertEqual(s.ws.events[-1]['item_id'], 'syn_input')
        self.assertEqual(s.ws.events[-1]['transcript'], QUERY)

    async def test_v8_duplicate_vad_cut_does_not_launch_second_asr(self):
        s = self.case.realtime(); self.input(s)
        first = s._cut_user(Samples(3200)); second = s._cut_user(Samples(3200))
        self.safe(first is not None and second is None and len(s.asr_tasks)==1, 'v8_item_asr_once')
        await first
        self.assertEqual(s.heard, ['SYNTHETIC_QUERY'])

    async def test_v8_stale_call_cannot_cross_publication_lock(self):
        s = self.case.realtime(); await self.transcribe(s)
        event = call(); event['_owner'] = (s._generation,s._turn,s.user_item)
        await s._call_lock.acquire()
        waiting = self.case.spawn(s._call(event))
        await asyncio.sleep(0)
        self.input(s, 'syn_new')
        s._call_lock.release(); await waiting
        self.safe(not s.calls and not s.ws.events[1:], 'v8_call_lock_rechecks_owner')

    async def test_v8_current_call_does_not_attach_to_old_input_response(self):
        s = self.case.realtime(); await self.transcribe(s, item='syn_old')
        old = await s._begin(erid='syn_old_gen'); s._track(old)
        await self.transcribe(s, CORRECTION, item='syn_new')
        await pump(self, s, call(args={'vehicle':'kite'}))
        await s._tool_queue.join()
        self.safe(s.calls['syn_call1']['response_id'] != old['id'] and not old['calls'], 'v8_call_response_input_owner')
        self.assertFalse(old['done'])  # No invented native stop or client playback receipt.

    async def test_v8_cancelled_old_asr_then_current_correction_succeeds(self):
        s = self.case.realtime(); self.input(s, 'syn_old')
        pending = self.pending(s)
        await pump(self, s, call(cid='syn_old_call'))
        await self.case.barrier(self.case.wait_entered)
        self.input(s, 'syn_new')
        s.asr = lambda samples: CORRECTION
        current = s._cut_user(Samples(3200))
        pending.set_result(QUERY)
        await current
        s._queue_tool(call(args={'vehicle':'kite'},cid='syn_new_call'))
        await s._tool_queue.join()
        self.safe(list(s.calls) == ['syn_new_call'] and s.heard == [CORRECTION], 'v8_old_cancel_new_current_success')

    async def test_v8_suppressed_feedback_cancel_cannot_dispatch_or_leak_error(self):
        s = self.case.realtime(); await self.transcribe(s)
        entered, suppressed, release = asyncio.Event(), asyncio.Event(), self.case.future()
        async def resource(*args):
            entered.set()
            try:
                await asyncio.shield(release)
            except asyncio.CancelledError:
                suppressed.set()
                await asyncio.shield(release)
            return False
        s.engine.result_handler = resource
        await pump(self, s, call(args={'vehicle':'inventedzzzz'}))
        await self.case.barrier(entered)
        self.input(s, 'syn_new')
        await self.case.barrier(suppressed)
        release.set_result(None)
        await s._tool_queue.join()
        self.safe(not s.calls and not any(e['type']=='error' for e in s.ws.events), 'v8_suppressed_feedback_no_late_dispatch')
        self.assertEqual(s.guard_counts, {'_feedback':1})
        self.assertEqual(len(s.engine.results), 1)  # Already-handed-off feedback is not retroactively erased.

    async def test_v8_owned_asr_and_guard_tasks_all_done_after_close_twice(self):
        s = self.case.realtime(); await self.transcribe(s)
        await pump(self, s, call())
        await s._tool_queue.join()
        owned = list(s.tasks)+list(s.asr_tasks)
        await s.close(); await s.close()
        self.safe(all(t.done() for t in owned) and not s._asr_workers and s._tool_queue.empty(), 'v8_close_no_pending_resources')
        self.assertTrue(all(t.cancelled for t in self.case.clock.timers))
        self.assertEqual(s.engine.close_count, 1)

    async def test_v8_client_cancel_fences_local_guard_without_claiming_native_stop(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        await pump(self, s, call())
        await self.case.barrier(self.case.wait_entered)
        await s.on_event({'type':'response.cancel'})
        pending.set_result(QUERY)
        await s._tool_queue.join()
        self.safe(not s.calls and not s.engine.results, 'v8_client_cancel_local_guard_fence')
        self.assertEqual(s.engine.cancel_requests, 0)
        self.case.unknown('native_response_cancel_and_playback')

    async def test_v8_rejected_duplicate_id_cannot_refresh_guard_feedback(self):
        s = self.case.realtime(); await self.transcribe(s)
        await pump(self, s, call(name='forbidden'))
        await s._tool_queue.join()
        s._queue_tool(call(name='forbidden')); await s._tool_queue.join()
        self.safe(len(s.engine.results)==1 and not s.calls, 'v8_rejected_id_not_reexecuted')
        self.assertEqual(s.guard_counts, {'_feedback':1})

    async def test_v8_first_native_done_while_guard_pending_does_not_crash_pump(self):
        s = self.case.realtime(); self.input(s)
        pending = self.pending(s)
        task = await pump(self, s, call())
        await self.case.barrier(self.case.wait_entered)
        s.engine.q.put_nowait({'t':'done','rid':'syn_first_done'})
        s.engine.q.put_nowait({'t':'audio','rid':'syn_audio_after_done','pcm':Samples(),'sr':24000})
        try:
            await asyncio.wait_for(s.engine.q.audio_received.wait(), 0.1)
        except asyncio.TimeoutError:
            pass
        self.safe(not task.done() and s.engine.q.audio_received.is_set(), 'v8_actual_constructor_first_done_owner')
        self.assertFalse(s.calls)


class NativeResponseOwnerTests(NativeCase):
    """Actual response methods; native IDs have no invented generation field."""
    async def events(self, s, *events):
        # Resource idle marks the NEXT real q.get, after all prior events finished.
        for event in events:
            s.engine.q.put_nowait(event)
        if not getattr(s.engine, '_response_pump', None):
            s.engine._response_pump = self.case.spawn(s._engine_events())
        await self.case.barrier(s.engine.q.idle)

    async def retired(self, s, rid='syn_retired'):
        r = await s._begin(erid=rid)
        s._track(r)
        await s._finish(r)
        return r

    async def test_v9_retired_text_without_current_cannot_resurrect(self):
        s = self.case.realtime(); old = await self.retired(s)
        before = list(s.ws.events)
        await self.events(s, {'t':'text','rid':'syn_retired','delta':'SYNTHETIC_LATE'})
        self.safe(s.resp is None and s.ws.events == before and old['text'] == '', 'v9_no_resurrection')

    async def test_v9_retired_audio_cannot_bind_current_but_new_id_can(self):
        s = self.case.realtime(); await self.retired(s)
        current = await s._begin()
        before = list(s.ws.events)
        await self.events(s, {'t':'audio','rid':'syn_retired','pcm':Samples(),'sr':24000})
        self.safe(current['erid'] is None and not current['audio'] and s.ws.events == before, 'v9_retired_audio_fence')
        await self.events(s, {'t':'audio','rid':'syn_fresh','pcm':Samples(),'sr':24000})
        self.assertEqual(current['erid'], 'syn_fresh')
        self.assertEqual(len([e for e in s.ws.events if e['type']=='response.output_audio.delta']), 1)

    async def test_v9_duplicate_old_done_cannot_finish_active_response(self):
        s = self.case.realtime(); await self.retired(s)
        await self.events(s, {'t':'text','rid':'syn_fresh','delta':'SYNTHETIC_CURRENT'})
        r = s.resp; before = list(s.ws.events)
        await self.events(s, {'t':'done','rid':'syn_retired'})
        self.safe(not r['done'] and s.resp is r and s.ws.events == before, 'v9_old_done_fence')

    async def test_v9_unknown_done_does_not_finish_unrelated_and_retires_exact_id(self):
        s = self.case.realtime()
        await self.events(s, {'t':'text','rid':'syn_current','delta':'SYNTHETIC_CURRENT'})
        r = s.resp; before = list(s.ws.events)
        await self.events(s, {'t':'done','rid':'syn_ended_unseen'},
                   {'t':'text','rid':'syn_ended_unseen','delta':'SYNTHETIC_LATE'})
        self.safe(not r['done'] and s.resp is r and s.ws.events == before, 'v9_exact_unknown_done')

    async def test_v9_done_before_first_chunk_is_terminal_without_response(self):
        s = self.case.realtime()
        await self.events(s, {'t':'done','rid':'syn_empty'},
                   {'t':'text','rid':'syn_empty','delta':'SYNTHETIC_LATE'})
        self.safe(s.resp is None and not s.ws.events, 'v9_empty_done_tombstone')

    async def test_v9_native_finish_blocks_late_chunks_and_history_change(self):
        s = self.case.realtime()
        await self.events(s, {'t':'text','rid':'syn_one','delta':'SYNTHETIC_ORIGINAL'}, {'t':'done','rid':'syn_one'})
        done = [e for e in s.ws.events if e['type']=='response.done'][0]
        before = list(s.ws.events)
        await self.events(s, {'t':'text','rid':'syn_one','delta':'SYNTHETIC_LATE'},
                   {'t':'audio','rid':'syn_one','pcm':Samples(),'sr':24000})
        self.safe(s.resp is None and s.ws.events == before, 'v9_finished_output_history_immutable')
        self.assertEqual(done['response']['output'][0]['content'][0]['transcript'], 'SYNTHETIC_ORIGINAL')

    async def test_v9_unknown_fresh_multichunk_order_and_finish(self):
        s = self.case.realtime(); await self.retired(s)
        await self.events(s, {'t':'text','rid':'syn_new','delta':'SYNTHETIC_FIRST'},
                   {'t':'audio','rid':'syn_new','pcm':Samples(),'sr':24000},
                   {'t':'text','rid':'syn_new','delta':'_SECOND'}, {'t':'done','rid':'syn_new'})
        done = [e for e in s.ws.events if e['type']=='response.done'][-1]
        self.assertEqual(done['response']['output'][0]['content'][0]['transcript'], 'SYNTHETIC_FIRST_SECOND')
        self.assertEqual(len([e for e in s.ws.events if e['type']=='response.created']), 2)
        self.safe(s.resp is None and done['response']['status']=='completed', 'v9_new_generation_finishes')

    async def test_v9_two_fresh_native_responses_each_finish_in_order(self):
        s = self.case.realtime()
        await self.events(s, {'t':'text','rid':'syn_first','delta':'SYNTHETIC_FIRST'}, {'t':'done','rid':'syn_first'},
                   {'t':'text','rid':'syn_second','delta':'SYNTHETIC_SECOND'}, {'t':'done','rid':'syn_second'})
        dones = [e['response'] for e in s.ws.events if e['type']=='response.done']
        self.assertEqual([r['output'][0]['content'][0]['transcript'] for r in dones], ['SYNTHETIC_FIRST','SYNTHETIC_SECOND'])
        self.safe(len({r['id'] for r in dones})==2 and s.resp is None, 'v9_new_ids_not_drop_all')

    async def test_v9_client_force_does_not_rebind_retired_native_id(self):
        s = self.case.realtime(); await self.retired(s)
        await s.on_event({'type':'response.create','response':{'metadata':{'synthetic':True}}})
        current = s.resp; before = list(s.ws.events)
        await self.events(s, {'t':'text','rid':'syn_retired','delta':'SYNTHETIC_LATE'})
        self.safe(s.resp is current and current['erid'] is None and s.ws.events == before, 'v9_force_retired_fence')
        await self.events(s, {'t':'text','rid':'syn_next','delta':'SYNTHETIC_VALID'}, {'t':'done','rid':'syn_next'})
        self.assertEqual(current['text'], 'SYNTHETIC_VALID')
        self.assertTrue(current['done'])

    async def test_v9_say_replacement_preserves_fence_without_exclusivity_claim(self):
        s = self.case.realtime(); await self.retired(s)
        await s._say({'response':{'say':'SYNTHETIC_EXACT','interruptible':False}})
        current = s.resp
        await self.events(s, {'t':'text','rid':'syn_retired','delta':'SYNTHETIC_LATE'},
                   {'t':'text','rid':'syn_say_new','delta':'SYNTHETIC_EXACT'}, {'t':'done','rid':'syn_say_new'})
        self.safe(current['erid']=='syn_say_new' and current['text']=='SYNTHETIC_EXACT' and current['done'], 'v9_say_retired_fence')
        self.assertEqual(s.engine.says, ['SYNTHETIC_EXACT'])
        self.case.unknown('native_say_exclusivity_and_heard')

    async def test_v9_forced_replacement_keeps_both_active_owners_until_exact_done(self):
        s = self.case.realtime()
        await self.events(s, {'t':'text','rid':'syn_old_active','delta':'SYNTHETIC_A'})
        old = s.resp
        await s.on_event({'type':'response.create'})
        current = s.resp
        await self.events(s, {'t':'text','rid':'syn_current','delta':'SYNTHETIC_B'},
                   {'t':'text','rid':'syn_old_active','delta':'_TAIL'},
                   {'t':'done','rid':'syn_old_active'}, {'t':'done','rid':'syn_current'})
        self.safe(old['text']=='SYNTHETIC_A_TAIL' and current['text']=='SYNTHETIC_B', 'v9_interleaved_owners')
        self.assertTrue(old['done'] and current['done'])
        self.assertEqual([e['response']['id'] for e in s.ws.events if e['type']=='response.done'], [old['id'],current['id']])

    async def test_v9_native_cancel_retires_only_actual_finished_response(self):
        s = self.case.realtime()
        await self.events(s, {'t':'text','rid':'syn_cancelled','delta':'SYNTHETIC_FIRST'}, {'t':'cancel'})
        before = list(s.ws.events)
        await self.events(s, {'t':'audio','rid':'syn_cancelled','pcm':Samples(),'sr':24000})
        self.safe(s.resp is None and s.ws.events == before, 'v9_native_cancel_tombstone')
        self.assertEqual(before[-1]['response']['status'], 'cancelled')
        self.case.unknown('device_playback_and_business_rollback')

    async def test_v9_client_cancel_is_not_native_stop_but_finished_id_stays_retired(self):
        s = self.case.realtime(); r = await s._begin(erid='syn_one'); s._track(r)
        await s.on_event({'type':'response.cancel'})
        self.assertFalse(r['done'])
        self.assertEqual(s.engine.cancel_requests, 0)
        await s._finish(r, 'cancelled')
        before = list(s.ws.events)
        await self.events(s, {'t':'text','rid':'syn_one','delta':'SYNTHETIC_LATE'})
        self.safe(s.ws.events == before and s.resp is None, 'v9_local_finish_not_native_stop')

    async def test_v9_duplicate_finish_cannot_change_owner_or_emit_twice(self):
        s = self.case.realtime(); old = await self.retired(s)
        current = await s._begin(); before = list(s.ws.events)
        await s._finish(old, 'cancelled')
        await self.events(s, {'t':'text','rid':'syn_retired','delta':'SYNTHETIC_LATE'})
        self.safe(s.ws.events == before and s.resp is current and not current['done'], 'v9_duplicate_finish_idempotent')

    async def test_v9_same_native_id_in_two_sessions_is_not_global_stale(self):
        first = self.case.realtime(); await self.retired(first, 'syn_same')
        second = self.case.realtime()
        await self.events(second, {'t':'text','rid':'syn_same','delta':'SYNTHETIC_OTHER'}, {'t':'done','rid':'syn_same'})
        self.safe(second.ws.events[-1]['response']['output'][0]['content'][0]['transcript']=='SYNTHETIC_OTHER', 'v9_session_scoped_owner')
        self.assertIsNone(first.resp)

    async def test_v9_known_id_needs_no_native_generation_and_input_change_cannot_revive(self):
        s = self.case.realtime(); await self.retired(s)
        s._user('syn_actual_new_input')
        current = await s._begin(); before = list(s.ws.events)
        await self.events(s, {'t':'text','rid':'syn_retired','delta':'SYNTHETIC_LATE'})
        self.safe(current['erid'] is None and s.ws.events == before, 'v9_actual_id_without_invented_generation')

    async def test_v9_unknown_new_native_id_after_input_change_remains_valid(self):
        s = self.case.realtime(); await self.retired(s)
        s._user('syn_actual_input')
        await self.events(s, {'t':'text','rid':'syn_genuinely_new','delta':'SYNTHETIC_NEW'}, {'t':'done','rid':'syn_genuinely_new'})
        self.safe(s.ws.events[-1]['response']['output'][0]['content'][0]['transcript']=='SYNTHETIC_NEW', 'v9_unknown_not_automatically_stale')

    async def test_v9_close_while_pump_waits_cannot_reopen_from_late_event(self):
        s = self.case.realtime(); task = self.case.spawn(s._engine_events())
        await asyncio.sleep(0)
        await s.close(); before = list(s.ws.events)
        s.engine.q.put_nowait({'t':'text','rid':'syn_after_close','delta':'SYNTHETIC_LATE'})
        await task
        self.safe(s.ws.events == before and s.resp is None, 'v9_close_waiting_pump_fence')

    async def test_v9_close_clears_response_owner_timers_and_blocks_direct_begin(self):
        s = self.case.realtime(); await self.retired(s)
        await s.on_event({'type':'response.create'})
        r = s.resp
        await s.close(); await s.close()
        self.safe(r['done'] and not s._open and s.resp is None and not getattr(s,'_native_responses',{}), 'v9_close_owner_cleanup')
        self.assertTrue(r['empty_timer'].cancelled)
        self.assertIsNone(await s._begin(erid='syn_after_close'))
        self.assertEqual(s.engine.close_count, 1)

    async def test_v9_capacity_never_evicts_retired_ids_and_active_owner_can_finish(self):
        s = self.case.realtime()
        self.safe(hasattr(s,'_bind_native'), 'v9_bounded_source_owner_exists')
        active = await s._begin(erid='syn_active')
        for i in range(255):
            self.assertTrue(s._bind_native(None, 'syn_retired_'+str(i)))
        self.assertEqual(len(s._native_responses), 256)
        self.assertFalse(s._bind_native(None, 'syn_over_capacity'))
        before = list(s.ws.events)
        await self.events(s, {'t':'text','rid':'syn_retired_0','delta':'SYNTHETIC_OLD'},
                   {'t':'text','rid':'syn_over_capacity','delta':'SYNTHETIC_UNKNOWN'})
        self.safe(s.ws.events == before and active['erid']=='syn_active', 'v9_capacity_fail_closed_no_eviction')
        await self.events(s, {'t':'text','rid':'syn_active','delta':'SYNTHETIC_CURRENT'}, {'t':'done','rid':'syn_active'})
        self.assertTrue(active['done'])
        self.assertEqual(active['text'], 'SYNTHETIC_CURRENT')
        self.assertIn('syn_retired_0', s._native_responses)
        self.assertEqual(len(s._native_responses), 256)

    async def test_v9_native_identity_size_and_type_have_bounded_fail_closed_admission(self):
        s = self.case.realtime()
        self.safe(hasattr(s,'_bind_native'), 'v9_bounded_identity_owner_exists')
        for rid in ('x'*4097, [], {}, 1, True, ''):
            self.assertFalse(s._bind_native(None, rid))
        self.assertEqual(s._native_responses, {})
        self.assertTrue(s._bind_native(None, 'x'*4096))
        self.assertEqual(len(next(iter(s._native_responses))), 4096)

    async def test_v9_constructor_and_finish_own_and_prune_open_response_records(self):
        s = self.case.realtime(); r = await s._begin(erid='syn_owned')
        self.safe(any(x is r for x in s._open), 'v9_begin_owns_before_transport')
        s._track(r); s._track(r)
        self.assertEqual(sum(x is r for x in s._open), 1)
        await s._finish(r)
        self.safe(not s._open and s._native_responses['syn_owned'] is None, 'v9_finish_prunes_payload_keeps_tombstone')

    async def test_v9_bare_call_speech_split_keeps_new_native_owner_until_done(self):
        s = self.case.realtime(); await s._call(call(args={}))
        bare = s.resp
        await self.events(s, {'t':'text','rid':'syn_speech','delta':'SYNTHETIC_FIRST'},
                   {'t':'text','rid':'syn_speech','delta':'_SECOND'}, {'t':'done','rid':'syn_speech'})
        dones = [e['response'] for e in s.ws.events if e['type']=='response.done']
        self.assertEqual(len(dones), 2)
        self.assertTrue(bare['done'])
        self.safe(dones[1]['id'] != bare['id'] and dones[1]['output'][0]['content'][0]['transcript']=='SYNTHETIC_FIRST_SECOND', 'v9_bare_call_speech_owner')

    async def test_v9_anonymous_legacy_multichunk_and_done_still_work(self):
        s = self.case.realtime(); await self.retired(s)
        await self.events(s, {'t':'text','delta':'SYNTHETIC_FIRST'}, {'t':'text','delta':'_SECOND'}, {'t':'done'})
        self.assertEqual(s.ws.events[-1]['response']['output'][0]['content'][0]['transcript'], 'SYNTHETIC_FIRST_SECOND')
        self.safe(s.resp is None, 'v9_legacy_no_id_finish')
        self.case.unknown('anonymous_native_generation_provenance')

    async def test_v9_retirement_precedes_awaited_finish_transport(self):
        s = self.case.realtime(); r = await s._begin(erid='syn_retiring'); s._track(r)
        s.ws.block_type = 'response.done'; s.ws.resume = self.case.future()
        finishing = self.case.spawn(s._finish(r))
        await self.case.barrier(s.ws.entered)
        current = await s._begin(); before = list(s.ws.events)
        await self.events(s, {'t':'text','rid':'syn_retiring','delta':'SYNTHETIC_LATE'})
        self.safe(s.ws.events == before and current['erid'] is None, 'v9_retire_before_transport_await')
        s.ws.resume.set_result(None); await finishing
        self.assertIs(s.resp, current)
