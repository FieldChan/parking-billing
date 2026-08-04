"""月卡有效期区间语义(左闭右开)单元测试。

规则 ↔ 用例映射(章程原则 IV):
  FR-017 -> test_entry_exactly_at_valid_from_is_free (US3 场景 6),
            test_entry_exactly_at_valid_until_is_not_free (US3 场景 7)
"""

import unittest

from src.billing.core import MonthlyPassInterval, compute_fee
from tests._support import build_config, sh


class MonthlyPassValidityBoundaryTest(unittest.TestCase):
    def setUp(self):
        self.config = build_config()

    def test_entry_exactly_at_valid_from_is_free(self):
        # spec.md US3 场景 6:车辆在月卡生效开始时刻当秒入场,该次停车免费(左闭区间)。
        valid_from = sh(2026, 8, 3, 9, 0, 0)
        pass_interval = MonthlyPassInterval(valid_from=valid_from, valid_until=sh(2026, 9, 1))
        total, lines = compute_fee(
            "S-1", valid_from, sh(2026, 8, 3, 10, 30), self.config, [pass_interval]
        )
        self.assertEqual(total, 0)
        self.assertEqual(lines[0].tier.value, "MONTHLY_PASS_FREE")

    def test_entry_exactly_at_valid_until_is_not_free(self):
        # spec.md US3 场景 7:车辆恰好在月卡到期时刻当秒入场,系统全程按临时车规则计费(右开区间)。
        valid_until = sh(2026, 8, 3, 9, 0, 0)
        pass_interval = MonthlyPassInterval(valid_from=sh(2026, 1, 1), valid_until=valid_until)
        total, lines = compute_fee(
            "S-1", valid_until, sh(2026, 8, 3, 10, 30), self.config, [pass_interval]
        )
        self.assertEqual(total, 1500)
        self.assertNotIn("MONTHLY_PASS_FREE", [line.tier.value for line in lines])


if __name__ == "__main__":
    unittest.main()
