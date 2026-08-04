"""US1 阶梯计费单元测试。

规则 ↔ 用例映射(章程原则 IV):
  FR-002 -> test_stay_within_free_grace_is_zero, test_stay_exactly_at_free_grace_boundary_is_zero
  FR-003 -> test_stay_just_over_free_grace_charges_first_hour,
            test_stay_exactly_one_hour_charges_first_hour_only
  FR-004 -> test_stay_just_over_one_hour_adds_one_half_hour_block,
            test_stay_ninety_minutes_charges_first_hour_plus_one_half_hour
  FR-005 -> test_long_stay_is_capped_at_daily_cap
  FR-016 -> test_second_level_boundary_at_free_grace, test_second_level_boundary_at_one_hour
  FR-023 -> test_fractional_rate_rounds_per_line, test_fractional_rate_rounds_per_line_multiple_blocks
  FR-011 -> test_rates_are_driven_by_config_not_hardcoded
"""

import unittest
from decimal import Decimal

from src.billing.core import compute_fee
from tests._support import build_config, sh


class BillingCoreTieringTest(unittest.TestCase):
    def setUp(self):
        self.config = build_config()  # 15分钟免费 / 1000分首小时 / 500分半小时 / 3000分封顶

    def _fee(self, entry, exit_):
        total, lines = compute_fee("S-1", entry, exit_, self.config)
        return total, lines

    # ---- spec.md US1 场景 1-2:免费时长(FR-002) ----------------------------------

    def test_stay_within_free_grace_is_zero(self):
        entry = sh(2026, 8, 3, 9, 0)
        total, lines = self._fee(entry, sh(2026, 8, 3, 9, 10))
        self.assertEqual(total, 0)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].tier.value, "FREE_GRACE")

    def test_stay_exactly_at_free_grace_boundary_is_zero(self):
        entry = sh(2026, 8, 3, 9, 0)
        total, _ = self._fee(entry, sh(2026, 8, 3, 9, 15))
        self.assertEqual(total, 0)

    # ---- spec.md US1 场景 3-4:首小时(FR-003) --------------------------------------

    def test_stay_just_over_free_grace_charges_first_hour(self):
        entry = sh(2026, 8, 3, 9, 0)
        total, _ = self._fee(entry, sh(2026, 8, 3, 9, 16))
        self.assertEqual(total, 1000)

    def test_stay_exactly_one_hour_charges_first_hour_only(self):
        entry = sh(2026, 8, 3, 9, 0)
        total, lines = self._fee(entry, sh(2026, 8, 3, 10, 0))
        self.assertEqual(total, 1000)
        self.assertNotIn("HALF_HOUR_INCREMENT", [line.tier.value for line in lines])

    # ---- spec.md US1 场景 5-6:半小时递增(FR-004) -----------------------------------

    def test_stay_just_over_one_hour_adds_one_half_hour_block(self):
        entry = sh(2026, 8, 3, 9, 0)
        total, _ = self._fee(entry, sh(2026, 8, 3, 10, 1))
        self.assertEqual(total, 1500)

    def test_stay_ninety_minutes_charges_first_hour_plus_one_half_hour(self):
        entry = sh(2026, 8, 3, 9, 0)
        total, lines = self._fee(entry, sh(2026, 8, 3, 10, 30))
        self.assertEqual(total, 1500)
        tiers = [line.tier.value for line in lines]
        self.assertEqual(tiers, ["FREE_GRACE", "FIRST_HOUR", "HALF_HOUR_INCREMENT"])

    # ---- spec.md US1 场景 7:单日封顶(FR-005) --------------------------------------

    def test_long_stay_is_capped_at_daily_cap(self):
        entry = sh(2026, 8, 3, 9, 0)
        # 210 分钟 = 首小时(1000) + 5 个半小时(2500) = 3500,超过封顶 3000。
        total, lines = self._fee(entry, sh(2026, 8, 3, 12, 30))
        self.assertEqual(total, 3000)
        self.assertEqual(lines[-1].tier.value, "DAILY_CAP_ADJUSTMENT")
        self.assertEqual(lines[-1].amount_cents, 3000 - 3500)
        self.assertEqual(sum(line.amount_cents for line in lines), 3000)

    # ---- spec.md US1 场景 10-12:秒级边界(FR-016) -----------------------------------

    def test_second_level_boundary_at_free_grace(self):
        entry = sh(2026, 8, 3, 9, 0, 0)
        total_at, _ = self._fee(entry, sh(2026, 8, 3, 9, 15, 0))
        total_over, _ = self._fee(entry, sh(2026, 8, 3, 9, 15, 1))
        self.assertEqual(total_at, 0)
        self.assertEqual(total_over, 1000)

    def test_second_level_boundary_at_one_hour(self):
        entry = sh(2026, 8, 3, 9, 0, 0)
        total_at, _ = self._fee(entry, sh(2026, 8, 3, 10, 0, 0))
        total_over, _ = self._fee(entry, sh(2026, 8, 3, 10, 0, 1))
        self.assertEqual(total_at, 1000)
        self.assertEqual(total_over, 1500)

    # ---- spec.md US1 场景 14-15:逐行取整(FR-023) -----------------------------------

    def test_fractional_rate_rounds_per_line(self):
        config = build_config(half_hour_increment_cents=Decimal("500.5"))
        entry = sh(2026, 8, 3, 9, 0)
        total, lines = compute_fee("S-1", entry, sh(2026, 8, 3, 10, 30), config)
        half_hour_lines = [line for line in lines if line.tier.value == "HALF_HOUR_INCREMENT"]
        self.assertEqual(len(half_hour_lines), 1)
        self.assertEqual(half_hour_lines[0].amount_cents, 501)
        self.assertEqual(total, 1501)

    def test_fractional_rate_rounds_per_line_multiple_blocks(self):
        config = build_config(half_hour_increment_cents=Decimal("500.5"))
        entry = sh(2026, 8, 3, 9, 0)
        # 150 分钟 = 首小时 + 3 个半小时档,均未触发封顶(3 * 501 + 1000 = 2503 < 3000)。
        total, lines = compute_fee("S-1", entry, sh(2026, 8, 3, 11, 30), config)
        half_hour_lines = [line for line in lines if line.tier.value == "HALF_HOUR_INCREMENT"]
        self.assertEqual(len(half_hour_lines), 3)
        self.assertTrue(all(line.amount_cents == 501 for line in half_hour_lines))
        # 逐行取整之和 2503,而非"先累加未取整金额(1501.5)再对总额取整"得到的 2502。
        self.assertEqual(total, 2503)
        self.assertNotEqual(total, 2502)
        self.assertEqual(sum(line.amount_cents for line in lines), total)


