"""Pure same-audio-clock calculations; no browser, audio device or model."""
import unittest
from live import s1_browser_latency as latency


class LatencyTests(unittest.TestCase):
    def source(self, **extra):
        return dict(clock_domain='browser_audiocontext',clock_origin='context_1',
            render_sample_rate_hz=48000,source_start_frame=0,source_end_frame=48000,
            speech_end_frame=24000,completed=True,**extra)

    def render(self, **extra):
        result=dict(clock_domain='browser_audiocontext',clock_origin='context_1',
                    render_frame=72000,render_sample_rate_hz=48000)
        result.update(extra);return result

    def test_exact_frame_difference_not_rounded_timestamp_subtraction(self):
        result=latency.calculate_turn(self.source(),self.render())
        self.assertEqual(result['source_speech_end_to_first_render_ms'],1000.0)
        self.assertEqual(result['source_audio_end_to_first_render_ms'],500.0)
        self.assertEqual(result['measurement_status'],'complete')
        self.assertEqual(result['budget_status'],'unconfigured')
        self.assertEqual(result['resolution_ms'],0.021)

    def test_unknown_speech_end_is_not_wav_eof_or_zero(self):
        source=self.source();source['speech_end_frame']=None
        result=latency.calculate_turn(source,self.render())
        self.assertIsNone(result['source_speech_end_to_first_render_ms'])
        self.assertEqual(result['source_audio_end_to_first_render_ms'],500.0)
        self.assertEqual(result['measurement_status'],'incomplete')

    def test_other_origin_or_domain_cannot_be_subtracted(self):
        for extra in ({'clock_origin':'context_2'}, {'clock_domain':'browser_perf_now'},
                      {'render_sample_rate_hz':44100}):
            with self.subTest(extra=extra):
                result=latency.calculate_turn(self.source(),self.render(**extra))
                self.assertIsNone(result['source_audio_end_to_first_render_ms'])
                self.assertIsNone(result['source_speech_end_to_first_render_ms'])

    def test_overlap_preserves_negative_latency(self):
        result=latency.calculate_turn(self.source(),self.render(render_frame=12000))
        self.assertEqual(result['source_speech_end_to_first_render_ms'],-250.0)
        self.assertTrue(result['overlaps_source_speech'])

    def test_budget_failure_is_not_functional_failure(self):
        result=latency.calculate_turn(self.source(),self.render(),budget_ms=900)
        self.assertEqual(result['budget_status'],'exceeded')
        self.assertNotIn('functional_result',result)
        self.assertEqual(result['measurement_status'],'complete')

    def test_cancel_or_invalid_frames_never_make_complete_measurement(self):
        for key,value in (('completed',False),('source_end_frame',True),('speech_end_frame',-1)):
            source=self.source();source[key]=value
            result=latency.calculate_turn(source,self.render(),budget_ms=1000)
            self.assertEqual(result['measurement_status'],'incomplete')
            self.assertNotEqual(result['budget_status'],'pass')

    def test_invalid_budgets_reject(self):
        for value in (0,-1,True,float('inf'),float('nan')):
            with self.assertRaises(ValueError):
                latency.calculate_turn(self.source(),self.render(),budget_ms=value)


class BrowserTraceTests(unittest.TestCase):
    def source_event(self, kind='fixture_source_scheduled'):
        return dict(schema=latency.SCHEMA,event=kind,
            ts_utc='2026-12-08T00:00:00.000Z',utc_observation_boundary='page_scheduled_future_source',
            boundary='page_scheduled_future_source',clock_domain='browser_audiocontext',clock_origin='ctx_1',
            render_frame=3,render_sample_rate_hz=48000,render_clock_ms=0.063,
            response_id=None,turn_id=None,generation_id=None,delivery_id=None,
            speculative_release='unknown',trace_complete=False,source_id='source_1',
            fixture_id='fixture_1',scenario_turn=1,annotation_kind=None,speech_end_sample=None,
            sample_start=0,sample_end=24000,consumed_samples=0,sample_rate_hz=24000,
            sample_domain='fixture_source_pcm',scheduled_source_start_frame=4800,
            scheduled_source_end_frame=52800,annotated_speech_end_frame=None,
            endpoint_frame_mapping='first_context_frame_at_or_after_source_endpoint',completion_eligible=True)

    def test_javascript_half_rounding_does_not_drop_real_frame_marker(self):
        row=self.source_event()
        self.assertEqual(round(3*1000/48000,3),0.062)
        self.assertIs(latency.validate_event(row),row)
        row['render_clock_ms']=0.064
        with self.assertRaises(ValueError):latency.validate_event(row)

    def test_source_schedule_is_not_completed_consumption(self):
        row=self.source_event()
        self.assertEqual(row['consumed_samples'],0)
        report=latency.build_report([row],{}, {})
        self.assertEqual(report['measurement_status'],'incomplete')
        self.assertIsNone(report['turns'][0]['first_any_audio']['source_audio_end_to_first_render_ms'])


