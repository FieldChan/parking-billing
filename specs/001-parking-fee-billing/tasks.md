---

description: "Task list template for feature implementation"
---

# Tasks: 停车场计费系统 (Parking Fee Billing)

**Input**: Design documents from `/specs/001-parking-fee-billing/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli-contract.md, quickstart.md

**Tests**: 本项目的宪法(章程原则 IV,NON-NEGOTIABLE)要求"每一条计费规则 MUST 有对应测试用例,
规则与用例的映射关系写在测试文件的注释里",且"任何任务在其测试未全部通过之前 MUST NOT 被标记为
完成"——因此测试任务不是可选项,是每个用户故事阶段的强制组成部分。

**Organization**: Tasks are grouped by user story (spec.md 中的 P1/P2/P3)以支持独立实现与测试。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

单项目结构(见 plan.md Structure Decision):`src/`、`tests/` 位于仓库根目录。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 项目初始化,建立 plan.md 中定义的目录骨架

- [X] T001 Create project directory structure per plan.md: `src/billing/`, `src/config/`, `src/storage/`, `src/models/`, `src/cli/`(各含 `__init__.py`), `tests/unit/`, `tests/integration/`, `tests/contract/`
- [X] T002 Create `pyproject.toml` declaring Python 3.11+ requirement and zero third-party runtime dependencies (research.md §1)
- [X] T003 [P] Add CLI entry point stub in `src/cli/main.py` with `argparse` top-level parser (no subcommands registered yet)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 所有用户故事共同依赖的基础设施(实体、存储、配置版本解析、结构化错误)

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T004 Define core dataclasses `Vehicle`, `ParkingSession`, `FeeBreakdownLine`, `BillingRuleConfig` in `src/models/entities.py` per data-model.md field/校验规则表(`MonthlyPass` 留给 US3,见 T032)
- [X] T005 [P] Create SQLite schema in `src/storage/schema.sql`: `vehicles`、`parking_sessions`、`fee_breakdown_lines`、`billing_rule_configs` 四张表,字段与约束按 data-model.md(`monthly_passes` 表留给 US3)
- [X] T006 Implement `src/storage/repository.py`: `init_db()`、Vehicle 的增查、ParkingSession 的创建/按车牌查进行中记录/按 id 查询/标记完成,强制 FR-012(同一车牌至多一条进行中记录)的唯一性约束
- [X] T007 [P] Implement `src/config/loader.py`: `get_effective_config(entry_time)` 按 data-model.md/research.md §7 的生效区间规则解析 `BillingRuleConfig` 版本(FR-011 的可配置性由本任务与 T004/T005 共同承载,版本归属规则见 FR-019),以及写入初始配置版本的辅助函数。**当 `entry_time` 落在任何配置版本的生效区间之外(含配置表为空)时,MUST 抛出 `UNKNOWN_BILLING_CONFIG` 错误(T008),不得回退到默认费率或最近的版本**(章程原则 VI:未知费率配置必须显式拒绝)
- [X] T008 [P] Implement structured error types in `src/billing/errors.py`: `INVALID_TIME_RANGE`、`DUPLICATE_ENTRY_IN_PROGRESS`、`NO_ACTIVE_SESSION`、`SESSION_NOT_FOUND`、`SESSION_IN_PROGRESS`、`UNKNOWN_BILLING_CONFIG` 六种错误(含 error_code + message),对应 contracts/cli-contract.md 错误表与章程原则 VI
- [X] T009 Wire `init-db` subcommand into `src/cli/main.py`(调用 T006 的 `init_db()`),`enter`/`exit`/`detail` 子命令先注册参数占位、处理器留待各用户故事阶段实现
- [X] T010 [P] Smoke test: `init-db` 后四张表均存在且字段与 data-model.md 一致,写在 `tests/unit/test_storage_init.py`

**Checkpoint**: Foundation ready — user story implementation can now begin

---

## Phase 3: User Story 1 - 临时车按停留时长计费 (Priority: P1) 🎯 MVP

**Goal**: 车辆入场/出场后,系统根据停留时长按免费时长→首小时→半小时递增→单日封顶(按自然日拆分)
规则算出费用。

**Independent Test**: 录入一对入场/出场时间戳(不关联月卡),通过 `enter`/`exit` CLI 命令验证输出的
`total_fee_cents` 符合规则,无需 US2/US3 的任何功能。

### Tests for User Story 1 ⚠️ 先写测试并确认其失败,再开始实现

- [X] T011 [P] [US1] 免费时长/首小时/半小时递增/单日封顶阶梯的单元测试(FR-002~FR-005、FR-016 秒级边界)
      覆盖 spec.md US1 验收场景 1-7、10-12(阈值 -1/0/+1),写在 `tests/unit/test_billing_core.py`,
      每个测试用注释标注对应 FR 编号。**另须包含 FR-023 逐行取整的用例:构造半小时费率为 500.5 分
      (含不足一分余数)的配置,覆盖 spec.md US1 验收场景 14-15,断言单档取整为 501 分、3 档合计
      2503 分(而非先累加再取整的 2502 分),且明细各行之和严格等于总费用**(章程原则 I 金额精度)
- [X] T012 [P] [US1] 跨自然日区段拆分的单元测试(FR-013)覆盖 spec.md US1 验收场景 8-9,写在
      `tests/unit/test_billing_segments.py`,注释标注 FR-013
- [X] T013 [P] [US1] 非法时间组合/重复入场/无进行中记录出场的拒绝逻辑单元测试(FR-009、FR-012、
      FR-020)写在 `tests/unit/test_session_validation.py`,注释标注对应 FR
- [X] T014 [P] [US1] 计费规则配置按入场时刻固化版本的单元测试(FR-019)覆盖 spec.md US1 验收场景 13,
      写在 `tests/unit/test_config_loader.py`,注释标注 FR-019。**同一文件内追加 `UNKNOWN_BILLING_CONFIG`
      的断言,覆盖 FR-024 列举的三种情形:(a) 配置表为空;(b) 入场时刻早于最早版本的 `effective_from`;
      (c) 相邻两版本之间存在空洞(前一版本的 `effective_until` 早于后一版本的 `effective_from`,入场
      时刻恰好落在空洞内)。三者均须抛出 `UNKNOWN_BILLING_CONFIG`,而非返回默认配置或最接近的版本**
      (FR-024、章程原则 VI,注释标注"未知费率配置")
- [X] T015 [P] [US1] `enter`/`exit` 命令的契约测试(成功输出结构 + `INVALID_TIME_RANGE` /
      `DUPLICATE_ENTRY_IN_PROGRESS` / `NO_ACTIVE_SESSION` / `UNKNOWN_BILLING_CONFIG` 四条错误路径)
      对照 contracts/cli-contract.md 错误表,写在 `tests/contract/test_cli_contract.py`。
      `UNKNOWN_BILLING_CONFIG` 用例:构造入场时刻不被任何配置版本覆盖的记录,断言 `exit` 返回该
      error_code 且不产生任何费用结果
- [X] T016 [P] [US1] 临时车完整入场→出场集成测试,含重复出场请求的幂等性验证(FR-021),写在
      `tests/integration/test_parking_session_flow.py`

### Implementation for User Story 1

- [X] T017 [US1] 实现跨自然日区段拆分的纯函数(FR-013)于 `src/billing/core.py`(使 T012 通过;
      不读时间、不做 IO,章程原则 III)
- [X] T018 [US1] 实现免费时长/首小时/半小时递增/单日封顶阶梯计算的纯函数(FR-002~FR-005、FR-016)于
      `src/billing/core.py`(使 T011 通过,依赖 T017 的区段作为输入)。FR-023 的取整 MUST 在生成每一条
      明细行金额时独立完成(四舍五入到分),总费用由取整后的明细行相加得出,函数内部不得保留或返回
      未取整的中间金额
- [X] T019 [US1] 实现 `compute_fee(segments, config)` 组装函数,产出 `FeeBreakdownLine` 列表与
      `total_fee_cents`,于 `src/billing/core.py`(依赖 T017、T018)
- [X] T020 [US1] 实现 `enter` 命令处理器(FR-001、FR-012)于 `src/cli/main.py`,调用 T006 仓储层与
      T008 错误类型(使 T013、T015 中 enter 相关用例通过)
- [X] T021 [US1] 实现 `exit` 命令处理器(FR-009、FR-019、FR-020、FR-021)于 `src/cli/main.py`:校验
      时间范围、经 T007 固化入场时刻生效的配置版本、调用 T019 计费、幂等持久化结果(依赖 T019、T020,
      使 T014、T016、T015 中 exit 相关用例通过)
- [X] T022 [US1] 用 quickstart.md 场景 1、2、3、5 手工跑通 `enter`/`exit` 流程,确认输出与期望一致

**Checkpoint**: User Story 1 独立可用 — 临时车计费(含跨天拆分)完整可测

---

## Phase 4: User Story 2 - 查询停车费用明细 (Priority: P2)

**Goal**: 车主可针对已完成计费的停车记录查询逐区段、逐档位的费用明细,能自行核对总费用是如何算出的。

**Independent Test**: 对一条 US1 产生的已完成停车记录调用 `detail` 命令,验证返回的明细项之和等于
总费用,且未出场/不存在的记录返回结构化错误而非部分数据。

### Tests for User Story 2 ⚠️ 先写测试并确认其失败,再开始实现

- [X] T023 [P] [US2] 费用明细按区段分组、含单日封顶调整行的格式化单元测试(FR-010)覆盖 spec.md US2
      验收场景 1-2,写在 `tests/unit/test_fee_breakdown_formatting.py`,注释标注 FR-010
- [X] T024 [P] [US2] `detail` 命令的契约测试(成功输出 + `SESSION_NOT_FOUND` + `SESSION_IN_PROGRESS`
      错误路径,FR-022)对照 contracts/cli-contract.md,追加到 `tests/contract/test_cli_contract.py`
- [X] T025 [P] [US2] 入场→出场→查询明细的集成测试,断言明细之和等于总费用,追加到
      `tests/integration/test_parking_session_flow.py`

### Implementation for User Story 2

- [X] T026 [US2] 在 `src/billing/core.py` 的 `compute_fee` 中补全单日封顶调整行生成逻辑(负数
      `DAILY_CAP_ADJUSTMENT` 行,确保区段内明细之和严格等于该区段实际收费,FR-010、FR-023),使
      T023 通过
- [X] T027 [US2] 实现 `detail` 命令处理器(FR-010、FR-022)于 `src/cli/main.py`:按 `session_id` 查询,
      `IN_PROGRESS` 返回 `SESSION_IN_PROGRESS`、不存在返回 `SESSION_NOT_FOUND`,否则按区段分组渲染
      JSON(依赖 T006、T019、T026,使 T024、T025 通过)

**Checkpoint**: User Story 1 AND 2 均可独立工作

---

## Phase 5: User Story 3 - 月卡车按有效期计费 (Priority: P3)

**Goal**: 月卡车在月卡有效期内的停留免费,有效期外(含期中到期/期中生效)按临时车规则重新计费。

**Independent Test**: 为一辆车关联一张带有效期的月卡,构造"完全在有效期内""入场前已过期""期中到期"
"期中生效"四类停车记录,独立验证费用是否符合月卡状态,不依赖 US2 的查询功能。

### Tests for User Story 3 ⚠️ 先写测试并确认其失败,再开始实现

- [X] T028 [P] [US3] 月卡有效期区间语义(左闭右开,FR-017)边界秒级单元测试覆盖 spec.md US3 验收场景
      6-7,写在 `tests/unit/test_monthly_pass.py`,注释标注 FR-017
- [X] T029 [US3] 月卡期中到期/期中生效拆分的单元测试(FR-014、FR-018)覆盖 spec.md US3 验收场景 1-5,
      追加到 `tests/unit/test_billing_segments.py`,注释标注 FR-014、FR-018
- [X] T030 [US3] 自然日边界与月卡边界同时存在时的拆分顺序单元测试(FR-015)覆盖 spec.md Edge Cases
      "计费段—免费段—计费段"场景,追加到 `tests/unit/test_billing_segments.py`(依赖 T029 同文件,
      按顺序编写)
- [X] T031 [P] [US3] 月卡车 `enter --vehicle-type MONTHLY` 到出场计费的集成测试,覆盖 FR-006~FR-008,
      对照 quickstart.md 场景 4,追加到 `tests/integration/test_parking_session_flow.py`。对"全程在
      有效期内"的记录,除断言总费用为 0 外,**MUST 显式断言明细中存在 `tier == "MONTHLY_PASS_FREE"`
      的行**,以区分"月卡免费"与"按规则算完恰好为 0"(FR-007、US2 验收场景 3)

### Implementation for User Story 3

- [X] T032 [US3] 新增 `MonthlyPass` 数据类(`src/models/entities.py`)、`monthly_passes` 表
      (`src/storage/schema.sql`)与仓储方法"按车牌查询与给定区间重叠的月卡"(`src/storage/
      repository.py`),校验同一车牌有效期不重叠(data-model.md 约束)
- [X] T033 [US3] 扩展 `src/billing/core.py` 的区段拆分纯函数,加入月卡生效/到期边界拆分(FR-014、
      FR-018),并按 FR-015 规定的顺序先拆月卡边界、再拆自然日边界(依赖 T017、T032,使 T029、T030
      通过)。**模块边界(data-model.md「跨模块职责边界」、章程原则 III):月卡有效期区间 MUST 由调用方
      预先解析后作为参数传入,`billing/core.py` MUST NOT 调用 `src/storage/repository.py` 或以任何方式
      读取存储、读取当前时间**
- [X] T034 [US3] 在 `compute_fee` 中接入月卡免费区段(FR-007 有效期内免费、FR-008 无有效月卡时回退
      临时车规则)于 `src/billing/core.py`(依赖 T033、T019,使 T028 通过)。**同 T033 的模块边界约束:
      只接受已解析好的月卡区间列表作为入参,不得查询存储**
- [X] T035 [US3] 扩展 `enter` 命令支持 `--vehicle-type MONTHLY` 并持久化车辆类型(FR-006)于
      `src/cli/main.py`(依赖 T020、T032,使 T031 通过)

**Checkpoint**: 全部三个用户故事均可独立工作

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: 跨故事的一致性与章程合规审计

- [X] T036 [P] 手工执行 quickstart.md 全部 6 个场景,逐一确认实际输出与期望一致
- [X] T037 审计 `tests/` 目录,确认 FR-002~FR-024 每一条在测试文件注释中都能找到至少一个映射的用例
      (章程原则 IV 逐条覆盖要求);同时确认章程点名的三类非法输入(非法时间区间、重复入场、未知费率
      配置)各有至少一条断言
- [X] T038 审计 `src/billing/core.py` 的 import 语句,确认只依赖 Python 标准库,不出现任何第三方包
      (章程原则 V);并确认其中没有对 `src/storage/`、`src/config/` 的 import,以及没有
      `datetime.now()` 一类的时间读取(章程原则 III 纯函数边界,呼应 T033/T034)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: 无依赖,可立即开始
- **Foundational (Phase 2)**: 依赖 Setup 完成 — 阻塞所有用户故事
- **User Story 1 (Phase 3)**: 依赖 Foundational 完成;不依赖 US2/US3
- **User Story 2 (Phase 4)**: 依赖 Foundational 完成;实现上复用 US1 产出的 `compute_fee`/CLI 骨架,
  但可在 US1 的测试通过后独立开发与验证
- **User Story 3 (Phase 5)**: 依赖 Foundational 完成;扩展 US1 的区段拆分与 `compute_fee`,同样独立
  可测
- **Polish (Phase 6)**: 依赖期望完成的所有用户故事

### User Story Dependencies

- **US1 (P1)**: 无其他故事依赖,是 MVP
- **US2 (P2)**: 依赖 US1 已产出的已完成停车记录用于查询,但不修改 US1 的对外行为
- **US3 (P3)**: 依赖 US1 的区段拆分与计费组装函数作为扩展点,不影响 US1/US2 在无月卡场景下的行为

### Within Each User Story

- 先写测试并确认失败,再实现(章程原则 IV)
- 纯函数(`billing/core.py`)先于命令处理器(`cli/main.py`)
- 每个故事完成后再进入下一优先级

### Parallel Opportunities

- Phase 1 中 T003 可与 T001/T002 并行(不同文件)
- Phase 2 中 T005、T007、T008、T010 互相可并行(不同文件),T004 需先于 T005(schema 参照实体字段)
- Phase 3 测试任务 T011-T016 六个文件互不相同,可全部并行编写
- Phase 4 测试任务 T023-T025 三个文件互不相同,可并行
- Phase 5 测试任务中 T028、T031 可并行;T029、T030 同写 `tests/unit/test_billing_segments.py`,需
  顺序执行
- Foundational 完成后,US1/US2/US3 三个故事可由不同开发者并行推进(各自独立可测)

---

## Parallel Example: User Story 1

```bash
# 并行编写 User Story 1 的全部测试:
Task: "免费时长/首小时/半小时/封顶阶梯单元测试 in tests/unit/test_billing_core.py"
Task: "跨自然日拆分单元测试 in tests/unit/test_billing_segments.py"
Task: "非法输入拒绝逻辑单元测试 in tests/unit/test_session_validation.py"
Task: "配置版本固化单元测试 in tests/unit/test_config_loader.py"
Task: "enter/exit 契约测试 in tests/contract/test_cli_contract.py"
Task: "入场→出场集成测试 in tests/integration/test_parking_session_flow.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. 完成 Phase 1: Setup
2. 完成 Phase 2: Foundational(关键阻塞项)
3. 完成 Phase 3: User Story 1
4. **STOP and VALIDATE**:按 quickstart.md 场景 1、2、3、5 独立验证临时车计费
5. 此时已具备可演示的核心计费能力(不含月卡、不含明细查询)

