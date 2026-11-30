SELECT
    p.productid,
    p.name,
    p.productnumber,
    p.color,
    p.standardcost,
    p.listprice,
    p.safetystocklevel,
    p.reorderpoint,
    p.daystomanufacture,
    p.makeflag,
    p.finishedgoodsflag,
    p.productline,
    p.class,
    p.style,
    p.productsubcategoryid,
    ps.name AS subcategory,
    pc.name AS category,
    p.productmodelid,
    p.sellstartdate,
    p.sellenddate,
    p.discontinueddate
FROM production.product p
LEFT JOIN production.productsubcategory ps
    ON p.productsubcategoryid = ps.productsubcategoryid
LEFT JOIN production.productcategory pc
    ON ps.productcategoryid = pc.productcategoryid;
