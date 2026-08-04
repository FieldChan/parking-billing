"""非法时间组合 / 重复入场 / 无进行中记录出场的拒绝逻辑单元测试。

规则 ↔ 用例映射(章程原则 IV):
  FR-009 -> test_exit_time_not_after_entry_time_is_rejected,
            test_exit_time_equal_to_entry_time_is_rejected
  FR-012 -> test_duplicate_entry_while_in_progress_is_rejected
  FR-020 -> test_exit_without_any_prior_entry_is_rejected
"""

import types
import unittest

from src.billing.errors import (
    DuplicateEntryInProgressError,
    InvalidTimeRangeError,
    NoActiveSessionError,
)
from src.cli.main import _handle_enter, _handle_exit
from tests._support import new_db, seed_default_config, sh


def _args(**kwargs):
    return types.SimpleNamespace(**kwargs)


class SessionValidationTest(unittest.TestCase):
    def setUp(self):
        self.conn = new_db()
        seed_default_config(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_exit_time_not_after_entry_time_is_rejected(self):
        _handle_enter(self.conn, _args(plate="沪A00001", time="2026-08-03T09:00:00+08:00", vehicle_type="TEMPORARY"))
        with self.assertRaises(InvalidTimeRangeError) as ctx:
            _handle_exit(self.conn, _args(plate="沪A00001", time="2026-08-03T08:00:00+08:00"))
        self.assertEqual(ctx.exception.error_code, "INVALID_TIME_RANGE")

    def test_exit_time_equal_to_entry_time_is_rejected(self):
        _handle_enter(self.conn, _args(plate="沪A00002", time="2026-08-03T09:00:00+08:00", vehicle_type="TEMPORARY"))
        with self.assertRaises(InvalidTimeRangeError):
            _handle_exit(self.conn, _args(plate="沪A00002", time="2026-08-03T09:00:00+08:00"))

    def test_duplicate_entry_while_in_progress_is_rejected(self):
        _handle_enter(self.conn, _args(plate="沪A00003", time="2026-08-03T09:00:00+08:00", vehicle_type="TEMPORARY"))
        with self.assertRaises(DuplicateEntryInProgressError) as ctx:
            _handle_enter(self.conn, _args(plate="沪A00003", time="2026-08-03T09:05:00+08:00", vehicle_type="TEMPORARY"))
        self.assertEqual(ctx.exception.error_code, "DUPLICATE_ENTRY_IN_PROGRESS")

    def test_exit_without_any_prior_entry_is_rejected(self):
        with self.assertRaises(NoActiveSessionError) as ctx:
            _handle_exit(self.conn, _args(plate="沪A00004", time="2026-08-03T09:00:00+08:00"))
        self.assertEqual(ctx.exception.error_code, "NO_ACTIVE_SESSION")


if __name__ == "__main__":
    unittest.main()
