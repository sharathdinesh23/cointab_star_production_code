WITH ranked AS (

SELECT 
    *,
    ROW_NUMBER() OVER (PARTITION BY 
    "processedBy",
    "skuName",
    CASE
    WHEN "transactionType" IN ('PURCHASE','RECURRING', 'ChargebackReversed') THEN "paymentAmount"::numeric
    ELSE 0 - ABS("paymentAmount"::numeric)
    END,
    "worldpayOrderCode",
    "invoice_id"
    ORDER BY "transactionDate"::DATE + "transactionTime"::TIME ASC) as "rank_id_number"
    FROM {schema_name}.{table_name}


    ),

    final_report AS (
            SELECT
            *,
            CASE 
                WHEN "skuName" = 'in.startv.hotstar.premium.ca.quarterly.self' THEN '49933'
                WHEN "skuName" = 'HSPremium.CA.Year.4999' THEN '49934'
                WHEN "skuName" = 'HSPremium.CA.Year.4999.NEW' THEN '49934'
                ELSE NULL
            END as "material_code",
            CASE "paymentGateway"
                WHEN 'ADYEN' THEN 50002612
                ELSE NULL
            END AS "gateway_name",
            CASE
            WHEN "transactionType" IN ('PURCHASE','RECURRING', 'ChargebackReversed') THEN "paymentAmount"::numeric
            ELSE 0 - ABS("paymentAmount"::numeric)
            END AS "final_amount"
        FROM ranked rn
    )

    SELECT 
    "skuName",
    COUNT(*) as count_transactions
    FROM final_report 
    WHERE "material_code" IS NULL
    GROUP BY "skuName"
