"""Actual Tag methods, synthetic external resources; desired failures stay RED."""
from types import SimpleNamespace as NS

from native_lifecycle_support import (
    LimitedList, NativeCase, bindings,
)

CALL = '<tool_call>{"name":"lookup","arguments":{"vehicle":"comet"}}</tool_call>'
RECEIPT_TEXT = 'SYNTHETIC_RECEIPT_ONLY'


def draft(tag, raw=CALL, released=False):
    """Seed inert engine-owned buffers, not a replacement scheduling algorithm."""
    info = dict(kind='reply', buf=tag.buf, spec=True, released=released, dropped=False,
                held=LimitedList(tag.session), raw='', a_text='', a_audio=[], t_plan=1000.0)
    tag.plugin._reqs['syn_r1'] = info
    tag.plugin._spec_rid['syn_spec1'] = 'syn_r1'
    return info, raw


def project(tag, text, stage=0):
    output = NS(request_id='syn_r1', stage_id=stage, finished=True,
                outputs=[NS(text=text, multimodal_output={})], multimodal_output={})
    return list(tag.plane.project({'data_plane_outputs': [output]}, context={'turn_id': 1}))


def announce(tag, raw=CALL):
    info = {'buf': tag.buf, 'raw': raw}
    tag.plugin._announce(info)
    return info['calls']


def ready(tag, calls):
    entry = {'user': 'SYNTHETIC_ORIGINAL_QUERY', 'a_text': '', 'tool_calls': calls}
    tag.buf.history.append(entry)
    tag.plugin._run_tools(tag.buf, entry, calls)
    return entry


