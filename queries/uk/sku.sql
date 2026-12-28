WITH ranked AS (

    SELECT 
    *,
    ROW_NUMBER() OVER (PARTITION BY 
    "processedBy",
    "skuName",
    "paymentAmount",
    "worldpayOrderCode",
    "invoice_id"
    ORDER BY "transactionDate"::DATE + "transactionTime"::TIME ASC) as "rank_id_number"
    FROM {schema_name}.{table_name}

    ),

    final_report AS (
            SELECT
            *,
            CASE 
                WHEN "skuName" = 'HSPremium.GB.Month.599' THEN '49935'
                WHEN "skuName" = 'in.startv.hotstar.premium.gb.quarterly.self' THEN '49938'
                WHEN "skuName" = 'HSPremium.GB.Year.4999' THEN '49937'
                WHEN "skuName" = 'in.startv.hotstar.premium.gb.yearly.self' THEN '49939'
                ELSE NULL
            END as "material_code",
            CASE "paymentGateway"
                WHEN 'ADYEN' THEN 50002520
                ELSE NULL
            END AS "gateway_name",
            CASE
                WHEN rn."transactionType" IN ('REFUND') THEN -ABS(ABS(rn."paymentAmount"::numeric) - rn."tax_amount"::numeric)
                WHEN rn."transactionType" IN ('Chargeback','SecondChargeback') THEN 0- ABS(rn."paymentAmount"::numeric)
                ELSE rn."hsBalance"::numeric
            END AS "final_amount"
        FROM ranked rn
    )

    SELECT 
    "skuName",
    COUNT(*) as count
    FROM final_report 
    WHERE "material_code" IS NULL
    GROUP BY "skuName"
