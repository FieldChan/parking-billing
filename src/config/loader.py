from __future__ import annotations

import sqlite3
from datetime import datetime
from decimal import Decimal

from src.billing.errors import UnknownBillingConfigError
from src.models.entities import BillingRuleConfig


def get_effective_config(conn: sqlite3.Connection, entry_time: datetime) -> BillingRuleConfig:
    """按 entry_time 解析生效的计费规则配置版本(FR-019)。

    若不存在覆盖 entry_time 的版本(配置缺失、版本区间存在空洞、entry_time 早于最早版本),
    MUST 抛出 UnknownBillingConfigError,不得回退到默认费率或最近版本(FR-024)。
    """
    entry_iso = entry_time.isoformat()
    row = conn.execute(
        "SELECT * FROM billing_rule_configs "
        "WHERE effective_from <= ? AND (effective_until IS NULL OR effective_until > ?) "
        "ORDER BY effective_from DESC LIMIT 1",
        (entry_iso, entry_iso),
    ).fetchone()
    if row is None:
        raise UnknownBillingConfigError(entry_time)
    return _config_from_row(row)


def add_config_version(
    conn: sqlite3.Connection,
    version_id: str,
    free_grace_minutes: int,
    first_hour_fee_cents: Decimal,
    half_hour_increment_cents: Decimal,
    daily_cap_cents: Decimal,
    effective_from: datetime,
) -> BillingRuleConfig:
    """写入一个新的配置版本,并将上一条当前生效版本(effective_until IS NULL)的
    effective_until 设置为新版本的 effective_from,保证同一时刻至多一个生效版本。
    """
    effective_from_iso = effective_from.isoformat()
    conn.execute(
        "UPDATE billing_rule_configs SET effective_until = ? "
        "WHERE effective_until IS NULL AND effective_from < ?",
        (effective_from_iso, effective_from_iso),
    )
    conn.execute(
        "INSERT INTO billing_rule_configs "
        "(version_id, free_grace_minutes, first_hour_fee_cents, half_hour_increment_cents, "
        "daily_cap_cents, effective_from, effective_until) VALUES (?, ?, ?, ?, ?, ?, NULL)",
        (
            version_id,
            free_grace_minutes,
            str(first_hour_fee_cents),
            str(half_hour_increment_cents),
            str(daily_cap_cents),
            effective_from_iso,
        ),
    )
    conn.commit()
    return BillingRuleConfig(
        version_id=version_id,
        free_grace_minutes=free_grace_minutes,
        first_hour_fee_cents=first_hour_fee_cents,
        half_hour_increment_cents=half_hour_increment_cents,
        daily_cap_cents=daily_cap_cents,
        effective_from=effective_from,
        effective_until=None,
    )


def get_config_by_version(conn: sqlite3.Connection, version_id: str) -> BillingRuleConfig | None:
    row = conn.execute(
        "SELECT * FROM billing_rule_configs WHERE version_id = ?", (version_id,)
    ).fetchone()
    return _config_from_row(row) if row is not None else None


def _config_from_row(row) -> BillingRuleConfig:
    return BillingRuleConfig(
        version_id=row["version_id"],
        free_grace_minutes=row["free_grace_minutes"],
        first_hour_fee_cents=Decimal(row["first_hour_fee_cents"]),
        half_hour_increment_cents=Decimal(row["half_hour_increment_cents"]),
        daily_cap_cents=Decimal(row["daily_cap_cents"]),
        effective_from=datetime.fromisoformat(row["effective_from"]),
        effective_until=(
            datetime.fromisoformat(row["effective_until"]) if row["effective_until"] else None
        ),
    )
