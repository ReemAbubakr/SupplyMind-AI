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
    d.linetotal,
    h.subtotal,
    h.totaldue
FROM sales.salesorderheader h
JOIN sales.salesorderdetail d
    ON h.salesorderid = d.salesorderid;
