import io
import json
import unittest
import urllib.error
from email.message import Message
from unittest.mock import patch

from agents.autogestao_groq_backend import GroqAPIError, GroqChatBackend


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit=-1):
        return json.dumps(self.payload).encode("utf-8")


class GroqBackendTests(unittest.TestCase):
    def make_backend(self, **kwargs):
        return GroqChatBackend(api_key="test-key", **kwargs)

    def test_uses_conservative_default_token_budget(self):
        backend = self.make_backend()
        self.assertEqual(backend.max_tokens, 2048)

    def test_caps_configured_token_budget(self):
        backend = self.make_backend(max_tokens=9000)
        self.assertEqual(backend.max_tokens, 4096)

    @patch("agents.autogestao_groq_backend.urllib.request.urlopen")
    def test_sends_completion_budget_and_reasoning_controls(self, mocked_open):
        mocked_open.return_value = FakeResponse({
            "choices": [{"message": {"content": "resposta"}}]
        })
        backend = self.make_backend(max_tokens=2048)
        self.assertEqual(backend("Analista", "Analise esta tarefa"), "resposta")
        request = mocked_open.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["max_completion_tokens"], 2048)
        self.assertNotIn("max_tokens", payload)
        self.assertEqual(payload["model"], "openai/gpt-oss-20b")
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertEqual(payload["reasoning_format"], "hidden")
        self.assertNotIn("response_format", payload)
        self.assertNotIn("test-key", request.data.decode("utf-8"))

    @patch("agents.autogestao_groq_backend.urllib.request.urlopen")
    def test_requests_json_mode_for_programmer_and_tester(self, mocked_open):
        mocked_open.side_effect = [
            FakeResponse({"choices": [{"message": {"content": "{}"}}]}),
            FakeResponse({"choices": [{"message": {"content": "{}"}}]}),
        ]
        backend = self.make_backend()
        self.assertEqual(backend("programador", "Retorne JSON"), "{}")
        self.assertEqual(backend("testador", "Retorne JSON"), "{}")
        payloads = [
            json.loads(call.args[0].data.decode("utf-8"))
            for call in mocked_open.call_args_list
        ]
        for payload in payloads:
            self.assertEqual(payload["response_format"], {"type": "json_object"})

    @patch("agents.autogestao_groq_backend.urllib.request.urlopen")
    def test_does_not_send_gpt_oss_controls_to_other_models(self, mocked_open):
        mocked_open.return_value = FakeResponse({
            "choices": [{"message": {"content": "resposta"}}]
        })
        backend = self.make_backend(model="llama-3.3-70b-versatile")
        self.assertEqual(backend("Analista", "Analise"), "resposta")
        payload = json.loads(mocked_open.call_args.args[0].data.decode("utf-8"))
        self.assertNotIn("reasoning_effort", payload)
        self.assertNotIn("reasoning_format", payload)
        self.assertNotIn("response_format", payload)

    @patch("agents.autogestao_groq_backend.urllib.request.urlopen")
    def test_empty_content_reports_finish_reason(self, mocked_open):
        mocked_open.return_value = FakeResponse({
            "choices": [{
                "message": {"content": ""},
                "finish_reason": "length",
            }]
        })
        backend = self.make_backend()
        with self.assertRaisesRegex(GroqAPIError, "finish_reason=length"):
            backend("programador", "Retorne JSON")

    @patch("agents.autogestao_groq_backend.time.sleep")
    @patch("agents.autogestao_groq_backend.urllib.request.urlopen")
    def test_retries_rate_limit_using_retry_after_header(self, mocked_open, mocked_sleep):
        headers = Message()
        headers["Retry-After"] = "3"
        rate_limit = urllib.error.HTTPError(
            "https://api.groq.com/openai/v1/chat/completions",
            429,
            "Too Many Requests",
            headers,
            io.BytesIO(b'{"error":"rate limit"}'),
        )
        mocked_open.side_effect = [
            rate_limit,
            FakeResponse({"choices": [{"message": {"content": "recuperado"}}]}),
        ]
        backend = self.make_backend(max_retries=1)
        self.assertEqual(backend("Testador", "Teste"), "recuperado")
        mocked_sleep.assert_called_once_with(4.0)
        self.assertEqual(mocked_open.call_count, 2)

    @patch("agents.autogestao_groq_backend.time.sleep")
    @patch("agents.autogestao_groq_backend.urllib.request.urlopen")
    def test_parses_long_retry_delay_from_minutes_and_seconds(self, mocked_open, mocked_sleep):
        rate_limit = urllib.error.HTTPError(
            "https://api.groq.com/openai/v1/chat/completions",
            429,
            "Too Many Requests",
            Message(),
            io.BytesIO(b'{"error":{"message":"Please try again in 9m48.384s."}}'),
        )
        mocked_open.side_effect = [
            rate_limit,
            FakeResponse({"choices": [{"message": {"content": "recuperado"}}]}),
        ]
        backend = self.make_backend(max_retries=1)
        self.assertEqual(backend("Analista", "Analise"), "recuperado")
        self.assertAlmostEqual(mocked_sleep.call_args.args[0], 589.384)
        self.assertEqual(mocked_open.call_count, 2)

    @patch("agents.autogestao_groq_backend.time.sleep")
    @patch("agents.autogestao_groq_backend.urllib.request.urlopen")
    def test_stops_after_retry_limit(self, mocked_open, mocked_sleep):
        def rate_limit_error():
            return urllib.error.HTTPError(
                "https://api.groq.com/openai/v1/chat/completions",
                429,
                "Too Many Requests",
                Message(),
                io.BytesIO(b'{"error":"try again in 2s"}'),
            )

        mocked_open.side_effect = [rate_limit_error(), rate_limit_error()]
        backend = self.make_backend(max_retries=1)
        with self.assertRaisesRegex(GroqAPIError, "Groq HTTP 429"):
            backend("Programador", "Implemente")
        self.assertEqual(mocked_open.call_count, 2)
        self.assertEqual(mocked_sleep.call_count, 1)

    def test_rejects_empty_prompt(self):
        backend = self.make_backend()
        with self.assertRaises(ValueError):
            backend("Analista", " ")


if __name__ == "__main__":
    unittest.main()
