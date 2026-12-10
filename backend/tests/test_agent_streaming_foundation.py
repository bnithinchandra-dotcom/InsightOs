from __future__ import annotations

import unittest

from app.agent.contracts import AssistantStreamEventEmitter
from app.agent.contracts import ProviderError
from app.agent.providers import OllamaStreamChunkParser


class AssistantStreamEventTests(unittest.TestCase):
    def test_event_emitter_is_monotonic_bounded_and_public(self):
        emitter = AssistantStreamEventEmitter(conversation_id=12, workflow_id="workflow-1")
        status = emitter.emit("status", {"stage": "request_accepted", "status": "queued"})
        progress = emitter.emit("progress", {"stage": "waiting_for_inference"})
        completed = emitter.emit("completed", {"status": "persisted"})

        self.assertEqual(status.sequence, 1)
        self.assertEqual(progress.sequence, 2)
        self.assertEqual(completed.sequence, 3)
        self.assertEqual(completed.payload, {"status": "persisted"})
        self.assertEqual(status.conversation_id, 12)
        self.assertEqual(status.workflow_id, "workflow-1")

    def test_event_emitter_rejects_internal_content_and_duplicate_terminal_events(self):
        emitter = AssistantStreamEventEmitter(conversation_id=12)
        emitter.emit("completed", {"status": "persisted"})
        with self.assertRaises(RuntimeError):
            emitter.emit("error", {"code": "provider_timeout"})

        unsafe = AssistantStreamEventEmitter(conversation_id=12)
        with self.assertRaises(ValueError):
            unsafe.emit("status", {"thinking": "hidden"})

    def test_event_emitter_rejects_text_delta_and_invalid_ids(self):
        emitter = AssistantStreamEventEmitter(conversation_id=12)
        with self.assertRaises(ValueError):
            emitter.emit("text_delta", {"text": "unsafe"})
        with self.assertRaises(ValueError):
            AssistantStreamEventEmitter(conversation_id=0)

    def test_public_field_cannot_wrap_private_payload_and_rejection_preserves_sequence(self):
        emitter = AssistantStreamEventEmitter(conversation_id=12)
        for private in ("thinking", "prompt", "context", "raw", "tool_arguments", "tool_result", "token", "draft"):
            with self.subTest(private=private):
                with self.assertRaises(ValueError):
                    emitter.emit("error", {"message": {private: "private-test-value"}})
        self.assertEqual(emitter.emit("error", {"code": "provider_timeout"}).sequence, 1)


