SELECT * 
FROM {schema_name}.{table_name}
WHERE "transactionDate"::DATE < (DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '3 days')::DATE
AND "skuName" LIKE 'Microdrama%'