class NativeToolLifecycleTests(NativeCase):
    async def test_H01_unreleased_call_has_no_dispatchable_publication(self):
        tag = self.case.tag()
        info, raw = draft(tag)
        self.assertEqual(project(tag, raw), [])
        self.assertEqual(len(info['held']), 1)
        self.assertFalse(info['released'])
        tag.plugin._drop('syn_spec1')
        self.assertTrue(info['dropped'])
        self.safe(tag.plugin.bridge.events == [], 'H01_no_proposal_before_trusted_release')

    async def test_H01_drop_before_thinker_finish_publishes_nothing(self):
        tag = self.case.tag()
        info, raw = draft(tag)
        tag.plugin._drop('syn_spec1')
        self.assertEqual(project(tag, raw), [])
        self.assertTrue(info['dropped'])
        self.safe(tag.plugin.bridge.events == [], 'H01_dropped_draft_zero_publication')

    async def test_H01_non_tool_speculative_text_is_held(self):
        tag = self.case.tag()
        info, _ = draft(tag)
        self.assertEqual(project(tag, 'SYNTHETIC_LEAD_IN'), [])
        self.assertEqual(len(info['held']), 1)
        self.assertEqual(tag.plugin.bridge.events, [])

    async def test_H01_release_pending_reservation_uses_actual_liveness(self):
        tag = self.case.tag()
        tag.buf.reservations.append(NS(active=True, payload={'spec_id': 'syn_spec1'}))
        self.assertTrue(tag.plugin._spec_alive('syn_spec1'))
        self.assertTrue(tag.plugin._release('syn_spec1'))
        self.assertEqual(tag.plugin._spec_pending, {'syn_spec1': 'release'})
        tag.buf.reservations[0].active = False
        self.assertFalse(tag.plugin._spec_alive('syn_spec1'))

    async def test_H01_release_dead_reservation_is_not_success(self):
        tag = self.case.tag()
        self.assertFalse(tag.plugin._release('syn_dead'))
        self.assertEqual(tag.plugin._spec_pending, {})

    async def test_H01_drop_pending_reservation_records_drop(self):
        tag = self.case.tag()
        tag.plugin._drop('syn_spec1')
        self.assertEqual(tag.plugin._spec_pending, {'syn_spec1': 'drop'})

    async def test_H01_finished_held_generation_cannot_release_witness(self):
        tag = self.case.tag()
        info, _ = draft(tag)
        project(tag, '', stage=2)
        self.assertTrue(info['gen_done'])
        self.assertFalse(tag.plugin._release('syn_spec1'))
        self.case.unknown('finished_held_release')

    async def test_H01_drop_cannot_be_resurrected_by_late_release(self):
        tag = self.case.tag()
        info, _ = draft(tag)
        tag.plugin._drop('syn_spec1')
        accepted = tag.plugin._release('syn_spec1')
        self.safe(not accepted and not info['released'], 'H01_drop_is_terminal_for_release')

    async def test_H01_release_before_stage0_publishes_once_with_lead_in(self):
        tag = self.case.tag()
        info, raw = draft(tag)
        # Real owner_release is called while the non-reentrant buf.lock is held.
        with tag.buf.lock:
            self.assertTrue(tag.plugin._release('syn_spec1'))
            self.assertTrue(tag.plugin._release('syn_spec1'))
        self.assertEqual(tag.plugin.bridge.events, [])
        events = project(tag, 'SYNTHETIC_LEAD '+raw)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['text'], 'SYNTHETIC_LEAD ')
        self.assertEqual(events[0]['audio_data'], '')
        self.assertEqual(info['held'], [])
        first = info['calls'][0]['id']
        with tag.buf.lock:
            self.assertTrue(tag.plugin._release('syn_spec1'))
        tag.plugin._announce(info)
        self.assertEqual(len(tag.plugin.bridge.events), 1)
        self.assertEqual(info['calls'][0]['id'], first)
        self.assertEqual(tag.plugin.bridge.events[0][1]['call_id'], first)

    async def test_H01_stage0_before_release_publishes_once_when_ready(self):
        tag = self.case.tag()
        info, raw = draft(tag)
        self.assertEqual(project(tag, 'SYNTHETIC_LEAD '+raw), [])
        self.assertTrue(info['thinker_done'])
        self.assertNotIn('calls', info)
        tag.plugin._announce(info)
        self.assertEqual(tag.plugin.bridge.events, [])
        self.assertEqual(len(info['held']), 1)
        with tag.buf.lock:
            self.assertTrue(tag.plugin._release('syn_spec1'))
        first = info['calls'][0]['id']
        with tag.buf.lock:
            self.assertTrue(tag.plugin._release('syn_spec1'))
        tag.plugin._announce(info)
        self.assertEqual(len(tag.plugin.bridge.events), 1)
        self.assertEqual(info['calls'][0]['id'], first)
        events = project(tag, '', stage=1)  # next output flushes held lead-in as before
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]['text'], 'SYNTHETIC_LEAD ')
        self.assertEqual(events[1]['text'], '')
        self.assertEqual(info['held'], [])

    async def test_H01_pending_drop_is_not_overwritten_by_late_release(self):
        tag = self.case.tag()
        tag.buf.reservations.append(NS(active=True, payload={'spec_id': 'syn_spec1'}))
        with tag.buf.lock:
            tag.plugin._drop('syn_spec1')
            self.assertTrue(tag.plugin._spec_alive('syn_spec1'))
            self.assertFalse(tag.plugin._release('syn_spec1'))
            tag.plugin._drop('syn_spec1')
            self.assertFalse(tag.plugin._release('syn_spec1'))
        self.assertEqual(tag.plugin._spec_pending, {'syn_spec1': 'drop'})
        self.assertEqual(tag.plugin.bridge.events, [])

    async def test_H01_drop_after_release_before_stage0_is_terminal(self):
        tag = self.case.tag()
        info, raw = draft(tag)
        with tag.buf.lock:
            self.assertTrue(tag.plugin._release('syn_spec1'))
            tag.plugin._drop('syn_spec1')
            self.assertFalse(tag.plugin._release('syn_spec1'))
        self.assertTrue(info['dropped'])
        self.assertEqual(project(tag, raw), [])
        self.assertEqual(info['held'], [])
        self.assertEqual(tag.plugin.bridge.events, [])
        self.assertEqual(project(tag, '', stage=2), [])
        self.assertNotIn('syn_r1', tag.plugin._reqs)

    async def test_H01_normal_non_spec_call_and_non_tool_output_are_preserved(self):
        tag = self.case.tag()
        info, raw = draft(tag, released=True)
        info['spec'] = False
        events = project(tag, 'SYNTHETIC_LEAD '+raw)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['text'], 'SYNTHETIC_LEAD ')
        self.assertEqual(len(tag.plugin.bridge.events), 1)
        self.assertTrue(info['announced'])
        self.assertEqual(info['calls'][0]['arguments'], {'vehicle': 'comet'})
        quiet = self.case.tag()
        plain, _ = draft(quiet, released=True)
        plain['spec'] = False
        events = project(quiet, 'SYNTHETIC_PLAIN_REPLY')
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['text'], 'SYNTHETIC_PLAIN_REPLY')
        self.assertEqual(plain['calls'], [])
        self.assertEqual(quiet.plugin.bridge.events, [])

    async def test_H01_mock_and_unbound_modes_do_not_publish_to_bridge(self):
        tag = self.case.tag()
        info, raw = draft(tag, released=True)
        tag.buf.tool_mode = 'mock'
        tag.buf.prev_user = 'SYNTHETIC_PRIOR_USER'
        self.assertEqual(len(project(tag, raw)), 1)
        first = info['calls'][0]['id']
        tag.plugin._announce(info)
        self.assertEqual(info['calls'][0]['id'], first)
        self.assertFalse(info['announced'])  # existing finish path still executes mock tools
        self.assertIsNone(tag.buf.prev_user)
        self.assertEqual(tag.plugin.bridge.events, [])
        unbound = {'buf': None, 'raw': raw}
        tag.plugin._announce(unbound)
        identity = unbound['calls'][0]['id']
        tag.plugin._announce(unbound)
        self.assertEqual(unbound['calls'][0]['id'], identity)
        self.assertFalse(unbound['announced'])
        self.assertEqual(tag.plugin.bridge.events, [])

    async def test_H02_first_result_explicitly_not_ready(self):
        tag = self.case.tag()
        calls = announce(tag)
        self.assertEqual(len(calls), 1)
        self.assertFalse(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        self.assertEqual(tag.buf.call_entry, {})
        self.assertEqual(tag.buf.history, [])

    async def test_H02_one_result_only_replay_after_history_ready(self):
        tag = self.case.tag()
        calls = announce(tag)
        effect = self.case.executor
        effect.start(tag.session)
        receipt = effect.complete(tag.session)
        effect.delivery(tag.session, receipt)
        self.assertFalse(tag.plugin._bridge_result(tag.session, calls[0]['id'], receipt, True))
        entry = ready(tag, calls)
        self.assertIs(tag.buf.call_entry[calls[0]['id']], entry)
        effect.delivery(tag.session, receipt)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], receipt, True))
        self.assertEqual(effect.started, {tag.session: 1})
        self.assertEqual(entry['chain'], [{'results': [receipt]}])

    async def test_H03_corrected_vehicle_fences_stale_result_and_speech(self):
        tag = self.case.tag()
        calls = announce(tag)
        old = ready(tag, calls)
        self.case.executor.start(tag.session)
        receipt = self.case.executor.complete(tag.session)
        corrected = {'user': 'SYNTHETIC_CORRECTION_GREEN_KITE', 'a_text': ''}
        tag.buf.history.append(corrected)
        accepted = tag.plugin._bridge_result(tag.session, calls[0]['id'], receipt, True)
        self.assertEqual(self.case.executor.receipts[tag.session], receipt)
        self.assertNotIn('chain', old)
        self.safe(not accepted and 'chain' not in corrected and not tag.buf.tool_followup,
                  'H03_old_receipt_retained_without_stale_speech_or_history')

    async def test_H04_unknown_call_rejected_even_with_latest_history(self):
        tag = self.case.tag()
        entry = ready(tag, announce(tag))
        accepted = tag.plugin._bridge_result(tag.session, 'syn_unknown_call', RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in entry, 'H04_unknown_call_rejected')

    async def test_H04_foreign_session_call_is_not_associated(self):
        first, second = self.case.tag(), self.case.tag()
        first_calls, second_calls = announce(first), announce(second)
        ready(first, first_calls)
        target = ready(second, second_calls)
        self.assertNotEqual(first_calls[0]['id'], second_calls[0]['id'])
        accepted = second.plugin._bridge_result(second.session, first_calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in target, 'H04_cross_session_call_rejected')

    async def test_H04_wrong_generation_call_rejected(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        accepted = tag.plugin._bridge_result(tag.session, calls[0]['id']+'_syn_oldgen', RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in entry, 'H04_wrong_generation_rejected')

    async def test_H04_unknown_bridge_key_is_rejected(self):
        tag = self.case.tag()
        ready(tag, announce(tag))
        self.assertFalse(tag.plugin._bridge_result('syn_unknown_session', 'syn_call', RECEIPT_TEXT, True))

    async def test_H05_repeated_announce_preserves_operation_identity(self):
        tag = self.case.tag()
        info = {'buf': tag.buf, 'raw': CALL}
        tag.plugin._announce(info)
        first = info['calls'][0]['id']
        tag.plugin._announce(info)
        self.safe(len(tag.plugin.bridge.events) == 1 and info['calls'][0]['id'] == first,
                  'H05_publication_idempotent')

    async def test_H05_parser_uuid_does_not_grant_new_operation(self):
        parse = bindings().tools.parse_tool_calls
        first, second = parse(CALL), parse(CALL)
        self.assertEqual(first[0]['arguments'], second[0]['arguments'])
        self.safe(first[0]['id'] == second[0]['id'], 'H05_reparse_is_not_fresh_execution_permission')

    async def test_H05_duplicate_result_applies_once(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(len(entry['chain']) == 1, 'H05_result_idempotent')

    async def test_H06_say_queue_exclusively_suppresses_automatic_reply(self):
        tag = self.case.tag()
        draft(tag, released=True)
        self.assertTrue(tag.plugin._bridge_say(tag.session, 'SYNTHETIC_EXACT_SAY'))
        events = project(tag, 'SYNTHETIC_AUTOMATIC_REPLY')
        self.assertEqual(tag.buf.say_q, ['SYNTHETIC_EXACT_SAY'])
        self.safe(events == [], 'H06_say_is_exclusive_not_just_queued')

    async def test_H07_unknown_execution_has_no_receipt_or_retry_permission(self):
        tag = self.case.tag()
        calls = announce(tag)
        self.case.executor.start(tag.session)
        self.case.clock.advance(31)
        tag.plugin._drop('syn_disconnected_spec')
        self.assertNotIn(tag.session, self.case.executor.receipts)
        self.assertFalse(tag.plugin._bridge_result('syn_reconnect_unknown', calls[0]['id'], RECEIPT_TEXT, True))
        self.assertEqual(self.case.executor.started, {tag.session: 1})
        self.case.unknown('native_execution_reconciliation')

    async def test_H07_lost_ack_same_receipt_replay_is_not_double_delivery(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        effect = self.case.executor
        effect.start(tag.session)
        receipt = effect.complete(tag.session)
        effect.delivery(tag.session, receipt)
        tag.plugin._bridge_result(tag.session, calls[0]['id'], receipt, True)
        effect.delivery(tag.session, receipt)
        tag.plugin._bridge_result(tag.session, calls[0]['id'], receipt, True)
        self.assertEqual(effect.started, {tag.session: 1})
        self.safe(len(entry['chain']) == 1, 'H07_delivery_replay_idempotent')

    async def test_H08_valid_parser_and_stream_cut_use_actual_functions(self):
        tools = bindings().tools
        calls = tools.parse_tool_calls('SYNTHETIC_LEAD '+CALL)
        self.assertEqual(calls[0]['name'], 'lookup')
        self.assertEqual(calls[0]['arguments'], {'vehicle': 'comet'})
        self.assertTrue(tools.has_tool(CALL))
        self.assertEqual(tools.cut_tool('SYNTHETIC_LEAD '+CALL), 'SYNTHETIC_LEAD ')
        self.assertEqual(tools.cut_tool('SYNTHETIC<too'), 'SYNTHETIC')
        self.assertEqual(tools.TC_OPEN.encode('utf-8'), b'<tool_call>')
        self.assertEqual(tools._loads('{"fictional":true}'), {'fictional': True})

    async def test_H08_malformed_json_is_not_a_call(self):
        self.assertEqual(bindings().tools.parse_tool_calls('<tool_call>{broken</tool_call>'), [])

    async def test_H08_nonobject_call_is_not_a_call(self):
        self.assertEqual(bindings().tools.parse_tool_calls('<tool_call>[]</tool_call>'), [])

    async def test_H08_scalar_arguments_are_rejected_not_normalized(self):
        calls = bindings().tools.parse_tool_calls('<tool_call>{"name":"lookup","arguments":17}</tool_call>')
        self.safe(calls == [], 'H08_scalar_args_rejected')

    async def test_H08_list_arguments_are_rejected_not_normalized(self):
        calls = bindings().tools.parse_tool_calls('<tool_call>{"name":"lookup","arguments":[1]}</tool_call>')
        self.safe(calls == [], 'H08_list_args_rejected')

    async def test_H08_fullwidth_structure_does_not_become_ascii(self):
        tools = bindings().tools
        text = '<tool_call>{"name"："lookup","arguments"：{}}</tool_call>'
        self.assertEqual(ord('：'), 0xFF1A)
        self.assertEqual('：'.encode('utf-8'), bytes.fromhex('efbc9a'))
        self.assertEqual(tools.parse_tool_calls(text), [])


class NativeResultLifecycleTests(NativeCase):
    async def test_current_result_is_accepted_at_exact_origin(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        self.assertEqual(entry['chain'], [{'results': [RECEIPT_TEXT]}])
        self.assertTrue(tag.buf.tool_followup)
        self.assertIs(tag.buf.call_entry[calls[0]['id']], entry)

    async def test_same_replay_ack_does_not_schedule_again(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        tag.buf.tool_followup = False  # actual scheduler consumed the flag
        replay = tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(replay and len(entry['chain']) == 1 and not tag.buf.tool_followup,
                  'same_replay_ack_without_new_speech')

    async def test_conflicting_replay_cannot_replace_factual_result(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        tag.buf.tool_followup = False
        conflict = tag.plugin._bridge_result(tag.session, calls[0]['id'], 'SYNTHETIC_CONFLICT', True)
        self.safe(not conflict and entry['chain'] == [{'results': [RECEIPT_TEXT]}]
                  and not tag.buf.tool_followup, 'conflicting_receipt_rejected')

    async def test_replay_cannot_upgrade_silent_delivery_to_speech(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, False))
        replay = tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(replay and len(entry['chain']) == 1 and not tag.buf.tool_followup,
                  'replay_not_new_speech_authority')

    async def test_multiple_calls_and_followup_round_keep_membership(self):
        tag = self.case.tag()
        calls = announce(tag, CALL+CALL)
        self.assertEqual(len(calls), 2)
        entry = ready(tag, calls)
        for i, c in enumerate(reversed(calls)):
            self.assertTrue(tag.plugin._bridge_result(tag.session, c['id'], f'SYNTHETIC_RESULT_{i}', False))
        later = bindings().tools.parse_tool_calls(CALL)
        entry['chain'][-1]['tool_calls'] = later
        tag.plugin._run_tools(tag.buf, entry, later)
        self.assertTrue(tag.plugin._bridge_result(tag.session, later[0]['id'], 'SYNTHETIC_LATER', False))
        tag.buf.tool_followup = False
        replay = tag.plugin._bridge_result(tag.session, calls[1]['id'], 'SYNTHETIC_RESULT_0', True)
        self.safe(replay and len(entry['chain']) == 3 and not tag.buf.tool_followup,
                  'multiple_calls_exact_independent_receipts')

    async def test_unknown_call_rejected_before_registration_with_history(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = {'user': 'SYNTHETIC_OLDER_QUERY', 'a_text': ''}
        tag.buf.history.append(entry)
        accepted = tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in entry and not tag.buf.tool_followup,
                  'publication_is_not_history_registration')

    async def test_invalid_call_id_types_fail_closed(self):
        tag = self.case.tag()
        entry = ready(tag, announce(tag))
        for invalid in (None, 0, True, [], {}, b'syn_call', '', ' '):
            accepted = tag.plugin._bridge_result(tag.session, invalid, RECEIPT_TEXT, True)
            self.safe(not accepted and 'chain' not in entry, 'invalid_call_id_fail_closed')

    async def test_invalid_key_types_fail_closed(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        for invalid in (None, 0, True, [], {}, b'syn_s1', '', ' '):
            try:
                accepted = tag.plugin._bridge_result(invalid, calls[0]['id'], RECEIPT_TEXT, True)
            except TypeError:
                self.safe(False, 'invalid_session_key_must_return_false_not_raise')
            self.safe(not accepted and 'chain' not in entry, 'invalid_session_key_fail_closed')

    async def test_noncanonical_call_and_alias_key_fail_closed(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        tag.plugin._keys['syn_alias'] = tag.buf
        for key, identity in ((tag.session, ' '+calls[0]['id']),
                              (tag.session, calls[0]['id']+' '), ('syn_alias', calls[0]['id'])):
            self.safe(not tag.plugin._bridge_result(key, identity, RECEIPT_TEXT, True)
                      and 'chain' not in entry, 'canonical_session_call_only')

    async def test_unbound_and_retired_buffer_rejected(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        tag.buf.bridge_key = None
        self.safe(not tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True),
                  'unbound_buffer_rejected')
        tag.buf.bridge_key = tag.session
        tag.plugin._bufs.clear()
        self.safe(not tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
                  and 'chain' not in entry, 'retired_buffer_rejected')

    async def test_nonmember_and_equal_but_distinct_call_rejected(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        entry['tool_calls'] = [dict(calls[0])]
        accepted = tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in entry, 'exact_registered_call_member_required')

    async def test_pruned_origin_never_reattaches_to_equal_latest_entry(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        tag.buf.history.clear()
        replacement = dict(entry)
        tag.buf.history.append(replacement)
        accepted = tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in replacement and not tag.buf.call_entry,
                  'origin_identity_not_dict_equality')

    async def test_delayed_receipt_retained_only_at_old_origin(self):
        tag = self.case.tag()
        calls = announce(tag)
        old = ready(tag, calls)
        tag.buf.history.append({'user': 'SYNTHETIC_CORRECTION', 'a_text': ''})
        accepted = tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        state = tag.buf.call_state.get(calls[0]['id'], {})
        self.safe(not accepted and state.get('output') == RECEIPT_TEXT
                  and tag.buf.call_entry[calls[0]['id']] is old
                  and all('chain' not in h for h in tag.buf.history) and not tag.buf.tool_followup,
                  'stale_factual_receipt_without_prompt_or_speech')

    async def test_generation_change_fences_still_latest_origin(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        tag.buf.gen += 1
        accepted = tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in entry and not tag.buf.tool_followup,
                  'registered_owner_generation_fence')

    async def test_user_speech_fences_before_new_history_or_gen(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        tag.buf.speech_ms = 100
        accepted = tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in entry and not tag.buf.tool_followup,
                  'in_progress_user_correction_fence')

    async def test_same_replay_after_new_turn_never_speaks_again(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        tag.buf.tool_followup = False
        newer = {'user': 'SYNTHETIC_NEW_QUERY', 'a_text': ''}
        tag.buf.history.append(newer)
        self.safe(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
                  and len(entry['chain']) == 1 and 'chain' not in newer and not tag.buf.tool_followup,
                  'ack_existing_receipt_after_turn_change')

    async def test_registration_repeat_does_not_reset_deduplication(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, False))
        tag.plugin._run_tools(tag.buf, entry, calls)
        self.safe(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True)
                  and len(entry['chain']) == 1 and not tag.buf.tool_followup,
                  'repeat_registration_keeps_receipt')

    async def test_cleanup_retires_pruned_receipts_without_new_calls(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, False))
        tag.buf.history.clear()
        tag.plugin._run_tools(tag.buf, entry, [])
        self.safe(not tag.buf.call_entry and not tag.buf.call_state, 'retire_pruned_receipt_indexes')

    async def test_receipt_metadata_bounded_by_retained_membership(self):
        tag = self.case.tag()
        for _ in range(6):
            tag.buf.history.clear()
            calls = announce(tag)
            entry = ready(tag, calls)
            self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, False))
            self.safe(len(tag.buf.call_entry) == len(tag.buf.call_state) == 1,
                      'metadata_bounded_by_live_history_calls')
        entry['tool_calls'] = []
        tag.plugin._run_tools(tag.buf, entry, [])
        self.safe(not tag.buf.call_entry and not tag.buf.call_state, 'removed_member_retires_receipt')

    async def test_actual_finish_registers_published_identity_and_generation(self):
        tag = self.case.tag()
        info, raw = draft(tag, released=True)
        info.update(user=None, a_text='', raw=raw)
        project(tag, raw)
        identity = info['calls'][0]['id']
        tag.buf.gen += 1
        tag.plugin._finish_reply_inner('syn_r1', info, tag.buf, None, True)
        self.assertIs(tag.buf.call_entry[identity], tag.buf.history[-1])
        accepted = tag.plugin._bridge_result(tag.session, identity, RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in tag.buf.history[-1],
                  'publication_generation_survives_finish_registration')

    async def test_actual_finish_current_generation_allows_result_only_replay(self):
        tag = self.case.tag()
        info, raw = draft(tag, released=True)
        info.update(user=None, a_text='', raw=raw)
        project(tag, raw)
        identity = info['calls'][0]['id']
        effect = self.case.executor
        effect.start(tag.session)
        receipt = effect.complete(tag.session)
        effect.delivery(tag.session, receipt)
        self.assertFalse(tag.plugin._bridge_result(tag.session, identity, receipt, True))
        tag.plugin._finish_reply_inner('syn_r1', info, tag.buf, None, True)
        effect.delivery(tag.session, receipt)
        self.assertTrue(tag.plugin._bridge_result(tag.session, identity, receipt, True))
        self.assertEqual(effect.started[tag.session], 1)
        self.assertEqual(tag.buf.history[-1]['chain'], [{'results': [receipt]}])

    def followup_plan(self, tag):
        # Actual whole plan_append builds the prompt; only PCM/tokenizer resources are fake.
        tag.plugin._bufs[id(tag.buf)] = tag.buf
        return tag.plugin.plan_append(request_id='syn_followup', fence=None,
            session_config=None, runtime_config={'tool_mode': 'client', 'bridge_key': tag.session},
            seq=1, turn_seq=1, payload={'audio': 'SYNTHETIC_PCM_RESOURCE',
            'sophon_buf': id(tag.buf), 'sophon_kind': 'reply', 'tool_followup': True},
            final=True, sampling_params=None)

    async def test_followup_prompt_uses_actual_current_receipt_once(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        entry['user'] = None
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        plan = self.followup_plan(tag)
        self.assertEqual([m['content'] for m in plan.prompt['prompt'] if m['role'] == 'tool'], [RECEIPT_TEXT])
        self.assertIs(tag.plugin._reqs['syn_followup']['entry'], entry)

    async def test_pending_result_cannot_move_to_newer_followup_prompt(self):
        tag = self.case.tag()
        calls = announce(tag)
        old = ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        newer = {'user': None, 'a_text': 'SYNTHETIC_NEW_REPLY'}
        tag.buf.history.append(newer)
        try:
            self.followup_plan(tag)
        except ValueError:
            pass  # real native configuration error must fail closed before prompt creation
        self.safe('syn_followup' not in tag.plugin._reqs and 'chain' not in newer
                  and old.get('chain') == [{'results': [RECEIPT_TEXT]}]
                  and not tag.buf.tool_followup, 'pending_receipt_never_moved_to_new_turn')

    async def test_pending_result_generation_change_blocks_followup_prompt(self):
        tag = self.case.tag()
        calls = announce(tag)
        ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        tag.buf.gen += 1
        try:
            self.followup_plan(tag)
        except ValueError:
            pass
        self.safe('syn_followup' not in tag.plugin._reqs and not tag.buf.tool_followup,
                  'pending_followup_generation_fence')

    async def test_rebound_buffer_cannot_accept_previous_key_call(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        tag.buf.bridge_key = 'syn_rebound'
        tag.plugin._keys['syn_rebound'] = tag.buf
        accepted = tag.plugin._bridge_result('syn_rebound', calls[0]['id'], RECEIPT_TEXT, True)
        self.safe(not accepted and 'chain' not in entry, 'registration_bound_to_original_session_key')

    async def test_stale_replay_and_conflict_never_revive_receipt(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        tag.buf.gen += 1
        self.assertFalse(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        tag.buf.gen -= 1  # even a forged restoration cannot promote factual-only delivery
        self.assertFalse(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        self.assertFalse(tag.plugin._bridge_result(tag.session, calls[0]['id'], 'SYNTHETIC_CONFLICT', True))
        self.assertEqual(tag.buf.call_state[calls[0]['id']]['output'], RECEIPT_TEXT)
        self.assertNotIn('chain', entry)
        self.assertFalse(tag.buf.tool_followup)

    async def test_invalid_output_and_wrong_mode_are_not_acceptance(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        for output in (None, 0, {}, [], b'SYNTHETIC_RECEIPT'):
            self.safe(not tag.plugin._bridge_result(tag.session, calls[0]['id'], output, True)
                      and 'chain' not in entry, 'result_output_requires_wire_string')
        tag.buf.tool_mode = 'mock'
        self.assertFalse(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        self.assertNotIn('chain', entry)

    async def test_duplicate_registration_cannot_steal_an_origin(self):
        tag = self.case.tag()
        calls = announce(tag)
        old = ready(tag, calls)
        newer = {'user': None, 'a_text': '', 'tool_calls': [dict(calls[0])]}
        tag.buf.history.append(newer)
        tag.plugin._run_tools(tag.buf, newer, newer['tool_calls'])
        self.assertIs(tag.buf.call_entry[calls[0]['id']], old)
        self.assertFalse(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        self.assertNotIn('chain', newer)

    async def test_actual_finish_history_bound_retires_client_indexes(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        entry["user"] = None
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        for i in range(8):
            info = dict(buf=tag.buf, user=None, a_audio=[], a_text='SYNTHETIC_NEW_REPLY',
                        raw='', announced=True, calls=[])
            tag.plugin._finish_reply_inner(f'syn_finish_{i}', info, tag.buf, None, True)
        self.safe(len(tag.buf.history) == 8 and not tag.buf.call_entry and not tag.buf.call_state
                  and tag.buf.client_followup is None and not tag.buf.tool_followup,
                  'actual_history_pruning_retires_receipt_owner')
        self.assertEqual(entry['chain'], [{'results': [RECEIPT_TEXT]}])

    async def test_pending_speech_and_removed_call_member_retire_followup(self):
        tag = self.case.tag()
        calls = announce(tag)
        entry = ready(tag, calls)
        self.assertTrue(tag.plugin._bridge_result(tag.session, calls[0]['id'], RECEIPT_TEXT, True))
        entry['tool_calls'] = []
        tag.plugin._run_tools(tag.buf, entry, [])
        self.safe(tag.buf.client_followup is None and not tag.buf.tool_followup,
                  'removed_member_cannot_remain_pending_speech')
        # A second actual registered result tests speech that starts after acceptance.
        later = announce(tag)
        ready(tag, later)['user'] = None
        self.assertTrue(tag.plugin._bridge_result(tag.session, later[0]['id'], RECEIPT_TEXT, True))
        tag.buf.speech_ms = 100
        try:
            self.followup_plan(tag)
        except ValueError:
            pass
        self.safe('syn_followup' not in tag.plugin._reqs and not tag.buf.tool_followup,
                  'speech_after_acceptance_blocks_followup_prompt')


class ParserHardeningTests(NativeCase):
    def parse(self, arguments, **fields):
        import json
        return bindings().tools.parse_tool_calls('<tool_call>'+json.dumps(
            dict(name='lookup', arguments=arguments, **fields), ensure_ascii=False)+'</tool_call>')

    async def test_v7_null_false_and_empty_arguments_are_invalid(self):
        for value in (None, False, True, '', 0, [], [1], 1.5):
            with self.subTest(kind=type(value).__name__):
                self.safe(self.parse(value) == [], 'v7_nonobject_arguments_rejected')

    async def test_v7_missing_arguments_not_implicit_zero_args(self):
        self.safe(bindings().tools.parse_tool_calls('<tool_call>{"name":"lookup"}</tool_call>') == [],
                  'v7_missing_arguments_rejected')

    async def test_v7_reasoning_inside_authoritative_tag_rejected(self):
        self.safe(bindings().tools.parse_tool_calls('<tool_call>reasoning '+CALL[11:-12]+'</tool_call>') == [],
                  'v7_reasoning_not_salvaged')

    async def test_v7_fenced_and_trailing_json_rejected(self):
        tools = bindings().tools
        for text in ('```json\n{"name":"lookup","arguments":{}}\n```',
                     '{"name":"lookup","arguments":{}} trailing',
                     '{"name":"lookup","arguments":{}} {}'):
            self.safe(tools.parse_tool_calls('<tool_call>'+text+'</tool_call>') == [], 'v7_junk_not_salvaged')

    async def test_v7_duplicate_keys_rejected_at_every_object_depth(self):
        for text in ('{"name":"lookup","name":"forbidden","arguments":{}}',
                     '{"name":"lookup","arguments":{"x":1,"x":2}}',
                     '{"name":"lookup","arguments":{"nested":{"x":1,"x":2}}}'):
            self.safe(bindings().tools.parse_tool_calls('<tool_call>'+text+'</tool_call>') == [],
                      'v7_duplicate_keys_rejected')

    async def test_v7_nonfinite_constants_and_overflow_rejected(self):
        for number in ('NaN', 'Infinity', '-Infinity', '1e999'):
            text = '<tool_call>{"name":"lookup","arguments":{"x":'+number+'}}</tool_call>'
            self.safe(bindings().tools.parse_tool_calls(text) == [], 'v7_nonfinite_rejected')

    async def test_v7_ascii_structural_bytes_not_fullwidth_or_assignment(self):
        self.assertEqual([ord(c) for c in ';:='], [0x3b, 0x3a, 0x3d])
        self.assertEqual(';:='.encode('utf-8'), bytes.fromhex('3b3a3d'))
        self.assertEqual([ord(c) for c in '；：'], [0xff1b, 0xff1a])
        self.assertEqual('；：'.encode('utf-8'), bytes.fromhex('efbc9befbc9a'))
        for text in ('{"name"="lookup","arguments":{}}', '{"name":"lookup"；"arguments":{}}',
                     '{"name"："lookup","arguments":{}}', '{"name":"lookup","arguments"={}}'):
            self.assertEqual(bindings().tools.parse_tool_calls('<tool_call>'+text+'</tool_call>'), [])

    async def test_v7_nested_objects_multicall_order_names_and_payload_bytes(self):
        import json
        args = {'query': '自然文本；：=', 'nested': {'list': [1, False, None, {'x': 2.5}]}}
        first = self.parse(args)
        self.safe(len(first) == 1, 'v7_valid_nested_object_retained')
        self.assertEqual(first[0]['arguments'], args)
        text = '<tool_call>'+json.dumps({'name': 'other_tool', 'arguments': args}, ensure_ascii=False)+'</tool_call>'
        calls = bindings().tools.parse_tool_calls(CALL+text)
        self.assertEqual([c['name'] for c in calls], ['lookup', 'other_tool'])
        self.assertEqual(calls[1]['arguments']['query'].encode('utf-8'), '自然文本'.encode('utf-8')+bytes.fromhex('efbc9befbc9a3d'))
        self.assertNotEqual(calls[0]['id'], calls[1]['id'])

    async def test_v7_chat_completion_encoded_object_compatibility(self):
        calls = self.parse('{"nested":{"vehicle":"comet"}}')
        self.safe(len(calls) == 1, 'v7_encoded_object_supported')
        self.assertEqual(calls[0]['arguments'], {'nested': {'vehicle': 'comet'}})

    async def test_v7_encoded_nonobjects_and_malformed_never_become_empty(self):
        for value in ('[]', '17', 'null', 'false', '""', '{broken', '{"x":1} junk',
                      'reason {"x":1}', '{"x":1,"x":2}', '{"x":NaN}', '"{}"'):
            self.safe(self.parse(value) == [], 'v7_invalid_encoded_arguments_rejected')

    async def test_v7_explicit_zeroargs_and_parameters_alias_supported(self):
        self.assertEqual(self.parse({})[0]['arguments'], {})
        calls = bindings().tools.parse_tool_calls('<tool_call>{"name":"lookup","parameters":{"x":1}}</tool_call>')
        self.assertEqual(calls[0]['arguments'], {'x': 1})

    async def test_v7_ambiguous_alias_and_invalid_names_rejected(self):
        self.safe(self.parse({}, parameters={'x': 1}) == [], 'v7_dual_argument_fields_rejected')
        for name in ('', ' lookup', 'lookup ', None, 7):
            import json
            self.safe(bindings().tools.parse_tool_calls('<tool_call>'+json.dumps({'name': name, 'arguments': {}})+'</tool_call>') == [],
                      'v7_invalid_name_rejected')

    async def test_v7_hermes_end_tag_and_streaming_contract_unchanged(self):
        tools = bindings().tools
        self.assertEqual(tools.parse_tool_calls(CALL[:-12])[0]['arguments'], {'vehicle': 'comet'})
        self.assertEqual(tools.cut_tool('lead '+CALL+'tail'), 'lead ')
        self.assertEqual(tools.cut_tool('lead <too'), 'lead ')
        self.assertEqual(tools.cut_tool('lead <too', final=True), 'lead <too')
        self.assertEqual(tools.cut_tool('<wait>'), '')
        self.assertEqual(tools.parse_tool_calls('<tool_call>{"name":"lookup","arguments":'), [])

    async def test_v7_loads_authoritative_no_substring_salvage(self):
        for text in ('reason {"x":1}', '{"x":1} end', '```{"x":1}```', '{"x":1,"x":2}'):
            self.safe(bindings().tools._loads(text) is None, 'v7_loads_strict_boundary')
