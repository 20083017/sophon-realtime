"""Closed fictional S1 state/policy checks; no service or business assets."""
from dataclasses import FrozenInstanceError
import unittest

from live.sophon_live.s1_core import (
    DEFAULT_SCRIPTS, S1Error, ScriptCore, canonical_arguments, strict_json,
)


class CoreTests(unittest.TestCase):
    def test_default_specs_and_context_are_immutable_and_fictional(self):
        core = ScriptCore('session-1')
        self.assertEqual(set(DEFAULT_SCRIPTS), {'Script_1', 'Script_4'})
        with self.assertRaises(TypeError):
            DEFAULT_SCRIPTS['Script_2'] = DEFAULT_SCRIPTS['Script_1']
        with self.assertRaises(FrozenInstanceError):
            core.context.current_script = 'Script_4'
        self.assertTrue(core.snapshot()['synthetic'])
        self.assertEqual(core.snapshot()['revision'], 0)

    def test_strict_json_rejects_duplicates_unicode_structure_and_nonfinite(self):
        for text in ('{"x":1,"x":1}', '{"x":NaN}', '{"x"：1}', '[]',
                     '﻿{}', '{', 'null', '{"x":Infinity}'):
            with self.subTest(text=text), self.assertRaises(S1Error) as caught:
                canonical_arguments(text)
            self.assertIsNone(caught.exception.__context__)
            self.assertIsNone(caught.exception.__cause__)
        self.assertEqual(strict_json('{"x":"自然语言：；"}'), {'x': '自然语言：；'})
        self.assertEqual(canonical_arguments({'b': 2, 'a': 1}),
                         canonical_arguments('{"a":1,"b":2}'))

    def test_rejected_transition_and_fields_leave_state_untouched(self):
        core = ScriptCore('session-1')
        before = core.snapshot()
        for args in ({}, {'target_script': '../Script_4'}, {'target_script': 'Script_4.json'},
                     {'target_script': 'Script_2'}, {'target_script': 'Script_4', 'fields': {}},
                     {'target_script': ['Script_4']}):
            with self.subTest(args=args), self.assertRaises(S1Error):
                core.validate_action('switch_script', args)
            self.assertEqual(core.snapshot(), before)
        core.switch('Script_4')
        self.assertEqual(core.context.revision, 1)
        with self.assertRaises(S1Error):
            core.validate_action('switch_script', {'target_script': 'Script_1'})
        self.assertFalse(core.switch('Script_4'))
        self.assertEqual(core.context.revision, 1)

    def test_skill_contract_and_snapshot_isolation(self):
        core = ScriptCore('session-1')
        with self.assertRaises(S1Error):
            core.validate_action('mario_skill', {'skill': 'vehicle_query',
                                               'params': {'vehicle_id': 'DEMO_CAR'}})
        core.switch('Script_4')
        old = core.snapshot()
        core.record_vehicle('DEMO_CAR')
        self.assertIsNone(old['fields']['vehicle_id'])
        self.assertEqual(core.context.fields.vehicle_id, 'DEMO_CAR')
        self.assertEqual(core.context.revision, 2)
        for params in ({}, {'vehicle_id': '../secret'}, {'vehicle_id': False},
                       {'vehicle_id': 'DEMO_CAR', 'extra': 'private'}):
            with self.subTest(params=params), self.assertRaises(S1Error):
                core.validate_action('mario_skill', {'skill': 'vehicle_query', 'params': params})

    def test_unpaired_surrogate_and_nonstring_object_keys_are_safe_rejections(self):
        escaped = '{"value":"' + chr(92) + 'ud800"}'
        for obj in (escaped, {'value': chr(0xD800)}, {1: 'not a JSON object key'}):
            with self.subTest(kind=type(obj).__name__), self.assertRaises(S1Error) as caught:
                canonical_arguments(obj)
            self.assertIsNone(caught.exception.__context__)

    def test_error_category_cannot_be_a_private_payload(self):
        error = S1Error('PRIVATE_SYNTHETIC_RAW_ERROR')
        self.assertEqual(error.code, 'integration_failure')
        self.assertNotIn('PRIVATE_SYNTHETIC', str(error))

    def test_recovery_is_closed_detached_guidance_not_a_transition(self):
        core = ScriptCore('session-1')
        before = core.snapshot()
        args = {'skill':'vehicle_query', 'params':{'vehicle_id':'DEMO_CAR'}}
        with self.assertRaises(S1Error) as caught: core.validate_action('mario_skill', args)
        self.assertEqual(caught.exception.code, 'unauthorized_skill')
        expected = {'current_script':'Script_1', 'required_script':'Script_4',
                    'next_action':{'name':'switch_script','arguments':{'target_script':'Script_4'}}}
        recovery = core.rejection_recovery(caught.exception.code)
        self.assertEqual(recovery, expected)
        recovery['next_action']['arguments']['target_script'] = 'PRIVATE'
        self.assertEqual(core.rejection_recovery(caught.exception.code), expected)
        self.assertIsNone(core.rejection_recovery('PRIVATE'))
        self.assertEqual(core.snapshot(), before)
        core.switch('Script_4')
        self.assertIsNone(core.rejection_recovery('unauthorized_skill'))
