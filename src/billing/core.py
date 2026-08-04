"""计费核心:纯函数,零第三方依赖(章程原则 III、V)。

不读取当前系统时间、不做任何 IO、除返回值外无副作用。所有依赖状态的输入(生效的计费规则配置、
已解析的月卡有效区间)均由调用方(src/config、src/storage、src/cli)预先解析后作为参数传入,
本模块不导入 src.storage 或 src.config 中的任何内容(data-model.md「跨模块职责边界」)。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from src.models.entities import BillingRuleConfig, FeeBreakdownLine, FeeTier, SegmentReason

# FR-013/FR-014/FR-018 均要求显式时区,MUST NOT 依赖运行环境的系统本地时区(章程原则 II)。
NATURAL_DAY_TZ = ZoneInfo("Asia/Shanghai")

_ONE_CENT = Decimal("1")
_ONE_HOUR = timedelta(hours=1)
_HALF_HOUR = timedelta(minutes=30)


@dataclass(frozen=True)
class MonthlyPassInterval:
    """一段"月卡有效期"区间 [valid_from, valid_until)(FR-017,左闭右开)。

    由调用方预先解析后作为参数传入,本模块不查询存储、不读取当前时间。
    """

    valid_from: datetime
    valid_until: datetime


@dataclass(frozen=True)
class _RawSegment:
    start: datetime
    end: datetime
    reason: SegmentReason
    is_monthly_free: bool


def compute_fee(
    session_id: str,
    entry_time: datetime,
    exit_time: datetime,
    config: BillingRuleConfig,
    monthly_pass_intervals: list[MonthlyPassInterval] | None = None,
) -> tuple[int, list[FeeBreakdownLine]]:
    """输入停留区间 [entry_time, exit_time)、生效配置、(可选)已解析的月卡有效区间列表,
    输出 (total_fee_cents, FeeBreakdownLine 列表)。相同输入 MUST 产生相同输出(章程原则 III)。
    """
    raw_segments = _split_into_segments(entry_time, exit_time, monthly_pass_intervals or [])
    lines: list[FeeBreakdownLine] = []
    for index, seg in enumerate(raw_segments):
        if seg.is_monthly_free:
            lines.append(
                FeeBreakdownLine(
                    session_id=session_id,
                    segment_index=index,
                    segment_start=seg.start,
                    segment_end=seg.end,
                    segment_reason=seg.reason,
                    tier=FeeTier.MONTHLY_PASS_FREE,
                    amount_cents=0,
                    description="月卡有效期内免费 0.00 元",
                )
            )
        else:
            lines.extend(_compute_paid_segment_lines(session_id, index, seg.start, seg.end, seg.reason, config))
    total_fee_cents = sum(line.amount_cents for line in lines)
    return total_fee_cents, lines


# ---- 区段拆分(FR-013、FR-014、FR-015、FR-018) -----------------------------------


def _split_into_segments(
    entry_time: datetime, exit_time: datetime, monthly_pass_intervals: list[MonthlyPassInterval]
) -> list[_RawSegment]:
    """FR-015:先按月卡生效/到期边界拆分,再对每个"计费段"按自然日边界进一步拆分。
    月卡"免费段"本身不再按自然日拆分(封顶只对计费段有意义)。
    """
    pass_segments = _split_by_monthly_pass(entry_time, exit_time, monthly_pass_intervals)
    segments: list[_RawSegment] = []
    for seg in pass_segments:
        if seg.is_monthly_free:
            segments.append(seg)
        else:
            segments.extend(_split_by_natural_day(seg.start, seg.end, seg.reason))
    return segments


def _split_by_monthly_pass(
    entry_time: datetime, exit_time: datetime, intervals: list[MonthlyPassInterval]
) -> list[_RawSegment]:
    """FR-014(到期拆分)、FR-018(生效拆分)、FR-017(有效期为左闭右开区间)。"""
    activation_points = {iv.valid_from for iv in intervals if entry_time < iv.valid_from < exit_time}
    expiry_points = {iv.valid_until for iv in intervals if entry_time < iv.valid_until < exit_time}
    boundaries = sorted(activation_points | expiry_points)
    cut_points = [entry_time, *boundaries, exit_time]

    segments: list[_RawSegment] = []
    for start, end in zip(cut_points, cut_points[1:]):
        if start >= end:
            continue
        is_free = any(iv.valid_from <= start < iv.valid_until for iv in intervals)
        if len(cut_points) == 2:
            reason = SegmentReason.NONE
        elif start in expiry_points:
            reason = SegmentReason.MONTHLY_PASS_EXPIRY_SPLIT
        elif start in activation_points:
            reason = SegmentReason.MONTHLY_PASS_ACTIVATION_SPLIT
        elif end in expiry_points:
            reason = SegmentReason.MONTHLY_PASS_EXPIRY_SPLIT
        elif end in activation_points:
            reason = SegmentReason.MONTHLY_PASS_ACTIVATION_SPLIT
        else:
            reason = SegmentReason.NONE
        segments.append(_RawSegment(start=start, end=end, reason=reason, is_monthly_free=is_free))
    return segments


def _split_by_natural_day(
    start: datetime, end: datetime, parent_reason: SegmentReason
) -> list[_RawSegment]:
    """FR-013:以 Asia/Shanghai 自然日(左闭右开 [00:00, 24:00))为界拆分。

    若本次未产生实际的跨天拆分(整段落在同一自然日内),保留调用方传入的 parent_reason
    (可能是月卡拆分产生的 EXPIRY/ACTIVATION_SPLIT),不得静默覆盖为 NONE —— 该值仍然是
    这个区段与相邻区段分离的真实原因。
    """
    boundaries = []
    cursor = _next_midnight(start)
    while cursor < end:
        boundaries.append(cursor)
        cursor = cursor + timedelta(days=1)
    cut_points = [start, *boundaries, end]

    segments: list[_RawSegment] = []
    is_split = len(cut_points) > 2
    for seg_start, seg_end in zip(cut_points, cut_points[1:]):
        if seg_start >= seg_end:
            continue
        reason = SegmentReason.NATURAL_DAY_SPLIT if is_split else parent_reason
        segments.append(_RawSegment(start=seg_start, end=seg_end, reason=reason, is_monthly_free=False))
    return segments


def _next_midnight(dt: datetime) -> datetime:
    """返回严格晚于 dt 的下一个 Asia/Shanghai 自然日边界(00:00)。"""
    shanghai_dt = dt.astimezone(NATURAL_DAY_TZ)
    next_date = (shanghai_dt + timedelta(days=1)).date()
    midnight = datetime(next_date.year, next_date.month, next_date.day, tzinfo=NATURAL_DAY_TZ)
    return midnight.astimezone(dt.tzinfo)


# ---- 阶梯计费与单日封顶(FR-002~FR-005、FR-016、FR-023) ------------------------------


def _compute_paid_segment_lines(
    session_id: str,
    segment_index: int,
    start: datetime,
    end: datetime,
    reason: SegmentReason,
    config: BillingRuleConfig,
) -> list[FeeBreakdownLine]:
    # FR-016:以秒为最小粒度参与阈值判定,不做分钟级取整或截断。
    duration = end - start
    free_grace = timedelta(minutes=config.free_grace_minutes)

    lines: list[FeeBreakdownLine] = [
        _line(
            session_id, segment_index, start, end, reason, FeeTier.FREE_GRACE, 0,
            f"免费时长(前 {config.free_grace_minutes} 分钟)0.00 元",
        )
    ]
    # FR-002:停留时长 <= 免费时长阈值(含边界)→ 全程免费。
    if duration <= free_grace:
        return lines

    # FR-003:超过免费时长、且 <= 60 分钟(含边界)→ 首小时费用,flat,不按比例折算。
    first_hour_cents = _round_cents(config.first_hour_fee_cents)
    lines.append(
        _line(
            session_id, segment_index, start, end, reason, FeeTier.FIRST_HOUR, first_hour_cents,
            f"首小时 {_format_yuan(config.first_hour_fee_cents)} 元",
        )
    )
    if duration <= _ONE_HOUR:
        return _apply_daily_cap(session_id, segment_index, start, end, reason, lines, config)

    # FR-004:超过 60 分钟,每半小时加收;不足一个完整半小时的部分仍按一个完整半小时计费。
    remaining = duration - _ONE_HOUR
    num_blocks = math.ceil(remaining / _HALF_HOUR)
    half_hour_cents = _round_cents(config.half_hour_increment_cents)
    for _ in range(num_blocks):
        lines.append(
            _line(
                session_id, segment_index, start, end, reason, FeeTier.HALF_HOUR_INCREMENT,
                half_hour_cents, f"半小时加收 {_format_yuan(config.half_hour_increment_cents)} 元",
            )
        )

    # FR-005:每一个自然日计费区段独立封顶。
    return _apply_daily_cap(session_id, segment_index, start, end, reason, lines, config)


def _apply_daily_cap(
    session_id: str,
    segment_index: int,
    start: datetime,
    end: datetime,
    reason: SegmentReason,
    lines: list[FeeBreakdownLine],
    config: BillingRuleConfig,
) -> list[FeeBreakdownLine]:
    raw_total = sum(line.amount_cents for line in lines)
    cap_cents = _round_cents(config.daily_cap_cents)
    if raw_total > cap_cents:
        adjustment = cap_cents - raw_total  # 负数
        lines.append(
            _line(
                session_id, segment_index, start, end, reason, FeeTier.DAILY_CAP_ADJUSTMENT, adjustment,
                (
                    f"单日封顶调整 {_format_yuan(adjustment)} 元"
                    f"(封顶前 {_format_yuan(raw_total)} 元,封顶后 {_format_yuan(cap_cents)} 元)"
                ),
            )
        )
    return lines


def _line(
    session_id: str,
    segment_index: int,
    start: datetime,
    end: datetime,
    reason: SegmentReason,
    tier: FeeTier,
    amount_cents: int,
    description: str,
) -> FeeBreakdownLine:
    return FeeBreakdownLine(
        session_id=session_id,
        segment_index=segment_index,
        segment_start=start,
        segment_end=end,
        segment_reason=reason,
        tier=tier,
        amount_cents=amount_cents,
        description=description,
    )


def _round_cents(amount) -> int:
    """FR-023:取整在每一条费用明细行上独立进行(四舍五入到分)。"""
    return int(Decimal(amount).quantize(_ONE_CENT, rounding=ROUND_HALF_UP))


def _format_yuan(cents) -> str:
    return f"{(Decimal(cents) / Decimal(100)):.2f}"
