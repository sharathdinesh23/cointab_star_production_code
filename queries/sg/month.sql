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
        CASE 
        WHEN TRIM("originalServiceStartDate") ~ '^\d{1,2}/\d{1,2}/\d{4}$'
            THEN TO_CHAR(TO_DATE(TRIM("originalServiceStartDate"), 'MM/DD/YYYY'), 'DD.MM.YYYY')

        WHEN TRIM("originalServiceStartDate") ~ '^\d{1,2}-\d{1,2}-\d{4}$'
            THEN TO_CHAR(TO_DATE(TRIM("originalServiceStartDate"), 'DD-MM-YYYY'), 'DD.MM.YYYY')

        WHEN TRIM("originalServiceStartDate") ~ '^\d{4}-\d{1,2}-\d{1,2} \d{1,2}:\d{1,2}:\d{1,2}$'
                THEN TO_CHAR(TO_TIMESTAMP(TRIM("originalServiceStartDate"), 'YYYY-MM-DD HH24:MI:SS'), 'DD.MM.YYYY')

        WHEN TRIM("originalServiceStartDate") ~ '^\d{4}-\d{1,2}-\d{1,2}$'
                THEN TO_CHAR(TO_TIMESTAMP(TRIM("originalServiceStartDate"), 'YYYY-MM-DD'), 'DD.MM.YYYY')

        END as "final_service_start_date",
        CASE
    WHEN TRIM("originalServiceEndDate") ~ '^\d{2}/\d{2}/\d{4}$'
        THEN TO_CHAR(TO_DATE(TRIM("originalServiceEndDate"), 'MM/DD/YYYY'), 'DD.MM.YYYY')
    WHEN TRIM("originalServiceEndDate") ~ '^\d{2}-\d{2}-\d{4}$'
        THEN TO_CHAR(TO_DATE(TRIM("originalServiceEndDate"), 'DD-MM-YYYY'), 'DD.MM.YYYY')
    WHEN TRIM("originalServiceEndDate") ~ '^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}(:?\d{2})?)?$'
        THEN TO_CHAR(
            REGEXP_REPLACE(TRIM("originalServiceEndDate"), '(Z|[+-]\d{2}(:?\d{2})?)$', '')::timestamp,
            'DD.MM.YYYY'
        )
    WHEN TRIM("originalServiceEndDate") ~ '^\d{4}-\d{2}-\d{2}$'
        THEN TO_CHAR(TO_DATE(TRIM("originalServiceEndDate"), 'YYYY-MM-DD'), 'DD.MM.YYYY')
END AS "final_service_end_date"

        FROM {schema_name}.{table_name}
        WHERE "transactionType" IN ('RECURRING','REFUND','PURCHASE')
        AND originalServiceStartDate IS NOT NULL AND invoice_id IS NOT NULL 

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
                    WHEN 'ADYEN' THEN 50002606
                    ELSE NULL
                END AS "gateway_name",
                CASE
                    WHEN rn."transactionType" IN ('REFUND') THEN -ABS("paymentAmount"::numeric / 1.09)
                    ELSE rn."hsBalance"::numeric
                END AS "final_amount"
            FROM ranked rn
        ),	
        aggregated_report AS (
            SELECT
                "gateway_name",
                final_report."material_code",
                "final_service_start_date",
                "final_service_end_date" AS "final_service_end_date",
                "state",
                "transactionType",
                COUNT(*) AS order_quantity,
                SUM("final_amount") AS rate_amount
            FROM final_report
            WHERE final_report."rank_id_number" = 1
            GROUP BY
                "gateway_name",
                final_report."material_code",
                "final_service_start_date",
                "final_service_end_date",
                "state",
                "transactionType"

        )


        SELECT
            '' AS "UNIQUE IDENTIFIER",
            '' AS "CONTRACT TYPE",
            2300 AS "SALES ORG",
            '' AS "DISTRIBUTION CHANNEL",
            '' AS "DIVISION",
            '' AS "SALES OFFICE",
            "gateway_name" AS "SOLD TO PARTY",
            '' AS "SHIP TO PARTY",
            '' AS "PO NUMBER",
            '' AS "PO DATE",
            'R002' AS "SALES REGION",
            '' AS "DESCRIPTION",
            '' AS "CONTRACT START DATE",
            '' AS "CONTRACT END DATE",
            '' AS "ORDER REASON",
            ROW_NUMBER() OVER (ORDER BY order_quantity DESC) AS "ITEM",
            "material_code" AS "MATERIAL CODE",
            '' AS "MATERIAL DESCRIPTION",
            order_quantity AS "ORDER QUANTITY",
            '' AS "UNIT OF MEASUREMENT",
            "final_service_start_date" AS "BILLING PLAN START DATE",
            "final_service_end_date" AS "BILLING PLAN END DATE",
            '' AS "PROFIT CENTRE",
            '' AS "CONDITION TYPE",
            ROUND(rate_amount,2) AS "RATE AMOUNT",
            'SGD' AS "CURRENCY",
            '' AS "CONDITION VALUE",
            '' AS "RULE FOR ORIGIN",
            '' AS "RIGHTS",
            '' AS "COUNTRY",
            "state" AS "State"
        FROM aggregated_report
        ORDER BY "gateway_name" ASC, "final_service_start_date" ASC, "final_service_end_date" ASC, ROW_NUMBER() OVER (ORDER BY order_quantity DESC) ASC
