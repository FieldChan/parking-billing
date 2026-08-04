# CLI Contract: 停车场计费系统 (Parking Fee Billing)

本功能对外暴露的唯一接口是命令行(`src/cli/main.py`,基于标准库 `argparse`)。三个子命令分别对应
spec.md 的三个用户故事。所有子命令的输出均为单行 JSON(便于脚本化校验,也便于 `tests/contract/`
断言),金额字段一律为整数分。所有错误路径均返回结构化错误(章程原则 VI),退出码非零,不抛出裸异常、
不静默返回 0。

## 通用错误对象格式

```json
{
  "error_code": "INVALID_TIME_RANGE",
  "message": "出场时间(2026-08-03T10:00:00+08:00)必须晚于入场时间(2026-08-03T10:30:00+08:00)"
}
```

| error_code | 触发条件 | 对应需求 |
|---|---|---|
| `INVALID_TIME_RANGE` | 出场时间早于或等于入场时间 | FR-009 |
| `DUPLICATE_ENTRY_IN_PROGRESS` | 该车牌已存在一条进行中的停车记录,又收到新的入场事件 | FR-012 |
| `NO_ACTIVE_SESSION` | 收到出场事件,但该车牌没有进行中的停车记录 | FR-020 |
| `SESSION_NOT_FOUND` | 查询费用明细时,给定的 `session_id` 不存在 | — |
| `SESSION_IN_PROGRESS` | 查询费用明细时,给定的 `session_id` 尚未出场(无最终费用) | FR-022 |
| `UNKNOWN_BILLING_CONFIG` | 车辆入场时刻不被任何计费规则配置版本的生效区间覆盖(配置缺失、版本区间存在空洞、入场时刻早于最早版本) | FR-024(呼应章程原则 VI) |

## `enter` — 车辆入场登记

```text
python -m src.cli.main enter --plate <车牌号> --time <ISO8601 时间戳> [--vehicle-type TEMPORARY|MONTHLY]
```

**成功输出**:

```json
{"session_id": "S-000123", "plate_no": "沪A12345", "entry_time": "2026-08-03T09:00:00+08:00", "status": "IN_PROGRESS"}
```

**失败**:返回 `DUPLICATE_ENTRY_IN_PROGRESS` 错误对象,退出码非零。

## `exit` — 车辆出场并计费

```text
python -m src.cli.main exit --plate <车牌号> --time <ISO8601 时间戳>
```

**成功输出**(费用明细内嵌,已按 `segment_index` 分组,对应 FR-010):

```json
{
  "session_id": "S-000123",
  "plate_no": "沪A12345",
  "entry_time": "2026-08-03T09:00:00+08:00",
  "exit_time": "2026-08-03T10:30:00+08:00",
  "status": "COMPLETED",
  "total_fee_cents": 1500,
  "segments": [
    {
      "segment_index": 0,
      "segment_start": "2026-08-03T09:00:00+08:00",
      "segment_end": "2026-08-03T10:30:00+08:00",
      "segment_reason": "NONE",
      "lines": [
        {"tier": "FIRST_HOUR", "amount_cents": 1000, "description": "首小时 10.00 元"},
        {"tier": "HALF_HOUR_INCREMENT", "amount_cents": 500, "description": "超出首小时,半小时加收 5.00 元"}
      ]
    }
  ]
}
```

**失败**:返回 `INVALID_TIME_RANGE`、`NO_ACTIVE_SESSION` 或 `UNKNOWN_BILLING_CONFIG` 错误对象。

**幂等性**(FR-021):对同一 `session_id` 已完成计费后再次调用等价的出场请求(相同车牌、该车牌当前
无新的进行中记录),MUST 返回与首次完全一致的 `total_fee_cents` 与 `segments`,不重新计费。

## `detail` — 查询停车费用明细

```text
python -m src.cli.main detail --session-id <停车记录ID>
```

**成功输出**:与 `exit` 命令成功时的输出结构相同(供车主随时回看,对应 US2)。

**失败**:
- `session_id` 不存在 → `SESSION_NOT_FOUND`
- `session_id` 存在但仍是 `IN_PROGRESS`(未出场)→ `SESSION_IN_PROGRESS`,提示"该次停车尚未出场,
  费用明细在出场后才能查询"(呼应 FR-022:进行中记录不产生最终费用,实时预估不在本次范围内)

## 契约测试覆盖要求(留待 tasks 阶段拆分为具体任务)

`tests/contract/test_cli_contract.py` MUST 至少覆盖:
1. 三个子命令各自的成功路径 JSON 结构与字段类型。
2. 上表列出的每一个 `error_code` 至少一条触发用例。
3. `exit` 命令的幂等性用例(重复调用两次,断言两次输出完全相同)。
