"""Direct read-only S1B scenario; historical two-tool evidence remains unchanged."""
from __future__ import annotations

from . import s1_browser_scenario as legacy

SCENARIO = 's1b-direct-tool-flow'
SEQUENCE_SCHEMA = 'sophon.s1.browser-sequence.v2'


class DirectSequence(legacy.Sequence):
    schema = SEQUENCE_SCHEMA
    scenario = SCENARIO
    required_tools = ('mario_skill',)

    def __init__(self, retain=False):
        super().__init__(retain)
        self.transcribed = set()
        self.asr_issues = {}
        self.latency_events = []
        self.final_responses = {}
        self.source_specs = {}

    def frame(self, direction, event):
        if direction != 'received':
            return
        kind = event.get('type')
        if kind == 'session.updated':
            if (event.get('session') or {}).get('tool_execution_policy')!='s1b_direct_readonly_v1':
                legacy.reject('direct_policy_unconfirmed')
            super().frame(direction,event)
        elif kind == 'input_audio_buffer.speech_started':
            item = legacy.alias(event.get('item_id'))
            if not self.turn or item in self.inputs or self.turn in self.inputs.values():
                legacy.reject('direct_input_identity_invalid')
            self.inputs[item] = self.turn
            self.emit('input_started', input_id=item)
        elif kind in ('conversation.item.input_audio_transcription.completed',
                       'conversation.item.input_audio_transcription.failed'):
            item=event.get('item_id')
            issue=None
            if not isinstance(item,str) or item not in self.inputs:
                issue='unbound_input'
            elif kind.endswith('.failed'):
                issue='failed'
            elif item in self.transcribed:
                issue='duplicate_or_conflict'
            else:
                try: value=legacy.text(event.get('transcript'))
                except legacy.api().SmokeError: issue='unavailable'
            if issue is not None:
                self.asr_issues[issue]=min(256,self.asr_issues.get(issue,0)+1)
                return
            self.transcribed.add(item)
            self.emit('input_transcription',owner_turn=self.inputs[item],input_id=item,text=value)
        elif kind == 'response.function_call_arguments.done':
            call = legacy.alias(event.get('call_id'))
            rid = legacy.alias(event.get('response_id'))
            item = legacy.alias(event.get('input_item_id'))
            name = event.get('name')
            args = legacy.tool_arguments(name, event.get('arguments'))
            if (self.turn != 2 or name != 'mario_skill' or self.calls
                    or self.inputs.get(item) != self.turn):
                legacy.reject('direct_tool_identity_or_order_invalid')
            self.calls[call] = (name, self.turn)
            self.tool_responses.add(rid)
            self.emit('tool_proposal', call_id=call, tool_name=name, arguments=args,
                      response_id=rid, input_id=item)
        else:
            super().frame(direction, event)

    def drained(self, snapshot):
        if snapshot.get('source_active'):
            return False
        result = super().drained(snapshot)
        if result:
            self.final_responses[self.turn] = self.records[-1]['response_id'] if self.retain else next(
                rid for rid,r in self.responses.items() if r['turn']==self.turn
                and r['done'] and r['text'] and r['nonzero'] and rid not in self.tool_responses
                and (self.turn!=2 or r['final_text_tool_count']==1))
        return result

    def source_metadata(self, audio):
        # User-reviewed energy proposals, not linguistic ground truth or WAV EOF.
        if type(self.turn) is not int or self.turn not in (1,2,3):
            legacy.reject('scenario_annotation_invalid')
        manifest=legacy.load_manifest(legacy.api().ROOT)
        entry=manifest['turns'][self.turn-1]
        legacy.validate_scenario_audio(audio,entry)
        metadata=dict(scenario_turn=self.turn,fixture_id='fixture_'+entry['sha256'][:32],
            speech_end_sample=entry['speech_end_sample'],
            annotation_kind=manifest['speech_end_annotation_provenance']['annotation_kind'])
        self.source_specs[self.turn]=dict(fixture_id=metadata['fixture_id'],
            sample_end=entry['samples'],sample_rate_hz=entry['sample_rate_hz'],
            speech_end_sample=metadata['speech_end_sample'],annotation_kind=metadata['annotation_kind'])
        return metadata

    def observe_latency(self, events):
        from .s1_browser_latency import SOURCE_EVENTS, validate_event
        if not isinstance(events,list) or len(self.latency_events)+len(events)>1024:
            self.latency_invalid=True
            return
        for row in events:
            try:
                validate_event(row)
                if row['event'] in SOURCE_EVENTS:
                    turn=row['scenario_turn']
                    spec=self.source_specs.get(turn) if type(turn) is int else None
                    if not spec or any(row[k]!=spec[k] for k in
                            ('fixture_id','sample_end','sample_rate_hz','speech_end_sample','annotation_kind')):
                        raise ValueError('source_annotation_pin_mismatch')
            except (ValueError,TypeError,KeyError,OverflowError):
                self.latency_invalid=True
                continue
            self.latency_events.append(row)

    def latency_report(self):
        from .s1_browser_latency import build_report
        if getattr(self,'latency_invalid',False):
            return dict(schema='sophon.s1.latency-report.v1',measurement_status='incomplete',
                budget_status='unconfigured',trace_complete=False,reasons=['invalid_browser_trace'])
        return build_report(self.latency_events,{rid:r['turn'] for rid,r in self.responses.items()},
                            self.final_responses,session_id=self.session,source_specs=self.source_specs)

    def write(self, output):
        super().write(output)
        if not self.retain:
            return
        import json
        target=legacy.api().checked_path(output/'latency-events.jsonl',exists=False)
        with target.open('x',encoding='utf-8') as stream:
            for row in self.latency_events:
                stream.write(json.dumps(row,ensure_ascii=True,allow_nan=False,separators=(',',':'))+'\n')
        legacy.api().write_new_json(output/'latency-collection.json',dict(
            schema='sophon.s1.latency-collection.v1',complete=not getattr(self,'latency_invalid',False),
            events_retained=len(self.latency_events)))
