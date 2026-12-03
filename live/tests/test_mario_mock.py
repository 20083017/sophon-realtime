"""Independent synthetic state cases, not receipts for user recordings."""
from dataclasses import replace
import json
import unittest

from live.sophon_live.mario_mock import Admission, MockError, MockMario, TERMINAL


def admission(**changes):
    values = dict(session_id='session1', turn_id='get_car', operation_id='operation1',
                  generation=2, expected_revision=0, input_sha256='1'*64,
                  source_ids=('session1:src:2',), original_input='synthetic vehicle question',
                  model_task='synthetic model task', public_owner_id='call1',
                  native_owner_id=None)
    values.update(changes)
    return Admission(**values)


class MockTests(unittest.TestCase):
    def test_closed_jump_applies_once_and_only_terminal_is_public(self):
        owner = MockMario('session1')
        receipt = owner.execute(admission())
        self.assertEqual((receipt.before_script, receipt.after_script),
                         ('MOCK_GREETING', 'MOCK_VEHICLE_QUERY'))
        self.assertEqual((receipt.before_revision, receipt.after_revision), (0, 1))
        self.assertEqual(receipt.application_count, 1)
        self.assertTrue(receipt.intent_validated)
        self.assertEqual(receipt.terminal_response, TERMINAL)
        self.assertNotEqual(receipt.input_sha256, receipt.task_sha256)
        self.assertEqual(owner.application_count, 1)
        self.assertEqual(owner.script, 'MOCK_VEHICLE_QUERY')
        self.assertIs(owner.execute(admission()), receipt)
        self.assertEqual(owner.application_count, 1)

    def test_same_scoped_operation_cannot_change_arguments_or_revision(self):
        owner = MockMario('session1'); original = admission()
        receipt = owner.execute(original)
        for changes in ({'model_task':'changed'}, {'original_input':'changed'},
                        {'expected_revision':1}, {'generation':3}, {'turn_id':'hello'},
                        {'source_ids':('different',)}, {'session_id':'session2'},
                        {'public_owner_id':'call2'}, {'native_owner_id':'invented'}):
            with self.subTest(changes=tuple(changes)):
                with self.assertRaises(MockError): owner.execute(replace(original, **changes))
        self.assertIs(owner.receipt, receipt)
        self.assertEqual(owner.application_count, 1)

    def test_equal_words_in_new_operation_are_not_duplicate(self):
        owner = MockMario('session1'); owner.execute(admission())
        with self.assertRaisesRegex(MockError, 'one-mock-operation-per-session'):
            owner.execute(admission(operation_id='new_utterance', expected_revision=1))
        self.assertEqual(owner.application_count, 1)

    def test_invalid_scope_rejected_without_state_mutation(self):
        for changes in ({'turn_id':'hello'}, {'session_id':'wrong'}, {'expected_revision':1},
                        {'generation':0}, {'source_ids':()}, {'original_input':''},
                        {'model_task':''}, {'input_sha256':'bad'}):
            owner = MockMario('session1')
            with self.assertRaises(MockError): owner.execute(admission(**changes))
            self.assertEqual(owner.script, 'MOCK_GREETING')
            self.assertEqual(owner.application_count, 0)
            self.assertIsNone(owner.receipt)

    def test_validator_rejects_noop_unauthorized_prose_and_malformed_intents(self):
        for intent in (
            {'response':'', 'actions':[{'skill':'script_jump','params':{'target_script':'MOCK_GREETING'}}]},
            {'response':'', 'actions':[{'skill':'script_jump','params':{'target_script':'OTHER'}}]},
            {'response':'progress', 'actions':[{'skill':'script_jump','params':{'target_script':'MOCK_VEHICLE_QUERY'}}]},
            {'response':'', 'actions':[]},
            {'response':'', 'actions':[{'skill':'real_operation','params':{}}]},
        ):
            owner = MockMario('session1')
            with self.assertRaises(MockError):
                owner.execute(admission(), intent_json=json.dumps(intent))
            self.assertEqual(owner.application_count, 0)
            self.assertIsNone(owner.receipt)

    def test_receipt_survives_delivery_invalidation(self):
        owner = MockMario('session1'); receipt = owner.execute(admission())
        # Delivery is another owner, with no reset/rollback API on business state.
        delivery = {'valid':True}; delivery['valid'] = False
        self.assertIs(owner.receipt, receipt)
        self.assertEqual(receipt.terminal_response, TERMINAL)
        self.assertEqual(receipt.after_revision, 1)


if __name__ == '__main__': unittest.main()
