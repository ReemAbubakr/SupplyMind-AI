SELECT
    i.productid,
    i.locationid,
    l.name AS location_name,
    i.shelf,
    i.bin,
    i.quantity
FROM production.productinventory i
LEFT JOIN production.location l
    ON i.locationid = l.locationid;
