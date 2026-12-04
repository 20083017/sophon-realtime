"""Opt-in CLOSED mock operation lifetime, separate from replace-on-handle runtime.

One loop/session/admission; no planner, provider cancellation, persistence, native
speech or device I/O. Trusted dispositions are injected, never parsed from words
or public packets. All callbacks must eventually finish after cancellation; the
owner fences synchronously and joins them, rather than abandoning their effects.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import Enum
import math
from typing import Awaitable, Callable, Protocol

from .mario_mock import Admission, MockMario, Receipt, digest

SCHEMA = 'sophon-mario-pending-v1'


class PendingError(ValueError):
    """Fixed payload-free lifecycle rejection."""


class Disposition(Enum):
    UNKNOWN = 'unknown'
    BACKCHANNEL = 'verified-backchannel'
    CORRECTION = 'committed-correction'
    AUDIO_CANCEL = 'audio-cancellation'
    BUSINESS_CANCEL = 'business-cancellation-intent'


class Clock(Protocol):
    def now(self) -> float: ...
    async def wait_until(self, deadline: float) -> None: ...


class MonotonicClock:
    def now(self) -> float:
        return asyncio.get_running_loop().time()

    async def wait_until(self, deadline: float) -> None:
        await asyncio.sleep(max(0, deadline - self.now()))


@dataclass(frozen=True, repr=False)
class SpeechToken:
    admission: Admission
    revision: int


@dataclass(frozen=True)
class Delivery:
    delivery_id: str
    audio_generation: int
    kind: str
    session_sha256: str
    operation_sha256: str
    input_sha256: str
    generation: int
    state_revision: int
    speech_revision: int


class ClosedSpeechSink:
    """Independent *simulated* audible owner. No audio/text/network is emitted.

    Delayed test subclasses must recheck eligible() at their simulated effect
    boundary. Return/ACK alone never grants or restores a delivery lease.
    """
    capability = 'closed-mock-independent-speech-v1'

    def __init__(self):
        self.active: Delivery | None = None
        self.max_active = 0

    async def start(self, delivery: Delivery, eligible: Callable[[], bool]) -> bool:
        if not eligible():
            return False
        if self.active is not None:
            raise PendingError('competing-mock-speech-owner')
        self.active = delivery
        self.max_active = max(self.max_active, 1)
        return True

    async def flush(self, delivery: Delivery) -> None:
        if self.active is delivery:
            self.active = None


MockWork = Callable[[Admission, Callable[[], Receipt]], Awaitable[Receipt | None]]
Terminal = Callable[[Receipt, Delivery, Callable[[], bool]], Awaitable[None]]


class PendingMockOperation:
    """MockMario owns commit; this component owns independent delivery leases.

    dispatch() arms one t+600ms timer and retains all work. wait() is shielded;
    callers close() in finally. The injected commit closure can apply only this
    CLOSED mock. Deadlines never settle an unknown business outcome as failure.
    """
    def __init__(self, mock: MockMario, *, clock: Clock | None = None,
                 speech_sink: ClosedSpeechSink | None = None,
                 is_current: Callable[[Admission], bool] = lambda _: True):
        self.mock, self.clock, self.speech_sink = mock, clock or MonotonicClock(), speech_sink
        self._is_current = is_current
        self.admission: Admission | None = None
        self.deadline = 0.0
        self.dispatched = False
        self.closed = False
        self.operation = 'not-admitted'
        self.speech = 'eligible'
        self.speech_before_close = None
        self.disposition = 'none'
        self.terminal_decision = 'not-attempted'
        self.business_cancel_intent = False
        self._revoked = False
        self._prevent_dispatch = False
        self._speech_revision = 0
        self._speech_token: SpeechToken | None = None
        self._delivery: Delivery | None = None
        self._filler: Delivery | None = None
        self._filler_sink: ClosedSpeechSink | None = None
        self._audio_generation = 0
        self._terminal: Receipt | None = None
        self._terminal_attempted = False
        self._timer: asyncio.Task | None = None
        self._work: asyncio.Task | None = None
        self._release: asyncio.Task | None = None
        self._cleanup: asyncio.Task | None = None
        self._retirement: asyncio.Task | None = None
        self._output_lock = asyncio.Lock()
        self.filler = 'not-armed'
        self.filler_releases = 0
        self.terminal_handoffs = 0
        self.error: str | None = None

    @property
    def receipt(self) -> Receipt | None:
        return self.mock.receipt

    def _check_lifecycle(self) -> None:
        if asyncio.current_task() in (self._timer, self._work, self._release, self._retirement, self._cleanup):
            raise PendingError('lifecycle-from-owned-callback')

    def _identity(self, admission: Admission) -> None:
        if type(admission) is not Admission or admission != self.admission:
            raise PendingError('wrong-operation-identity')

    def admit(self, admission: Admission, *, deadline: float) -> bool:
        if self.closed:
            raise PendingError('owner-closed')
        if self.admission is not None:
            if admission == self.admission and deadline == self.deadline:
                return False
            raise PendingError('one-admission-per-session')
        self.mock.validate_admission(admission)
        if (type(deadline) not in (int, float) or not math.isfinite(deadline)
                or deadline <= self.clock.now() or admission.expected_revision != self.mock.revision
                or self.mock.receipt is not None):
            raise PendingError('stale-admission-revision-or-deadline')
        self.admission, self.deadline, self.operation = admission, deadline, 'admitted'
        return True

    def _context(self, *, applied: bool) -> bool:
        a = self.admission
        return (not self.closed and a is not None and a.session_id == self.mock.session_id
                and self.clock.now() < self.deadline and self._is_current(a)
                and self.mock.revision == a.expected_revision + int(applied))

    def dispatch(self, work: MockWork | None = None) -> bool:
        if self.dispatched or self.admission is None:
            raise PendingError('dispatch-once-after-admission')
        if self._prevent_dispatch or not self._context(applied=False):
            self.operation = 'not-started'
            return False
        self.dispatched, self.operation = True, 'pending'
        due = self.clock.now() + .600
        self.filler = 'armed'
        self._timer = asyncio.create_task(self._expire(due), name='mario-pending-filler')
        self._work = asyncio.create_task(self._run(work), name='mario-pending-work')
        return True

    def _commit(self) -> Receipt:
        if not self.dispatched or not self._context(applied=self.receipt is not None):
            raise PendingError('stale-mock-commit')
        receipt = self.mock.execute(self.admission)
        self.operation = 'applied'
        self._cancel_timer()
        if self._retirement is None:
            self._retirement = asyncio.create_task(self._flush_filler(), name='mario-pending-retirement')
        return receipt

    def record_terminal(self, admission: Admission, receipt: Receipt) -> bool:
        self._identity(admission)
        if (receipt is not self.receipt or type(receipt) is not Receipt
                or receipt.session_sha256 != digest(admission.session_id)
                or receipt.operation_sha256 != digest(admission.operation_id)
                or receipt.input_sha256 != admission.input_sha256
                or receipt.original_input_sha256 != digest(admission.original_input)
                or receipt.task_sha256 != digest(admission.model_task)
                or receipt.generation != admission.generation
                or receipt.before_revision != admission.expected_revision
                or receipt.after_revision != admission.expected_revision + 1):
            raise PendingError('unverified-mock-terminal')
        if self._terminal is receipt:
            return False
        if not self._context(applied=True):
            raise PendingError('stale-terminal-context')
        self._terminal, self.operation = receipt, 'applied'
        self._cancel_timer()
        return True

    async def _run(self, work: MockWork | None) -> Receipt | None:
        try:
            result = await work(self.admission, self._commit) if work else self._commit()
            if result is not None:
                self.record_terminal(self.admission, result)
            else:
                self.operation = 'applied' if self.receipt else 'outcome-unknown'
            return self._terminal
        except asyncio.CancelledError:
            raise
        except Exception:
            self.error = 'mock-work-or-terminal-rejected'
            self.operation = 'applied' if self.receipt else 'outcome-unknown'
            return None
        finally:
            self._cancel_timer()
            if self._retirement is not None:
                await asyncio.shield(self._retirement)
            else:
                await self._flush_filler()

    @property
    def work_done(self) -> bool:
        return self._work is None or self._work.done()

    async def wait(self) -> Receipt | None:
        self._check_lifecycle()
        return await asyncio.shield(self._work) if self._work else None

    def _cancel_timer(self) -> None:
        if self._timer is not None and not self._timer.done() and not self._timer.cancelling():
            self._timer.cancel()
        if self.filler == 'armed':
            self.filler = 'retired'

    def _speech_allowed(self) -> bool:
        return not self._revoked and self.speech == 'eligible'

    def _new_delivery(self, kind: str) -> Delivery:
        a = self.admission
        self._audio_generation += 1
        scope = digest(repr((a.session_id, a.operation_id, a.generation, a.input_sha256)))
        delivery = Delivery(f'{scope}:{self._audio_generation}',
                            self._audio_generation, kind, digest(a.session_id), digest(a.operation_id),
                            a.input_sha256, a.generation, self.mock.revision, self._speech_revision)
        self._delivery = delivery
        return delivery

    def ack(self, delivery: Delivery) -> bool:
        return (type(delivery) is Delivery and self._delivery is delivery and self._speech_allowed()
                and delivery.speech_revision == self._speech_revision
                and self._context(applied=self.receipt is not None)
                and delivery.state_revision == self.mock.revision
                and (delivery.kind != 'interim_filler' or self.operation == 'pending'))

    async def _expire(self, due: float) -> None:
        try:
            await self.clock.wait_until(due)
            async with self._output_lock:
                if (self.clock.now() < due or self.operation != 'pending'
                        or not self._context(applied=False) or not self._speech_allowed()):
                    self.filler = 'held'
                    return
                sink = self.speech_sink
                if (not isinstance(sink, ClosedSpeechSink)
                        or sink.capability != ClosedSpeechSink.capability):
                    self.filler = 'unavailable'
                    return
                delivery = self._new_delivery('interim_filler')
                self._filler, self._filler_sink = delivery, sink
                accepted = await sink.start(delivery, lambda: self.ack(delivery))
                if accepted and self.ack(delivery):
                    self.filler_releases += 1
                    self.filler = 'released-closed-mock'
                else:
                    self._delivery = None
                    await sink.flush(delivery)
                    self.filler = 'retired'
        except asyncio.CancelledError:
            raise
        except Exception:
            self._delivery = None
            self.filler = 'sink-failed'
            self.error = 'closed-speech-sink-failure'
            if self._filler_sink is not None and self._filler is not None:
                try:
                    await self._filler_sink.flush(self._filler)
                except Exception:
                    self.error = 'closed-speech-sink-cleanup-failure'

    async def _flush_filler(self, *, cancel_timer: bool = True) -> None:
        if cancel_timer:
            self._cancel_timer()
            if self._timer is not None:
                await asyncio.shield(asyncio.gather(self._timer, return_exceptions=True))
        async with self._output_lock:
            filler = self._filler
            if filler is not None:
                if self._delivery is filler:
                    self._delivery = None
                if self._filler_sink is not None:
                    await self._filler_sink.flush(filler)
                self._filler, self._filler_sink = None, None
                self.filler = 'retired'

    def fence(self) -> None:
        """Fence before cancellation; this is not business cancellation."""
        self._revoked = True
        self.speech = 'invalidated'
        self._speech_revision += 1
        self._speech_token = None
        self._delivery = None
        self._cancel_timer()

    async def _stop_release(self) -> None:
        if self._release is not None and not self._release.done():
            if not self._release.cancelling():
                self._release.cancel()
            await asyncio.shield(asyncio.gather(self._release, return_exceptions=True))

    async def user_speaking(self, admission: Admission) -> SpeechToken:
        self._check_lifecycle()
        self._identity(admission)
        if self.closed:
            raise PendingError('owner-closed')
        self._speech_revision += 1
        self.speech = 'held'
        self._delivery = None
        speech = SpeechToken(admission, self._speech_revision)
        self._speech_token = speech
        await self._stop_release()
        await self._flush_filler(cancel_timer=self._filler is not None)
        return speech

    async def finalize(self, speech: SpeechToken, disposition: Disposition) -> bool:
        self._check_lifecycle()
        if (type(disposition) is not Disposition or self.closed
                or speech is not self._speech_token or speech.revision != self._speech_revision):
            raise PendingError('untrusted-or-stale-disposition')
        self._identity(speech.admission)
        self.disposition = disposition.value
        self._speech_token = None
        if disposition is Disposition.BACKCHANNEL:
            self.speech = 'invalidated' if self._revoked else 'eligible'
        elif disposition is Disposition.UNKNOWN:
            self.speech = 'held'
        else:
            self._revoked = True
            self.speech = 'invalidated'
            self._delivery = None
            if disposition is Disposition.CORRECTION:
                self._prevent_dispatch = True
            if disposition is Disposition.BUSINESS_CANCEL:
                self.business_cancel_intent = True
                self._prevent_dispatch = True
        await self._flush_filler(cancel_timer=self._revoked or self._filler is not None)
        return True

    async def release(self, terminal: Terminal) -> bool:
        self._check_lifecycle()
        # Retained/shielded handoff: close can fence, cancel and JOIN its callback.
        if (self._terminal is None or self._terminal_attempted or not self._speech_allowed()
                or not self._context(applied=True)):
            if not self._terminal_attempted:
                self.terminal_decision = 'held'
            return False
        self._terminal_attempted = True
        self.terminal_decision = 'queued-for-flush'
        self._release = asyncio.create_task(self._handoff(terminal), name='mario-pending-terminal')
        return await asyncio.shield(self._release)

    async def _handoff(self, terminal: Terminal) -> bool:
        await self._flush_filler()
        async with self._output_lock:
            if not self._speech_allowed() or not self._context(applied=True):
                self.terminal_decision = 'held-after-flush'
                return False
            delivery = self._new_delivery('terminal')
            self.terminal_handoffs += 1
            self.terminal_decision = 'handoff-started-not-transport-ack'
            try:
                await terminal(self._terminal, delivery, lambda: self.ack(delivery))
            except BaseException:
                self._delivery = None
                self.terminal_decision = 'callback-failed-or-cancelled'
                raise
            self.terminal_decision = 'handed-off' if self.ack(delivery) else 'retired-handoff'
            return self.ack(delivery)

    async def _close(self) -> None:
        for task in (self._timer, self._work, self._release):
            if task is not None and not task.done() and not task.cancelling():
                task.cancel()
        await asyncio.gather(*(t for t in (self._timer, self._work, self._release, self._retirement) if t is not None),
                             return_exceptions=True)
        await self._flush_filler()
        if self.receipt is not None:
            self.operation = 'applied'
        elif self.dispatched:
            self.operation = 'outcome-unknown'

    async def close(self) -> None:
        """No forced timeout can safely kill an uncooperative injected callback."""
        self._check_lifecycle()
        if self._cleanup is None:
            self.speech_before_close = self.speech
            self.closed = True
            self.fence()
            self._cleanup = asyncio.create_task(self._close(), name='mario-pending-cleanup')
        interrupted = False
        while not self._cleanup.done():
            try:
                await asyncio.shield(self._cleanup)
            except asyncio.CancelledError:
                interrupted = True
        self._cleanup.result()
        if interrupted:
            raise asyncio.CancelledError

    def metadata(self) -> dict[str, object]:
        return {'schema':SCHEMA, 'producer':'sophon_live.mario_pending', 'producer_version':1,
                'operation':self.operation, 'speech':self.speech,
                'speech_before_close':self.speech_before_close, 'disposition':self.disposition,
                'terminal_decision':self.terminal_decision,
                'business_cancel_intent':self.business_cancel_intent,
                'receipt_id':self.receipt.receipt_id if self.receipt else None,
                'filler':self.filler, 'filler_releases':self.filler_releases,
                'terminal_handoffs':self.terminal_handoffs, 'progress_slot_writes':0,
                'closed_mock_speech_only':True, 'native_speech_capability':False,
                'error':self.error, 'closed':self.closed,
                'fake_speech_active':bool(self._filler_sink and self._filler_sink.active is not None),
                'cleanup_pending':int(bool(self._filler_sink and self._filler_sink.active is not None))+sum(t is not None and not t.done()
                                      for t in (self._timer, self._work, self._release, self._retirement))}
