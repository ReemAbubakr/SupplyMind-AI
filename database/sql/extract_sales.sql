SELECT
    h.salesorderid,
    h.orderdate,
    h.customerid,
    d.productid,
    d.orderqty,
    d.unitprice,
    h.totaldue
FROM sales.salesorderheader h
JOIN sales.salesorderdetail d
ON h.salesorderid = d.salesorderid;