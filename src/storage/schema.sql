CREATE TABLE IF NOT EXISTS vehicles (
    plate_no TEXT PRIMARY KEY,
    vehicle_type TEXT NOT NULL CHECK (vehicle_type IN ('TEMPORARY', 'MONTHLY'))
);

-- 费率字段以 TEXT 存储十进制字符串(而非 INTEGER/REAL),允许配置出现不足一分的余数
-- (FR-023),并避免二进制浮点表示金额(章程原则 I)。应用层用 decimal.Decimal 解析。
CREATE TABLE IF NOT EXISTS billing_rule_configs (
    version_id TEXT PRIMARY KEY,
    free_grace_minutes INTEGER NOT NULL,
    first_hour_fee_cents TEXT NOT NULL,
    half_hour_increment_cents TEXT NOT NULL,
    daily_cap_cents TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    effective_until TEXT
);

CREATE TABLE IF NOT EXISTS parking_sessions (
    session_id TEXT PRIMARY KEY,
    plate_no TEXT NOT NULL REFERENCES vehicles(plate_no),
    entry_time TEXT NOT NULL,
    exit_time TEXT,
    status TEXT NOT NULL CHECK (status IN ('IN_PROGRESS', 'COMPLETED')),
    billing_rule_config_version TEXT REFERENCES billing_rule_configs(version_id),
    total_fee_cents INTEGER
);

-- Enforces FR-012: at most one IN_PROGRESS session per plate, at the storage layer.
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_in_progress_per_plate
    ON parking_sessions(plate_no)
    WHERE status = 'IN_PROGRESS';

CREATE INDEX IF NOT EXISTS idx_sessions_plate_status
    ON parking_sessions(plate_no, status);

-- 有效期为左闭右开区间 [valid_from, valid_until)(FR-017)。
CREATE TABLE IF NOT EXISTS monthly_passes (
    pass_id TEXT PRIMARY KEY,
    plate_no TEXT NOT NULL REFERENCES vehicles(plate_no),
    valid_from TEXT NOT NULL,
    valid_until TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_monthly_passes_plate ON monthly_passes(plate_no);

CREATE TABLE IF NOT EXISTS fee_breakdown_lines (
    session_id TEXT NOT NULL REFERENCES parking_sessions(session_id),
    segment_index INTEGER NOT NULL,
    line_index INTEGER NOT NULL,
    segment_start TEXT NOT NULL,
    segment_end TEXT NOT NULL,
    segment_reason TEXT NOT NULL,
    tier TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    description TEXT NOT NULL,
    PRIMARY KEY (session_id, segment_index, line_index)
);
