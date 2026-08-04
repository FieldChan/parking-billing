"""命令行入口:参数解析与组装 config/storage/billing 三层,不包含任何计费逻辑
(章程原则 III:计费核心与命令行解析必须分离在不同模块)。
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime

from src.billing.core import NATURAL_DAY_TZ, compute_fee
from src.billing.errors import BillingError, InvalidTimeRangeError, NoActiveSessionError, SessionInProgressError, SessionNotFoundError
from src.config.loader import get_effective_config
from src.models.entities import SessionStatus, VehicleType
from src.storage import repository

DEFAULT_DB_PATH = "parking_billing.db"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="parking-billing")
    parser.add_argument("--db", default=DEFAULT_DB_PATH, help="SQLite 数据库文件路径")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="初始化数据库表结构")

    enter_parser = sub.add_parser("enter", help="车辆入场登记")
    enter_parser.add_argument("--plate", required=True)
    enter_parser.add_argument("--time", required=True, help="ISO8601 时间戳,须含时区")
    enter_parser.add_argument("--vehicle-type", choices=["TEMPORARY", "MONTHLY"], default="TEMPORARY")

    exit_parser = sub.add_parser("exit", help="车辆出场并计费")
    exit_parser.add_argument("--plate", required=True)
    exit_parser.add_argument("--time", required=True, help="ISO8601 时间戳,须含时区")

    detail_parser = sub.add_parser("detail", help="查询停车费用明细")
    detail_parser.add_argument("--session-id", required=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    conn = repository.connect(args.db)
    try:
        if args.command == "init-db":
            result = _handle_init_db(conn)
        elif args.command == "enter":
            result = _handle_enter(conn, args)
        elif args.command == "exit":
            result = _handle_exit(conn, args)
        elif args.command == "detail":
            result = _handle_detail(conn, args)
        else:  # pragma: no cover - argparse 的 required=True 已阻止到达此处
            raise AssertionError(f"unknown command {args.command}")
    except BillingError as exc:
        print(json.dumps(exc.to_dict(), ensure_ascii=False))
        return 1
    finally:
        conn.close()
    print(json.dumps(result, ensure_ascii=False))
    return 0


def _handle_init_db(conn) -> dict:
    repository.init_db(conn)
    return {"status": "ok"}


def _handle_enter(conn, args) -> dict:
    entry_time = _parse_time(args.time)
    vehicle_type = VehicleType(args.vehicle_type)
    repository.upsert_vehicle(conn, args.plate, vehicle_type)
    session_id = f"S-{uuid.uuid4().hex[:12]}"
    # FR-012: 重复入场时,repository.create_session 会抛出 DuplicateEntryInProgressError。
    session = repository.create_session(conn, session_id, args.plate, entry_time)
    return {
        "session_id": session.session_id,
        "plate_no": session.plate_no,
        "entry_time": session.entry_time.isoformat(),
        "status": session.status.value,
    }


def _handle_exit(conn, args) -> dict:
    exit_time = _parse_time(args.time)
    session = repository.get_in_progress_session(conn, args.plate)

    if session is None:
        # FR-021: 幂等 —— 若该车牌没有进行中的记录,但最近一条已完成记录的出场时间恰好与本次
        # 请求相同,视为重放请求,直接返回原结果,而非报错或重新计费。
        completed = repository.get_latest_completed_session(conn, args.plate)
        if completed is not None and completed.exit_time == exit_time:
            return _render_session(conn, completed)
        raise NoActiveSessionError(args.plate)

    if exit_time <= session.entry_time:
        raise InvalidTimeRangeError(session.entry_time, exit_time)

    # FR-019: 采用入场时刻生效的配置版本;若无版本覆盖,get_effective_config 抛出
    # UnknownBillingConfigError(FR-024)。
    config = get_effective_config(conn, session.entry_time)

    pass_intervals = []
    vehicle = repository.get_vehicle(conn, args.plate)
    if vehicle is not None and vehicle.vehicle_type == VehicleType.MONTHLY:
        pass_intervals = repository.get_overlapping_monthly_passes(
            conn, args.plate, session.entry_time, exit_time
        )

    total_fee_cents, lines = compute_fee(
        session.session_id, session.entry_time, exit_time, config, pass_intervals
    )
    completed_session = repository.complete_session(
        conn, session.session_id, exit_time, config.version_id, total_fee_cents, lines
    )
    return _render_session(conn, completed_session)


def _handle_detail(conn, args) -> dict:
    session = repository.get_session(conn, args.session_id)
    if session is None:
        raise SessionNotFoundError(args.session_id)
    if session.status != SessionStatus.COMPLETED:
        raise SessionInProgressError(args.session_id)
    return _render_session(conn, session)


def _render_session(conn, session) -> dict:
    """按 FR-010 要求先按区段分组,再展示各计费档位。"""
    lines = repository.get_fee_breakdown_lines(conn, session.session_id)
    segments_by_index: dict[int, dict] = {}
    for line in lines:
        segment = segments_by_index.setdefault(
            line.segment_index,
            {
                "segment_index": line.segment_index,
                "segment_start": line.segment_start.isoformat(),
                "segment_end": line.segment_end.isoformat(),
                "segment_reason": line.segment_reason.value,
                "lines": [],
            },
        )
        segment["lines"].append(
            {"tier": line.tier.value, "amount_cents": line.amount_cents, "description": line.description}
        )
    segments = [segments_by_index[idx] for idx in sorted(segments_by_index)]
    return {
        "session_id": session.session_id,
        "plate_no": session.plate_no,
        "entry_time": session.entry_time.isoformat(),
        "exit_time": session.exit_time.isoformat() if session.exit_time else None,
        "status": session.status.value,
        "total_fee_cents": session.total_fee_cents,
        "segments": segments,
    }


def _parse_time(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError(f"时间戳缺少时区信息: {value}")
    return dt.astimezone(NATURAL_DAY_TZ)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
