"""费用明细按区段分组、含单日封顶调整行的格式化单元测试。

规则 ↔ 用例映射(章程原则 IV):
  FR-010 -> test_breakdown_shows_free_grace_first_hour_and_half_hour_lines (US2 场景 1),
            test_capped_segment_includes_cap_adjustment_line_with_before_after (US2 场景 2)
"""

import unittest

from src.billing.core import compute_fee
from tests._support import build_config, sh


class FeeBreakdownFormattingTest(unittest.TestCase):
    def setUp(self):
        self.config = build_config()

    def test_breakdown_shows_free_grace_first_hour_and_half_hour_lines(self):
        # spec.md US2 场景 1:90 分钟停车,总费用 15 元,明细含"免费时长 0 元、首小时 10 元、
        # 半小时加收档 5 元",各项之和等于总费用。
        total, lines = compute_fee("S-1", sh(2026, 8, 3, 9, 0), sh(2026, 8, 3, 10, 30), self.config)
        tiers = [line.tier.value for line in lines]
        self.assertEqual(tiers, ["FREE_GRACE", "FIRST_HOUR", "HALF_HOUR_INCREMENT"])
        self.assertEqual(sum(line.amount_cents for line in lines), total)
        self.assertEqual(total, 1500)

    def test_capped_segment_includes_cap_adjustment_line_with_before_after(self):
        # spec.md US2 场景 2:费用被单日封顶限制的记录,明细中须能看出封顶前/后的金额对比。
        total, lines = compute_fee("S-1", sh(2026, 8, 3, 9, 0), sh(2026, 8, 3, 12, 30), self.config)
        cap_lines = [line for line in lines if line.tier.value == "DAILY_CAP_ADJUSTMENT"]
        self.assertEqual(len(cap_lines), 1)
        self.assertIn("封顶前", cap_lines[0].description)
        self.assertIn("封顶后", cap_lines[0].description)
        self.assertEqual(total, 3000)
        self.assertEqual(sum(line.amount_cents for line in lines), total)


if __name__ == "__main__":
    unittest.main()
