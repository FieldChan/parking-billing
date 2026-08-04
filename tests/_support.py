"""测试共用辅助函数(不含以 test_ 开头的用例,unittest 不会将其当作测试收集)。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.config import loader
from src.models.entities import BillingRuleConfig
from src.storage import repository

TZ = ZoneInfo("Asia/Shanghai")


def sh(year, month, day, hour=0, minute=0, second=0) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=TZ)


def build_config(
    version_id="v1",
    free_grace_minutes=15,
    first_hour_fee_cents=Decimal("1000"),
    half_hour_increment_cents=Decimal("500"),
    daily_cap_cents=Decimal("3000"),
    effective_from=None,
    effective_until=None,
) -> BillingRuleConfig:
    """构造一个纯内存的 BillingRuleConfig,不经过 DB,供 billing/core.py 的纯函数单元测试使用。"""
    return BillingRuleConfig(
        version_id=version_id,
        free_grace_minutes=free_grace_minutes,
        first_hour_fee_cents=first_hour_fee_cents,
        half_hour_increment_cents=half_hour_increment_cents,
        daily_cap_cents=daily_cap_cents,
        effective_from=effective_from or sh(2020, 1, 1),
        effective_until=effective_until,
    )


def new_db():
    conn = repository.connect(":memory:")
    repository.init_db(conn)
    return conn


def seed_default_config(
    conn,
    version_id="v1",
    effective_from=None,
    free_grace_minutes=15,
    first_hour_fee_cents=Decimal("1000"),
    half_hour_increment_cents=Decimal("500"),
    daily_cap_cents=Decimal("3000"),
):
    return loader.add_config_version(
        conn,
        version_id,
        free_grace_minutes,
        first_hour_fee_cents,
        half_hour_increment_cents,
        daily_cap_cents,
        effective_from or sh(2020, 1, 1),
    )
