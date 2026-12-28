SELECT 
 *
FROM {schema_name}.{table_name}
WHERE ("originalServiceStartDate" IS NULL OR "originalServiceEndDate" IS NULL)
