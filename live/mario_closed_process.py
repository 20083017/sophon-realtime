#!/usr/bin/env python3
"""Explicit CLOSED reference diagnostic. Default/import/help are offline.

This caller never starts the gateway/Mario application or a model service. --run
is required even with config/request files. Runtime connections require separate
authority; an example configuration is NOT permission to send a model request.
Output is metadata JSON only; protocol/prompt/model bodies must never be logged.
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys


def example_config():
    """Public v1 shape; private paths are placeholders, NOT deployed values."""
    return dict(schema='sophon.mario-closed.config.v1', mario_mode='real',
        reference_binding_file='/absolute/private/linux-test-session.json',
        planner_binding_file='/absolute/private/mario-planner-session.json',
        artifact_root='/absolute/owned/artifact/root', source_kind='reference',
        fixture_provenance='synthetic', session_id='synthetic-session',
        initial_script='Script_1', scripts={
            'Script_1': '# SYNTHETIC entry\nFictional CLOSED demonstration only.',
            'Script_4': '# SYNTHETIC destination\nNo real-world effects.'},
        transitions={'Script_1': ['Script_4'], 'Script_4': []},
        template='SYNTHETIC closed demonstration. No vehicle/customer/provider tools. '
                 'Return complete JSON with response and actions. Speech requires nonblank '
                 'response and empty actions; a script_jump requires empty response.',
        budget=dict(requests=2, max_tokens=1536, timeout_s=30, total_s=75,
                    response_bytes=1048576))


async def run(config_path, request_path):
    # Only explicit execution loads the new harness. No external reference is
    # imported here; the owned worker does that after source/path verification.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sophon_live.mario_closed import ClosedConfig, ClosedError, ClosedHarness, Operation
    from sophon_live.mario_closed_worker import number, read_document
    failed = False
    try:
        config = ClosedConfig.from_dict(read_document(config_path))
        request = read_document(request_path)
        fields = {'schema', 'input_id', 'generation', 'operation_id', 'expected_revision',
                  'original_input', 'task', 'deadline_s'}
        if set(request) != fields or request['schema'] != 'sophon.mario-closed.request.v1':
            raise ClosedError('Invalid closed request schema.')
        number(request['deadline_s'], .01, config.budget.timeout_s)
        # Validate operation shape/scope before creating any worker or HTTP session.
        job = Operation(config.session_id, request['input_id'], request['generation'],
            request['operation_id'], request['expected_revision'], request['original_input'],
            request['task'], __import__('time').monotonic() + request['deadline_s'])
        harness = ClosedHarness(config)
        harness._shape(job)
        if job.expected_revision != 0:
            raise ClosedError('New caller lifetime requires initial revision zero.')
        async with harness:
            harness.set_scope(job.input_id, job.generation)
            receipt = await harness.execute(job)
            # Exercise the real release fence, but do not publish speech text.
            eligible = False
            if receipt.status in ('jumped', 'no_action'):
                try:
                    harness.release(job)
                    eligible = True
                except ClosedError:
                    pass
            report = receipt.metadata()
            report['speech_release_eligible'] = eligible
        report['worker_joined'] = harness.worker_returncode is not None
        report['http_closed'] = harness.http_closed
    except (ClosedError, OSError, ValueError):
        failed = True
    if failed:
        print('Closed harness rejected configuration/request or could not open.', file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0 if receipt.status in ('jumped', 'no_action') else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        'Use --example-config for the v1 real-primary shape. Explicit mock config removes '
        'planner_binding_file and adds mock_reply (a completed strict V2 JSON string). '
        'Request schema sophon.mario-closed.request.v1 requires input_id, generation, '
        'operation_id, expected_revision, original_input, task and deadline_s. '
        'source_kind=reference uses retained built-in source pins; synthetic-double with '
        'source_sha256 is ONLY for labelled module-double tests. No durable recovery.'))
    parser.add_argument('--run', action='store_true', help='explicitly open one closed harness lifetime')
    parser.add_argument('--config', type=Path, help='absolute private v1 configuration JSON')
    parser.add_argument('--request', type=Path, help='absolute synthetic v1 request JSON')
    parser.add_argument('--example-config', action='store_true', help='print offline real-primary shape')
    args = parser.parse_args(argv)
    if args.example_config:
        if args.run:
            parser.error('--example-config cannot run')
        print(json.dumps(example_config(), indent=2))
        return 0
    if not args.run:
        parser.print_help()
        return 0
    if args.config is None or args.request is None:
        parser.error('--run requires --config and --request')
    return asyncio.run(run(args.config, args.request))


if __name__ == '__main__':
    raise SystemExit(main())
