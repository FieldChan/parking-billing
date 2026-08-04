from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum


class VehicleType(str, Enum):
    TEMPORARY = "TEMPORARY"
    MONTHLY = "MONTHLY"


class SessionStatus(str, Enum):
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"


class SegmentReason(str, Enum):
    NATURAL_DAY_SPLIT = "NATURAL_DAY_SPLIT"
    MONTHLY_PASS_EXPIRY_SPLIT = "MONTHLY_PASS_EXPIRY_SPLIT"
    MONTHLY_PASS_ACTIVATION_SPLIT = "MONTHLY_PASS_ACTIVATION_SPLIT"
    NONE = "NONE"


class FeeTier(str, Enum):
    FREE_GRACE = "FREE_GRACE"
    FIRST_HOUR = "FIRST_HOUR"
    HALF_HOUR_INCREMENT = "HALF_HOUR_INCREMENT"
    MONTHLY_PASS_FREE = "MONTHLY_PASS_FREE"
    DAILY_CAP_ADJUSTMENT = "DAILY_CAP_ADJUSTMENT"


@dataclass(frozen=True)
class Vehicle:
    plate_no: str
    vehicle_type: VehicleType = VehicleType.TEMPORARY


@dataclass(frozen=True)
class MonthlyPass:
    """有效期为左闭右开区间 [valid_from, valid_until)(FR-017)。"""

    pass_id: str
    plate_no: str
    valid_from: datetime
    valid_until: datetime


@dataclass(frozen=True)
class ParkingSession:
    session_id: str
    plate_no: str
    entry_time: datetime
    exit_time: datetime | None = None
    status: SessionStatus = SessionStatus.IN_PROGRESS
    billing_rule_config_version: str | None = None
    total_fee_cents: int | None = None


@dataclass(frozen=True)
class FeeBreakdownLine:
    session_id: str
    segment_index: int
    segment_start: datetime
    segment_end: datetime
    segment_reason: SegmentReason
    tier: FeeTier
    amount_cents: int
    description: str


@dataclass(frozen=True)
class BillingRuleConfig:
    """费率字段单位均为"分",类型为 Decimal 而非 int:配置允许出现不足一分的余数
    (spec.md FR-023 / US1 验收场景 14-15),取整仅在 billing/core.py 生成每一条
    FeeBreakdownLine 时逐行进行,BillingRuleConfig 本身不做任何取整或截断。
    """

    version_id: str
    free_grace_minutes: int
    first_hour_fee_cents: Decimal
    half_hour_increment_cents: Decimal
    daily_cap_cents: Decimal
    effective_from: datetime
    effective_until: datetime | None = None
