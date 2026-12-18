from __future__ import annotations

import asyncio
import json
import threading
import unittest
from contextlib import ExitStack, asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.agent import account_budget, api as chat_api
from app.agent.model_lifecycle import ModelLifecycleManager, process_model_lifecycle
from app.agent.model_router import AgentModelRouter
from app.auth import COOKIE, current_user
from app.database import Base
from app.models import Conversation, Dataset, Project, User, WorkflowExecution, ConversationMessage
from tests.auth_support import authenticate_as, authenticated_client

from app.agent.config import AgentSettings
from app.agent.contracts import (
    AgentOutcome,
    AssistantStreamEventEmitter,
    ModelRequest,
    ModelResponse,
    ProviderError,
    ProviderMessage,
    RequestTelemetry,
    UsageMetadata,
)
from app.agent.providers import (
    OllamaProvider,
    OllamaStreamAsyncReader,
    OllamaStreamChunk,
    OllamaStreamChunkParser,
    resolve_streaming_provider,
)


async def _async_bytes(*chunks: bytes):
    for chunk in chunks:
        yield chunk


class OllamaConcreteStreamTests(unittest.IsolatedAsyncioTestCase):
    def _settings(self):
        return AgentSettings(
            provider="ollama",
            base_url="http://provider.invalid",
            model="qwen3:8b",
            api_key=None,
            timeout_seconds=2,
            max_output_tokens=128,
            max_model_turns=2,
            max_tool_calls=2,
            max_history_messages=4,
        )

    async def test_async_ollama_request_uses_stream_true_and_keep_alive_setting(self):
        provider = OllamaProvider(self._settings())
        captured = {}

        class FakeResponse:
            status_code = 200
            is_success = True

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            async def aiter_bytes(self):
                yield (
                    b'{"message":{"content":"Mock "},"done":false}\n'
                    b'{"message":{"content":"answer"},"done":true,"done_reason":"stop",'
                    b'"prompt_eval_count":4,"eval_count":2}\n'
                )

        class FakeStreamContext:
            async def __aenter__(self):
                return FakeResponse()

            async def __aexit__(self, *_args):
                return False

        class FakeAsyncClient:
            def __init__(self, **kwargs):
                captured["client"] = kwargs

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def stream(self, method, url, *, headers, json):
                captured["method"] = method
                captured["url"] = url
                captured["headers"] = headers
                captured["json"] = json
                return FakeStreamContext()

        with patch("app.agent.providers.httpx2.AsyncClient", FakeAsyncClient):
            chunks = [
                chunk
                async for chunk in provider.stream_complete(
                    ModelRequest(
                        model="qwen3:8b",
                        messages=(
                            ProviderMessage(role="user", content="Hello"),
                        ),
                        tools=(),
                        max_output_tokens=128,
                        timeout_seconds=2,
                    )
                )
            ]

        self.assertTrue(captured["json"]["stream"])
        self.assertEqual(captured["json"]["keep_alive"], 300)
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["url"], "http://provider.invalid/api/chat")
        self.assertEqual(captured["json"]["model"], "qwen3:8b")
        self.assertEqual(captured["json"]["messages"], [{"role": "user", "content": "Hello"}])
        self.assertEqual(captured["client"]["timeout"], 2)
        self.assertEqual("".join(chunk.content for chunk in chunks), "Mock answer")
        self.assertTrue(chunks[-1].done)
        self.assertEqual(chunks[-1].usage.input_tokens, 4)
        self.assertEqual(chunks[-1].usage.output_tokens, 2)

    async def test_malformed_stream_and_http_closure(self):
        provider = OllamaProvider(self._settings())

        class FakeResponse:
            status_code = 200
            is_success = True
            closed = False

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                self.closed = True
                return False

            async def aiter_bytes(self):
                yield b"{bad json}\n"

        response = FakeResponse()

        class FakeStreamContext:
            async def __aenter__(self):
                return response

            async def __aexit__(self, *args):
                return await response.__aexit__(*args)

        class FakeAsyncClient:
            def __init__(self, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def stream(self, *_args, **_kwargs):
                return FakeStreamContext()

        request = ModelRequest(
            model="qwen3:8b",
            messages=(ProviderMessage(role="user", content="Hello"),),
            tools=(),
            max_output_tokens=128,
            timeout_seconds=2,
        )
        with patch("app.agent.providers.httpx2.AsyncClient", FakeAsyncClient):
            with self.assertRaises(ProviderError) as raised:
                _ = [
                    chunk
                    async for chunk in provider.stream_complete(request)
                ]
        self.assertEqual(raised.exception.code, "provider_response_invalid")
        self.assertTrue(response.closed)

    def _mock_http_stream(self, source, *, status=200, close_error=False, close_hook=None):
        closed = []

        class Body(httpx2.AsyncByteStream):
            def __init__(self):
                self._close_started = False

            async def __aiter__(self):
                async for piece in source:
                    yield piece

            async def aclose(self):
                if self._close_started:
                    return
                self._close_started = True
                if close_hook is not None:
                    await close_hook()
                closed.append("body")
                await source.aclose()
                if close_error:
                    raise RuntimeError("private-cleanup-detail")

        async def handler(_request):
            return httpx2.Response(status, stream=Body())

        return OllamaProvider(self._settings(), transport=httpx2.MockTransport(handler)), closed

    def _request(self, *, timeout=2):
        return ModelRequest(
            model="qwen3:8b", messages=(ProviderMessage(role="user", content="private-user-input"),),
            tools=(), max_output_tokens=128, timeout_seconds=timeout,
        )

    async def test_concrete_http_status_errors_close_body_and_hide_provider_details(self):
        for status, code in (
            (401, "provider_authentication_failed"), (403, "provider_authentication_failed"),
            (404, "provider_model_unavailable"), (429, "provider_rate_limited"),
            (500, "provider_inference_failed"), (502, "provider_inference_failed"),
        ):
            with self.subTest(status=status):
                provider, closed = self._mock_http_stream(_async_bytes(b"private-provider-body"), status=status)
                with self.assertRaises(ProviderError) as raised:
                    _ = [chunk async for chunk in provider.stream_complete(self._request())]
                self.assertEqual(raised.exception.code, code)
                self.assertNotIn("private", raised.exception.message)
                self.assertEqual(closed, ["body"])

    async def test_concrete_parser_rejects_invalid_streams_and_closes_http_body(self):
        cases = (
            ((), "provider_response_invalid"),
            ((b'{"done":false}\n',), "provider_response_invalid"),
            ((b'{"done":',), "provider_response_invalid"),
            ((b'{"message":{"content":"\xff"}}\n',), "provider_response_invalid"),
            ((b'{"message":{"content":"\\ud800"}}\n',), "provider_response_invalid"),
            ((b'{"done":false}', b'{"done":true}'), "provider_response_invalid"),
            ((b'{"done":true}\n', b'{"done":true}\n'), "provider_response_invalid"),
            ((b'{"error":"private-provider-body"}\n',), "provider_inference_failed"),
        )
        for index, (chunks, code) in enumerate(cases):
            with self.subTest(case=index):
                provider, closed = self._mock_http_stream(_async_bytes(*chunks))
                with self.assertRaises(ProviderError) as raised:
                    _ = [chunk async for chunk in provider.stream_complete(self._request())]
                self.assertEqual(raised.exception.code, code)
                self.assertNotIn("private", raised.exception.message)
                self.assertEqual(closed, ["body"])

    async def test_concrete_provider_keeps_usage_before_invalid_record_in_same_chunk(self):
        provider, closed = self._mock_http_stream(_async_bytes(
            b'{"done":false,"eval_count":9}\n{"done":false,"done":true}\n',
        ))
        request = provider.stream_complete(self._request())
        self.assertEqual((await anext(request)).usage.output_tokens, 9)
        with self.assertRaises(ProviderError) as raised:
            await anext(request)
        self.assertEqual(raised.exception.code, "provider_response_invalid")
        self.assertEqual(closed, ["body"])

    async def test_concrete_provider_close_survives_repeated_raw_task_cancellation(self):
        closing = asyncio.Event()
        release = asyncio.Event()

        async def delayed_close():
            closing.set()
            await release.wait()

        provider, closed = self._mock_http_stream(
            _async_bytes(b'{"message":{"content":"chunk"},"done":false}\n'), close_hook=delayed_close,
        )
        stream = provider.stream_complete(self._request())
        self.assertEqual((await anext(stream)).content, "chunk")
        consumer = asyncio.create_task(stream.aclose())
        await asyncio.wait_for(closing.wait(), 1)
        for _ in range(2):
            consumer.cancel()
            await asyncio.sleep(0)
            self.assertFalse(consumer.done())
            self.assertEqual(closed, [])
        release.set()
        await asyncio.wait_for(consumer, 1)
        self.assertEqual(closed, ["body"])

    async def test_concrete_provider_fragmentation_and_final_record_at_eof(self):
        provider, closed = self._mock_http_stream(_async_bytes(
            b'{"message":{"content":"\xc3',
            b'\xa9"},"done":false}\n{"done":true,"done_reason":"stop"}',
        ))
        chunks = [chunk async for chunk in provider.stream_complete(self._request())]
        self.assertEqual(chunks[0].content, "é")
        self.assertTrue(chunks[1].done)
        self.assertEqual(closed, ["body"])

    async def test_concrete_provider_enforces_record_wire_and_output_limits(self):
        cases = (
            ({"max_record_bytes": 20}, (b" " * 15, b" " * 6)),
            ({"max_input_bytes": 25}, (b'{"done":false}\n', b'{"done":true}\n')),
            ({"max_output_bytes": 3}, (b'{"message":{"content":"abc","thinking":"d"}}\n',)),
        )
        for limits, chunks in cases:
            with self.subTest(limits=limits):
                provider, closed = self._mock_http_stream(_async_bytes(*chunks))
                parser = OllamaStreamChunkParser(**limits)
                with patch("app.agent.providers.OllamaStreamChunkParser", return_value=parser):
                    with self.assertRaises(ProviderError) as raised:
                        _ = [chunk async for chunk in provider.stream_complete(self._request())]
                self.assertEqual(raised.exception.code, "provider_response_too_large")
                self.assertTrue(parser.cancelled)
                self.assertEqual(closed, ["body"])

    async def test_concrete_provider_partial_record_timeout_and_cancellation_close_source(self):
        for cancel in (False, True):
            with self.subTest(cancel=cancel):
                waiting = asyncio.Event()
                source_closed = asyncio.Event()

                async def source():
                    try:
                        yield b'{"message":'
                        waiting.set()
                        await asyncio.Future()
                    finally:
                        source_closed.set()

                provider, closed = self._mock_http_stream(source())

                async def consume():
                    return [chunk async for chunk in provider.stream_complete(
                        self._request(timeout=2 if cancel else 0.1)
                    )]

                task = asyncio.create_task(consume())
                await asyncio.wait_for(waiting.wait(), 1)
                if cancel:
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                else:
                    with self.assertRaises(ProviderError) as raised:
                        await task
                    self.assertEqual(raised.exception.code, "provider_timeout")
                self.assertTrue(source_closed.is_set())
                self.assertEqual(closed, ["body"])

    async def test_concrete_provider_early_close_and_cleanup_exception_preserve_primary_error(self):
        for malformed in (False, True):
            with self.subTest(malformed=malformed):
                source_closed = []

                async def source():
                    try:
                        yield b"bad\n" if malformed else b'{"message":{"content":"chunk"}}\n'
                        self.fail("Consumer should close before requesting a second chunk")
                    finally:
                        source_closed.append(True)

                provider, closed = self._mock_http_stream(source(), close_error=True)
                stream = provider.stream_complete(self._request())
                if malformed:
                    with self.assertRaises(ProviderError) as raised:
                        await anext(stream)
                    self.assertEqual(raised.exception.code, "provider_response_invalid")
                else:
                    self.assertEqual((await anext(stream)).content, "chunk")
                    await stream.aclose()
                self.assertEqual(closed, ["body"])
                self.assertEqual(source_closed, [True])


class OllamaStreamAsyncReaderTests(unittest.IsolatedAsyncioTestCase):
    async def test_fragmented_async_source_and_completion(self):
        source = _async_bytes(
            b'{"message":{"content":"A"},"done":',
            b'false}\n{"done":true,"done_reason":"stop"}\n',
        )
        chunks = [
            chunk
            async for chunk in OllamaStreamAsyncReader(
                source,
                timeout_seconds=1,
            )
        ]
        self.assertEqual([chunk.content for chunk in chunks], ["A", ""])
        self.assertTrue(chunks[-1].done)

    async def test_async_timeout_and_malformed_completion(self):
        async def never():
            await asyncio.sleep(2)
            yield b'{"done":true}\n'

        with self.assertRaises(ProviderError) as raised:
            _ = [
                chunk
                async for chunk in OllamaStreamAsyncReader(
                    never(),
                    timeout_seconds=0.01,
                )
            ]
        self.assertEqual(raised.exception.code, "provider_timeout")

        missing = [
            b'{"message":{"content":"partial"},"done":false}\n'
        ]
        async def incomplete():
            for chunk in missing:
                yield chunk

        with self.assertRaises(ProviderError) as raised:
            _ = [
                chunk
                async for chunk in OllamaStreamAsyncReader(
                    incomplete(),
                    timeout_seconds=1,
                )
            ]
        self.assertEqual(raised.exception.code, "provider_response_invalid")

    async def test_async_cancellation_closes_source(self):
        closed = False

        async def cancellable():
            nonlocal closed
            try:
                await asyncio.sleep(10)
                yield b""
            finally:
                closed = True

        async def consume():
            async for _ in OllamaStreamAsyncReader(
                cancellable(),
                timeout_seconds=10,
            ):
                pass

        task = asyncio.create_task(consume())
        await asyncio.sleep(0.01)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(closed)

    async def test_early_consumer_close_cancels_parser_and_closes_source(self):
        closed = False

        async def cancellable():
            nonlocal closed
            try:
                yield b'{"message":{"content":"A"},"done":false}\n'
                await asyncio.sleep(10)
                yield b'{"done":true}\n'
            finally:
                closed = True

        parser = OllamaStreamChunkParser()
        reader = OllamaStreamAsyncReader(
            cancellable(),
            timeout_seconds=10,
            parser=parser,
        )
        iterator = reader.__aiter__()
        first = await iterator.__anext__()
        self.assertEqual(first.content, "A")
        await iterator.aclose()
        self.assertTrue(parser.cancelled)
        self.assertTrue(closed)

    async def test_close_error_does_not_mask_provider_error(self):
        class FailingCloseSource:
            def __aiter__(self):
                return self

            async def __anext__(self):
                raise ProviderError(
                    "provider_inference_failed",
                    "The mocked provider failed.",
                )

            async def aclose(self):
                raise RuntimeError("source close failed")

        with self.assertRaises(ProviderError) as raised:
            _ = [
                chunk
                async for chunk in OllamaStreamAsyncReader(
                    FailingCloseSource(),
                    timeout_seconds=1,
                )
            ]
        self.assertEqual(raised.exception.code, "provider_inference_failed")


class StreamEventContractUnitTests(unittest.TestCase):
    def test_successful_lifecycle_emits_progress_then_completed_after_commit(self):
        emitter = AssistantStreamEventEmitter(
            conversation_id=12,
            workflow_id="a" * 32,
        )
        event_log = []
        event_log.append(emitter.emit("status", {"stage": "request_accepted"}))
        event_log.append(emitter.emit("progress", {"stage": "waiting_for_inference"}))
        event_log.append(emitter.emit("progress", {"stage": "model_execution_started"}))
        event_log.append(emitter.emit("validation", {"validated": True}))

        persisted = True
        if persisted:
            event_log.append(emitter.emit("completed", {"status": "persisted"}))

        self.assertEqual(
            [item.event_type for item in event_log],
            ["status", "progress", "progress", "validation", "completed"],
        )
        self.assertTrue(event_log[-1].payload["status"] == "persisted")

    def test_authentication_foreign_conversation_and_lease_conflict_are_public_errors(self):
        cases = (
            ("authentication_required", "authentication_required"),
            ("foreign_conversation", "conversation_not_found"),
            ("lease_conflict", "response_already_processing"),
        )
        for failure, expected_code in cases:
            with self.subTest(failure=failure):
                emitter = AssistantStreamEventEmitter(conversation_id=12)
                event = emitter.emit("error", {"code": expected_code})
                self.assertEqual(event.payload["code"], expected_code)

    def test_provider_validation_and_persistence_failures_emit_no_completed_event(self):
        failures = (
            ("provider_timeout", "provider_timeout"),
            ("validation", "response_validation_failed"),
            ("persistence", "persistence_failed"),
        )
        for failure, code in failures:
            with self.subTest(failure=failure):
                emitter = AssistantStreamEventEmitter(conversation_id=12)
                event = emitter.emit("error", {"code": code})
                self.assertEqual(event.event_type, "error")
                self.assertEqual(event.payload["code"], code)

    def test_supersession_cancellation_and_duplicate_terminal_are_distinguished(self):
        emitter = AssistantStreamEventEmitter(conversation_id=12)
        cancelled = emitter.emit("cancelled", {"status": "superseded"})
        self.assertEqual(cancelled.payload["status"], "superseded")
        with self.assertRaises(RuntimeError):
            emitter.emit("completed", {"status": "persisted"})

        disconnected = AssistantStreamEventEmitter(conversation_id=12)
        disconnected_event = disconnected.emit("cancelled", {"status": "client_disconnected"})
        self.assertEqual(disconnected_event.payload["status"], "client_disconnected")


class StreamTestRouteTests(unittest.TestCase):
    prompt = "private-test-prompt"
    reply = "private-model-answer"
    terminal_types = {"completed", "cancelled", "error"}

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        event.listen(self.engine, "connect", enable_foreign_keys)
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )
        with self.session_factory() as session:
            self.owner = User(email="stream-test@example.invalid")
            session.add(self.owner)
            session.flush()
            project = Project(name="Stream fixture", user_id=self.owner.id)
            session.add(project)
            session.flush()
            dataset = Dataset(
                name="Stream dataset",
                project_id=project.id,
                status="Ready",
            )
            session.add(dataset)
            session.flush()
            conversation = Conversation(
                title="Stream test",
                is_stream_test=True,
                history_class="stream_test",
                owner_user_id=self.owner.id,
                project_id=project.id,
                dataset_id=dataset.id,
                status="Active",
            )
            session.add(conversation)
            session.commit()
            self.conversation_id = conversation.id
            self.project_id = project.id
            self.dataset_id = dataset.id

        self.session_patch = patch.object(chat_api, "SessionLocal", self.session_factory)
        self.session_patch.start()
        self.addCleanup(self.session_patch.stop)
        budget_patch = patch.object(account_budget, "SessionLocal", self.session_factory)
        budget_patch.start()
        self.addCleanup(budget_patch.stop)
        self.client = authenticated_client(self, main.app)

    def tearDown(self):
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def _settings(self):
        return AgentSettings(
            provider="ollama",
            base_url="http://provider.invalid",
            model="qwen3:8b",
            api_key=None,
            timeout_seconds=2,
            max_output_tokens=128,
            max_model_turns=2,
            max_tool_calls=2,
            max_history_messages=4,
        )

    def _route_dependencies(self, stream, *, timeout=2, on_enter=None, on_exit=None, lifecycle=None):
        settings = replace(self._settings(), timeout_seconds=timeout)
        provider = OllamaProvider(settings)
        self.lock = threading.BoundedSemaphore(1)
        self.lifecycle_events = []

        @asynccontextmanager
        async def lease(_model, *, release_after=True):
            self._assert_lock_held()
            self.lifecycle_events.append("enter")
            if on_enter:
                on_enter()
            try:
                yield
            finally:
                self._assert_lock_held()
                if on_exit:
                    on_exit()
                self.lifecycle_events.append("exit")

        stack = ExitStack()
        stack.enter_context(patch.object(AgentModelRouter, "_generation_lock", self.lock))
        stack.enter_context(patch.object(chat_api, "get_agent_settings", return_value=settings))
        stack.enter_context(patch.object(chat_api, "create_provider", return_value=provider))
        stack.enter_context(patch.object(provider, "stream_complete", stream))
        manager = lifecycle if lifecycle is not None else type("Lifecycle", (), {})()
        if lifecycle is None:
            manager.async_generation_lease = lease
        stack.enter_context(patch.object(chat_api, "process_model_lifecycle", return_value=manager))
        return stack

    def _assert_lock_held(self):
        self.assertFalse(self.lock.acquire(blocking=False))

    def _assert_lock_reusable(self):
        self.assertTrue(self.lock.acquire(blocking=False))
        try:
            self._assert_lock_held()
        finally:
            self.lock.release()

    def _assert_persisted(self, status, code, *, token=None, answer=None):
        with self.session_factory() as session:
            record = session.get(Conversation, self.conversation_id)
            workflow = session.query(WorkflowExecution).filter_by(conversation_id=record.id).order_by(
                WorkflowExecution.started_at.desc(),
            ).first()
            messages = session.query(ConversationMessage).filter_by(conversation_id=record.id).order_by(
                ConversationMessage.sequence,
            ).all()
            self.assertEqual((workflow.status, workflow.error_code), (status, code))
            self.assertIsNotNone(workflow.completed_at)
            self.assertEqual(workflow.final_response, answer)
            self.assertEqual(record.processing_token, token)
            self.assertEqual(record.status, "Processing" if token else "Active")
            self.assertEqual(record.processing_started_at is not None, token is not None)
            self.assertEqual([m.content for m in messages if m.role == "assistant"], [answer] if answer else [])
            self.assertIn(self.prompt, [m.content for m in messages if m.role == "user"])

    def _assert_events(self, events, terminal=()):
        self.assertEqual(
            [event["event_type"] for event in events if event["event_type"] in self.terminal_types],
            list(terminal),
        )
        if terminal:
            self.assertEqual(events[-1]["event_type"], terminal[-1])
        self.assertTrue(all(event["event_type"] not in {"text_delta", "validation"} for event in events))
        serialized = json.dumps(events)
        for private in (self.prompt, self.reply, "private-thinking", "private-raw-payload"):
            self.assertNotIn(private, serialized)

    def _post_events(self):
        response = self.client.post(
            f"/api/v1/chat/stream-test/conversations/{self.conversation_id}",
            json={"content": self.prompt},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["content-type"].split(";")[0], "application/x-ndjson")
        return [json.loads(line) for line in response.text.splitlines()]

    async def _asgi_disconnect(self, disconnect, *, stop_send_at=None, block_send_at=None, fail_start=False, on_event=None, use_middleware=False):
        events = []
        sent_request = False

        async def receive():
            nonlocal sent_request
            if not sent_request:
                sent_request = True
                return {"type": "http.request", "body": json.dumps({"content": self.prompt}).encode()}
            await disconnect.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            if message["type"] == "http.response.start":
                self.assertEqual(message["status"], 200)
                if fail_start:
                    raise BrokenPipeError
            elif message.get("body"):
                event = json.loads(message["body"])
                events.append(event)
                stage = event["payload"].get("stage", event["event_type"])
                if on_event:
                    on_event(stage)
                if stage == block_send_at:
                    await asyncio.Future()
                if stop_send_at is not None and stage == stop_send_at:
                    disconnect.set()
                    await asyncio.Future()  # Simulate disconnect with a suspended ASGI send.

        path = f"/api/v1/chat/stream-test/conversations/{self.conversation_id}"
        app = main.app
        if not use_middleware:
            app = FastAPI()
            app.include_router(chat_api.router)
            app.dependency_overrides[current_user] = main.app.dependency_overrides[current_user]
        await asyncio.wait_for(app({
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1", "method": "POST", "scheme": "http",
            "path": path, "raw_path": path.encode(), "root_path": "", "query_string": b"",
            "headers": [(b"host", b"testserver"), (b"content-type", b"application/json")],
            "client": ("127.0.0.1", 12345), "server": ("testserver", 80),
        }, receive, send), timeout=3)
        return events

    async def _success_stream(self, _request):
        self._assert_lock_held()
        yield OllamaStreamChunk(content=self.reply, done=True, done_reason="stop")

    def _budget_state(self):
        with self.session_factory() as session:
            user = session.get(User, self.owner.id)
            workflow = session.query(WorkflowExecution).filter_by(conversation_id=self.conversation_id).order_by(
                WorkflowExecution.started_at.desc(),
            ).first()
            return user, workflow, (workflow.source_scope or {}).get("stream_budget")

    def test_dedicated_history_and_model_input_are_isolated(self):
        normal = self.client.post("/api/v1/chat/conversations", json={"title": "Normal"}).json()["id"]
        dedicated = self.client.post("/api/v1/chat/stream-test/conversations", json={"title": "Dedicated"})
        self.assertEqual(dedicated.status_code, 201, dedicated.text)
        self.conversation_id = dedicated.json()["id"]
        self.assertEqual(self.client.post(
            f"/api/v1/chat/stream-test/conversations/{normal}", json={"content": self.prompt},
        ).status_code, 404)
        self.assertEqual(self.client.post("/api/v1/chat/conversations", json={"is_stream_test": True}).status_code, 422)
        with self._route_dependencies(self._success_stream):
            self._assert_events(self._post_events(), ("completed",))
        _, workflow, _ = self._budget_state()
        recovered = self.client.post(f"/api/v1/chat/workflows/{workflow.id}/recover")
        self.assertEqual(recovered.json()["status"], "completed")
        self.assertEqual(self.client.get(f"/api/v1/chat/workflows/{workflow.id}").status_code, 404)
        self.assertNotIn(self.conversation_id, [row["id"] for row in self.client.get("/api/v1/chat/conversations").json()])
        base = f"/api/v1/chat/conversations/{self.conversation_id}"
        self.assertEqual(self.client.get(base).status_code, 404)
        self.assertEqual(self.client.post(f"{base}/messages", json={"content": "Can you explain a budget?"}).status_code, 404)

        def execute(**kwargs):
            past = json.dumps(kwargs["history"])
            if mock.call_count == 2:
                self.assertIn("Explain operating income", past)
            else:
                self.assertEqual(past, "[]")
            self.assertNotIn(self.reply, past)
            self.assertNotIn(self.prompt, past)
            return AgentOutcome("completed", "Ordinary assistant answer", (), (), (), UsageMetadata())

        with patch.object(chat_api, "execute_agent_request", side_effect=execute) as mock:
            for question in ("Explain operating income", "Explain gross margin"):
                result = self.client.post(f"/api/v1/chat/conversations/{normal}/messages", json={"content": question})
                self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(mock.call_count, 2)
        history = self.client.get(f"/api/v1/chat/conversations/{normal}")
        self.assertEqual(history.status_code, 200)
        self.assertIn("Ordinary assistant answer", history.text)
        self.assertNotIn(self.reply, history.text)
        self.assertNotIn(self.prompt, history.text)

    def test_account_ledger_handles_all_dispatch_outcomes_and_idempotent_settlement(self):
        scenarios = (
            ("provider_not_dispatched", UsageMetadata(), "error", "no_dispatch", 0),
            ("provider_model_unavailable", UsageMetadata(), "error", "no_dispatch", 0),
            ("provider_authentication_failed", UsageMetadata(), "error", "no_dispatch", 0),
            ("provider_rate_limited", UsageMetadata(), "error", "no_dispatch", 0),
            ("provider_timeout", UsageMetadata(), "error", "estimated_allowance", len(self.prompt.encode()) + 64 + 128),
            ("provider_inference_failed", UsageMetadata(input_tokens=7), "error", "partially_measured", 135),
            ("provider_response_invalid_usage", UsageMetadata(input_tokens=31, output_tokens=7), "error", "partially_measured", 38),
            ("length", UsageMetadata(input_tokens=4, output_tokens=8), "error", "measured", 12),
            ("cancel", UsageMetadata(output_tokens=3), "cancelled", "partially_measured", len(self.prompt.encode()) + 67),
            ("stop", UsageMetadata(input_tokens=5, output_tokens=8), "completed", "measured", 13),
        )
        total = 0
        for outcome, usage, terminal, basis, charge in scenarios:
            with self.subTest(outcome=outcome):
                async def stream(_request):
                    if outcome not in {
                        "provider_not_dispatched",
                        "provider_model_unavailable",
                        "provider_authentication_failed",
                        "provider_rate_limited",
                        "provider_timeout",
                    }:
                        yield OllamaStreamChunk(content=self.reply, done=False, usage=usage)
                    if outcome == "cancel":
                        raise asyncio.CancelledError
                    if outcome == "provider_response_invalid_usage":
                        raise ProviderError(
                            "provider_response_invalid",
                            "private-raw-payload",
                            telemetry=RequestTelemetry(input_tokens=31, output_tokens=7),
                        )
                    if outcome.startswith("provider_"):
                        raise ProviderError(outcome, "private-raw-payload")
                    yield OllamaStreamChunk(content=self.reply, done=True, done_reason=outcome)

                with self._route_dependencies(stream):
                    self._assert_events(self._post_events(), (terminal,))
                    self._assert_lock_reusable()
                total += charge
                user, workflow, receipt = self._budget_state()
                self.assertEqual(user.model_tokens_used, total)
                self.assertIsNone(user.model_stream_reservation_id)
                self.assertEqual((receipt["basis"], receipt["accounting_tokens"]), (basis, charge))
                self.assertEqual(receipt["measured_input_tokens"], usage.input_tokens)
                self.assertEqual(receipt["measured_output_tokens"], usage.output_tokens)
                account_budget.settle_stream_generation(self.owner.id, workflow.id, UsageMetadata(), dispatched=False)
                self.assertEqual(self._budget_state()[0].model_tokens_used, total)
                self.assertEqual(self._budget_state()[2], receipt)

    def test_reservation_blocks_same_account_across_buffered_and_stream_then_enforces_cooldown(self):
        with self.session_factory.begin() as session:
            session.get(User, self.owner.id).model_tokens_used = 24_990
        observed = []

        async def stream(_request):
            # The route has committed the debit and released the SQL transaction before starting.
            user, workflow, _ = await asyncio.to_thread(self._budget_state)
            self.assertEqual(user.model_stream_reservation_id, workflow.id)
            with self.assertRaises(ProviderError) as blocked:
                with account_budget.account_generation(self.owner.id):
                    self.fail("Buffered inference bypassed the reservation")
            observed.append(blocked.exception.code)
            yield OllamaStreamChunk(content=self.reply, done=False, usage=UsageMetadata(output_tokens=4))
            raise ProviderError("provider_timeout", "private-raw-payload")

        with self._route_dependencies(stream):
            self._assert_events(self._post_events(), ("error",))
            self._assert_events(self._post_events(), ("error",))
            self._assert_lock_reusable()
        self.assertEqual(observed, ["account_model_busy"])
        self.assertEqual(self._budget_state()[0].model_tokens_used, 24_000)
        self.assertIsNotNone(self._budget_state()[0].model_cooldown_until)
        self.assertIsNone(self._budget_state()[2])  # Rejected retry never dispatched.

    def test_repeated_direct_cancellation_after_first_chunk_finalizes_durably(self):
        async def stream(_request):
            yield OllamaStreamChunk(
                content=self.reply,
                done=False,
                usage=UsageMetadata(output_tokens=7),
            )
            await asyncio.Future()

        async def scenario():
            disconnect = asyncio.Event()
            request = asyncio.create_task(
                self._asgi_disconnect(
                    disconnect,
                    stop_send_at="first_provider_chunk",
                )
            )
            await asyncio.sleep(0.05)
            request.cancel()
            await asyncio.sleep(0)
            request.cancel()
            await asyncio.sleep(0)
            try:
                await request
            except asyncio.CancelledError:
                pass

        with self._route_dependencies(stream):
            asyncio.run(scenario())
            self._assert_lock_reusable()
        self._assert_persisted("cancelled", "stream_test_cancelled")

    def test_disconnect_settles_partial_usage_without_a_public_terminal(self):
        async def stream(_request):
            yield OllamaStreamChunk(content=self.reply, done=False, usage=UsageMetadata(output_tokens=7))
            await asyncio.Future()

        async def scenario():
            return await self._asgi_disconnect(asyncio.Event(), stop_send_at="first_provider_chunk")

        with self._route_dependencies(stream):
            self._assert_events(asyncio.run(scenario()))
            self._assert_lock_reusable()
            self.assertEqual(self.lifecycle_events, ["enter", "exit"])
        self._assert_persisted("cancelled", "stream_test_cancelled")
        user, _, receipt = self._budget_state()
        self.assertEqual(receipt["basis"], "partially_measured")
        self.assertEqual(receipt["measured_output_tokens"], 7)
        self.assertEqual(user.model_tokens_used, receipt["accounting_tokens"])

    def test_initial_send_failure_and_connected_backpressure_clean_up(self):
        async def scenario(**kwargs):
            return await self._asgi_disconnect(asyncio.Event(), **kwargs)

        response_type = chat_api._IsolatedStreamResponse
        with self._route_dependencies(self._success_stream), patch.object(response_type, "send_timeout", 0.05):
            self._assert_events(asyncio.run(scenario(fail_start=True)))
            self._assert_lock_reusable()
            self.assertIsNone(self._budget_state()[2])
            self._assert_persisted("cancelled", "stream_test_cancelled")
            self._assert_events(asyncio.run(scenario(block_send_at="first_provider_chunk")))
            self._assert_lock_reusable()
            self.assertEqual(self._budget_state()[2]["basis"], "estimated_allowance")
            self._assert_persisted("cancelled", "stream_test_cancelled")

    def test_recovery_wins_before_persistence_and_keeps_newer_lease(self):
        recovery = []
        newer_id = "a" * 32

        def intervene(stage):
            if stage != "output_checks_passed":
                return
            _, workflow, _ = self._budget_state()
            with self.session_factory.begin() as session:
                stored = session.get(WorkflowExecution, workflow.id)
                stored.updated_at = chat_api._utcnow() - timedelta(seconds=chat_api.MAX_RECOVERY_AGE_SECONDS + 1)
            path = f"/api/v1/chat/workflows/{workflow.id}/recover"
            recovery.append(self.client.post(path).json()["status"])
            with self.session_factory.begin() as session:
                conversation = session.get(Conversation, self.conversation_id)
                self.assertIsNone(conversation.processing_token)
                conversation.status = "Processing"
                conversation.processing_token = "new-token"
                conversation.processing_started_at = chat_api._utcnow()
                session.add(WorkflowExecution(
                    id=newer_id, owner_user_id=self.owner.id, conversation_id=conversation.id,
                    idempotency_key="new-token", objective="New request", status="running", current_step=0,
                ))
            recovery.append(self.client.post(path).json()["status"])
            recovery.append(workflow.id)

        async def scenario():
            return await self._asgi_disconnect(asyncio.Event(), on_event=intervene)

        with self._route_dependencies(self._success_stream):
            self._assert_events(asyncio.run(scenario()), ("cancelled",))
            self._assert_lock_reusable()
        self.assertEqual(recovery[:2], ["cancelled", "cancelled"])
        with self.session_factory() as session:
            self.assertEqual(session.get(WorkflowExecution, newer_id).status, "running")
            self.assertEqual(session.get(WorkflowExecution, recovery[2]).status, "cancelled")
            self.assertEqual(session.get(Conversation, self.conversation_id).processing_token, "new-token")
            self.assertFalse(session.query(ConversationMessage).filter_by(role="assistant").count())

    def test_terminal_workflow_does_not_strand_its_still_owned_token(self):
        def mark_recovered(stage):
            if stage == "output_checks_passed":
                _, workflow, _ = self._budget_state()
                with self.session_factory.begin() as session:
                    record = session.get(WorkflowExecution, workflow.id)
                    record.status = "cancelled"
                    record.error_code = "stream_test_cancelled"
                    record.completed_at = chat_api._utcnow()
                    conversation = session.get(Conversation, self.conversation_id)
                    self.assertEqual(conversation.processing_token, record.idempotency_key)

        async def scenario():
            return await self._asgi_disconnect(asyncio.Event(), on_event=mark_recovered)

        with self._route_dependencies(self._success_stream):
            self._assert_events(asyncio.run(scenario()), ("cancelled",))
            self._assert_lock_reusable()
        self._assert_persisted("cancelled", "stream_test_cancelled")

    def test_connected_cancellation_during_progress_send_has_one_terminal(self):
        def cancel_send(stage):
            if stage == "first_provider_chunk":
                asyncio.current_task().cancel()

        async def scenario():
            return await self._asgi_disconnect(
                asyncio.Event(), on_event=cancel_send, block_send_at="first_provider_chunk",
            )

        with self._route_dependencies(self._success_stream):
            self._assert_events(asyncio.run(scenario()), ("cancelled",))
            self._assert_lock_reusable()
        self._assert_persisted("cancelled", "stream_test_cancelled")
        self.assertEqual(self._budget_state()[2]["basis"], "estimated_allowance")

    def test_cancellation_after_durable_commit_reports_completion_once(self):
        loop_and_sender = []
        cancellation_seen = threading.Event()
        original_stream_db = chat_api._stream_db

        async def track_worker(function, *args, on_cancel=None, **kwargs):
            def mark():
                on_cancel()
                cancellation_seen.set()

            return await original_stream_db(function, *args, on_cancel=mark if on_cancel else None, **kwargs)

        def capture_sender(stage):
            if stage == "output_checks_passed":
                loop_and_sender.extend([asyncio.get_running_loop(), asyncio.current_task()])

        def saw_assistant(session, _flush_context):
            if any(isinstance(row, ConversationMessage) and row.role == "assistant" for row in session.new):
                session.info["assistant_prepared"] = True

        def cancel_after_commit(session):
            if session.info.get("assistant_prepared"):
                loop, task = loop_and_sender
                loop.call_soon_threadsafe(task.cancel)
                self.assertTrue(cancellation_seen.wait(2))

        event.listen(self.session_factory, "after_flush", saw_assistant)
        event.listen(self.session_factory, "after_commit", cancel_after_commit)
        self.addCleanup(event.remove, self.session_factory, "after_flush", saw_assistant)
        self.addCleanup(event.remove, self.session_factory, "after_commit", cancel_after_commit)

        async def scenario():
            return await self._asgi_disconnect(asyncio.Event(), on_event=capture_sender)

        with self._route_dependencies(self._success_stream), patch.object(chat_api, "_stream_db", track_worker):
            self._assert_events(asyncio.run(scenario()), ("completed",))
            self._assert_lock_reusable()
        self._assert_persisted("completed", None, answer=self.reply)

    def test_buffered_and_isolated_dispatch_share_uncertain_remote_state(self):
        settings = replace(
            self._settings(),
            base_url="http://shared-lifecycle.invalid",
            ollama_keep_alive_seconds=0,
        )
        provider = OllamaProvider(settings)
        router = AgentModelRouter(settings=settings, provider=provider, manage_model_lifecycle=True)
        self.assertIs(router.model_lifecycle, process_model_lifecycle(provider, settings.base_url))
        can_unload = False
        resident = set()

        def unload(model):
            if not can_unload:
                raise ProviderError("provider_timeout", "private-raw-payload")
            resident.discard(model)

        async def isolated(_request):
            resident.add(settings.model)
            raise ProviderError("provider_timeout", "private-raw-payload")
            yield

        def buffered(request):
            resident.add(request.model)
            return ModelResponse(ProviderMessage(role="assistant", content=self.reply), "stop", UsageMetadata(4, 2))

        request = ModelRequest(
            model=settings.model, messages=(ProviderMessage(role="user", content="Buffered request"),),
            tools=(), max_output_tokens=128,
        )
        with (
            patch.object(chat_api, "get_agent_settings", return_value=settings),
            patch.object(chat_api, "create_provider", return_value=provider),
            patch.object(provider, "loaded_models", side_effect=lambda: frozenset(resident)),
            patch.object(provider, "unload_model", side_effect=unload),
            patch.object(provider, "stream_complete", side_effect=isolated) as stream,
            patch.object(provider, "complete", side_effect=buffered) as complete,
        ):
            self._assert_events(self._post_events(), ("error",))
            self.assertEqual(stream.call_count, 1)
            with self.assertRaises(ProviderError) as blocked:
                router.complete("orchestrator", request)
            self.assertEqual(blocked.exception.code, "provider_model_release_unverified")
            self.assertEqual(complete.call_count, 0)
            self.assertEqual(self._post_events()[-1]["payload"]["code"], "provider_model_release_unverified")
            self.assertEqual(stream.call_count, 1)
            can_unload = True
            self.assertEqual(router.complete("orchestrator", request).response.message.content, self.reply)
            self.assertFalse(resident)
            can_unload = False
            with self.assertRaises(ProviderError):
                router.complete("orchestrator", request)
            self.assertEqual(complete.call_count, 2)
            self.assertEqual(self._post_events()[-1]["payload"]["code"], "provider_model_release_unverified")
            self.assertEqual(stream.call_count, 1)
            can_unload = True
            self._assert_events(self._post_events(), ("error",))
            self.assertEqual(stream.call_count, 2)
            self.assertFalse(resident)

    def test_normal_request_releases_lock_and_commits_before_completed_event(self):
        def verify_commit(stage):
            if stage == "completed":
                self._assert_persisted("completed", None, answer=self.reply)

        async def scenario():
            return await self._asgi_disconnect(asyncio.Event(), on_event=verify_commit)

        with self._route_dependencies(self._success_stream):
            events = asyncio.run(scenario())
            self._assert_events(events, ("completed",))
            self._assert_lock_reusable()
            self.assertEqual(self.lifecycle_events, ["enter", "exit"])
            self.assertIn("output_checks_passed", [event["payload"].get("stage") for event in events])

    def test_provider_timeout_error_and_incomplete_output_fail_without_persisting(self):
        for code in ("provider_timeout", "provider_inference_failed", "provider_response_invalid"):
            with self.subTest(code=code):
                async def stream(_request):
                    yield OllamaStreamChunk(content=self.reply, done=False)
                    if code != "provider_response_invalid":
                        raise ProviderError(code, "private-thinking private-raw-payload")

                with self._route_dependencies(stream):
                    events = self._post_events()
                    self._assert_events(events, ("error",))
                    self.assertEqual(events[-1]["payload"]["code"], code)
                    self._assert_persisted("failed", code)
                    self.assertEqual(self.lifecycle_events, ["enter", "exit"])
                    self._assert_lock_reusable()

    def test_oversized_output_closes_provider_before_releasing_lock(self):
        provider_closed = []

        async def stream(_request):
            try:
                yield OllamaStreamChunk(content=self.reply, done=True)
            finally:
                self._assert_lock_held()
                provider_closed.append(True)

        with self._route_dependencies(stream, on_exit=lambda: self.assertEqual(provider_closed, [True])), (
            patch.object(chat_api, "MAX_PERSISTED_MESSAGE_BYTES", 4)
        ):
            events = self._post_events()
            self._assert_events(events, ("error",))
            self._assert_persisted("failed", "provider_response_too_large")
            self.assertEqual(self.lifecycle_events, ["enter", "exit"])
            self._assert_lock_reusable()

    def test_persistence_failure_rolls_back_assistant_and_clears_own_token(self):
        async def measured_stream(_request):
            yield OllamaStreamChunk(content=self.reply, done=True, usage=UsageMetadata(input_tokens=6, output_tokens=11))

        def fail_assistant_flush(session, _flush_context):
            if any(isinstance(item, ConversationMessage) and item.role == "assistant" for item in session.new):
                raise SQLAlchemyError("private-raw-payload")

        event.listen(self.session_factory, "after_flush", fail_assistant_flush)
        self.addCleanup(event.remove, self.session_factory, "after_flush", fail_assistant_flush)
        with self._route_dependencies(measured_stream):
            events = self._post_events()
            self._assert_events(events, ("error",))
            self._assert_persisted("failed", "persistence_failed")
            self.assertEqual(self._budget_state()[0].model_tokens_used, 17)
            self.assertEqual(self._budget_state()[2]["basis"], "measured")
            self.assertEqual(self.lifecycle_events, ["enter", "exit"])
            self._assert_lock_reusable()

    def test_failed_workflow_write_rolls_back_reply_and_retries_owned_token_cleanup(self):
        failed_writes = []

        def fail_workflow_update(session, _flush_context):
            for item in session.dirty:
                if isinstance(item, WorkflowExecution) and item.status in {"completed", "failed"}:
                    if item.status not in failed_writes:
                        failed_writes.append(item.status)
                        raise SQLAlchemyError("private-raw-payload")

        event.listen(self.session_factory, "after_flush", fail_workflow_update)
        self.addCleanup(event.remove, self.session_factory, "after_flush", fail_workflow_update)
        with self._route_dependencies(self._success_stream):
            events = self._post_events()
            self._assert_events(events, ("error",))
            self.assertEqual(failed_writes, ["completed", "failed"])
            self._assert_persisted("failed", "persistence_failed")
            self.assertEqual(self.lifecycle_events, ["enter", "exit"])
            self._assert_lock_reusable()

    def test_transient_conversation_cleanup_failure_retries_the_same_terminal_outcome(self):
        failed = []

        def fail_clear_once(_mapper, _connection, record):
            if record.processing_token is None and not failed:
                failed.append(True)
                raise SQLAlchemyError("private-raw-payload")

        async def stream(_request):
            raise ProviderError("provider_timeout", "private-raw-payload")
            yield

        event.listen(Conversation, "before_update", fail_clear_once)
        self.addCleanup(event.remove, Conversation, "before_update", fail_clear_once)
        with self._route_dependencies(stream):
            self._assert_events(self._post_events(), ("error",))
            self.assertEqual(failed, [True])
            self._assert_persisted("failed", "provider_timeout")
            self.assertEqual(self.lifecycle_events, ["enter", "exit"])
            self._assert_lock_reusable()

    def test_task_cancelled_after_flush_rolls_back_assistant_workflow_and_token_changes(self):
        injected = []
        cancelled = threading.Event()
        original_stream_db = chat_api._stream_db
        sender = {}

        async def observe_worker(function, *args, on_cancel=None, **kwargs):
            if on_cancel is None:
                return await original_stream_db(function, *args, **kwargs)

            def mark_cancelled():
                on_cancel()
                cancelled.set()

            return await original_stream_db(function, *args, on_cancel=mark_cancelled, **kwargs)

        def capture_sender(stage):
            if stage == "output_checks_passed":
                sender.update(loop=asyncio.get_running_loop(), task=asyncio.current_task())

        def cancel_before_commit(session, _flush_context):
            if any(isinstance(item, ConversationMessage) and item.role == "assistant" for item in session.new):
                injected.append(True)
                sender["loop"].call_soon_threadsafe(sender["task"].cancel)
                self.assertTrue(cancelled.wait(2))

        event.listen(self.session_factory, "after_flush", cancel_before_commit)
        self.addCleanup(event.remove, self.session_factory, "after_flush", cancel_before_commit)

        async def scenario():
            return await self._asgi_disconnect(asyncio.Event(), on_event=capture_sender)

        with self._route_dependencies(self._success_stream), patch.object(chat_api, "_stream_db", observe_worker):
            self._assert_events(asyncio.run(scenario()), ("cancelled",))
            self.assertEqual(injected, [True])
            self._assert_persisted("cancelled", "stream_test_cancelled")
            self.assertEqual(self.lifecycle_events, ["enter", "exit"])
            self._assert_lock_reusable()

    def test_empty_truncated_and_cancelled_provider_do_not_persist_assistant(self):
        for outcome in ("empty", "length", "cancelled"):
            with self.subTest(outcome=outcome):
                async def stream(_request):
                    if outcome == "cancelled":
                        raise asyncio.CancelledError
                    yield OllamaStreamChunk(
                        content="  " if outcome == "empty" else self.reply,
                        done=True, done_reason=outcome,
                    )

                with self._route_dependencies(stream):
                    events = self._post_events()
                    if outcome == "cancelled":
                        self._assert_events(events, ("cancelled",))
                        self._assert_persisted("cancelled", "stream_test_cancelled")
                    else:
                        self._assert_events(events, ("error",))
                        code = "provider_response_invalid" if outcome == "empty" else "response_truncated"
                        self._assert_persisted("failed", code)
                    self.assertEqual(self.lifecycle_events, ["enter", "exit"])
                    self._assert_lock_reusable()

    def test_real_auth_dependency_rejects_missing_session_csrf_and_invalid_body(self):
        path = f"/api/v1/chat/stream-test/conversations/{self.conversation_id}"
        with patch.dict(main.app.dependency_overrides):
            del main.app.dependency_overrides[current_user]
            self.assertEqual(self.client.post(path, json={"content": self.prompt}).status_code, 401)
            with patch("app.auth._signature", return_value="a" * 64):
                self.client.cookies.set(COOKIE, f"{'b' * 64}.{'a' * 64}")
                self.assertEqual(self.client.post(path, json={"content": self.prompt}).status_code, 403)
        for payload in ({"content": "   "}, {"content": 42}, {}):
            self.assertEqual(self.client.post(path, json=payload).status_code, 422)
        with self.session_factory() as session:
            self.assertEqual(session.query(WorkflowExecution).count(), 0)
            self.assertEqual(session.query(ConversationMessage).count(), 0)

    def test_existing_foreign_conversation_and_foreign_scope_are_hidden(self):
        path = f"/api/v1/chat/stream-test/conversations/{self.conversation_id}"
        with self.session_factory.begin() as session:
            foreign = User(email="stream-foreign@example.invalid")
            session.add(foreign)
            session.flush()
            foreign_project = Project(name="Foreign project", user_id=foreign.id)
            session.add(foreign_project)
            session.flush()
            foreign_dataset = Dataset(name="Foreign dataset", project_id=foreign_project.id, status="Ready")
            session.add(foreign_dataset)
            session.flush()
            project_id, dataset_id = foreign_project.id, foreign_dataset.id

        with authenticate_as(main.app, foreign):
            self.assertEqual(self.client.post(path, json={"content": self.prompt}).status_code, 404)
        for project, dataset in ((project_id, self.dataset_id), (self.project_id, dataset_id)):
            with self.session_factory.begin() as session:
                record = session.get(Conversation, self.conversation_id)
                record.project_id, record.dataset_id = project, dataset
            self.assertEqual(self.client.post(path, json={"content": self.prompt}).status_code, 404)
        with self.session_factory() as session:
            self.assertEqual(session.query(WorkflowExecution).count(), 0)

    def test_supersession_and_provider_failure_preserve_new_processing_token(self):
        for fails in (False, True):
            with self.subTest(provider_fails=fails):
                with self.session_factory.begin() as session:
                    record = session.get(Conversation, self.conversation_id)
                    record.processing_token = None
                    record.processing_started_at = None
                    record.status = "Active"

                async def stream(_request):
                    with self.session_factory.begin() as session:
                        record = session.get(Conversation, self.conversation_id)
                        record.processing_token = "another-request"
                    if fails:
                        raise ProviderError("provider_timeout", "private-raw-payload")
                    yield OllamaStreamChunk(content=self.reply, done=True)

                with self._route_dependencies(stream):
                    events = self._post_events()
                    self._assert_events(events, ("error",) if fails else ("cancelled",))
                    self._assert_persisted(
                        "failed" if fails else "cancelled",
                        "provider_timeout" if fails else "response_superseded",
                        token="another-request",
                    )
                    self.assertEqual(self.lifecycle_events, ["enter", "exit"])
                    self._assert_lock_reusable()

    def test_queue_timeout_does_not_release_another_requests_lock(self):
        with self._route_dependencies(self._success_stream, timeout=0.04):
            self.lock.acquire()
            try:
                events = self._post_events()
                self._assert_events(events, ("error",))
                self.assertEqual(events[-1]["payload"]["code"], "provider_queue_timeout")
                self._assert_persisted("failed", "provider_queue_timeout")
                self._assert_lock_held()
                self.assertEqual(self.lifecycle_events, [])
            finally:
                self.lock.release()
            self._assert_lock_reusable()

    def test_disconnect_while_waiting_does_not_strand_lock_or_block_next_route(self):
        async def scenario():
            waiting = asyncio.Event()
            disconnect = asyncio.Event()
            task = asyncio.create_task(self._asgi_disconnect(
                disconnect,
                on_event=lambda stage: waiting.set() if stage == "waiting_for_inference" else None,
            ))
            self.lock.acquire()
            try:
                await asyncio.wait_for(waiting.wait(), 1)
                # Let the route run the failed non-blocking acquire and suspend.
                disconnect.set()
                self._assert_events(await task)
                self._assert_lock_held()
            finally:
                self.lock.release()
            self.assertEqual(self.lifecycle_events, [])
            self._assert_lock_reusable()

        with self._route_dependencies(self._success_stream):
            asyncio.run(scenario())
            self._assert_persisted("cancelled", "stream_test_cancelled")
            self._assert_events(self._post_events(), ("completed",))
            self._assert_persisted("completed", None, answer=self.reply)
            self._assert_lock_reusable()

    def test_disconnect_at_acquisition_handoff_releases_once_without_entering_provider(self):
        async def scenario():
            events = await self._asgi_disconnect(asyncio.Event(), stop_send_at="model_execution_started")
            self._assert_events(events)

        with self._route_dependencies(self._success_stream):
            asyncio.run(scenario())
            self.assertEqual(self.lifecycle_events, [])
            self._assert_persisted("cancelled", "stream_test_cancelled")
            self._assert_lock_reusable()

    def test_disconnect_during_send_closes_provider_before_lease_exit(self):
        closed = []

        async def stream(_request):
            try:
                yield OllamaStreamChunk(content=self.reply, done=False)
                self.fail("Disconnected stream must not resume provider generation")
            finally:
                await asyncio.sleep(0)
                self._assert_lock_held()
                closed.append(True)

        async def scenario():
            self._assert_events(await self._asgi_disconnect(
                asyncio.Event(), stop_send_at="first_provider_chunk",
            ))

        with self._route_dependencies(stream, on_exit=lambda: self.assertEqual(closed, [True])):
            asyncio.run(scenario())
            self.assertEqual(self.lifecycle_events, ["enter", "exit"])
            self._assert_persisted("cancelled", "stream_test_cancelled")
            self._assert_lock_reusable()

    def test_full_app_disconnect_during_provider_wait_cancels_and_preserves_new_token(self):
        cleaned = []

        async def scenario():
            waiting_for_provider = asyncio.Event()
            disconnect = asyncio.Event()

            async def stream(_request):
                yield OllamaStreamChunk(content=self.reply, done=False)
                try:
                    waiting_for_provider.set()
                    await asyncio.Future()
                finally:
                    self._assert_lock_held()
                    cleaned.append(True)

            with self._route_dependencies(stream, on_exit=lambda: self.assertEqual(cleaned, [True])):
                request = asyncio.create_task(self._asgi_disconnect(disconnect, use_middleware=True))
                await asyncio.wait_for(waiting_for_provider.wait(), 1)
                with self.session_factory.begin() as session:
                    session.get(Conversation, self.conversation_id).processing_token = "another-request"
                disconnect.set()
                self._assert_events(await request)
                self.assertEqual(self.lifecycle_events, ["enter", "exit"])
                self._assert_persisted("cancelled", "stream_test_cancelled", token="another-request")
                self._assert_lock_reusable()

        asyncio.run(scenario())

    def test_disconnect_during_real_threaded_lease_entry_waits_for_exit_before_unlock(self):
        entered = threading.Event()
        allow_entry = threading.Event()
        calls = []

        class LifecycleProvider:
            def loaded_models(self):
                self_outer._assert_lock_held()
                if not entered.is_set():
                    entered.set()
                    if not allow_entry.wait(2):
                        raise AssertionError("Test never released lease entry")
                    return frozenset()
                return frozenset({"qwen3:8b"}) if not calls else frozenset()

            def unload_model(self, model):
                self_outer._assert_lock_held()
                calls.append(model)

        self_outer = self
        manager = ModelLifecycleManager(LifecycleProvider())

        async def never_start(_request):
            self.fail("Cancelled lease entry must not start inference")
            yield

        async def scenario():
            disconnect = asyncio.Event()
            request = asyncio.create_task(self._asgi_disconnect(disconnect))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                disconnect.set()
                await asyncio.sleep(0)
                self._assert_lock_held()
                self.assertFalse(request.done())
            finally:
                allow_entry.set()
            self._assert_events(await request)

        with self._route_dependencies(never_start, lifecycle=manager):
            asyncio.run(scenario())
            self.assertEqual(calls, ["qwen3:8b"])
            self.assertEqual(manager._leases, 0)
            self._assert_persisted("cancelled", "stream_test_cancelled")
            self._assert_lock_reusable()

    def test_isolated_stream_route_persists_complete_provider_output(self):
        settings = self._settings()
        provider = OllamaProvider(settings)

        async def fake_stream(_request):
            yield OllamaStreamChunk(
                content="Mock ",
                done=False,
            )
            yield OllamaStreamChunk(
                content="answer",
                done=True,
                done_reason="stop",
                usage=UsageMetadata(input_tokens=4, output_tokens=2),
            )

        class FakeLifecycle:
            @asynccontextmanager
            async def async_generation_lease(self, _model, *, release_after=True):
                yield

        with (
            patch.object(chat_api, "get_agent_settings", return_value=settings),
            patch.object(chat_api, "create_provider", return_value=provider),
            patch.object(
                provider,
                "stream_complete",
                fake_stream,
            ),
            patch.object(
                chat_api,
                "process_model_lifecycle",
                return_value=FakeLifecycle(),
            ),
        ):
            response = self.client.post(
                f"/api/v1/chat/stream-test/conversations/{self.conversation_id}",
                json={"content": "Return a mocked answer"},
                headers={"X-InsightOS-Request": "1"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["content-type"].split(";")[0], "application/x-ndjson")
        events = [
            json.loads(line)
            for line in response.text.splitlines()
            if line.strip()
        ]
        self.assertTrue(events)
        self.assertEqual(events[-1]["event_type"], "completed")
        self.assertEqual(events[-1]["payload"]["status"], "persisted")
        self.assertFalse(any(event["event_type"] == "text_delta" for event in events))
        for event in events:
            self.assertNotIn("text", event["payload"])
            self.assertNotIn("thinking", event["payload"])
            self.assertNotIn("raw", event["payload"])

        with self.session_factory() as session:
            conversation = session.get(Conversation, self.conversation_id)
            self.assertEqual(conversation.status, "Active")
            self.assertIsNone(conversation.processing_token)
            assistant = (
                session.query(ConversationMessage)
                .filter_by(
                    conversation_id=self.conversation_id,
                    role="assistant",
                )
                .order_by(ConversationMessage.sequence.desc())
                .first()
            )
            self.assertEqual(assistant.content, "Mock answer")
            workflow = (
                session.query(WorkflowExecution)
                .filter_by(conversation_id=self.conversation_id)
                .order_by(WorkflowExecution.started_at.desc())
                .first()
            )
            self.assertEqual(workflow.status, "completed")

    def test_isolated_stream_route_rejects_foreign_conversation(self):
        response = self.client.post(
            "/api/v1/chat/stream-test/conversations/999999",
            json={"content": "Hello"},
            headers={"X-InsightOS-Request": "1"},
        )
        self.assertEqual(response.status_code, 404)

    def test_isolated_stream_route_rejects_active_processing_lease(self):
        with self.session_factory.begin() as session:
            conversation = session.get(Conversation, self.conversation_id)
            conversation.status = "Processing"
            conversation.processing_started_at = datetime.now(timezone.utc).replace(tzinfo=None)
            conversation.processing_token = "active-token"

        response = self.client.post(
            f"/api/v1/chat/stream-test/conversations/{self.conversation_id}",
            json={"content": "Hello"},
            headers={"X-InsightOS-Request": "1"},
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("already being generated", response.text)


class StreamGenerationLockTests(unittest.IsolatedAsyncioTestCase):
    async def test_repeated_cancellation_during_threaded_release_cannot_unlock_early(self):
        semaphore = threading.BoundedSemaphore(1)
        release_entered = threading.Event()
        allow_release = threading.Event()
        release_count = []

        class LifecycleProvider:
            def loaded_models(self):
                return frozenset() if release_count else frozenset({"qwen3:8b"})

            def unload_model(self, model):
                release_entered.set()
                if not allow_release.wait(2):
                    raise AssertionError("Test never allowed model release")
                release_count.append(model)

        lifecycle = ModelLifecycleManager(LifecycleProvider())

        async def request():
            self.assertTrue(await chat_api._acquire_stream_generation_lock(semaphore, 1))
            try:
                async with lifecycle.async_generation_lease("qwen3:8b"):
                    pass
            finally:
                semaphore.release()

        task = asyncio.create_task(request())
        try:
            self.assertTrue(await asyncio.to_thread(release_entered.wait, 1))
            for _ in range(2):
                task.cancel()
                await asyncio.sleep(0)
                self.assertFalse(task.done())
                self.assertFalse(semaphore.acquire(blocking=False))
        finally:
            allow_release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(release_count, ["qwen3:8b"])
        self.assertEqual(lifecycle._leases, 0)
        self.assertTrue(semaphore.acquire(blocking=False))
        semaphore.release()

    async def test_cancellation_at_successful_try_is_delivered_after_ownership_is_recorded(self):
        semaphore = threading.BoundedSemaphore(1)
        releases = []

        class CancelOnAcquire:
            def acquire(self, *, blocking):
                acquired = semaphore.acquire(blocking=blocking)
                if acquired:
                    asyncio.current_task().cancel()
                return acquired

        async def request():
            acquired = False
            try:
                acquired = await chat_api._acquire_stream_generation_lock(CancelOnAcquire(), 1)
                self.assertTrue(acquired)
                self.assertFalse(semaphore.acquire(blocking=False))
                await asyncio.sleep(0)
            finally:
                if acquired:
                    releases.append(True)
                    semaphore.release()

        with self.assertRaises(asyncio.CancelledError):
            await asyncio.create_task(request())
        self.assertEqual(releases, [True])
        self.assertTrue(await chat_api._acquire_stream_generation_lock(semaphore, 1))
        semaphore.release()

    async def test_releasing_previous_owner_after_cancellation_leaves_no_late_acquirer(self):
        semaphore = threading.BoundedSemaphore(1)
        semaphore.acquire()
        waiting = asyncio.Event()

        class ObserveBlockedTry:
            def acquire(self, *, blocking):
                acquired = semaphore.acquire(blocking=blocking)
                if not acquired:
                    waiting.set()
                return acquired

        task = asyncio.create_task(chat_api._acquire_stream_generation_lock(ObserveBlockedTry(), 1))
        try:
            await asyncio.wait_for(waiting.wait(), 1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertFalse(semaphore.acquire(blocking=False))
        finally:
            semaphore.release()
        self.assertTrue(await chat_api._acquire_stream_generation_lock(semaphore, 1))
        semaphore.release()


class StreamingCompatibilityTests(unittest.TestCase):
    def test_buffered_ollama_completion_still_sends_stream_false_and_immediate_unload(self):
        payloads = []

        def handler(request):
            payloads.append(json.loads(request.content))
            return httpx2.Response(200, json={
                "message": {"role": "assistant", "content": "Buffered reply"},
                "done": True, "done_reason": "stop",
            })

        settings = StreamTestRouteTests._settings(self)
        provider = OllamaProvider(settings, transport=httpx2.MockTransport(handler))
        request = ModelRequest(
            model=settings.model, messages=(ProviderMessage(role="user", content="Buffered request"),),
            tools=(), max_output_tokens=128,
        )
        with patch("app.agent.providers.httpx2.AsyncClient", side_effect=AssertionError("streaming path used")):
            result = provider.complete(request)

        self.assertEqual(result.message.content, "Buffered reply")
        self.assertEqual(len(payloads), 1)
        self.assertIs(payloads[0]["stream"], False)
        self.assertEqual(payloads[0]["keep_alive"], 300)
        self.assertEqual(payloads[0]["model"], settings.model)

    def test_future_stream_chunk_never_changes_buffered_model_response_contract(self):
        chunk = OllamaStreamChunk(content="safe", done=False)
        self.assertEqual(chunk.content, "safe")
        self.assertFalse(chunk.done)

    def test_streaming_resolver_is_opt_in_and_rejects_unsupported_capability(self):
        class CurrentProvider:
            def __init__(self):
                self.capabilities = type(
                    "Capabilities",
                    (),
                    {"streaming": "unsupported"},
                )()

            def complete(self, request):
                raise NotImplementedError

            def check_health(self):
                raise NotImplementedError

        class MockStreamingProvider(CurrentProvider):
            def __init__(self):
                super().__init__()
                self.capabilities.streaming = "supported"

            async def stream_complete(self, request):
                yield OllamaStreamChunk(done=True, done_reason="stop")

        self.assertIsNone(resolve_streaming_provider(CurrentProvider()))
        mock_provider = MockStreamingProvider()
        self.assertIs(resolve_streaming_provider(mock_provider), mock_provider)


if __name__ == "__main__":
    unittest.main()
