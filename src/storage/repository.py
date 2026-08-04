from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from src.billing.core import MonthlyPassInterval
from src.billing.errors import BillingError, DuplicateEntryInProgressError
from src.models.entities import (
    FeeBreakdownLine,
    MonthlyPass,
    ParkingSession,
    SegmentReason,
    SessionStatus,
    Vehicle,
    VehicleType,
    FeeTier,
)


class OverlappingMonthlyPassError(BillingError):
    """同一车牌的月卡有效期不得相互重叠(data-model.md 约束)。"""

    error_code = "OVERLAPPING_MONTHLY_PASS"

    def __init__(self, plate_no: str):
        super().__init__(f"车牌 {plate_no} 已存在与新月卡有效期重叠的月卡")

_SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()


# ---- Vehicle -----------------------------------------------------------

def upsert_vehicle(
    conn: sqlite3.Connection, plate_no: str, vehicle_type: VehicleType = VehicleType.TEMPORARY
) -> Vehicle:
    conn.execute(
        "INSERT INTO vehicles(plate_no, vehicle_type) VALUES (?, ?) "
        "ON CONFLICT(plate_no) DO UPDATE SET vehicle_type = excluded.vehicle_type",
        (plate_no, vehicle_type.value),
    )
    conn.commit()
    return Vehicle(plate_no=plate_no, vehicle_type=vehicle_type)


def get_vehicle(conn: sqlite3.Connection, plate_no: str) -> Vehicle | None:
    row = conn.execute("SELECT * FROM vehicles WHERE plate_no = ?", (plate_no,)).fetchone()
    if row is None:
        return None
    return Vehicle(plate_no=row["plate_no"], vehicle_type=VehicleType(row["vehicle_type"]))


# ---- ParkingSession ------------------------------------------------------

def get_in_progress_session(conn: sqlite3.Connection, plate_no: str) -> ParkingSession | None:
    row = conn.execute(
        "SELECT * FROM parking_sessions WHERE plate_no = ? AND status = 'IN_PROGRESS'",
        (plate_no,),
    ).fetchone()
    return _session_from_row(row) if row is not None else None


def get_latest_completed_session(conn: sqlite3.Connection, plate_no: str) -> ParkingSession | None:
    row = conn.execute(
        "SELECT * FROM parking_sessions WHERE plate_no = ? AND status = 'COMPLETED' "
        "ORDER BY exit_time DESC LIMIT 1",
        (plate_no,),
    ).fetchone()
    return _session_from_row(row) if row is not None else None


def get_session(conn: sqlite3.Connection, session_id: str) -> ParkingSession | None:
    row = conn.execute(
        "SELECT * FROM parking_sessions WHERE session_id = ?", (session_id,)
    ).fetchone()
    return _session_from_row(row) if row is not None else None


def create_session(
    conn: sqlite3.Connection, session_id: str, plate_no: str, entry_time: datetime
) -> ParkingSession:
    """FR-012: 同一车牌至多一条进行中的记录 —— 由本函数与 schema 的部分唯一索引共同保证。"""
    if get_in_progress_session(conn, plate_no) is not None:
        raise DuplicateEntryInProgressError(plate_no)
    conn.execute(
        "INSERT INTO parking_sessions"
        "(session_id, plate_no, entry_time, exit_time, status, billing_rule_config_version, total_fee_cents) "
        "VALUES (?, ?, ?, NULL, 'IN_PROGRESS', NULL, NULL)",
        (session_id, plate_no, entry_time.isoformat()),
    )
    conn.commit()
    return ParkingSession(session_id=session_id, plate_no=plate_no, entry_time=entry_time)


def complete_session(
    conn: sqlite3.Connection,
    session_id: str,
    exit_time: datetime,
    config_version: str,
    total_fee_cents: int,
    lines: list[FeeBreakdownLine],
) -> ParkingSession:
    conn.execute(
        "UPDATE parking_sessions SET exit_time = ?, status = 'COMPLETED', "
        "billing_rule_config_version = ?, total_fee_cents = ? WHERE session_id = ?",
        (exit_time.isoformat(), config_version, total_fee_cents, session_id),
    )
    _save_fee_breakdown_lines(conn, session_id, lines)
    conn.commit()
    return get_session(conn, session_id)


