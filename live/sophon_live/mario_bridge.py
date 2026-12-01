"""Opt-in isolated development adapter; importing this module opens nothing.

The regular Live client protocol is unchanged. This adapter owns generated
business history only, not speech readiness, native cancellation or audibility.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import hashlib
import importlib
import importlib.util
import json
import logging
import os
import time
from pathlib import Path
import ssl
import sys
from urllib.parse import urlsplit
import uuid

from .mario_reply import parse_mario_reply, parse_mario_reply_v2, parse_mario_reply_v3
from .mario_runtime import MarioRequest, MarioRuntime
from .logging_utils import Context, configure

log = logging.getLogger("sophon_live.mario_bridge")
configure(log)


def _directory(value: object) -> Path:
    if not isinstance(value, str) or not value.startswith("/"):
        raise ValueError("An absolute isolated Linux directory is required.")
    path = Path(value)
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError("Linked development bindings are forbidden.")
    if path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("Missing or noncanonical development directory.")
    return path


@dataclass(frozen=True, repr=False)
class DevBindings:
    development_root: Path
    mario_root: Path
    assets_root: Path
    runtime_root: Path
    fixtures_root: Path
    sessions_root: Path
    logs_root: Path
    reports_root: Path
    model: dict = field(repr=False)
    ca_bundle: str = field(repr=False)
    config: dict = field(repr=False)

    @classmethod
    def from_config(cls, config: dict) -> DevBindings:
        try:
            b = config["development_integration"]
            if (b["plan_id"] != "2026-11-25-sophon-mario-development-integration"
                    or b["activation_authorized"] is not False or b["normal_observe_enabled"] is not False):
                raise ValueError("Only non-activating isolated Mario development is supported.")
            root = _directory(b["development_root"])
            mario, runtime = _directory(b["mario_library_root"]), _directory(b["runtime_root"])
            source = _directory(config["remote_source_root"])
            reference = _directory(config["mario_reference_root"])
            assets = _directory(b["mario_assets_root"])
            if (mario != root / "Mario" or runtime != root / "runtime" or source != root / "sophon-realtime"
                    or b["sophon_source_root"] != str(source) or assets != mario / "script-system"
                    or root.is_relative_to(reference) or reference.is_relative_to(root)):
                raise ValueError("Unsafe isolated development roots.")
            dirs = [_directory(b[key + "_root"]) for key in ("fixtures", "sessions", "logs", "reports")]
            if any(path != runtime / name for path, name in zip(dirs, ("fixtures", "sessions", "logs", "reports"))):
                raise ValueError("Runtime resources must stay in their bound isolated directories.")
            ownership_path = Path(b["resource_ownership_receipt"])
            if ownership_path != runtime / "reports/p1-source-copy/ownership.json" or ownership_path.is_symlink():
                raise ValueError("Invalid resource ownership receipt.")
            ownership = json.loads(ownership_path.read_text(encoding="utf-8"))
            if ownership["token"] != b["ownership_token"]:
                raise ValueError("Development ownership differs.")
            for rel, identity in ownership["directories"].items():
                path = root / rel
                if not path.resolve(strict=True).is_relative_to(root) or path.is_symlink():
                    raise ValueError("Ownership path escaped development root.")
                st = path.stat()
                if (st.st_dev, st.st_ino) != (identity["dev"], identity["ino"]):
                    raise ValueError("Owned resource identity changed.")
            manifest_path = Path(b["source_manifest"])
            if manifest_path != runtime / "reports/p1-source-copy/manifest.json" or manifest_path.is_symlink():
                raise ValueError("Invalid source manifest binding.")
            data = manifest_path.read_bytes()
            if hashlib.sha256(data).hexdigest() != b["source_manifest_sha256"]:
                raise ValueError("Source manifest changed.")
            manifest = json.loads(data)
            for entry in manifest["files"]:
                if entry["destination_relative"].startswith("script-system/"):
                    path = mario / entry["destination_relative"]
                    if (path.is_symlink() or not path.resolve(strict=True).is_relative_to(assets)
                            or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]):
                        raise ValueError("Immutable Mario assets changed.")
            budget = b["model_budget"]
            expected = {"max_total_requests": 6, "max_output_tokens_per_request": 1536,
                        "timeout_seconds_per_request": 30, "concurrency": 1, "automatic_retries": 0, "max_loop_rounds": 3}
            if any(type(budget[k]) is not int or budget[k] != v for k, v in expected.items()):
                raise ValueError("The shared model workload limits must not change.")
            model = dict(b["model"])
            url = urlsplit(model["base_url"])
            if (url.scheme not in ("http", "https") or not url.hostname or url.username or url.password
                    or url.query or url.fragment or url.path.rstrip("/") != "/v1" or not model["model_id"]):
                raise ValueError("Explicit safe model binding required.")
            tls = b["tls"]
            if tls["verify"] is not True:
                raise ValueError("TLS verification cannot be disabled.")
            return cls(root, mario, assets, runtime, *dirs, model, tls["ca_bundle"], dict(config))
        except (KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
            raise ValueError("Missing or unsafe isolated Mario configuration.") from None


def load_business_package(root: Path):
    """Load a real regular package by bound spec, without changing sys.path."""
    package_dir = root / "mario_business"
    expected = package_dir / "__init__.py"
    for name, module in tuple(sys.modules.items()):
        if name == "mario_business" or name.startswith("mario_business."):
            location = getattr(module, "__file__", None)
            if location is None or not Path(location).resolve().is_relative_to(package_dir.resolve()):
                raise ValueError("Mario package name is already bound to a different source.")
    if "mario_business" in sys.modules:
        return sys.modules["mario_business"]
    if not expected.is_file() or expected.is_symlink():
        raise ValueError("Bound Mario library package is missing.")
    spec = importlib.util.spec_from_file_location("mario_business", expected, submodule_search_locations=[str(package_dir)])
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load bound Mario library package.")
    module = importlib.util.module_from_spec(spec)
    before = set(sys.modules)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        for name in set(sys.modules) - before:
            if name == "mario_business" or name.startswith("mario_business."):
                del sys.modules[name]
        raise
    return module


class MarioFactory:
    """One real library/state manager and shared client gate; unique UID per Live."""

    @classmethod
    async def open(cls, bindings: DevBindings, *, transport=None, resource_root: Path | None = None,
                   reply_version: int = 1, fixture_workflow=None):
        if type(reply_version) is not int or reply_version not in (1, 2, 3):
            raise ValueError("Supported explicit Mario reply versions are 1, 2 and fixture-only 3.")
        if reply_version == 3:
            import httpx
            from .mario_vehicle_workflow import FixtureVehicleWorkflow
            if (resource_root is None or not isinstance(transport, httpx.MockTransport)
                    or not isinstance(fixture_workflow, FixtureVehicleWorkflow)
                    or fixture_workflow.bindings != bindings):
                raise ValueError("V3 requires CLOSED MOCK workflow and owned fixture resources.")
        elif fixture_workflow is not None:
            raise ValueError("Fixture workflow is available only with explicit V3.")
        if not isinstance(bindings, DevBindings):
            raise ValueError("Safe isolated bindings are required.")
        # Revalidate disk identities on explicit open, not merely at config load.
        if DevBindings.from_config(bindings.config) != bindings:
            raise ValueError("Bindings differ from their verified external configuration.")
        load_business_package(bindings.mario_root)
        library_type = importlib.import_module("mario_business.library").BusinessLibrary
        llm_module = importlib.import_module("mario_business.llm.llm_client")
        import httpx
        if resource_root is None:
            resources = bindings.sessions_root / ("library_" + uuid.uuid4().hex)
            resources.mkdir()
            budget_path = bindings.reports_root / "mario-qwen-budget.json"
            log_path = bindings.logs_root / (resources.name + ".jsonl")
        else:
            if not isinstance(transport, httpx.MockTransport):
                raise ValueError("A separate fixture budget is permitted only with mocked HTTP.")
            resources = resource_root.resolve(strict=True)
            if (resource_root.is_symlink() or not resources.is_relative_to(bindings.fixtures_root)
                    or (reply_version == 3 and any(p.is_symlink() for p in resource_root.parents))):
                raise ValueError("Test resources must be in owned fixtures.")
            budget_path = resources / "budget.json"
            log_path = resources / "events.jsonl"
        verify = ssl.create_default_context(cafile=bindings.ca_bundle)
        headers = {}
        key_env = bindings.model.get("api_key_env")
        if key_env:
            if not os.environ.get(key_env):
                raise ValueError("Required model credential environment is missing.")
            headers["Authorization"] = "Bearer " + os.environ[key_env]
        http = httpx.AsyncClient(base_url=bindings.model["base_url"].rstrip("/") + "/", headers=headers,
                                 verify=verify, transport=transport, timeout=30, follow_redirects=False, trust_env=False)
        client = llm_module.LLMClient(client=http, model=bindings.model["model_id"], budget=llm_module.RequestBudget(budget_path))
        factory = cls()
        factory.bindings = bindings
        factory.reply_version, factory.fixture_workflow = reply_version, fixture_workflow
        factory.bridges = set()
        factory.closed = False
        factory._close_task = None
        try:
            version_options = {} if reply_version == 1 else {"reply_version": reply_version}
            if reply_version == 3:
                version_options["fixture_workflow"] = fixture_workflow
            validator = {1: parse_mario_reply, 2: parse_mario_reply_v2, 3: parse_mario_reply_v3}[reply_version]
            factory.library = await library_type.open(assets_root=bindings.assets_root, store_path=resources / "business.db",
                                                       log_path=log_path, client=client, validator=validator,
                                                       **version_options)
        except BaseException:
            await client.close()
            raise
        return factory

    async def create(self, session_id, emit):
        if self.closed:
            raise RuntimeError("Mario factory is closed.")
        uid = await self.library.create_session()
        bridge = SessionBridge(self, uid, session_id, emit)
        self.bridges.add(bridge)
        return bridge

    async def _close(self):
        try:
            for bridge in list(self.bridges):
                await bridge.close()
        finally:
            await self.library.close()

    async def close(self):
        if self._close_task is None:
            self.closed = True
            for bridge in self.bridges:
                bridge.closed = True
                bridge.invalidate()
            self._close_task = asyncio.create_task(self._close(), name="mario-factory-close")
        interrupted = False
        while not self._close_task.done():
            try:
                await asyncio.shield(self._close_task)
            except asyncio.CancelledError:
                interrupted = True
        self._close_task.result()
        if interrupted:
            raise asyncio.CancelledError


@dataclass(frozen=True)
class BusinessContext:
    """Client-owned original query; task stays distinct, never customer words.

    This context is not a native committed-turn assertion. Server callers omit
    it and retain their existing task-based behavior.
    """

    original_query: str
    delegated_task: str


class SessionBridge:
    def __init__(self, factory, uid, session_id, emit):
        self.factory, self.uid, self.emit = factory, uid, emit
        self._diag = Context(log, "mario_bridge", gateway_session=session_id, mapping="local_owner")
        self.epoch = 0
        self.closed = False
        self.drivers = set()
        self._delivery = None
        self._business_context = None
        self.fixture_run = None
        self.runtime = MarioRuntime(session_id, self._business, self._emit)
        self._close_task = None

    @property
    def busy(self):
        return any(not task.done() for task in self.drivers)

    def valid(self, epoch, revision):
        state = self.factory.library.manager.get_session(self.uid)
        return not self.closed and epoch == self.epoch and state is not None and state.revision == revision

    def invalidate(self):
        # Synchronous fence BEFORE cancellation or callback/queued timer can run.
        self.epoch += 1
        self._diag.event("business_invalidate", "decision", "fenced", epoch=self.epoch, reason="local_invalidation", native_stop="unverified")
        workflow = getattr(self.factory, "fixture_workflow", None)
        if workflow is not None:
            workflow.invalidate(self.uid, self.epoch)
        self.runtime.invalidate()
        for task in tuple(self.drivers):
            task.cancel()

    def submit(self, event, *, turn_id, business_context: BusinessContext | None = None, fixture_selection=None):
        if self.closed:
            raise RuntimeError("Mario session bridge is closed.")
        if business_context is not None:
            if (not isinstance(business_context, BusinessContext)
                    or not isinstance(business_context.original_query, str)
                    or not business_context.original_query.strip()
                    or len(business_context.original_query.encode("utf-8")) > 8192
                    or business_context.delegated_task != event.get("delegation", {}).get("task")):
                raise ValueError("Invalid original-query business context.")
        workflow = getattr(self.factory, "fixture_workflow", None)
        if workflow is not None:
            if business_context is None or fixture_selection is None:
                raise ValueError("V3 requires original synthetic input and independent fixture selection.")
        elif fixture_selection is not None:
            raise ValueError("Fixture selection is unavailable in V1/V2.")
        self.invalidate()
        self._business_context = business_context
        if workflow is not None:
            self.fixture_run = workflow.begin(self.uid, self.epoch, fixture_selection,
                                              business_context.original_query, business_context.delegated_task)
        epoch = self.epoch
        self._diag.event("business_submit", "start", "scheduled", epoch=epoch, delegation_id=event["delegation"].get("id") if isinstance(event, dict) and isinstance(event.get("delegation"), dict) else None,
                         owner_id=turn_id, run_id=self.fixture_run.run_id if self.fixture_run is not None else None)
        task = asyncio.create_task(self._drive(event, turn_id, epoch), name="mario-live-driver")
        self.drivers.add(task)
        task.add_done_callback(self._driver_done)
        return epoch

    def update_fixture_context(self, selection):
        """Synchronous owner correction; old work can finish only as a receipt."""
        workflow = getattr(self.factory, "fixture_workflow", None)
        if workflow is None:
            raise ValueError("No fixture workflow is open.")
        workflow.update(self.fixture_run, selection)

    def _driver_done(self, task):
        self.drivers.discard(task)
        if not task.cancelled():
            task.exception()  # callback failures never retry or escape unobserved

    async def _drive(self, event, turn_id, epoch):
        if epoch != self.epoch or self.closed:
            self._diag.once("business_drop", reason="superseded", epoch=epoch)
            return
        await self.runtime.handle(event, turn_id=turn_id)

    async def _business(self, request: MarioRequest):
        epoch = self.epoch
        self._delivery = None
        workflow = getattr(self.factory, "fixture_workflow", None)
        run = self.fixture_run
        active = lambda: (not self.closed and self.epoch == epoch and self.runtime.is_active(request)
                          and (workflow is None or workflow.is_current(run)))
        started = time.monotonic()
        self._diag.event("business_run", "start", "attempt", epoch=epoch, delegation_id=request.delegation_id,
                         operation="business_run", model_role="external_unobserved")
        try:
            context = self._business_context
            user_input = request.task if context is None else context.original_query
            options = {} if workflow is None else {"fixture_run": run}
            result = await self.factory.library.run(self.uid, user_input, active=active, **options)
        except asyncio.CancelledError:
            self._diag.event("business_run", "terminal", "cancelled", epoch=epoch, delegation_id=request.delegation_id,
                             elapsed_ms=(time.monotonic() - started) * 1000, model_role="external_unobserved")
            raise
        except Exception as exc:
            self._diag.event("business_run", "terminal", "failed", epoch=epoch, delegation_id=request.delegation_id,
                             elapsed_ms=(time.monotonic() - started) * 1000, exception_type=type(exc).__name__, model_role="external_unobserved")
            outcome = self.factory.library.last_outcomes.get(self.uid)
            if active() and outcome is not None:
                self._delivery = (epoch, outcome.revision, request.delegation_id)
            raise
        self._diag.event("business_run", "terminal", "completed", epoch=epoch, revision=result.revision, delegation_id=request.delegation_id,
                         elapsed_ms=(time.monotonic() - started) * 1000, model_role="external_unobserved")
        self._delivery = (epoch, result.revision, request.delegation_id)
        return result.text

    async def _emit(self, event):
        delivery = self._delivery
        workflow = getattr(self.factory, "fixture_workflow", None)
        if (delivery is not None and self.valid(delivery[0], delivery[1])
                and (workflow is None or workflow.is_current(self.fixture_run))):
            await self.emit(event, *delivery)
            self._diag.event("business_publication", "output", "forwarded", epoch=delivery[0], revision=delivery[1], delegation_id=delivery[2], playback="unknown")
        else:
            self._diag.once("business_publication", reason="stale", epoch=self.epoch)

    async def drain(self):
        while self.drivers:
            tasks = tuple(self.drivers)
            await asyncio.gather(*tasks, return_exceptions=True)
            # gather of already-finished tasks may not suspend on Python 3.12.
            # Retire synchronously rather than spin ahead of done callbacks.
            for task in tasks:
                if task.done():
                    self._driver_done(task)

    async def _close(self):
        self.closed = True
        self.invalidate()
        await self.drain()
        await self.runtime.close()
        await self.factory.library.release_session(self.uid)
        workflow = getattr(self.factory, "fixture_workflow", None)
        if workflow is not None:
            workflow.release(self.uid)
        self.factory.bridges.discard(self)
        self._diag.event("business_close", "terminal", "completed")
        self._diag.close()

    async def close(self):
        if self._close_task is None:
            # Fence immediately, before the cleanup task is scheduled.
            self.closed = True
            self.invalidate()
            self._close_task = asyncio.create_task(self._close(), name="mario-bridge-close")
        interrupted = False
        while not self._close_task.done():
            try:
                await asyncio.shield(self._close_task)
            except asyncio.CancelledError:
                interrupted = True
            except Exception:
                self._diag.once("cleanup", reason="cleanup_incomplete")
                raise
        self._close_task.result()
        if interrupted:
            raise asyncio.CancelledError
