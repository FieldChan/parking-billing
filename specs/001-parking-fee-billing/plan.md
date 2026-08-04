# Implementation Plan: 停车场计费系统 (Parking Fee Billing)

**Branch**: `001-parking-fee-billing` | **Date**: 2026-08-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-parking-fee-billing/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

构建一个停车场计费系统:根据车辆的入场/出场时间点和车辆类型(临时车/月卡车),计算出应缴停车费用,并支持按停车记录查询可读的费用明细。核心是一个无副作用的纯函数计费引擎(输入停留时段与生效配置,输出费用及明细行),与独立的配置加载、CLI 查询入口、以及基于 SQLite 的历史记录/月卡/计费规则版本存储分离。全部实现仅使用 Python 标准库,不引入任何第三方依赖。

## Technical Context

**Language/Version**: Python 3.11+(标准库自带 `decimal`、`zoneinfo`、`sqlite3`、`dataclasses`,足以满足章程对金额精度、时区显式化与零第三方依赖的要求)

**Primary Dependencies**: 无第三方依赖;仅使用 Python 标准库(`decimal`、`zoneinfo`、`sqlite3`、`argparse`、`dataclasses`、`unittest`)

**Storage**: SQLite(`sqlite3` 标准库模块),本地单文件数据库,保存停车记录、车辆、月卡、计费规则配置的历史版本

**Testing**: `unittest`(Python 标准库),按章程原则 IV 要求在测试文件注释中标注"规则 ↔ 用例"映射关系

**Target Platform**: 本地命令行工具 / 单机后端服务,运行于任何支持 Python 3.11+ 的 POSIX 环境(Linux/macOS)

**Project Type**: single project(CLI + 计费核心库),对应下方 Option 1 结构

**Performance Goals**: 规格未给出量化性能目标(见 spec.md Assumptions);计费为单次同步纯函数计算,不涉及网络 IO,预期在毫秒级完成,无需专门的性能设计

**Constraints**: 计费核心函数 MUST 无 IO、无当前时间读取、无第三方依赖(章程原则 III、V);所有金额以分为最小单位的整数存储和输出,中间比例计算 MUST 使用 `Decimal`(章程原则 I);跨自然日与月卡边界拆分 MUST 使用显式时区 `Asia/Shanghai`(UTC+8,无夏令时,章程原则 II)

**Scale/Scope**: 规格未给出具体规模假设为单一停车场、中小规模历史数据量(数千至数万条停车记录量级);无并发写入热点,SQLite 单文件存储在此规模下足够,如未来有多停车场或高并发需求需重新评估存储方案

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | 原则 | 本次设计如何满足 | 状态 |
|---|------|------------------|------|
| I | 金额精度铁律 | 金额一律以整数分存储/传输(`int`);仅在需要按比例折算的中间步骤使用 `decimal.Decimal`,计算全程不出现 `float`;取整方向已在 spec FR-023 中显式声明为"四舍五入到分" | PASS |
| II | 时间边界显式化 | 所有区间在 data-model.md 中显式标注左闭右开/左闭右闭;跨自然日判定固定使用 `Asia/Shanghai`(不依赖系统时区);阈值 -1/0/+1 测试用例已在 spec.md 验收场景中列出,tasks 阶段将逐条转为单元测试 | PASS |
| III | 规则外置与纯函数核心 | `src/billing/core.py` 只接受"停留区间 + 生效配置"作为参数、返回费用与明细,不读取时间、不做 IO;费率等参数来自 `src/config` 加载的配置对象,不硬编码;core/config/cli 三个模块物理分离 | PASS |
| IV | 测试驱动的规则覆盖(NON-NEGOTIABLE) | 每条 FR-002~FR-024 对应的规则都在 tasks.md 中拆出至少一个单元测试任务;测试文件按章程要求以注释标注规则编号 | PASS |
| V | 依赖最小化 | 全部依赖为 Python 标准库,plan 阶段未引入任何第三方包;计费核心模块(`src/billing/`)不 import 任何非标准库模块 | PASS |
| VI | 结构化错误处理 | contracts/cli-contract.md 定义了统一的错误码枚举(`INVALID_TIME_RANGE`、`DUPLICATE_ENTRY_IN_PROGRESS`、`NO_ACTIVE_SESSION`、`SESSION_NOT_FOUND`、`SESSION_IN_PROGRESS`、`UNKNOWN_BILLING_CONFIG`),所有非法输入路径返回结构化错误对象而非裸异常或静默 0;章程点名的"未知费率配置"由 FR-024 规定、`UNKNOWN_BILLING_CONFIG` 承载 | PASS |

