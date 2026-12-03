import json
import tempfile
import unittest
from pathlib import Path

from agents.autogestao_dev_team import DevelopmentTeam
from agents.autogestao_workspace import WorkspaceAdapter


class PassingTestRunner:
    def __init__(self):
        self.calls = []

    def run(self, suite):
        self.calls.append(suite)
        return {
            "suite": suite,
            "status": "passed",
            "returncode": 0,
            "output": "Suite simulada aprovada.",
            "truncated": False,
        }


class DevelopmentTeamIntegrationTests(unittest.TestCase):
    def test_four_roles_complete_and_apply_validated_proposal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "workspace"
            root.mkdir()
            workspace = WorkspaceAdapter(root)
            test_runner = PassingTestRunner()
            programmer_answer = json.dumps({
                "summary": "Adicionar documento de prova da equipe.",
                "files": [{
                    "path": "docs/agent-team-proof.md",
                    "content": "# Prova da equipe\n\nArquivo aplicado pelo papel Programador.\n",
                }],
                "tests": ["unittest"],
            }, ensure_ascii=False)

            responses = {
                "analista": "Objetivo e critérios analisados.",
                "pesquisador": "Contexto e restrições pesquisados.",
                "programador": programmer_answer,
                "testador": json.dumps({
                    "verdict": "PASS",
                    "evidence": "A proposta foi aplicada e a suíte autorizada retornou passed.",
                }),
            }
            called_roles = []

            def model_call(role, prompt):
                called_roles.append(role)
                self.assertIn("OBJETIVO:", prompt)
                return responses[role]

            team = DevelopmentTeam(
                root / "data" / "tasks.sqlite3",
                model_call=model_call,
                max_attempts=1,
                workspace_adapter=workspace,
                test_runner=test_runner,
            )
            task_id = team.enqueue(
                "Validar o fluxo integrado dos quatro papéis.",
                evidence="Teste determinístico, sem provedor externo.",
            )

            processed_id = team.run_next()

            self.assertEqual(processed_id, task_id)
            task = team.get_task(task_id)
            self.assertEqual(task["status"], "completed")
            self.assertEqual(
                called_roles,
                ["analista", "pesquisador", "programador", "testador"],
            )
            self.assertEqual(test_runner.calls, ["unittest"])
            applied = root / "docs" / "agent-team-proof.md"
            self.assertTrue(applied.is_file())
            self.assertIn("Arquivo aplicado", applied.read_text(encoding="utf-8"))
            events = team.events(task_id)
            completed_roles = [
                event["role"] for event in events
                if event["status"] == "completed"
                and event["role"] in {"analista", "pesquisador", "programador", "testador"}
            ]
            self.assertEqual(
                completed_roles,
                ["analista", "pesquisador", "programador", "testador"],
            )


if __name__ == "__main__":
    unittest.main()
