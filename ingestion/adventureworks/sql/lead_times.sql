-- Observed replenishment lead times per product (read-only).
--   manufactured (MakeFlag = 1): duration of the product's work orders (start -> end), median and
--                                90th percentile, plus the share of work orders that finished late
--   purchased    (MakeFlag = 0): purchasing.productvendor.averageleadtime, median across vendors
WITH work_orders AS (
    SELECT
        productid,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY (enddate::date - startdate::date)) AS production_days_p50,
        percentile_cont(0.9) WITHIN GROUP (ORDER BY (enddate::date - startdate::date)) AS production_days_p90,
        avg(CASE WHEN enddate > duedate THEN 1.0 ELSE 0.0 END)                         AS late_share,
        count(*)                                                                        AS work_orders
    FROM production.workorder
    WHERE enddate IS NOT NULL
    GROUP BY productid
),
vendors AS (
    SELECT
        productid,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY averageleadtime) AS vendor_lead_days,
        count(*)                                                      AS vendors
    FROM purchasing.productvendor
    GROUP BY productid
)
SELECT
    p.productid,
    p.makeflag,
    w.production_days_p50,
    w.production_days_p90,
    w.late_share,
    w.work_orders,
    v.vendor_lead_days,
    v.vendors
FROM production.product p
LEFT JOIN work_orders w ON w.productid = p.productid
LEFT JOIN vendors v     ON v.productid = p.productid
WHERE w.productid IS NOT NULL OR v.productid IS NOT NULL;
