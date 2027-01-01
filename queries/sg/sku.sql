WITH ranked AS (

        SELECT 
        *,
        ROW_NUMBER() OVER (PARTITION BY 
        "processedBy",
        "skuName",
        "paymentAmount",
        "worldpayOrderCode",
        "invoice_id"
        ORDER BY "transactionDate"::DATE + "transactionTime"::TIME ASC) as "rank_id_number",
        "originalServiceStartDate" as service_start_date,
        "originalServiceEndDate" as "serviceEndDate"
        FROM {schema_name}.{table_name}

        ),

        final_report AS (
                SELECT
                *,
                CASE 
                    WHEN "skuName" = 'in.startv.hotstar.premium.sg.quarterly.self' THEN '49965'
                    WHEN "skuName" = 'HSPremium.SG.Year.6998' THEN '49961'
                    WHEN "skuName" = 'in.startv.hotstar.premium.sg.yearly.self' THEN '49961'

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
        COUNT(*) as count_transactions
        FROM final_report 
        WHERE "material_code" IS NULL
        GROUP BY "skuName"
