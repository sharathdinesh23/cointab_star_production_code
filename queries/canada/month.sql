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
            ORDER BY "transactionDate"::DATE + "transactionTime"::TIME ASC) as "rank_id_number",
            CASE 
            WHEN TRIM(service_start_date) ~ '^\d{2}/\d{2}/\d{4}$'
                THEN TO_CHAR(TO_DATE(TRIM(service_start_date), 'MM/DD/YYYY'), 'DD.MM.YYYY')

            WHEN TRIM(service_start_date) ~ '^\d{2}-\d{2}-\d{4}$'
                THEN TO_CHAR(TO_DATE(TRIM(service_start_date), 'DD-MM-YYYY'), 'DD.MM.YYYY')

            WHEN TRIM(service_start_date) ~ '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$'
                    THEN TO_CHAR(TO_TIMESTAMP(TRIM(service_start_date), 'YYYY-MM-DD HH24:MI:SS'), 'DD.MM.YYYY')

            WHEN TRIM(service_start_date) ~ '^\d{4}-\d{2}-\d{2}$'
                    THEN TO_CHAR(TO_TIMESTAMP(TRIM(service_start_date), 'YYYY-MM-DD'), 'DD.MM.YYYY')

            END as "final_service_start_date",

            CASE 
            WHEN TRIM("serviceEndDate") ~ '^\d{2}/\d{2}/\d{4}$'
                THEN TO_CHAR(TO_DATE(TRIM("serviceEndDate"), 'MM/DD/YYYY'), 'DD.MM.YYYY')

            WHEN TRIM("serviceEndDate") ~ '^\d{2}-\d{2}-\d{4}$'
                THEN TO_CHAR(TO_DATE(TRIM("serviceEndDate"), 'DD-MM-YYYY'), 'DD.MM.YYYY')

            WHEN TRIM("serviceEndDate") ~ '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$'
                    THEN TO_CHAR(TO_TIMESTAMP(TRIM("serviceEndDate"), 'YYYY-MM-DD HH24:MI:SS'), 'DD.MM.YYYY')

            WHEN TRIM("serviceEndDate") ~ '^\d{4}-\d{2}-\d{2}$'
                    THEN TO_CHAR(TO_TIMESTAMP(TRIM("serviceEndDate"), 'YYYY-MM-DD'), 'DD.MM.YYYY')

            END as "final_service_end_date"


            FROM {schema_name}.{table_name}
            WHERE service_start_date IS NOT NULL AND invoice_id IS NOT NULL  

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
                    WHEN "transactionType" IN ('PURCHASE','RECURRING') THEN "paymentAmount"::numeric
                    ELSE 0 - ABS("paymentAmount"::numeric)
                    END AS "final_amount"
                FROM ranked rn
            ),	
            aggregated_report AS (
                SELECT
                    "gateway_name",
                    final_report."material_code",
                    "final_service_start_date" AS "final_service_start_date",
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

            ),

            final_summary AS (

            SELECT
                '' AS "UNIQUE IDENTIFIER",
                '' AS "CONTRACT TYPE",
                2500 AS "SALES ORG",
                '' AS "DISTRIBUTION CHANNEL",
                '' AS "DIVISION",
                '' AS "SALES OFFICE",
                "gateway_name" AS "SOLD TO PARTY",
                '' AS "SHIP TO PARTY",
                '' AS "PO NUMBER",
                '' AS "PO DATE",
                'R014' AS "SALES REGION",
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
                rate_amount AS "RATE AMOUNT",
                'CAD' AS "CURRENCY",
                '' AS "CONDITION VALUE",
                '' AS "RULE FOR ORIGIN",
                '' AS "RIGHTS",
                '' AS "COUNTRY",
                "state" AS "State"
            FROM aggregated_report
            ORDER BY "gateway_name" ASC, "final_service_start_date" ASC, "final_service_end_date" ASC, ROW_NUMBER() OVER (ORDER BY order_quantity DESC) ASC

            )

            SELECT 
            *
            FROM final_summary
