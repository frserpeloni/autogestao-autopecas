import json
import unittest
from unittest.mock import patch

from agents.autogestao_ollama_backend import OllamaChatBackend, OllamaError


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return json.dumps(self.payload).encode("utf-8")


class OllamaBackendTests(unittest.TestCase):
    def test_local_endpoint_and_model_defaults(self):
        backend = OllamaChatBackend()
        self.assertEqual(backend.base_url, "http://127.0.0.1:11434")
        self.assertEqual(backend.model, "qwen2.5:7b")

    def test_rejects_remote_endpoint(self):
        with self.assertRaises(OllamaError):
            OllamaChatBackend(base_url="http://example.com:11434")

    @patch("agents.autogestao_ollama_backend.urllib.request.urlopen")
    def test_returns_assistant_content(self, urlopen):
        urlopen.return_value = FakeResponse({"message": {"content": "Análise concluída."}})
        backend = OllamaChatBackend(model="qwen2.5:7b")
        self.assertEqual(backend("analista", "Analise esta tarefa."), "Análise concluída.")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(json.loads(request.data)["model"], "qwen2.5:7b")

    @patch("agents.autogestao_ollama_backend.urllib.request.urlopen")
    def test_rejects_empty_response(self, urlopen):
        urlopen.return_value = FakeResponse({"message": {"content": ""}})
        with self.assertRaises(OllamaError):
            OllamaChatBackend()("analista", "Teste")


if __name__ == "__main__":
    unittest.main()
