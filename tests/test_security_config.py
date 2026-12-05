import os
import unittest
from unittest.mock import patch

from backend.app.security import _secret


class AuthenticationSecretTests(unittest.TestCase):
    def test_secret_is_required(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "ao menos 32 bytes"):
                _secret()

    def test_secret_must_have_at_least_32_bytes(self):
        with patch.dict(os.environ, {"AUTOGESTAO_AUTH_SECRET": "curto"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "ao menos 32 bytes"):
                _secret()

    def test_configured_secret_is_returned(self):
        value = "test-secret-for-unit-tests-only!"
        with patch.dict(os.environ, {"AUTOGESTAO_AUTH_SECRET": value}, clear=True):
            self.assertEqual(_secret(), value.encode("utf-8"))


class SchemaCreationGuardTests(unittest.TestCase):
    def test_schema_auto_creation_is_disabled_by_default(self):
        from backend.app.main import create_development_tables
        with patch.dict(os.environ, {"AUTOGESTAO_ENV": "production"}, clear=True):
            with patch("backend.app.main.Base.metadata.create_all") as create_all:
                create_development_tables()
                create_all.assert_not_called()

    def test_schema_auto_creation_is_rejected_in_production(self):
        from backend.app.main import create_development_tables
        env = {
            "AUTOGESTAO_ENV": "production",
            "AUTOGESTAO_AUTO_CREATE_SCHEMA": "true",
        }
        with patch.dict(os.environ, env, clear=True):
            with patch("backend.app.main.Base.metadata.create_all") as create_all:
                with self.assertRaisesRegex(RuntimeError, "só é permitido em development ou test"):
                    create_development_tables()
                create_all.assert_not_called()

    def test_schema_auto_creation_is_allowed_in_test_environment(self):
        from backend.app.main import create_development_tables
        env = {
            "AUTOGESTAO_ENV": "test",
            "AUTOGESTAO_AUTO_CREATE_SCHEMA": "true",
        }
        with patch.dict(os.environ, env, clear=True):
            with patch("backend.app.main.Base.metadata.create_all") as create_all:
                create_development_tables()
                create_all.assert_called_once()


if __name__ == "__main__":
    unittest.main()
