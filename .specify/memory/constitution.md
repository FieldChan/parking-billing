<!--
Sync Impact Report
Version change: [TEMPLATE] → 1.0.0 (initial ratification)
Modified principles: N/A (first concrete ratification; all placeholders replaced)
Added principles:
  - I. 金额精度铁律 (Amount Precision Integrity)
  - II. 时间边界显式化 (Explicit Time Boundaries)
  - III. 规则外置与纯函数核心 (Externalized Rules & Pure Calculation Core)
  - IV. 测试驱动的规则覆盖 (Test-Driven Rule Coverage) — NON-NEGOTIABLE
  - V. 依赖最小化 (Minimal Dependencies)
  - VI. 结构化错误处理 (Structured Error Handling)
Added sections: Governance (amendment procedure, versioning policy, compliance review)
Removed sections: [SECTION_2_NAME] / [SECTION_3_NAME] placeholders — not used; the user's
  15 non-negotiable rules were fully captured as six Core Principles, so no separate
  "Additional Constraints" or "Development Workflow" section was needed.
Templates checked for consistency:
  - .specify/templates/plan-template.md — no hardcoded principle names/count, OK
  - .specify/templates/spec-template.md — no hardcoded principle names/count, OK
  - .specify/templates/tasks-template.md — no hardcoded principle names/count, OK
  - .specify/templates/checklist-template.md — no hardcoded principle names/count, OK
Follow-up TODOs: none — all placeholders resolved.
-->

# 停车计费系统（Parking Billing）项目宪法

## Core Principles

### I. 金额精度铁律 (Amount Precision Integrity)
- 所有金额字段 MUST 以最小货币单位（分）的整数存储和传输；MUST NOT 在计算、存储或传输任一环节使用
  float/double 等二进制浮点类型表示金额。
- 需要中间计算（如按比例分摊、按时长折算费率）时 MUST 使用 Decimal 或等价的十进制定点运算，
  MUST NOT 使用二进制浮点运算。
- 任何取整行为（向上取整、向下取整、四舍五入等）MUST 在规格文档中显式声明取整方向以及取整发生的
  具体步骤，MUST NOT 依赖语言或库的默认取整行为。

**Rationale**: 金额若使用浮点数表示或依赖隐式取整规则，会引入不可预测的精度误差，在处理真实资金的
计费系统中属于不可接受的缺陷来源。

### II. 时间边界显式化 (Explicit Time Boundaries)
- 所有时间区间（计费时段、免费时长窗口等）MUST 在规格中显式声明边界语义（左闭右开 `[a, b)` 或
  左闭右闭 `[a, b]` 等），MUST NOT 存在未定义的边界语义。
- 涉及"跨天""跨自然日"判定的逻辑 MUST 显式声明所使用的时区，MUST NOT 依赖运行环境的系统本地时区。
- 每个业务阈值（免费时长上限、费率切换点、封顶金额等）MUST 有专门的测试用例，且至少覆盖
  `阈值-1` / `阈值` / `阈值+1` 三个取值。

**Rationale**: 计费边界语义歧义和隐式时区依赖是计费错误、跨环境行为不一致以及客诉纠纷最常见的根源。

### III. 规则外置与纯函数核心 (Externalized Rules & Pure Calculation Core)
- 费率、免费时长、封顶金额等业务参数 MUST 全部来自配置，MUST NOT 硬编码在计算逻辑中。
- 计费核心函数 MUST 是纯函数：相同输入 MUST 产生相同输出；MUST NOT 读取当前系统时间、
  MUST NOT 执行 IO、MUST NOT 产生日志以外的任何副作用。
- 计费核心模块 MUST 与配置加载模块、命令行解析模块在物理上分离，不允许混合在同一模块中。

**Rationale**: 纯函数与配置外置保证计费逻辑可测试、可复现、可审计，是财务系统正确性与可维护性的基础。

### IV. 测试驱动的规则覆盖 (Test-Driven Rule Coverage) — NON-NEGOTIABLE
- 每一条计费规则 MUST 至少有一个对应的测试用例；规则与测试用例之间的映射关系 MUST 写在测试文件
  的注释中。
- 任何任务在其相关测试未全部通过之前 MUST NOT 被标记为完成。
- MUST NOT 为了让测试通过而直接修改测试的期望值；如确需修改期望值，MUST 同步修改规格文档并说明
  变更原因。

**Rationale**: 测试是计费规则正确性的唯一可验证证据；放松这一约束等同于允许未经验证的计费逻辑上线，
在处理资金的系统中风险不可接受。

### V. 依赖最小化 (Minimal Dependencies)
- MUST NOT 引入在 plan 阶段未声明的第三方依赖。
- 计费核心模块 MUST NOT 依赖任何第三方库，仅允许使用语言标准库。

**Rationale**: 计费核心是系统中风险最高、最需要长期稳定与可审计的部分；未经规划的第三方依赖会带来
版本漂移、供应链风险和不可预期的行为变化，与这一目标直接冲突。

### VI. 结构化错误处理 (Structured Error Handling)
- 非法输入（出场时间早于入场时间、负时长、引用未知的费率配置等）MUST 返回结构化错误，包含错误码
  与可读的错误信息。
- MUST NOT 抛出未分类、无错误码的裸异常，也 MUST NOT 静默返回 0 或其他默认值来掩盖非法输入。

**Rationale**: 计费系统的错误必须可追溯、可分类；静默失败或裸异常会掩盖数据问题，并导致下游财务
错误累积、难以定位。

## Governance

本宪法优先于其他任何开发实践、编码约定或临时决策；当项目文档或既有代码与本宪法冲突时，以本宪法
为准，并须在冲突处提出修订或整改计划。

**修订流程**：任何对本宪法的修改 MUST 以 PR 形式提交；PR 描述中 MUST 说明修改涉及的原则、修改
原因，以及对应的版本号变更类型（MAJOR / MINOR / PATCH）。修订须经项目维护者审核通过后方可合并。

**版本策略**：本宪法版本号遵循语义化版本（MAJOR.MINOR.PATCH）：
- MAJOR：移除或以不兼容方式重新定义已有原则或治理规则。
- MINOR：新增原则，或对现有原则做实质性扩展。
- PATCH：措辞澄清、错别字修正等非语义性修改。

**合规审查**：所有 PR 与代码评审 MUST 核对是否符合本宪法各项原则，尤其是金额精度（原则 I）、
纯函数计费核心（原则 III）、测试规则覆盖（原则 IV）三项。任何超出本宪法约束的复杂性引入 MUST 在
设计/计划文档中说明理由，未说明理由的复杂性不得通过评审。

**Version**: 1.0.0 | **Ratified**: 2026-08-03 | **Last Amended**: 2026-08-03
