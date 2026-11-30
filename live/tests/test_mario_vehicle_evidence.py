"""FICT seam ONLY: compile original-equivalent preserved class, mock HTTP I/O.

Requires existing isolated Linux bindings/httpx; not imported in local core-only
checks. No Mario app/SkillEngine import or dynamic product-source AST use.
"""
import ast
import asyncio
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest

from live.sophon_live.vehicle_evidence import retrieve, validate_result
from live.tests.test_vehicle_evidence import context, snapshot


# Original reference: src/skills/pre_processor.py:188-195, SHA256
ORIGINAL_SHA256 = '06e7b9a19bfec9164cbd7e69b6bbdb72a19d9558d6a7989e712f311c9890e3ca'
COPIED_SHA256 = '81c39f87150d1d5306906031f284edd113fe76385ef55fe13d430fab609408d4'
CLASS_AST_SHA256 = 'efa39ed4670296b3d753409394e91393b2a054a9607b20c4f9513039f19459a1'
CLASS_SOURCE_SHA256 = '34075b59c054253507e39be7e1198916836707acd502bf245b9fb2ca15c2fd73'


class MarioVehicleEvidenceTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cfg = json.loads(os.environ['MARIO_TEST_BINDINGS'])
        root = Path(cfg['development_integration']['mario_library_root'])
        path = root / 'mario_business/skills/pre_processor.py'
        if (not root.is_absolute() or any(p.is_symlink() for p in (path, *path.parents))
                or not path.resolve(strict=True).is_relative_to(root.resolve(strict=True))):
            raise ValueError('Unsafe isolated Mario source path.')
        data = path.read_bytes()
        if len(data) > 30000 or hashlib.sha256(data).hexdigest() != COPIED_SHA256:
            raise ValueError('Preserved Mario source hash differs.')
        text = data.decode('utf-8')
        tree = ast.parse(text)
        classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'QueryVehiclePreProcessor']
        if len(classes) != 1:
            raise ValueError('Preserved Mario class is missing.')
        node = classes[0]
        ast_hash = hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()
        source_hash = hashlib.sha256(ast.get_source_segment(text, node).encode()).hexdigest()
        if ast_hash != CLASS_AST_SHA256 or source_hash != CLASS_SOURCE_SHA256:
            raise ValueError('Original-equivalent Mario class differs.')
        cls.code = compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec')

    async def asyncSetUp(self):
        import httpx
        self.httpx = httpx
        self.s = snapshot()
        self.ctx = context()
        self.query = '  FICT 原始后排通风？；：\t\n'
        self.body = retrieve(self.s, self.query, expected=self.ctx).to_dict()
        self.status = 200
        self.calls = []
        self.clients = []
        self.timeout_error = False

        async def http(request):
            self.calls.append(json.loads(request.content))
            if self.timeout_error:
                raise httpx.ReadTimeout('FICT offline timeout', request=request)
            return httpx.Response(self.status, json=self.body)

        def client(*, timeout):
            self.assertEqual(timeout, 10.0)
            real = httpx.AsyncClient(timeout=timeout, transport=httpx.MockTransport(http), trust_env=False)
            self.clients.append(real)
            return real

        def getenv(name, default):
            self.assertEqual(name, 'VEHICLE_API_URL')
            return 'https://fict-vehicle.invalid/query'

        ns = dict(BaseSkillPreProcessor=type('FictBase', (), {}),
                  SkillChannel=SimpleNamespace(CLOUD='FICT-CLOUD'),
                  os=SimpleNamespace(getenv=getenv), httpx=SimpleNamespace(AsyncClient=client))
        exec(self.code, ns)
        self.processor = ns['QueryVehiclePreProcessor']()
        self.assertEqual(self.processor.channel, 'FICT-CLOUD')

    async def asyncTearDown(self):
        self.assertTrue(all(c.is_closed for c in self.clients))

    async def execute(self, **extra):
        return await asyncio.wait_for(self.processor.execute(None, dict(query=self.query, **extra), None), 3)

    def check(self, returned, expected=None):
        return validate_result(json.dumps(returned, ensure_ascii=False, allow_nan=False), self.s,
                               self.query, expected=self.ctx if expected is None else expected)

    async def test_actual_body_query_only_verbatim_separate_trusted_context(self):
        returned = await self.execute(model_id='FICT-other', trim_id='FICT-trim-B', generation=99)
        self.assertEqual(self.calls, [{'query': self.query}])
        self.assertEqual(self.calls[0]['query'].encode(), self.query.encode())
        self.assertEqual(returned, self.body)
        self.assertEqual(self.check(returned).equipment_status, 'OPTIONAL')

    async def test_bare_text_and_missing_evidence_fail_closed(self):
        for body in ['FICT bare answer', {'answer': 'FICT optional'}, {'binding': self.body['binding']}]:
            self.body = body
            r = self.check(await self.execute())
            self.assertEqual((r.status, r.equipment_status, r.citations), ('UNRESOLVED', None, ()))

    async def test_wrong_trim_and_corrected_generation_reject_old_result(self):
        old = await self.execute()
        for new in [replace(self.ctx, identity=replace(self.ctx.identity, trim_id='FICT-trim-B')),
                    replace(self.ctx, generation=2, request_id='FICT-corrected-request')]:
            r = self.check(old, new)
            self.assertEqual((r.reason, r.equipment_status), ('CONTEXT_MISMATCH', None))
        b = replace(self.ctx, identity=replace(self.ctx.identity, trim_id='FICT-trim-B'))
        self.body = retrieve(self.s, self.query, expected=b).to_dict()
        self.assertEqual(self.check(await self.execute()).reason, 'CONTEXT_MISMATCH')

    async def test_error_JSON_is_not_a_verified_query_or_fact(self):
        self.status = 503
        self.body = {'error': 'FICT unavailable'}
        returned = await self.execute()
        # The original class DOES NOT raise_for_status; do not imply otherwise.
        self.assertEqual(returned, self.body)
        r = self.check(returned)
        self.assertEqual((r.status, r.equipment_status, r.citations), ('UNRESOLVED', None, ()))

    async def test_forged_binding_still_requires_canonical_applicable_support(self):
        self.body['citations'][0]['evidence_id'] = 'FICT-rear-B'
        self.body['equipment_status'] = 'STANDARD'
        self.assertEqual(self.check(await self.execute()).reason, 'INVALID_EVIDENCE')

    async def test_snapshot_revision_mismatch_is_unresolved(self):
        self.body['citations'][0]['snapshot_revision'] = 'FICT-snapshot-r2'
        r = self.check(await self.execute())
        self.assertEqual((r.reason, r.equipment_status), ('INVALID_EVIDENCE', None))

    async def test_expired_table_result_remains_unresolved(self):
        self.ctx = replace(self.ctx, feature_id='FICT-expired-rear-vent')
        self.body = retrieve(self.s, self.query, expected=self.ctx).to_dict()
        r = self.check(await self.execute())
        self.assertEqual((r.reason, r.equipment_status), ('NO_APPLICABLE_EVIDENCE', None))

    async def test_transport_timeout_propagates_without_a_fact_or_task(self):
        self.timeout_error = True
        with self.assertRaises(self.httpx.ReadTimeout):
            await self.execute()
        self.assertEqual(self.calls, [{'query': self.query}])
