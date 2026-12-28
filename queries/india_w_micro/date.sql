SELECT 
    *
FROM {schema_name}.{table_name}
WHERE (service_start_date IS NULL OR "serviceEndDate" IS NULL) AND "skuName" NOT LIKE 'Microdrama%'