class FullReportTests(unittest.TestCase):
    source_event = BrowserTraceTests.source_event
    def fixture_events(self):
        from copy import deepcopy
        events=[];owners={};finals={}
        for turn in (1,2,3):
            source=self.source_event();start=turn*240000
            source.update(source_id=f'source_{turn}',fixture_id=f'fixture_{turn}',scenario_turn=turn,
                render_frame=start-4800,render_clock_ms=round((start-4800)/48,3),
                scheduled_source_start_frame=start,scheduled_source_end_frame=start+48000,
                annotated_speech_end_frame=start+24000,speech_end_sample=12000,
                annotation_kind='test_defined_speech_boundary')
            end=deepcopy(source);end.update(event='fixture_source_completed',consumed_samples=24000,
                render_frame=start+48128,render_clock_ms=round((start+48128)/48,3))
            events.extend((source,end))
            ids=(f'ack_{turn}',f'final_{turn}') if turn==2 else (f'final_{turn}',)
            finals[turn]=f'final_{turn}'
            for i,rid in enumerate(ids):
                owners[rid]=turn;frame=start+72000+i*24000
                common=dict(schema=latency.SCHEMA,ts_utc='2026-12-08T00:00:00.000Z',
                    utc_observation_boundary='controlled_test_boundary',boundary='controlled_test_boundary',
                    session_id='session_1',response_id=rid,delivery_id=f'delivery_{rid}',
                    audio_generation_id=f'audio_{rid}',identity_scope='client_local_s1_delivery',
                    turn_id=None,generation_id=None,native_generation_id=None,speculative_release='unknown',
                    trace_complete=False,sample_domain='transmitted_source_pcm',sample_rate_hz=24000,
                    sample_start=0,sample_end=0,consumed_samples=0)
                received=dict(common,event='browser_first_audio_received',mono_ms=turn*1000,
                    clock_domain='browser_perf_now',clock_origin='page_1')
                rendered=dict(common,event='browser_first_source_render',render_frame=frame,
                    render_sample_rate_hz=48000,render_clock_ms=round(frame/48,3),
                    clock_domain='browser_audiocontext',clock_origin='ctx_1',source_sample=0,
                    report_received_mono_ms=turn*1000+20,report_received_clock_domain='browser_perf_now',
                    report_received_clock_origin='page_1',
                    browser_first_audio_receive_to_first_render_report_receipt_ms=20)
                events.extend((received,rendered))
        return events,owners,finals

    def test_three_turn_known_annotations_separate_first_ack_and_final_tool_audio(self):
        events,owners,finals=self.fixture_events()
        report=latency.build_report(events,owners,finals,session_id='session_1')
        self.assertEqual(report['measurement_status'],'complete',report)
        self.assertEqual(report['budget_status'],'unconfigured')
        tool=report['turns'][1]
        self.assertEqual(tool['first_any_audio']['source_speech_end_to_first_render_ms'],1000.0)
        self.assertEqual(tool['first_final_audio']['source_speech_end_to_first_render_ms'],1500.0)

    def test_unmatched_completion_and_clock_mapping_never_qualify(self):
        events,owners,finals=self.fixture_events();events.pop(0)
        self.assertEqual(latency.build_report(events,owners,finals)['measurement_status'],'incomplete')
        events,owners,finals=self.fixture_events()
        events[-1]['report_received_clock_origin']='other_page'
        self.assertEqual(latency.build_report(events,owners,finals)['measurement_status'],'incomplete')
