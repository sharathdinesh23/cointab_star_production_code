SELECT 
    *
FROM {schema_name}.{table_name}
WHERE "invoice_id" IS NULL AND "skuName" NOT LIKE 'Microdrama%'