class OllamaStreamChunkParserTests(unittest.TestCase):
    def test_complete_fragmented_and_multiple_chunks(self):
        parser = OllamaStreamChunkParser()
        first = parser.feed(
            b'{"message":{"content":"Hel"},"done":false}\n'
            b'{"message":{"content":"lo"},"done":false}\n'
        )
        self.assertEqual([item.content for item in first], ["Hel", "lo"])
        self.assertEqual(parser.feed(
            b'{"message":{"content":"!"},"done":true,"done_reason":"stop"}'
        ), [])
        final = parser.finish()
        self.assertEqual([item.content for item in final], ["!"])
        self.assertTrue(final[0].done)
        self.assertEqual(final[0].done_reason, "stop")
        self.assertEqual(parser.finish(), [])

    def test_fragmented_json_across_network_chunks(self):
        parser = OllamaStreamChunkParser()
        self.assertEqual(parser.feed(b'{"message":{"cont'), [])
        chunks = parser.feed(b'ent":"Hi"},"done":false}\n')
        self.assertEqual(chunks[0].content, "Hi")
        parser.feed(b'{"done":true,"done_reason":"stop"}\n')
        self.assertEqual(parser.finish(), [])

    def test_multiple_lines_in_one_chunk(self):
        parser = OllamaStreamChunkParser()
        chunks = parser.feed(
            b'{"message":{"content":"A"},"done":false}\n'
            b'{"message":{"content":"B"},"done":false}\n'
            b'{"done":true,"done_reason":"stop"}\n'
        )
        self.assertEqual([item.content for item in chunks], ["A", "B", ""])
        self.assertTrue(chunks[-1].done)

    def test_malformed_json_missing_completion_and_provider_error(self):
        malformed = OllamaStreamChunkParser()
        with self.assertRaises(ProviderError) as raised:
            malformed.feed(b"{bad json}\n")
        self.assertEqual(raised.exception.code, "provider_response_invalid")

        missing = OllamaStreamChunkParser()
        missing.feed(b'{"message":{"content":"partial"},"done":false}\n')
        with self.assertRaises(ProviderError) as raised:
            missing.finish()
        self.assertEqual(raised.exception.code, "provider_response_invalid")

        failed = OllamaStreamChunkParser()
        with self.assertRaises(ProviderError) as raised:
            failed.feed(b'{"error":"model failed"}\n')
        self.assertEqual(raised.exception.code, "provider_inference_failed")

    def test_nonstandard_json_constants_rejected_at_top_nested_array_and_eof(self):
        for record in (
            b'{"done":true,"ignored":NaN}',
            b'{"done":true,"nested":{"value":Infinity}}',
            b'{"done":true,"values":[-Infinity]}',
        ):
            for newline in (False, True):
                with self.subTest(record=record, newline=newline):
                    parser = OllamaStreamChunkParser()
                    with self.assertRaises(ProviderError) as raised:
                        if newline:
                            parser.feed(record + b"\n")
                            parser.finish()
                        else:
                            parser.feed(record)
                            parser.finish()
                    self.assertEqual(raised.exception.code, "provider_response_invalid")

    def test_duplicate_members_rejected_in_records_and_at_eof(self):
        for record in (
            b'{"trace":"private","trace":"private","done":true}',
            b'{"done":false,"done":true}',
            b'{"error":"private","error":"hidden"}',
            b'{"message":{"content":"private","content":"hidden"},"done":true}',
        ):
            for newline in (False, True):
                with self.subTest(record=record, newline=newline):
                    parser = OllamaStreamChunkParser()
                    with self.assertRaises(ProviderError) as raised:
                        if newline:
                            parser.feed(record + b"\n")
                        else:
                            parser.feed(record)
                            parser.finish()
                    self.assertEqual(raised.exception.code, "provider_response_invalid")
                    self.assertNotIn("private", str(raised.exception))

    def test_invalid_done_preserves_trustworthy_usage_on_error(self):
        parser = OllamaStreamChunkParser()
        with self.assertRaises(ProviderError) as raised:
            parser.feed(
                b'{"prompt_eval_count":31,"eval_count":7,"done":"yes"}\n'
            )
        self.assertEqual(raised.exception.code, "provider_response_invalid")
        self.assertEqual(raised.exception.telemetry.input_tokens, 31)
        self.assertEqual(raised.exception.telemetry.output_tokens, 7)

    def test_output_and_chunk_limits_and_cancellation(self):
        oversized = OllamaStreamChunkParser(max_chunk_bytes=8)
        with self.assertRaises(ProviderError) as raised:
            oversized.feed(b"123456789")
        self.assertEqual(raised.exception.code, "provider_response_too_large")

        output_limited = OllamaStreamChunkParser(max_output_bytes=4)
        with self.assertRaises(ProviderError) as raised:
            output_limited.feed(
                b'{"message":{"content":"12345"},"done":false}\n'
            )
        self.assertEqual(raised.exception.code, "provider_response_too_large")

        cancelled = OllamaStreamChunkParser()
        cancelled.cancel()
        with self.assertRaises(ProviderError) as raised:
            cancelled.feed(b'{"done":true}\n')
        self.assertEqual(raised.exception.code, "provider_request_cancelled")


if __name__ == "__main__":
    unittest.main()