### Incremental Delivery

1. Setup + Foundational → 基础就绪
2. + User Story 1 → 独立测试 → MVP:临时车计费可用
3. + User Story 2 → 独立测试 → 车主可查询费用明细
4. + User Story 3 → 独立测试 → 月卡车按有效期计费上线
5. 每个故事在不破坏前序故事的前提下增量交付价值

### Parallel Team Strategy

多人协作时:

1. 全员共同完成 Setup + Foundational
2. Foundational 完成后:
   - 开发者 A:User Story 1(MVP,建议优先单独完成以尽早验证核心计费正确性)
   - 开发者 B:User Story 2(可在 US1 测试先行编写完成后并行开发)
   - 开发者 C:User Story 3(依赖 US1 的区段拆分函数签名稳定后再并行开发,避免频繁冲突)

---

## Notes

- `[P]` 任务 = 不同文件、无相互依赖
- `[Story]` 标签用于按用户故事追踪任务
- 每个用户故事应可独立完成与测试
- 实现前先确认对应测试失败(红灯),实现后转绿灯(章程原则 IV)
- 测试未全部通过的任务不得标记为完成(章程原则 IV)
- 建议每完成一个任务或一组逻辑相关的任务后提交一次
- 可在任意 Checkpoint 停下,独立验证该用户故事
- 避免:模糊的任务描述、同文件冲突、破坏故事独立性的跨故事硬依赖
