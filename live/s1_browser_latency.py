"""Calculations on verified integer AudioContext positions, never UTC/cross clocks.

Frame coordinates identify rendered audio positions in one context lifetime.
Annotations define a controlled fixture boundary, not human acoustic ground truth.
A completed WAV without a reviewed speech annotation yields only source-EOF timing.
"""
from __future__ import annotations
import math


def calculate_turn(source, rendered, *, budget_ms=None):
    """Return measurement/budget outcomes independent of business qualification."""
    if budget_ms is not None and (type(budget_ms) not in (int,float)
            or not math.isfinite(budget_ms) or budget_ms<=0):
        raise ValueError('invalid_latency_budget')
    result=dict(source_speech_end_to_first_render_ms=None,
        source_audio_end_to_first_render_ms=None,measurement_status='incomplete',
        budget_status='unconfigured' if budget_ms is None else 'incomplete',
        resolution_ms=None,overlaps_source_speech=None,reasons=[])
    if not isinstance(source,dict) or not isinstance(rendered,dict):
        result['reasons'].append('missing_source_or_render');return result
    rate=source.get('render_sample_rate_hz')
    if (source.get('clock_domain')!='browser_audiocontext'
            or rendered.get('clock_domain')!='browser_audiocontext'
            or not isinstance(source.get('clock_origin'),str) or not source['clock_origin']
            or source['clock_origin']!=rendered.get('clock_origin')
            or type(rate) is not int or not 8000<=rate<=384000
            or rendered.get('render_sample_rate_hz')!=rate):
        result['reasons'].append('unverified_clock_origin_or_rate');return result
    start,end,frame=(source.get('source_start_frame'),source.get('source_end_frame'),
                     rendered.get('render_frame'))
    if (any(type(v) is not int or not 0<=v<=2**53-1 for v in (start,end,frame))
            or end<=start or source.get('completed') is not True):
        result['reasons'].append('invalid_or_uncompleted_source');return result
    speech=source.get('speech_end_frame')
    if speech is not None and (type(speech) is not int or not start<=speech<=end):
        result['reasons'].append('invalid_speech_annotation');return result
    result['resolution_ms']=round(1000/rate,3)
    result['source_audio_end_to_first_render_ms']=round((frame-end)*1000/rate,3)
    if speech is None:
        result['reasons'].append('speech_end_unannotated');return result
    result.update(source_speech_end_to_first_render_ms=round((frame-speech)*1000/rate,3),
                  measurement_status='complete',overlaps_source_speech=frame<speech)
    if budget_ms is not None:
        # Compare the original integer-frame duration, not the rounded report.
        result['budget_status']='pass' if (frame-speech)*1000/rate<=budget_ms else 'exceeded'
    return result


SCHEMA = 'sophon.s1.browser-latency.v1'
SOURCE_EVENTS = frozenset(('fixture_source_scheduled','fixture_source_completed','fixture_source_cancelled'))
_COMMON = frozenset(('schema','event','ts_utc','utc_observation_boundary','clock_domain','clock_origin',
    'turn_id','generation_id','delivery_id','speculative_release','trace_complete','sample_domain',
    'sample_rate_hz','sample_start','sample_end','consumed_samples','boundary','response_id'))
_IDENTITIES = frozenset(('session_id','audio_generation_id','identity_scope','native_generation_id'))
_CONTEXT = frozenset(('render_frame','render_sample_rate_hz','render_clock_ms'))
_SOURCE = frozenset(('source_id','fixture_id','scenario_turn','annotation_kind','speech_end_sample',
    'scheduled_source_start_frame','scheduled_source_end_frame','annotated_speech_end_frame',
    'endpoint_frame_mapping','completion_eligible'))
_REPORT = frozenset(('report_received_mono_ms','report_received_clock_domain',
    'report_received_clock_origin','source_sample',
    'browser_first_audio_receive_to_first_render_report_receipt_ms'))


def _integer(value):
    return type(value) is int and 0<=value<=2**53-1


