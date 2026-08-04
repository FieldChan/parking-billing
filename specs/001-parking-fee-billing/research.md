# Phase 0 Research: 停车场计费系统 (Parking Fee Billing)

本文档解决 Technical Context 中未由用户或 spec.md 明确指定的技术选型。所有决策均以章程
(`.specify/memory/constitution.md`)六项原则为首要约束,其次考虑规格中未声明规模/性能目标这一
事实(见 spec.md Assumptions),优先选择最简单、依赖最少的方案。

## 1. 实现语言与运行时

**Decision**: Python 3.11+

**Rationale**: 仓库现有的 spec-kit 脚本(`.specify/scripts/python/`)已选择 Python
(`init-options.json` 中 `"script": "py"`),延续同一语言可避免引入额外工具链。更重要的是
Python 标准库自带 `decimal.Decimal`(满足章程原则 I 的十进制精确计算要求)、`zoneinfo`(满足
原则 II 的显式时区要求)、`sqlite3`(满足存储需求且零第三方依赖)、`dataclasses` 与 `unittest`,
无需任何第三方包即可覆盖本功能的全部技术需求,与原则 V"依赖最小化"高度契合。

**Alternatives considered**:
- **Rust/Go**:标准库同样具备定点数值和时区能力,但团队现有脚本与配置均为 Python,且规格未提出
  高并发/高性能场景,引入新语言的学习与维护成本没有对应收益,故不采用。
- **TypeScript/Node.js**:原生不提供十进制定点类型,需要第三方库(如 `decimal.js`)才能满足原则 I,
  与"计费核心零第三方依赖"冲突,故不采用。

## 2. 金额与精度计算方式

**Decision**: 金额一律以整数"分"(`int`)存储、传输和展示;仅当需要按比例折算出现小数分(例如
FR-023 描述的未来费率调整场景)时,在计费核心内部使用 `decimal.Decimal` 完成中间计算,最终按
FR-023 声明的"四舍五入到分"(`ROUND_HALF_UP`)转换回整数分,并保证明细行金额之和与总费用严格相等
(尾差归属规则见 data-model.md)。

**Rationale**: 直接对应章程原则 I 的三条硬性规则(整数分存储、Decimal 中间计算、显式取整方向),
且当前 spec.md 给出的具体费率(15 分钟免费、10 元/首小时、5 元/半小时、30 元/日)在整数分下天然
无需取整,`Decimal` 路径只在未来费率变化时才会真正被触发,提前打好精度基础可避免后续引入 float 的
诱惑。

**Alternatives considered**:
- **直接用 `int` 分做所有运算,不引入 `Decimal`**:在当前费率下可行,但一旦配置出现比例折算(如
  "每分钟 x 元"这类非整除费率),`int` 运算会丢失小数分导致误差累积,不满足原则 I 对中间计算的要求,
  故仍保留 `Decimal` 作为中间计算的正式手段。
- **`float`**:章程原则 I 明确禁止,不予考虑。

## 3. 时区与自然日边界

**Decision**: 固定使用 `zoneinfo.ZoneInfo("Asia/Shanghai")`(等价于 UTC+8,且该时区不实行夏令时)
作为唯一的自然日边界计算依据,不读取运行环境的系统本地时区。

**Rationale**: 直接落实 spec.md Assumptions 中"自然日边界统一采用中国标准时间(UTC+8)"的业务
决策,以及章程原则 II"MUST NOT 依赖运行环境的系统本地时区"的强制要求。`zoneinfo` 是 Python 3.9+
标准库,无需第三方 `pytz` 之类的依赖。

**Alternatives considered**:
- **`datetime.timezone(timedelta(hours=8))` 固定偏移**:效果等价且同样是标准库,但不具名、可读性差,
  且如果未来需要处理真正带夏令时的时区会失效;`zoneinfo.ZoneInfo("Asia/Shanghai")` 语义更明确,
  故优先采用,两者均满足"标准库、零依赖"的约束。

## 4. 存储方案

**Decision**: 使用 Python 标准库 `sqlite3`,以本地单文件 SQLite 数据库保存停车记录、车辆、月卡、
以及计费规则配置的历史版本(带生效起止时间,用于满足 FR-019 的"入场时刻生效版本"要求)。

