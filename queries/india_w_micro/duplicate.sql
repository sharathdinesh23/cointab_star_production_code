WITH ranked AS (

        SELECT 
        *,
        ROW_NUMBER() OVER (PARTITION BY 
        "processedBy",
        "skuName",
        "paymentAmount",
        "worldpayOrderCode"
        -- "invoice_id"
        ORDER BY "transactionDate"::DATE + "transactionTime"::TIME ASC) as "rank_id_number"
        FROM {schema_name}.{table_name}
        WHERE "skuName" NOT LIKE 'Microdrama%'

        )


        SELECT * 
        FROM ranked 
        WHERE "rank_id_number" <> 1