def validate_event(row):
    """Validate the versioned browser producer; unknown payload fields fail closed."""
    from datetime import datetime, timedelta
    if not isinstance(row,dict) or row.get('schema')!=SCHEMA:
        raise ValueError('invalid_browser_latency_event')
    kind=row.get('event')
    if kind in SOURCE_EVENTS:allowed=_COMMON|_CONTEXT|_SOURCE
    elif kind=='browser_first_audio_received':allowed=_COMMON|_IDENTITIES|{'mono_ms'}
    elif kind=='browser_first_source_render':allowed=_COMMON|_IDENTITIES|_CONTEXT|_REPORT
    else:raise ValueError('unknown_browser_latency_event')
    required=allowed-{'browser_first_audio_receive_to_first_render_report_receipt_ms'}
    if set(row)-allowed or not required<=set(row) or row.get('trace_complete') is not False or row.get('speculative_release')!='unknown':
        raise ValueError('invalid_browser_latency_fields')
    if any(row.get(k) is not None for k in ('turn_id','generation_id','native_generation_id')):
        raise ValueError('unverified_native_identity')
    if not isinstance(row['ts_utc'],str) or len(row['ts_utc'])>40:
        raise ValueError('invalid_browser_latency_utc')
    stamp=datetime.fromisoformat(row['ts_utc'])
    if stamp.utcoffset()!=timedelta(0):raise ValueError('invalid_browser_latency_utc')
    if not isinstance(row['clock_origin'],str) or not 1<=len(row['clock_origin'])<=128:
        raise ValueError('invalid_browser_clock_origin')
    for key,value in row.items():
        if key.endswith('_ms') and value is not None:
            if type(value) not in (int,float) or not math.isfinite(value) or round(value,3)!=value:
                raise ValueError('invalid_browser_milliseconds')
    if (any(not _integer(row[k]) for k in ('sample_start','sample_end','consumed_samples'))
            or row['sample_end']<row['sample_start']
            or row['consumed_samples']>row['sample_end']-row['sample_start']
            or row['sample_rate_hz']!=24000):
        raise ValueError('invalid_browser_sample_range')
    domain='browser_perf_now' if kind=='browser_first_audio_received' else 'browser_audiocontext'
    if row['clock_domain']!=domain:raise ValueError('invalid_browser_clock_domain')
    if kind!='browser_first_audio_received':
        rate=row['render_sample_rate_hz']
        if (not _integer(row['render_frame']) or type(rate) is not int or not 8000<=rate<=384000
                or abs(row['render_clock_ms']-row['render_frame']*1000/rate)>0.000500001):
            raise ValueError('invalid_browser_render_clock')
    import re
    for key in ('source_id','fixture_id','response_id','session_id','delivery_id','audio_generation_id','annotation_kind'):
        value=row.get(key)
        if value is not None and (not isinstance(value,str) or re.fullmatch(r'[A-Za-z0-9_-]{1,128}',value) is None):
            raise ValueError('invalid_browser_identity')
    for key in ('mono_ms','render_clock_ms','report_received_mono_ms'):
        if key in row and (type(row[key]) not in (int,float) or row[key]<0):
            raise ValueError('invalid_browser_timestamp')
    if kind in SOURCE_EVENTS:
        start,end=row['scheduled_source_start_frame'],row['scheduled_source_end_frame']
        speech=row['speech_end_sample'];annotation=row['annotated_speech_end_frame']
        if (not _integer(start) or not _integer(end) or row['sample_start']!=0
                or row['sample_domain']!='fixture_source_pcm'
                or end!=start+(row['sample_end']*rate+23999)//24000
                or row['endpoint_frame_mapping']!='first_context_frame_at_or_after_source_endpoint'
                or (speech is None)!=(row['annotation_kind'] is None)
                or (speech is None)!=(annotation is None)):
            raise ValueError('invalid_source_annotation_or_schedule')
        if speech is not None and (not _integer(speech) or speech>row['sample_end']
                or annotation!=start+(speech*rate+23999)//24000):
            raise ValueError('invalid_source_annotation_frame')
    return row


def build_report(events, response_turns, final_responses, *, session_id=None, source_specs=None):
    """Join explicit fixture/response aliases; never infer causality from timing."""
    report=dict(schema='sophon.s1.latency-report.v1',measurement_status='incomplete',
        budget_status='unconfigured',scope='controlled_fixture_source_to_local_render',
        trace_complete=False,physical_audibility='unverified',turns=[],reasons=[])
    if not isinstance(events,list) or len(events)>1024:
        report['reasons']=['invalid_event_budget'];return report
    schedules={};sources={};renders={};receipts={}
    stable=('clock_origin','render_sample_rate_hz','source_id','fixture_id','scenario_turn',
        'annotation_kind','speech_end_sample','sample_start','sample_end','sample_rate_hz','sample_domain',
        'scheduled_source_start_frame','scheduled_source_end_frame','annotated_speech_end_frame',
        'endpoint_frame_mapping')
    try:
        for row in events:
            validate_event(row);kind=row['event']
            if kind in SOURCE_EVENTS:
                turn=row['scenario_turn'];sid=row['source_id']
                if type(turn) is not int or turn not in (1,2,3) or not isinstance(sid,str):
                    raise ValueError('unbound_source')
                if kind=='fixture_source_scheduled':
                    if sid in schedules:raise ValueError('duplicate_source')
                    spec=source_specs.get(turn) if source_specs is not None else None
                    if source_specs is not None and (not spec or any(row[k]!=spec[k] for k in
                            ('fixture_id','sample_end','sample_rate_hz'))):
                        raise ValueError('source_fixture_mismatch')
                    schedules[sid]=row
                else:
                    scheduled=schedules.get(sid)
                    if not scheduled or any(row[k]!=scheduled[k] for k in stable):
                        raise ValueError('source_completion_unbound')
                    if kind=='fixture_source_cancelled':
                        if turn in sources:raise ValueError('source_already_completed')
                        sources[turn]=dict(completed=False)
                    else:
                        if (turn in sources or row['completion_eligible'] is not True
                                or row['render_frame']<row['scheduled_source_end_frame']
                                or row['consumed_samples']!=row['sample_end']):
                            raise ValueError('source_not_naturally_completed')
                        sources[turn]=dict(clock_domain=row['clock_domain'],clock_origin=row['clock_origin'],
                            render_sample_rate_hz=row['render_sample_rate_hz'],completed=True,
                            source_start_frame=row['scheduled_source_start_frame'],
                            source_end_frame=row['scheduled_source_end_frame'],
                            speech_end_frame=row['annotated_speech_end_frame'])
            else:
                rid=row['response_id']
                if (not isinstance(rid,str) or rid not in response_turns
                        or session_id is not None and row['session_id']!=session_id):
                    raise ValueError('unbound_response')
                selected=receipts if kind=='browser_first_audio_received' else renders
                if rid in selected:raise ValueError('duplicate_first_audio_boundary')
                selected[rid]=row
    except (ValueError,TypeError,KeyError,OverflowError):
        report['reasons']=['invalid_or_unbound_browser_trace'];return report
    for turn in (1,2,3):
        source=sources.get(turn)
        selected=[r for rid,r in renders.items() if response_turns[rid]==turn]
        for row in selected:
            receipt=receipts.get(row['response_id'])
            if (receipt is None or any(receipt[k]!=row[k] for k in
                    ('session_id','response_id','delivery_id','audio_generation_id'))
                    or receipt['clock_origin']!=row['report_received_clock_origin']
                    or row['report_received_clock_domain']!='browser_perf_now'):
                report['reasons']=['unbound_receive_render_mapping'];return report
        same_clock=bool(source) and all(r['clock_origin']==source.get('clock_origin')
            and r['render_sample_rate_hz']==source.get('render_sample_rate_hz') for r in selected)
        first=min(selected,key=lambda r:r['render_frame']) if selected and same_clock else None
        final=renders.get(final_responses.get(turn))
        any_metric=calculate_turn(source,first)
        final_metric=calculate_turn(source,final)
        row=dict(scenario_turn=turn,turn_kind='tool' if turn==2 else 'non_tool',
            first_any_audio=any_metric,first_final_audio=final_metric,
            final_response_id=final_responses.get(turn),
            browser_first_audio_receive_to_first_render_report_receipt_ms=(
                final.get('browser_first_audio_receive_to_first_render_report_receipt_ms') if final else None))
        report['turns'].append(row)
    if all(t['first_any_audio']['measurement_status']=='complete'
           and t['first_final_audio']['measurement_status']=='complete' for t in report['turns']):
        report['measurement_status']='complete'
    return report


def recorded_report(directory, rows, session_id):
    """Recompute offline rather than trust a summary's claimed performance result."""
    import json
    from . import s1_browser_scenario as legacy
    tool=legacy.api()
    responses={};finals={};specs={}
    for row in rows:
        turn=row['scenario_turn']
        if row['event']=='input_sent':
            specs[turn]=dict(fixture_id='fixture_'+row['fixture_sha256'][:32],
                            sample_end=row['sample_end'],sample_rate_hz=row['sample_rate_hz'])
        if row['event']=='response_done':
            if row['response_id'] in responses and responses[row['response_id']]!=turn:
                return build_report(None,{}, {})
            responses[row['response_id']]=turn
        if row['event']=='reply_render_drained':finals[turn]=row['response_id']
    path=tool.checked_path(directory/'latency-events.jsonl',exists=False)
    if not path.exists():return build_report([],responses,finals)
    try:
        raw=tool.bounded_file(path,4*1024*1024).decode('utf-8')
        lines=raw.splitlines()
        if len(lines)>1024 or any(len(x)>8192 for x in lines):raise ValueError()
        events=[tool.parse_json(line) for line in lines]
        collection=tool.checked_path(directory/'latency-collection.json',exists=False)
        if collection.exists():
            state=tool.parse_json(tool.bounded_file(collection,2048))
            if (not isinstance(state,dict) or set(state)!={'schema','complete','events_retained'}
                    or state['schema']!='sophon.s1.latency-collection.v1' or state['complete'] is not True
                    or type(state['events_retained']) is not int or state['events_retained']!=len(events)):
                raise ValueError('incomplete_latency_collection')
    except (ValueError,UnicodeError,tool.SmokeError):
        return build_report(None,responses,finals)
    return build_report(events,responses,finals,session_id=session_id,source_specs=specs)
