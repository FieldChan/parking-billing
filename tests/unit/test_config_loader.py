"""计费规则配置版本解析的单元测试。

规则 ↔ 用例映射(章程原则 IV):
  FR-019 -> test_entry_pins_config_version_even_if_config_changes_before_exit
  FR-024(未知费率配置) -> test_empty_config_table_raises_unknown_billing_config,
            test_entry_before_earliest_version_raises_unknown_billing_config,
            test_gap_between_versions_raises_unknown_billing_config
"""

import unittest
from decimal import Decimal

from src.billing.errors import UnknownBillingConfigError
from src.config import loader
from src.cli.main import _handle_enter, _handle_exit
from tests._support import new_db, seed_default_config, sh
import types


def _args(**kwargs):
    return types.SimpleNamespace(**kwargs)


class ConfigVersionPinningTest(unittest.TestCase):
    def setUp(self):
        self.conn = new_db()

    def tearDown(self):
        self.conn.close()

    def test_entry_pins_config_version_even_if_config_changes_before_exit(self):
        # spec.md US1 场景 13:车辆入场后,首小时费率由 10 元改为 12 元;出场时仍按入场时刻
        # 生效的配置(10 元)完成计费。
        seed_default_config(self.conn, version_id="v1", effective_from=sh(2020, 1, 1))
        _handle_enter(
            self.conn,
            _args(plate="沪A00001", time="2026-08-03T09:00:00+08:00", vehicle_type="TEMPORARY"),
        )
        loader.add_config_version(
            self.conn, "v2", 15, Decimal("1200"), Decimal("500"), Decimal("3000"),
            sh(2026, 8, 3, 9, 30),
        )
        result = _handle_exit(self.conn, _args(plate="沪A00001", time="2026-08-03T10:30:00+08:00"))
        # 90 分钟,按 v1(首小时 10 元)= 15 元,而非按 v2(首小时 12 元)= 17 元。
        self.assertEqual(result["total_fee_cents"], 1500)


class UnknownBillingConfigTest(unittest.TestCase):
    """FR-024:入场时刻不被任何配置版本覆盖时必须显式拒绝,不得回退到默认或最近版本。"""

    def setUp(self):
        self.conn = new_db()

    def tearDown(self):
        self.conn.close()

    def test_empty_config_table_raises_unknown_billing_config(self):
        with self.assertRaises(UnknownBillingConfigError) as ctx:
            loader.get_effective_config(self.conn, sh(2026, 8, 3, 9, 0))
        self.assertEqual(ctx.exception.error_code, "UNKNOWN_BILLING_CONFIG")

    def test_entry_before_earliest_version_raises_unknown_billing_config(self):
        seed_default_config(self.conn, version_id="v1", effective_from=sh(2026, 1, 1))
        with self.assertRaises(UnknownBillingConfigError):
            loader.get_effective_config(self.conn, sh(2025, 12, 31, 23, 59, 59))

    def test_gap_between_versions_raises_unknown_billing_config(self):
        loader.add_config_version(
            self.conn, "v1", 15, Decimal("1000"), Decimal("500"), Decimal("3000"), sh(2026, 1, 1)
        )
        # 手工把 v1 提前关闭,制造一个 v1.effective_until 早于 v2.effective_from 的空洞。
        self.conn.execute(
            "UPDATE billing_rule_configs SET effective_until = ? WHERE version_id = 'v1'",
            (sh(2026, 3, 1).isoformat(),),
        )
        loader.add_config_version(
            self.conn, "v2", 15, Decimal("1200"), Decimal("500"), Decimal("3000"), sh(2026, 4, 1)
        )
        with self.assertRaises(UnknownBillingConfigError):
            loader.get_effective_config(self.conn, sh(2026, 3, 15))  # 落在空洞内


if __name__ == "__main__":
    unittest.main()
