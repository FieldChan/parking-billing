"""对照 contracts/cli-contract.md 的 CLI 契约测试。

规则 ↔ 用例映射(章程原则 IV):
  FR-001/FR-012 -> test_enter_success_shape, test_duplicate_entry_error
  FR-009        -> test_invalid_time_range_error
  FR-020/FR-021 -> test_no_active_session_error, test_exit_idempotent_replay
  FR-024        -> test_unknown_billing_config_error
  FR-022        -> test_detail_in_progress_error, test_detail_not_found_error
  FR-010        -> test_exit_success_shape, test_detail_success_shape
"""

import contextlib
import io
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from src.cli.main import main
from src.config import loader
from src.storage import repository
from tests._support import sh


def run_cli(db_path: str, argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(["--db", db_path, *argv])
    return code, json.loads(buf.getvalue())


class CliContractTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._tmp.name) / "test.db")
        code, _ = run_cli(self.db_path, ["init-db"])
        self.assertEqual(code, 0)
        conn = repository.connect(self.db_path)
        loader.add_config_version(
            conn, "v1", 15, Decimal("1000"), Decimal("500"), Decimal("3000"), sh(2020, 1, 1)
        )
        conn.close()

    def tearDown(self):
        self._tmp.cleanup()

    def test_enter_success_shape(self):
        code, body = run_cli(
            self.db_path, ["enter", "--plate", "沪A00001", "--time", "2026-08-03T09:00:00+08:00"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(body["plate_no"], "沪A00001")
        self.assertEqual(body["status"], "IN_PROGRESS")
        self.assertIn("session_id", body)

    def test_exit_success_shape(self):
        run_cli(self.db_path, ["enter", "--plate", "沪A00002", "--time", "2026-08-03T09:00:00+08:00"])
        code, body = run_cli(
            self.db_path, ["exit", "--plate", "沪A00002", "--time", "2026-08-03T10:30:00+08:00"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(body["status"], "COMPLETED")
        self.assertEqual(body["total_fee_cents"], 1500)
        self.assertIsInstance(body["segments"], list)
        self.assertEqual(
            sum(line["amount_cents"] for seg in body["segments"] for line in seg["lines"]),
            body["total_fee_cents"],
        )

    def test_detail_success_shape(self):
        run_cli(self.db_path, ["enter", "--plate", "沪A00003", "--time", "2026-08-03T09:00:00+08:00"])
        _, exit_body = run_cli(
            self.db_path, ["exit", "--plate", "沪A00003", "--time", "2026-08-03T10:30:00+08:00"]
        )
        code, detail_body = run_cli(
            self.db_path, ["detail", "--session-id", exit_body["session_id"]]
        )
        self.assertEqual(code, 0)
        self.assertEqual(detail_body, exit_body)

    def test_invalid_time_range_error(self):
        run_cli(self.db_path, ["enter", "--plate", "沪A00004", "--time", "2026-08-03T09:00:00+08:00"])
        code, body = run_cli(
            self.db_path, ["exit", "--plate", "沪A00004", "--time", "2026-08-03T08:00:00+08:00"]
        )
        self.assertEqual(code, 1)
        self.assertEqual(body["error_code"], "INVALID_TIME_RANGE")

    def test_duplicate_entry_error(self):
        run_cli(self.db_path, ["enter", "--plate", "沪A00005", "--time", "2026-08-03T09:00:00+08:00"])
        code, body = run_cli(
            self.db_path, ["enter", "--plate", "沪A00005", "--time", "2026-08-03T09:05:00+08:00"]
        )
        self.assertEqual(code, 1)
        self.assertEqual(body["error_code"], "DUPLICATE_ENTRY_IN_PROGRESS")

    def test_no_active_session_error(self):
        code, body = run_cli(
            self.db_path, ["exit", "--plate", "沪A00006", "--time", "2026-08-03T09:00:00+08:00"]
        )
        self.assertEqual(code, 1)
        self.assertEqual(body["error_code"], "NO_ACTIVE_SESSION")

    def test_unknown_billing_config_error(self):
        # 入场时刻早于唯一配置版本(v1, effective_from=2020-01-01)的生效起点。
        conn = repository.connect(self.db_path)
        conn.execute("DELETE FROM billing_rule_configs")
        conn.commit()
        loader.add_config_version(
            conn, "v-future", 15, Decimal("1000"), Decimal("500"), Decimal("3000"), sh(2027, 1, 1)
        )
        conn.close()
        run_cli(self.db_path, ["enter", "--plate", "沪A00007", "--time", "2026-08-03T09:00:00+08:00"])
        code, body = run_cli(
            self.db_path, ["exit", "--plate", "沪A00007", "--time", "2026-08-03T10:00:00+08:00"]
        )
        self.assertEqual(code, 1)
        self.assertEqual(body["error_code"], "UNKNOWN_BILLING_CONFIG")

    def test_detail_not_found_error(self):
        code, body = run_cli(self.db_path, ["detail", "--session-id", "does-not-exist"])
        self.assertEqual(code, 1)
        self.assertEqual(body["error_code"], "SESSION_NOT_FOUND")

    def test_detail_in_progress_error(self):
        _, enter_body = run_cli(
            self.db_path, ["enter", "--plate", "沪A00008", "--time", "2026-08-03T09:00:00+08:00"]
        )
        code, body = run_cli(self.db_path, ["detail", "--session-id", enter_body["session_id"]])
        self.assertEqual(code, 1)
        self.assertEqual(body["error_code"], "SESSION_IN_PROGRESS")

    def test_exit_idempotent_replay(self):
        run_cli(self.db_path, ["enter", "--plate", "沪A00009", "--time", "2026-08-03T09:00:00+08:00"])
        _, first = run_cli(
            self.db_path, ["exit", "--plate", "沪A00009", "--time", "2026-08-03T10:30:00+08:00"]
        )
        code, second = run_cli(
            self.db_path, ["exit", "--plate", "沪A00009", "--time", "2026-08-03T10:30:00+08:00"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