未发现需要豁免的违规项,无需填写 Complexity Tracking。

**Post-Phase 1 re-check**(2026-08-03,对照 data-model.md / contracts/cli-contract.md / research.md
复核):六项原则仍全部 PASS。特别核对了 Phase 1 设计中新增的两个跨模块决策:(a) 计费规则配置的版本化
(research.md §7、data-model.md `BillingRuleConfig`)把"读取生效版本"这一带状态的操作留在
`config/loader.py`,`billing/core.py` 仍只接收单一已解析配置,未破坏原则 III 的纯函数边界;
(b) 跨自然日/月卡边界的区段拆分被设计为 `billing` 模块内部另一个独立纯函数(不读数据库、不读当前
时间),同样满足原则 III、V。无新增违规,Complexity Tracking 保持为空。

**Post-`/speckit.analyze` 复核**(2026-08-03):analyze 报告的 5 项问题已全部处理,原则 IV 此前"执行细节
留待 tasks 阶段"的延期已结清——(G1)章程原则 VI 点名的"未知费率配置"现有 spec 侧的权威条款 FR-024 与
US1 验收场景 16,并由 T007 实现、T014/T015 断言;(G2)FR-023 的取整语义收紧为"逐明细行取整、总费用为
取整后各行之和",并由 US1 验收场景 14-15 与 T011/T018 覆盖,原则 I 的取整分支不再是不可达路径;
(D1)FR-011 收窄为纯粹的"参数可配置、不硬编码",配置变更的不追溯保证统一归口 FR-019;(U1)T033/T034
补入 data-model.md 跨模块职责边界的内联约束,T038 增加 import 与时间读取的静态审计;(G3)T031 显式
断言 `MONTHLY_PASS_FREE` 档位。

## Project Structure

### Documentation (this feature)

```text
specs/[###-feature]/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/           # Phase 1 output (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
src/
├── billing/                # 计费核心:纯函数,零第三方依赖(章程原则 III、V)
│   ├── __init__.py
│   ├── core.py              # compute_fee(session, config) -> FeeResult,不读时间/不做IO
│   └── rules.py              # 计费规则的数据结构(BillingRuleConfig 等),仅类型定义
├── config/                  # 配置加载模块,与计费核心物理分离(章程原则 III)
│   └── loader.py             # 从存储层读取"入场时刻生效"的计费规则配置版本
├── storage/                 # SQLite 仓储层
│   ├── schema.sql             # 停车记录/车辆/月卡/计费规则配置(带生效区间)表结构
│   └── repository.py          # 增删查接口,封装 FR-012/FR-019/FR-020/FR-021 的约束
├── models/                  # 领域实体的数据类(Vehicle, ParkingSession, MonthlyPass,
│   └── entities.py           # FeeBreakdownLine, BillingRuleConfig)
└── cli/                     # 命令行入口,与计费核心物理分离(章程原则 III)
    └── main.py                # `enter` / `exit` / `detail` 等子命令,组装 config+storage+billing

tests/
├── unit/                    # 计费核心纯函数用例,逐条规则映射写在注释中(章程原则 IV)
│   └── test_billing_core.py
├── integration/             # 仓储层 + CLI 端到端流程(入场→出场→查询明细)
│   └── test_parking_session_flow.py
└── contract/                # 对照 contracts/cli-contract.md 校验 CLI 输入输出与错误码
    └── test_cli_contract.py
```

**Structure Decision**: 采用单项目(Option 1)布局。选择该结构是因为章程原则 III 要求"计费核心
与配置加载、命令行解析必须分离在不同模块",单项目内以 `billing/`、`config/`、`cli/`、`storage/`
四个职责分明的目录即可满足,无需 web/mobile 场景下的前后端拆分。`billing/` 是唯一被章程原则 V
要求零第三方依赖的模块,其余模块(config/storage/cli)如未来确需引入第三方包,必须在后续 plan
修订中显式声明。

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| [e.g., 4th project] | [current need] | [why 3 projects insufficient] |
| [e.g., Repository pattern] | [specific problem] | [why direct DB access insufficient] |
