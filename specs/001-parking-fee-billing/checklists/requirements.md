# Specification Quality Checklist: 停车场计费系统 (Parking Fee Billing)

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-08-03
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- Items marked incomplete require spec updates before `/speckit-clarify` or `/speckit-plan`
- Both clarifications resolved: Q1 (跨自然日单日封顶) → 按自然日拆分,各自封顶 30 元 (FR-013);
  Q2 (月卡到期边界) → 以到期时刻拆分,到期后重新起算 (FR-014, FR-015). All items pass.

## 人工挑刺记录 (Step 3, 2026-08-03)

对照 spec.md 逐条人工复核,**手动补充 9 条规格缺口**。AI 生成的 spec 已覆盖计费档位、封顶、跨天拆分、月卡到期拆分与非法时间组合;以下为 AI 未意识到的遗漏:

| # | 缺口 | 补充位置 | 性质 |
|---|------|---------|------|
| 1 | 停留时长的度量粒度未定义(秒/分钟、是否取整),导致 15:00 与 15:01 的判定无据可依 | FR-016 + US1 场景 10–12 | 阈值语义真空 |
| 2 | 月卡有效期的区间闭合语义未定义(到期时刻当秒是否仍免费) | FR-017 + US3 场景 6–7 | 边界语义真空 |
| 3 | 只处理了月卡"到期"边界,未处理对称的"生效开始"边界(入场时未生效、停留中生效) | FR-018 + US3 场景 5 | 对称性遗漏 |
| 4 | FR-011 只说配置变更不影响历史记录,未说明变更时刻已入场、未出场的记录用哪版费率 | FR-019 + US1 场景 13 | 规则版本归属 |
| 5 | 只拒绝了重复入场,未拒绝无入场记录的出场事件 | FR-020 | 反向异常遗漏 |
| 6 | 未要求计费幂等,出场事件重发/结算重试可能重复收费 | FR-021 + SC-006 | 重复执行 |
| 7 | 未声明进行中记录不产生应缴费用,与"在场预估"边界模糊 | FR-022 | 状态语义 |
| 8 | 金额精度被推给实现(原假设声明"不涉及精度"),与配置可调费率冲突 | FR-023 + 假设修订 | 与 constitution 冲突 |
| 9 | 明细未要求按拆分区段分组,跨天/跨月卡到期时车主无法逐段核对,SC-002 无法达成 | FR-010 修订 + SC-007 | 需求内部不自洽 |

其他修订(不计入 9 条):新增 Out of Scope 章节 7 项;SC-005 措辞修正(封顶为"每自然日区段"而非"单次记录");Edge Cases 补充 6 条;假设中补充 UTC+8 无夏令时、时间源可信性。
