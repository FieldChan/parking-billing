"""跨自然日 / 月卡边界的区段拆分单元测试。

规则 ↔ 用例映射(章程原则 IV):
  FR-013 -> test_cross_midnight_stay_splits_into_two_free_segments,
            test_three_consecutive_days_each_capped_separately
  FR-014 -> test_monthly_pass_expiry_mid_session_splits_free_then_paid
  FR-018 -> test_monthly_pass_activation_mid_session_splits_paid_then_free
  FR-015 -> test_combined_natural_day_and_monthly_pass_boundaries_split_in_order
"""

import unittest

from src.billing.core import MonthlyPassInterval, compute_fee
from tests._support import build_config, sh


class NaturalDaySplitTest(unittest.TestCase):
    """FR-013"""

    def setUp(self):
        self.config = build_config()

    def test_cross_midnight_stay_splits_into_two_free_segments(self):
        # spec.md US1 场景 8:23:48 入场,次日 00:08 出场,总 20 分钟,拆成 12 分钟 + 8 分钟
        # 两段,均落在各自 15 分钟免费时长内,总费用为 0。
        entry = sh(2026, 8, 3, 23, 48)
        exit_ = sh(2026, 8, 4, 0, 8)
        total, lines = compute_fee("S-1", entry, exit_, self.config)
        segment_indices = {line.segment_index for line in lines}
        self.assertEqual(len(segment_indices), 2)
        self.assertEqual(total, 0)
        self.assertTrue(all(line.segment_reason.value == "NATURAL_DAY_SPLIT" for line in lines))

    def test_three_consecutive_days_each_capped_separately(self):
        # spec.md US1 场景 9:连续停留 3 个自然日,每日均产生超过 30 元的应计费用,
        # 每个自然日区段各自封顶 30 元,总费用为 90 元(而非整体只封顶一次)。
        entry = sh(2026, 8, 3, 0, 0)
        exit_ = sh(2026, 8, 6, 0, 0)  # 恰好 3 个完整自然日
        total, lines = compute_fee("S-1", entry, exit_, self.config)
        segment_indices = {line.segment_index for line in lines}
        self.assertEqual(len(segment_indices), 3)
        self.assertEqual(total, 9000)
        for idx in segment_indices:
            segment_total = sum(line.amount_cents for line in lines if line.segment_index == idx)
            self.assertEqual(segment_total, 3000)


class MonthlyPassSplitTest(unittest.TestCase):
    """FR-014、FR-018、FR-015"""

    def setUp(self):
        self.config = build_config()

    def test_monthly_pass_expiry_mid_session_splits_free_then_paid(self):
        # spec.md US3 场景 4:入场后 40 分钟月卡到期,再停留 50 分钟后出场。
        # 到期前 40 分钟免费,到期后 50 分钟以到期时刻为新起点重新计费:50 分钟超过免费时长
        # 但未超过首小时阈值(60 分钟),按首小时 10 元收费,不加收半小时档,总费用 10 元。
        entry = sh(2026, 8, 3, 9, 0)
        expiry = sh(2026, 8, 3, 9, 40)
        exit_ = sh(2026, 8, 3, 10, 30)
        pass_interval = MonthlyPassInterval(valid_from=sh(2020, 1, 1), valid_until=expiry)
        total, lines = compute_fee("S-1", entry, exit_, self.config, [pass_interval])
        self.assertEqual(total, 1000)
        free_lines = [line for line in lines if line.tier.value == "MONTHLY_PASS_FREE"]
        self.assertEqual(len(free_lines), 1)
        self.assertEqual(free_lines[0].segment_end, expiry)
        self.assertTrue(
            all(line.segment_reason.value == "MONTHLY_PASS_EXPIRY_SPLIT" for line in lines)
        )

    def test_monthly_pass_activation_mid_session_splits_paid_then_free(self):
        # spec.md US3 场景 5:入场时月卡尚未生效,入场后 50 分钟生效,再停留 3 小时后出场。
        # 生效前 50 分钟按临时车规则计费(10 元),生效后免费,总费用 10 元。
        entry = sh(2026, 8, 3, 9, 0)
        activation = sh(2026, 8, 3, 9, 50)
        exit_ = sh(2026, 8, 3, 12, 50)
        pass_interval = MonthlyPassInterval(valid_from=activation, valid_until=sh(2030, 1, 1))
        total, lines = compute_fee("S-1", entry, exit_, self.config, [pass_interval])
        self.assertEqual(total, 1000)
        free_lines = [line for line in lines if line.tier.value == "MONTHLY_PASS_FREE"]
        self.assertEqual(len(free_lines), 1)
        self.assertEqual(free_lines[0].segment_start, activation)
        self.assertTrue(
            all(line.segment_reason.value == "MONTHLY_PASS_ACTIVATION_SPLIT" for line in lines)
        )

    def test_combined_natural_day_and_monthly_pass_boundaries_split_in_order(self):
        # spec.md Edge Cases:月卡生效与到期均落在停留期间内,按"计费段—免费段—计费段"拆分,
        # 各计费段再按自然日边界进一步拆分(FR-015)。此处让第二个计费段跨越自然日边界,
        # 验证先拆月卡边界、再对计费段拆自然日边界的顺序。
        entry = sh(2026, 8, 3, 9, 0)
        activation = sh(2026, 8, 3, 9, 30)
        expiry = sh(2026, 8, 3, 10, 0)
        exit_ = sh(2026, 8, 4, 1, 0)  # 到期后一直开到次日 01:00,跨自然日
        pass_interval = MonthlyPassInterval(valid_from=activation, valid_until=expiry)
        total, lines = compute_fee("S-1", entry, exit_, self.config, [pass_interval])

        segment_indices = sorted({line.segment_index for line in lines})
        # 计费段(09:00-09:30)、免费段(09:30-10:00)、计费段(10:00-24:00)、计费段(00:00-01:00)
        self.assertEqual(len(segment_indices), 4)

        free_lines = [line for line in lines if line.tier.value == "MONTHLY_PASS_FREE"]
        self.assertEqual(len(free_lines), 1)
        self.assertEqual(free_lines[0].segment_start, activation)
        self.assertEqual(free_lines[0].segment_end, expiry)

        day_split_lines = [line for line in lines if line.segment_reason.value == "NATURAL_DAY_SPLIT"]
        self.assertTrue(len(day_split_lines) > 0)
        self.assertGreater(total, 0)


if __name__ == "__main__":
    unittest.main()
