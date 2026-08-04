# Quickstart: 停车场计费系统 (Parking Fee Billing)

本指南用于端到端验证本功能是否按 spec.md 的验收场景正确工作。字段与错误码定义见
[contracts/cli-contract.md](./contracts/cli-contract.md);实体结构见 [data-model.md](./data-model.md)。

## 前置条件

- Python 3.11+(无需安装任何第三方包,见 research.md)
- 已初始化本地 SQLite 数据库文件(实现阶段提供的初始化命令,例如 `python -m src.cli.main init-db`),
  并写入一条初始生效的 `BillingRuleConfig` 版本:15 分钟免费 / 首小时 1000 分 / 每半小时 500 分 /
  单日封顶 3000 分,`effective_from` 早于下方所有场景的时间戳。

## 场景 1:临时车基础计费(对应 spec.md US1,场景 3、6)

```bash
python -m src.cli.main enter --plate 沪A12345 --time 2026-08-03T09:00:00+08:00
python -m src.cli.main exit  --plate 沪A12345 --time 2026-08-03T10:30:00+08:00
```

**期望**:`exit` 输出 `total_fee_cents = 1500`(首小时 1000 分 + 一个半小时 500 分),且
`total_fee_cents` 等于 `segments[].lines[].amount_cents` 之和。

## 场景 2:免费时长边界(对应 spec.md US1,场景 1、2、3)

```bash
python -m src.cli.main enter --plate 沪B00001 --time 2026-08-03T09:00:00+08:00
python -m src.cli.main exit  --plate 沪B00001 --time 2026-08-03T09:15:00+08:00   # 恰好15分钟 → 0分
python -m src.cli.main enter --plate 沪B00002 --time 2026-08-03T09:00:00+08:00
python -m src.cli.main exit  --plate 沪B00002 --time 2026-08-03T09:15:01+08:00   # 超出1秒 → 1000分
```

**期望**:第一次出场 `total_fee_cents = 0`;第二次出场 `total_fee_cents = 1000`,验证 FR-016 的秒级
边界判定。

## 场景 3:跨自然日拆分与单日封顶(对应 spec.md US1,场景 8、9)

```bash
python -m src.cli.main enter --plate 沪C00001 --time 2026-08-03T23:48:00+08:00
python -m src.cli.main exit  --plate 沪C00001 --time 2026-08-04T00:08:00+08:00
```

**期望**:`total_fee_cents = 0`(拆分为 23:48–24:00 与 00:00–00:08 两个各自在免费时长内的区段);
`segments` 长度为 2,`segment_reason = "NATURAL_DAY_SPLIT"`。

## 场景 4:月卡到期边界拆分(对应 spec.md US3,场景 4)

```bash
# 假设已为车牌 沪D00001 创建一张 valid_from=09:00:00, valid_until=09:40:00 的月卡
python -m src.cli.main enter --plate 沪D00001 --time 2026-08-03T09:00:00+08:00
python -m src.cli.main exit  --plate 沪D00001 --time 2026-08-03T10:30:00+08:00
```

**期望**:`total_fee_cents = 1000`(到期前 40 分钟免费;到期后 50 分钟以到期时刻为新起点重新计费,
超过免费时长但未超过首小时阈值,按首小时 10 元收费,不加收半小时档);`segments` 中出现
`segment_reason = "MONTHLY_PASS_EXPIRY_SPLIT"`。

## 场景 5:非法输入被拒绝(对应 spec.md Edge Cases、FR-009、FR-012、FR-020)

```bash
python -m src.cli.main enter --plate 沪E00001 --time 2026-08-03T09:00:00+08:00
python -m src.cli.main exit  --plate 沪E00001 --time 2026-08-03T08:00:00+08:00   # 早于入场
```

**期望**:退出码非零,输出 `error_code = "INVALID_TIME_RANGE"`;数据库中不产生任何 `total_fee_cents`。

```bash
python -m src.cli.main exit --plate 沪F00001 --time 2026-08-03T09:00:00+08:00   # 该车牌从未入场
```

**期望**:`error_code = "NO_ACTIVE_SESSION"`。

## 场景 6:查询费用明细(对应 spec.md US2)

```bash
python -m src.cli.main detail --session-id <场景1中 enter 返回的 session_id>
```

**期望**:输出结构与 `exit` 命令一致,车主可逐段、逐档核对出 `total_fee_cents` 是如何累加得出的
(SC-002、SC-007)。

## 验证清单

- [ ] 场景 1-6 全部按期望产出结果
- [ ] `tests/unit/test_billing_core.py` 中每条 FR 均有至少一个对应用例(章程原则 IV)
- [ ] `tests/contract/test_cli_contract.py` 覆盖 cli-contract.md 中列出的全部 `error_code`
- [ ] `tests/integration/test_parking_session_flow.py` 覆盖入场→出场→查询的完整流程
