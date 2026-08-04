"""Foundational 冒烟测试:init_db 后表结构与 data-model.md 一致。"""

import unittest

from src.storage import repository
from tests._support import new_db


class StorageInitTest(unittest.TestCase):
    def test_init_db_creates_all_tables(self):
        conn = new_db()
        try:
            tables = {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            expected = {
                "vehicles",
                "billing_rule_configs",
                "parking_sessions",
                "monthly_passes",
                "fee_breakdown_lines",
            }
            self.assertTrue(expected.issubset(tables))
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
