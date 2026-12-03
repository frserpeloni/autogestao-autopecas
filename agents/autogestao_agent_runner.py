"""Executor independente da equipe Autogestão. Ollama local é o padrão."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from agents.autogestao_dev_team import DevelopmentTeam
from agents.autogestao_groq_backend import GroqChatBackend
from agents.autogestao_ollama_backend import OllamaChatBackend
from agents.autogestao_workspace import TestRunner, WorkspaceAdapter


def main() -> int:
    parser = argparse.ArgumentParser(description="Equipe de desenvolvimento Autogestão")
    parser.add_argument("--task", required=True, help="Objetivo autorizado da tarefa")
    parser.add_argument(
        "--backend", choices=("ollama", "groq"), default="ollama",
        help="Ollama local sem API paga (padrão) ou Groq externa, sujeita a custos",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    workspace = WorkspaceAdapter(root)
    runner = TestRunner(workspace, timeout_seconds=180, isolate_as_nobody=False)
    try:
        backend = OllamaChatBackend() if args.backend == "ollama" else GroqChatBackend(max_retries=2)
        team = DevelopmentTeam(
            root / "data" / "agent_tasks.sqlite3",
            model_call=backend,
            max_attempts=2,
            workspace_adapter=workspace,
            test_runner=runner,
        )
        task_id = team.enqueue(args.task, evidence=(
            "Projeto independente SERMAX AUTOGESTÃO. Workspace restrito ao repositório atual. "
            "Não acesse o SERMAX original, outros repositórios, credenciais ou dados reais. "
            "Não altere workflows, infraestrutura da equipe ou arquivos de segredos."
        ))
        team.run_next()
        task = team.get_task(task_id)
    except Exception as exc:
        print(f"Falha na execução da equipe: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print(f"Tarefa: {task_id}\nStatus: {task['status']}")
    if task["status"] != "completed":
        print(task.get("error", "Tarefa não concluída."), file=sys.stderr)
        return 1
    print(task["result"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
