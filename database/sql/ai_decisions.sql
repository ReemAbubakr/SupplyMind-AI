-- User decisions on recommendations. Created by database/decisions.py; safe to run repeatedly.
--
-- Append-only audit log: a change or an undo is a new row, and the latest row per item is its current state.
-- It is separate from ai_schema.sql on purpose: the result tables there are truncated on every pipeline run,
-- decisions must survive. No foreign key to a result table, because TRUNCATE ... CASCADE would follow it.

CREATE SCHEMA IF NOT EXISTS ai;

CREATE TABLE IF NOT EXISTS ai.decision (
    decisionid   BIGSERIAL PRIMARY KEY,
    kind         VARCHAR(20)  NOT NULL CHECK (kind IN ('reorder', 'retention')),
    itemid       INT          NOT NULL,              -- product id (reorder) or customer id (retention)
    itemname     VARCHAR(200),
    action       VARCHAR(20)  NOT NULL CHECK (action IN ('approved', 'deferred', 'rejected', 'flagged', 'withdrawn')),
    quantity     INT          CHECK (quantity >= 0), -- approved order quantity
    note         VARCHAR(500),
    decidedby    VARCHAR(100) NOT NULL,              -- as typed by the user; the dashboard has no sign-in
    decidedat    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    resultsat    TIMESTAMP,                          -- pipeline run the decision was based on
    basis        JSONB        NOT NULL DEFAULT '{}'  -- the recommendation as shown at that moment
);

CREATE INDEX IF NOT EXISTS decision_item ON ai.decision (kind, itemid, decisionid DESC);