class ConfigDrivenRatesTest(unittest.TestCase):
    def test_rates_are_driven_by_config_not_hardcoded(self):
        # FR-011:免费时长阈值、首小时费率、半小时费率、单日封顶金额一律来自配置,不得硬编码。
        # 用两套完全不同取值的配置对同一停留区间计费,结果必须分别反映各自配置的取值,
        # 证明计费核心从未绕过传入的 config 直接使用固定常量。
        entry, exit_ = sh(2026, 8, 3, 9, 0), sh(2026, 8, 3, 10, 30)

        cheap = build_config(
            free_grace_minutes=30, first_hour_fee_cents=Decimal("200"),
            half_hour_increment_cents=Decimal("100"), daily_cap_cents=Decimal("9000"),
        )
        total_cheap, _ = compute_fee("S-1", entry, exit_, cheap)
        self.assertEqual(total_cheap, 300)  # 90分钟-30分钟免费=60分钟计费区间内 -> 首小时200分

        expensive = build_config(
            free_grace_minutes=5, first_hour_fee_cents=Decimal("5000"),
            half_hour_increment_cents=Decimal("2000"), daily_cap_cents=Decimal("9000"),
        )
        total_expensive, _ = compute_fee("S-1", entry, exit_, expensive)
        self.assertEqual(total_expensive, 7000)  # 首小时5000 + 一个半小时2000

        self.assertNotEqual(total_cheap, total_expensive)


if __name__ == "__main__":
    unittest.main()
