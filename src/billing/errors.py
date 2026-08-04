from __future__ import annotations


class BillingError(Exception):
    """Base for all structured errors (章程原则 VI: 结构化错误处理,禁止裸异常/静默返回0)."""

    error_code = "BILLING_ERROR"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

    def to_dict(self) -> dict:
        return {"error_code": self.error_code, "message": self.message}


class InvalidTimeRangeError(BillingError):
    """FR-009: 出场时间必须严格晚于入场时间。"""

    error_code = "INVALID_TIME_RANGE"

    def __init__(self, entry_time, exit_time):
        super().__init__(f"出场时间({exit_time})必须晚于入场时间({entry_time})")


class DuplicateEntryInProgressError(BillingError):
    """FR-012: 同一车牌同一时刻至多一条进行中的停车记录。"""

    error_code = "DUPLICATE_ENTRY_IN_PROGRESS"

    def __init__(self, plate_no):
        super().__init__(f"车牌 {plate_no} 已存在一条进行中的停车记录")


class NoActiveSessionError(BillingError):
    """FR-020: 拒绝没有对应进行中记录的出场事件。"""

    error_code = "NO_ACTIVE_SESSION"

    def __init__(self, plate_no):
        super().__init__(f"车牌 {plate_no} 没有进行中的停车记录")


class SessionNotFoundError(BillingError):
    """查询费用明细时 session_id 不存在。"""

    error_code = "SESSION_NOT_FOUND"

    def __init__(self, session_id):
        super().__init__(f"停车记录 {session_id} 不存在")


class SessionInProgressError(BillingError):
    """FR-022: 进行中的记录不产生最终费用,查询明细须被拒绝。"""

    error_code = "SESSION_IN_PROGRESS"

    def __init__(self, session_id):
        super().__init__(f"停车记录 {session_id} 尚未出场,费用明细在出场后才能查询")


class UnknownBillingConfigError(BillingError):
    """FR-024: 入场时刻不被任何计费规则配置版本覆盖时必须显式拒绝,不得回退到默认/最近版本。"""

    error_code = "UNKNOWN_BILLING_CONFIG"

    def __init__(self, entry_time):
        super().__init__(f"入场时刻 {entry_time} 不被任何计费规则配置版本覆盖(未知费率配置)")
