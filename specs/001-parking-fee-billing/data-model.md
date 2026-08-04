# Phase 1 Data Model: 停车场计费系统 (Parking Fee Billing)

来源:spec.md 的 Key Entities 章节 + Functional Requirements(FR-001~FR-023)+ research.md 第 4、7 节
的存储/版本化决策。所有金额字段均为整数分(章程原则 I);所有时间字段均为带时区信息的时间戳,自然日
判定统一换算到 `Asia/Shanghai`(章程原则 II,详见 research.md 第 3 节)。

## 实体总览与关系

```text
Vehicle (车辆) 1 ── 0..N MonthlyPass (月卡)
Vehicle (车辆) 1 ── 0..N ParkingSession (停车记录)
ParkingSession (停车记录) 1 ── 0..N FeeBreakdownLine (费用明细行)
BillingRuleConfig (计费规则配置) 独立于车辆/记录,按生效时间区间版本化;
  ParkingSession 在计费时通过"入场时刻"关联到唯一一个生效版本(FR-019)
```

## Vehicle(车辆)

| 字段 | 类型 | 说明 | 校验规则 |
|------|------|------|----------|
| `plate_no` | string(主键) | 车牌号,车辆的唯一标识 | 非空;同一 `plate_no` 全局唯一 |
| `vehicle_type` | enum(`TEMPORARY` \| `MONTHLY`) | 车辆当前登记类型,仅影响是否需要关联月卡查询,不直接决定计费结果(计费结果取决于停留时段与月卡有效期的交集,见 FR-007/FR-014/FR-018) | — |

## MonthlyPass(月卡)

| 字段 | 类型 | 说明 | 校验规则 |
|------|------|------|----------|
| `pass_id` | string(主键) | 月卡唯一标识 | 非空 |
| `plate_no` | string(外键 → Vehicle) | 归属车辆 | 必须引用已存在的 Vehicle |
| `valid_from` | timestamp(含时区) | 生效开始时刻,区间左闭 | 非空;`valid_from < valid_until` |
| `valid_until` | timestamp(含时区) | 到期时刻,区间右开 | 非空 |

**有效期语义**(FR-017):`[valid_from, valid_until)`,即 `valid_from` 当秒起免费,`valid_until`
当秒起不再免费。

**约束**:同一 `plate_no` 的多张 `MonthlyPass` 记录,其有效期区间 MUST NOT 相互重叠(同一时刻至多一张
有效月卡,对应 spec.md Assumptions)。该约束由 `storage/repository.py` 在写入时校验,计费核心不重复
校验。

## ParkingSession(停车记录)

| 字段 | 类型 | 说明 | 校验规则 |
|------|------|------|----------|
| `session_id` | string(主键) | 停车记录唯一标识 | 非空 |
| `plate_no` | string(外键 → Vehicle) | 所属车辆 | 必须引用已存在的 Vehicle |
| `entry_time` | timestamp(含时区,精确到秒) | 入场时刻 | 非空 |
| `exit_time` | timestamp(含时区,精确到秒) \| NULL | 出场时刻;`NULL` 表示"进行中" | 若非 NULL,MUST 满足 `exit_time > entry_time`(FR-009,严格晚于,不允许相等) |
| `status` | enum(`IN_PROGRESS` \| `COMPLETED`) | 派生自 `exit_time` 是否为空,冗余存储以加速唯一性约束查询 | 见下方状态转换 |
| `billing_rule_config_version` | string(外键 → BillingRuleConfig.version_id) \| NULL | 本次计费实际采用的配置版本,由 `entry_time` 解析得出并在出场计费时固化;`IN_PROGRESS` 状态下为 NULL | 出场计费完成后 MUST 非空且不可再变更(FR-019) |
| `total_fee_cents` | integer \| NULL | 本次停车总费用(分);`IN_PROGRESS` 状态下为 NULL(FR-022:进行中记录不产生最终应缴费用) | 计费完成后非负整数 |

### 状态转换

```text
[创建] --(收到入场事件, 且该车牌无其他 IN_PROGRESS 记录)--> IN_PROGRESS
IN_PROGRESS --(收到该车牌的出场事件, exit_time > entry_time)--> COMPLETED(计算 total_fee_cents 与明细行)
```

- 收到入场事件但该车牌已存在 `IN_PROGRESS` 记录 → 拒绝,返回结构化错误 `DUPLICATE_ENTRY_IN_PROGRESS`(对应 FR-012)。
- 收到出场事件但该车牌不存在 `IN_PROGRESS` 记录 → 拒绝,返回结构化错误 `NO_ACTIVE_SESSION`(对应 FR-020)。
- 收到出场事件且 `exit_time <= entry_time` → 拒绝,返回结构化错误 `INVALID_TIME_RANGE`(对应 FR-009)。
- `COMPLETED` 记录 MUST NOT 被再次转换状态或修改 `total_fee_cents`(已完成计费记录的更正/作废不在本次范围内,见 spec.md Out of Scope);对同一 `session_id` 重复触发计费只读返回已存储的结果(FR-021 幂等)。

## FeeBreakdownLine(费用明细行)