def _save_fee_breakdown_lines(
    conn: sqlite3.Connection, session_id: str, lines: list[FeeBreakdownLine]
) -> None:
    conn.executemany(
        "INSERT INTO fee_breakdown_lines"
        "(session_id, segment_index, line_index, segment_start, segment_end, segment_reason, "
        "tier, amount_cents, description) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                session_id,
                line.segment_index,
                line_index,
                line.segment_start.isoformat(),
                line.segment_end.isoformat(),
                line.segment_reason.value,
                line.tier.value,
                line.amount_cents,
                line.description,
            )
            for line_index, line in enumerate(lines)
        ],
    )


def get_fee_breakdown_lines(conn: sqlite3.Connection, session_id: str) -> list[FeeBreakdownLine]:
    rows = conn.execute(
        "SELECT * FROM fee_breakdown_lines WHERE session_id = ? "
        "ORDER BY segment_index, line_index",
        (session_id,),
    ).fetchall()
    return [_line_from_row(row) for row in rows]


# ---- MonthlyPass ---------------------------------------------------------

def add_monthly_pass(
    conn: sqlite3.Connection, pass_id: str, plate_no: str, valid_from: datetime, valid_until: datetime
) -> MonthlyPass:
    """校验同一车牌的月卡有效期不相互重叠(data-model.md 约束)。"""
    existing = conn.execute(
        "SELECT 1 FROM monthly_passes WHERE plate_no = ? AND valid_from < ? AND ? < valid_until",
        (plate_no, valid_until.isoformat(), valid_from.isoformat()),
    ).fetchone()
    if existing is not None:
        raise OverlappingMonthlyPassError(plate_no)
    conn.execute(
        "INSERT INTO monthly_passes(pass_id, plate_no, valid_from, valid_until) VALUES (?, ?, ?, ?)",
        (pass_id, plate_no, valid_from.isoformat(), valid_until.isoformat()),
    )
    conn.commit()
    return MonthlyPass(pass_id=pass_id, plate_no=plate_no, valid_from=valid_from, valid_until=valid_until)


def get_overlapping_monthly_passes(
    conn: sqlite3.Connection, plate_no: str, range_start: datetime, range_end: datetime
) -> list[MonthlyPassInterval]:
    """返回与 [range_start, range_end) 有交集的月卡区间,供 billing/core.py 作为已解析参数使用。"""
    rows = conn.execute(
        "SELECT * FROM monthly_passes WHERE plate_no = ? AND valid_from < ? AND ? < valid_until",
        (plate_no, range_end.isoformat(), range_start.isoformat()),
    ).fetchall()
    return [
        MonthlyPassInterval(
            valid_from=datetime.fromisoformat(row["valid_from"]),
            valid_until=datetime.fromisoformat(row["valid_until"]),
        )
        for row in rows
    ]


def _session_from_row(row: sqlite3.Row) -> ParkingSession:
    return ParkingSession(
        session_id=row["session_id"],
        plate_no=row["plate_no"],
        entry_time=datetime.fromisoformat(row["entry_time"]),
        exit_time=datetime.fromisoformat(row["exit_time"]) if row["exit_time"] else None,
        status=SessionStatus(row["status"]),
        billing_rule_config_version=row["billing_rule_config_version"],
        total_fee_cents=row["total_fee_cents"],
    )


def _line_from_row(row: sqlite3.Row) -> FeeBreakdownLine:
    return FeeBreakdownLine(
        session_id=row["session_id"],
        segment_index=row["segment_index"],
        segment_start=datetime.fromisoformat(row["segment_start"]),
        segment_end=datetime.fromisoformat(row["segment_end"]),
        segment_reason=SegmentReason(row["segment_reason"]),
        tier=FeeTier(row["tier"]),
        amount_cents=row["amount_cents"],
        description=row["description"],
    )