**Rationale**: spec.md 未给出具体规模目标,只在 Assumptions 中排除了多停车场/高并发场景;`sqlite3`
零配置、零第三方依赖、原生支持事务,足以满足 FR-012(同一车牌至多一条进行中记录的唯一性约束)、
FR-020(拒绝无入场记录的出场事件)、FR-021(重复计费幂等)等对"可查询的持久状态"的要求,同时不
违反章程原则 V。

**Alternatives considered**:
- **纯内存字典 + 手工持久化到 JSON 文件**:实现简单,但唯一性约束、按生效时间查询配置版本等需求
  需要手写索引逻辑,容易出现与 SQLite 原生支持相比更高的实现风险,故不采用。
- **PostgreSQL/MySQL 等外部数据库**:需要额外的运行环境与驱动依赖(驱动本身即为第三方包),与当前
  未声明的规模需求不成比例,过度设计,故不采用;如未来出现多停车场/高并发场景可重新评估。

## 5. 测试框架

**Decision**: 使用 Python 标准库 `unittest`。

**Rationale**: 章程原则 IV 要求"每一条计费规则必须有对应的测试用例,映射关系写在测试文件注释里"——
`unittest` 完全满足这一要求且无需任何第三方依赖;规格也未对测试框架提出特殊要求(如需要的高级
fixture/参数化能力),标准库已经足够。

**Alternatives considered**:
- **`pytest`**:功能更丰富(参数化、更简洁的断言输出),是社区事实标准,但属于第三方依赖;在当前
  规模下 `unittest` 的表达力已经足够覆盖 spec.md 列出的所有阈值(-1/0/+1)与拆分场景用例,引入
  `pytest` 除开发体验外没有必达的收益,与依赖最小化原则冲突,故不作为默认选择;如后续实现阶段确有
  强烈的人体工学诉求,应作为一次显式的、需说明理由的 plan 修订,而非默认项。

## 6. 命令行解析方式

**Decision**: 使用 Python 标准库 `argparse` 构建 CLI(子命令:`enter` 入场登记、`exit` 出场并计费、
`detail` 查询费用明细)。

**Rationale**: `argparse` 是标准库,足以支撑本功能所需的几个简单子命令,且与章程原则 III"计费核心
与命令行解析必须分离在不同模块"天然契合——CLI 层只负责参数解析和调用 `config`/`storage`/`billing`
三层,不包含任何计费逻辑。

**Alternatives considered**:
- **`click`/`typer`**:开发体验更好,但属第三方依赖,在子命令数量少、无复杂交互需求的情况下收益
  有限,故不采用。

## 7. 计费规则配置的版本化(呼应 /speckit-clarify 阶段标记的"低影响、留待 plan 解决"事项)

**Decision**: `计费规则配置` 在存储层建模为多版本记录,每个版本包含
`(免费时长阈值, 首小时费率, 半小时费率, 单日封顶金额, 生效开始时间, 生效结束时间或 NULL 表示当前生效)`;
`config/loader.py` 对外只暴露"给定一个时间点,返回该时间点生效的配置版本"这一查询能力,计费核心
(`billing/core.py`)不感知版本概念,只接收已解析出的单一配置对象。

**Rationale**: 直接支撑 FR-019("系统 MUST 对每条停车记录整次采用其入场时刻所生效的那一版配置完成
计费"),并保持计费核心的纯函数特性不被版本查询逻辑污染,版本查询的时间/IO 副作用被限制在
`config/loader.py` 与 `storage/` 层。详细字段设计见 data-model.md。

**未命中版本的处理**(FR-024):版本查询是一个可能失败的操作。当 `entry_time` 落在所有版本的生效区间
之外(配置表为空、版本区间之间存在空洞、入场时刻早于最早版本的 `effective_from`)时,
`config/loader.py` MUST 抛出 `UNKNOWN_BILLING_CONFIG` 结构化错误,MUST NOT 回退到最近的版本或任何
内置默认费率——静默兜底会产出一个无据可查的金额,是章程原则 VI 明确点名要拒绝的情形。

**Alternatives considered**:
- **只保留单一"当前配置",变更时直接覆盖**:实现最简单,但会导致历史停车记录在配置变更后被错误
  地用新费率重新计算,直接违反 FR-019 与章程原则 IV(测试不通过的任务不允许标记完成——若不做版本化,
  “配置变更不影响进行中记录”这一验收场景将永远无法通过测试),故不采用。

## 结论

Technical Context 中的全部未知项均已在上表中给出决策,无遗留的 `NEEDS CLARIFICATION` 标记,可以
进入 Phase 1 设计。
