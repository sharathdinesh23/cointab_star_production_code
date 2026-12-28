SELECT 
    *
FROM {schema_name}.{table_name}
WHERE "worldpayOrderCode" IS NULL AND "skuName" NOT LIKE 'Microdrama%'
