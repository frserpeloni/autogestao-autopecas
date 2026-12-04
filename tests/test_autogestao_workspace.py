import tempfile
import unittest
import sys
from unittest.mock import patch

from agents import autogestao_workspace
from pathlib import Path

from agents.autogestao_workspace import WorkspaceAdapter, TestRunner, WorkspaceError


class WorkspaceAdapterTests(unittest.TestCase):
    def test_read_write_and_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "src").mkdir()
            (root / "src" / "sample.py").write_text("old", encoding="utf-8")
            ws = WorkspaceAdapter(root)
            self.assertEqual(ws.read_text("src/sample.py"), "old")
            ws.write_text("src/sample.py", "new")
            self.assertEqual(ws.read_text("src/sample.py"), "new")
            self.assertEqual(
                (root / ".autogestao_dev_backups" / "src" / "sample.py").read_text(),
                "old",
            )

    def test_blocks_protected_and_traversal_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            ws = WorkspaceAdapter(folder)
            for name in ("../outside.txt", "..\\outside.txt", "memoria_autogestao.json",
                         "memoria_neural_pestinha.json", ".git/config"):
                with self.subTest(name=name), self.assertRaises(WorkspaceError):
                    ws.read_text(name)

    def test_blocks_symlink_escape(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as outside:
            root = Path(folder)
            link = root / "escape"
            try:
                link.symlink_to(Path(outside), target_is_directory=True)
            except OSError as exc:
                if getattr(exc, "winerror", None) != 1314:
                    raise
                # Windows sem privilégio para criar symlink: simula o marcador
                # do sistema de arquivos e valida que o adaptador bloqueia o caminho.
                with patch.object(Path, "is_symlink", autospec=True,
                                  side_effect=lambda path: path == link):
                    ws = WorkspaceAdapter(root)
                    with self.assertRaises(WorkspaceError):
                        ws.write_text("escape/file.txt", "blocked")
                return
            ws = WorkspaceAdapter(root)
            with self.assertRaises(WorkspaceError):
                ws.write_text("escape/file.txt", "blocked")

    def test_test_runner_allowlist(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tests_dir = root / "tests"
            tests_dir.mkdir()
            (tests_dir / "test_smoke.py").write_text(
                "import unittest\n"
                "class SmokeTests(unittest.TestCase):\n"
                "    def test_runner_executes_discovered_tests(self):\n"
                "        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            ws = WorkspaceAdapter(root)
            runner = TestRunner(ws)
            with self.assertRaises(WorkspaceError):
                runner.run("arbitrary-shell")
            result = runner.run("unittest")
            self.assertEqual(result["status"], "passed", result["output"])
            self.assertIn("Ran 1 test", result["output"])


    def test_test_runner_enforces_output_limit_during_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            ws = WorkspaceAdapter(folder)
            runner = TestRunner(ws, timeout_seconds=10)
            original = autogestao_workspace.ALLOWED_TESTS["compileall"]
            try:
                autogestao_workspace.ALLOWED_TESTS["compileall"] = (
                    sys.executable, "-c",
                    "import sys; sys.stdout.write('x' * 200000); sys.stdout.flush()",
                )
                result = runner.run("compileall")
                self.assertEqual(result["status"], "output_limit")
                self.assertTrue(result["truncated"])
            finally:
                autogestao_workspace.ALLOWED_TESTS["compileall"] = original

    def test_backup_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as outside:
            root = Path(folder)
            backup_link = root / ".autogestao_dev_backups"
            try:
                backup_link.symlink_to(Path(outside), target_is_directory=True)
            except OSError as exc:
                if getattr(exc, "winerror", None) != 1314:
                    raise
                # Mantém a validação da regra em Windows sem privilégio de symlink.
                (root / "file.txt").write_text("old", encoding="utf-8")
                ws = WorkspaceAdapter(root)
                with patch.object(Path, "is_symlink", autospec=True,
                                  side_effect=lambda path: path == backup_link):
                    with self.assertRaises(WorkspaceError):
                        ws.write_text("file.txt", "new")
                return
            (root / "file.txt").write_text("old", encoding="utf-8")
            ws = WorkspaceAdapter(root)
            with self.assertRaises(WorkspaceError):
                ws.write_text("file.txt", "new")


    def test_isolated_workspace_copy_excludes_credentials_and_build_artifacts(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "workspace"
            root.mkdir()
            (root / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / ".venv-jarvis").mkdir()
            (root / ".venv-jarvis" / "secretless-runtime.txt").write_text("runtime")
            (root / ".deps" / "pestinha").mkdir(parents=True)
            (root / ".deps" / "pestinha" / "brain.py").write_text("VALUE = 2")
            (root / ".autogestao_dev_backups").mkdir()
            (root / ".autogestao_dev_backups" / "old.py").write_text("OLD = 1")
            workspace = WorkspaceAdapter(root)
            runner = TestRunner(workspace, isolate_as_nobody=True)
            with tempfile.TemporaryDirectory() as temporary:
                with patch("agents.autogestao_workspace.subprocess.run") as mocked:
                    sandbox = runner._prepare_isolated_workspace(temporary)
                self.assertTrue((sandbox / "module.py").is_file())
                self.assertTrue((sandbox / ".deps" / "pestinha" / "brain.py").is_file())
                self.assertFalse((sandbox / ".venv-jarvis").exists())
                self.assertFalse((sandbox / ".autogestao_dev_backups").exists())
                self.assertEqual(mocked.call_count, 2)

    def test_isolated_runner_restores_sandbox_ownership_and_disables_bytecode(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "workspace"
            (root / "tests").mkdir(parents=True)
            runner = TestRunner(
                WorkspaceAdapter(root), isolate_as_nobody=True
            )
            captured = {}

            class FakeProcess:
                returncode = 0

                def poll(self):
                    return 0

            def fake_popen(_command, **kwargs):
                captured["env"] = kwargs["env"]
                kwargs["stdout"].write(b"simulated test output")
                kwargs["stdout"].flush()
                return FakeProcess()

            with (
                patch("agents.autogestao_workspace.os.getuid", return_value=1234, create=True),
                patch("agents.autogestao_workspace.os.getgid", return_value=5678, create=True),
                patch("agents.autogestao_workspace.subprocess.run") as mocked_run,
                patch("agents.autogestao_workspace.subprocess.Popen", side_effect=fake_popen),
            ):
                result = runner.run("unittest")

            self.assertEqual(result["status"], "passed", result["output"])
            self.assertEqual(captured["env"]["PYTHONDONTWRITEBYTECODE"], "1")
            commands = [call.args[0] for call in mocked_run.call_args_list]
            self.assertEqual(len(commands), 4)
            self.assertEqual(commands[-2][2], "chown")
            self.assertIn("1234:5678", commands[-2])
            self.assertIn("--no-dereference", commands[-2])
            self.assertEqual(commands[-1][2], "chmod")
            self.assertIn("u+rwX", commands[-1])

    def test_windows_install_path_is_rejected_by_path_guard(self):
        self.assertTrue(autogestao_workspace._is_inside_windows_install(r"C:\\AUTOGESTAO"))
        self.assertTrue(autogestao_workspace._is_inside_windows_install(r"C:\\AUTOGESTAO\\workspace"))
        self.assertFalse(autogestao_workspace._is_inside_windows_install(r"C:\\AUTOGESTAO_DEV"))

if __name__ == "__main__":
    unittest.main()