| 字段 | 类型 | 说明 | 校验规则 |
|------|------|------|----------|
| `session_id` | string(外键 → ParkingSession) | 所属停车记录 | 必须引用已存在的 ParkingSession |
| `segment_index` | integer | 区段序号(跨自然日/跨月卡边界拆分产生的第几段,从 0 开始),用于 FR-010 要求的"先按区段分组"展示 | 非负整数 |
| `segment_start` / `segment_end` | timestamp(含时区) | 本区段的起止时刻(左闭右开) | `segment_start < segment_end` |
| `segment_reason` | enum(`NATURAL_DAY_SPLIT` \| `MONTHLY_PASS_EXPIRY_SPLIT` \| `MONTHLY_PASS_ACTIVATION_SPLIT` \| `NONE`) | 该区段产生的拆分原因,`NONE` 表示未发生拆分(单一区段) | — |
| `tier` | enum(`FREE_GRACE` \| `FIRST_HOUR` \| `HALF_HOUR_INCREMENT` \| `MONTHLY_PASS_FREE` \| `DAILY_CAP_ADJUSTMENT`) | 命中的计费档位(对应 FR-002~FR-007) | — |
| `amount_cents` | integer | 本档位金额(分),可为负数(仅 `DAILY_CAP_ADJUSTMENT` 用于表示封顶前后差额的展示行,见下方说明) | — |
| `description` | string | 面向车主的可读说明(如"首小时 10.00 元") | 非空 |

**封顶展示规则**(呼应 US2 场景 2 与 FR-010):当某一自然日区段的阶梯档位金额之和超过单日封顶金额时,
除正常的 `FREE_GRACE`/`FIRST_HOUR`/`HALF_HOUR_INCREMENT` 明细行外,额外追加一条
`tier=DAILY_CAP_ADJUSTMENT` 的调整行,其 `amount_cents` 为"封顶金额 − 拆分前累加金额"(负数),使
`该区段全部明细行 amount_cents 之和 == 该区段实际收取金额`,同时明细文案中说明封顶前/后的对比金额。

**一致性约束**:一条 `ParkingSession` 的全部 `FeeBreakdownLine.amount_cents` 之和 MUST 严格等于
`ParkingSession.total_fee_cents`(FR-010、FR-023)。

## BillingRuleConfig(计费规则配置,版本化)

| 字段 | 类型 | 说明 | 校验规则 |
|------|------|------|----------|
| `version_id` | string(主键) | 配置版本标识 | 非空 |
| `free_grace_minutes` | integer | 免费时长阈值(分钟),当前取值 15 | 正整数 |
| `first_hour_fee_cents` | integer | 首小时费用(分),当前取值 1000(10 元) | 非负整数 |
| `half_hour_increment_cents` | integer | 每半小时加收费用(分),当前取值 500(5 元) | 非负整数 |
| `daily_cap_cents` | integer | 单日封顶金额(分),当前取值 3000(30 元) | 正整数;MUST >= `first_hour_fee_cents` |
| `effective_from` | timestamp(含时区) | 本版本生效开始时刻,区间左闭 | 非空 |
| `effective_until` | timestamp(含时区) \| NULL | 本版本失效时刻,区间右开;`NULL` 表示当前仍在生效的最新版本 | 若非 NULL,MUST > `effective_from` |

**版本选取规则**(呼应 research.md 第 7 节、FR-019):`config/loader.py` 根据某条 `ParkingSession`
的 `entry_time`,选取满足 `effective_from <= entry_time < (effective_until 或 +infinity)` 的唯一
一条 `BillingRuleConfig` 记录。同一时刻的有效版本 MUST 唯一(写入新版本时必须将上一条当前版本的
`effective_until` 设置为新版本的 `effective_from`,由 `storage/repository.py` 保证,而非计费核心)。

**未命中版本**(FR-024):若不存在满足上述条件的记录(配置表为空、版本区间之间存在空洞、`entry_time`
早于最早版本的 `effective_from`),`config/loader.py` MUST 抛出 `UNKNOWN_BILLING_CONFIG` 错误
(contracts/cli-contract.md),MUST NOT 回退到最近的版本或内置默认值,调用方据此拒绝本次计费。

## 跨模块职责边界(呼应章程原则 III)

- `billing/core.py` 的输入只有:一个已拆分好的停留区段列表(每段含起止时刻)+ 车辆在各区段的月卡
  状态 + 一个已解析好的 `BillingRuleConfig` 对象;输出是 `FeeBreakdownLine` 列表与 `total_fee_cents`。
  它不知道"数据库""版本""当前时间"这些概念。
- 自然日拆分(FR-013)、月卡到期/生效拆分(FR-014/FR-018)属于"区段切分"逻辑,由 `billing` 模块内
  一个独立的、同样无 IO 的纯函数完成(输入原始 `entry_time`/`exit_time`/月卡区间列表,输出区段列表),
  与"金额计算"函数分离,便于章程原则 IV 要求的逐规则单元测试。
- 配置版本查询(依赖"当前存储状态")、车牌唯一性校验(依赖"当前进行中记录")等一切需要读状态的逻辑
  全部留在 `config/loader.py` 与 `storage/repository.py`,不下沉进 `billing/`。
