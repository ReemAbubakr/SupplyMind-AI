SELECT
    territoryid,
    name,
    countryregioncode,
    "group" AS region_group,
    salesytd,
    saleslastyear,
    costytd,
    costlastyear
FROM sales.salesterritory;
