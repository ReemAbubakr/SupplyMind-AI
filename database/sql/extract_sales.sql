SELECT
    h.salesorderid,
    d.salesorderdetailid,
    h.orderdate,
    h.customerid,
    h.territoryid,
    h.onlineorderflag,
    d.productid,
    d.orderqty,
    d.unitprice,
    d.unitpricediscount,
    -- LineTotal is a computed column in SQL Server and is missing from some
    -- PostgreSQL ports of AdventureWorks, so compute it with the same formula.
    (d.unitprice * (1 - d.unitpricediscount) * d.orderqty)::numeric(38, 6) AS linetotal,
    h.subtotal,
    h.totaldue
FROM sales.salesorderheader h
JOIN sales.salesorderdetail d
    ON h.salesorderid = d.salesorderid;
