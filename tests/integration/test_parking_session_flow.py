"""端到端集成测试:入场 -> 出场 -> (查询明细)。

规则 ↔ 用例映射(章程原则 IV):
  FR-001/FR-002~FR-005/FR-021 -> test_temporary_vehicle_full_flow_and_idempotent_reexit (US1)
  FR-010                      -> test_detail_query_matches_exit_result_and_sums_to_total (US2)
  FR-006~FR-008                -> test_monthly_vehicle_full_flow_free_within_validity (US3)
"""

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from src.cli.main import _handle_detail, _handle_enter, _handle_exit
from src.config import loader
from src.models.entities import VehicleType
from src.storage import repository
from tests._support import sh
import types


def _args(**kwargs):
    return types.SimpleNamespace(**kwargs)


class TemporaryVehicleFlowTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        db_path = str(Path(self._tmp.name) / "flow.db")
        self.conn = repository.connect(db_path)
        repository.init_db(self.conn)
        loader.add_config_version(
            self.conn, "v1", 15, Decimal("1000"), Decimal("500"), Decimal("3000"), sh(2020, 1, 1)
        )

    def tearDown(self):
        self.conn.close()
        self._tmp.cleanup()

    def test_temporary_vehicle_full_flow_and_idempotent_reexit(self):
        enter_result = _handle_enter(
            self.conn,
            _args(plate="沪B00001", time="2026-08-03T09:00:00+08:00", vehicle_type="TEMPORARY"),
        )
        self.assertEqual(enter_result["status"], "IN_PROGRESS")

        exit_result = _handle_exit(
            self.conn, _args(plate="沪B00001", time="2026-08-03T10:30:00+08:00")
        )
        self.assertEqual(exit_result["status"], "COMPLETED")
        self.assertEqual(exit_result["total_fee_cents"], 1500)

        # FR-021:重复调用等价的出场请求(相同车牌、无新的进行中记录)必须返回完全一致的结果。
        replay_result = _handle_exit(
            self.conn, _args(plate="沪B00001", time="2026-08-03T10:30:00+08:00")
        )
        self.assertEqual(exit_result, replay_result)

        # 出场后该车牌可以重新入场(不再有进行中记录占用车位)。
        second_enter = _handle_enter(
            self.conn,
            _args(plate="沪B00001", time="2026-08-03T11:00:00+08:00", vehicle_type="TEMPORARY"),
        )
        self.assertNotEqual(second_enter["session_id"], enter_result["session_id"])


class FeeDetailQueryFlowTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        db_path = str(Path(self._tmp.name) / "flow.db")
        self.conn = repository.connect(db_path)
        repository.init_db(self.conn)
        loader.add_config_version(
            self.conn, "v1", 15, Decimal("1000"), Decimal("500"), Decimal("3000"), sh(2020, 1, 1)
        )

    def tearDown(self):
        self.conn.close()
        self._tmp.cleanup()

    def test_detail_query_matches_exit_result_and_sums_to_total(self):
        _handle_enter(
            self.conn,
            _args(plate="沪B00002", time="2026-08-03T09:00:00+08:00", vehicle_type="TEMPORARY"),
        )
        exit_result = _handle_exit(
            self.conn, _args(plate="沪B00002", time="2026-08-03T10:30:00+08:00")
        )
        detail_result = _handle_detail(
            self.conn, _args(session_id=exit_result["session_id"])
        )
        self.assertEqual(exit_result, detail_result)
        line_sum = sum(
            line["amount_cents"] for seg in detail_result["segments"] for line in seg["lines"]
        )
        self.assertEqual(line_sum, detail_result["total_fee_cents"])


class MonthlyPassVehicleFlowTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        db_path = str(Path(self._tmp.name) / "flow.db")
        self.conn = repository.connect(db_path)
        repository.init_db(self.conn)
        loader.add_config_version(
            self.conn, "v1", 15, Decimal("1000"), Decimal("500"), Decimal("3000"), sh(2020, 1, 1)
        )

    def tearDown(self):
        self.conn.close()
        self._tmp.cleanup()

    def test_monthly_vehicle_full_flow_free_within_validity(self):
        # quickstart.md 场景 4 的姊妹场景:整个停留时段都在月卡有效期内 -> 免费。
        # monthly_passes.plate_no 外键要求车辆先存在,故先 upsert 车辆再关联月卡。
        repository.upsert_vehicle(self.conn, "沪D00001", VehicleType.MONTHLY)
        repository.add_monthly_pass(
            self.conn, "P-1", "沪D00001", sh(2020, 1, 1), sh(2030, 1, 1)
        )
        _handle_enter(
            self.conn,
            _args(plate="沪D00001", time="2026-08-03T09:00:00+08:00", vehicle_type="MONTHLY"),
        )
        exit_result = _handle_exit(
            self.conn, _args(plate="沪D00001", time="2026-08-03T10:30:00+08:00")
        )
        self.assertEqual(exit_result["total_fee_cents"], 0)
        # FR-007、US2 场景 3:MUST 显式区分"月卡免费"与"按规则算完恰好为 0"。
        all_tiers = [
            line["tier"] for seg in exit_result["segments"] for line in seg["lines"]
        ]
        self.assertIn("MONTHLY_PASS_FREE", all_tiers)


if __name__ == "__main__":
    unittest.main()
