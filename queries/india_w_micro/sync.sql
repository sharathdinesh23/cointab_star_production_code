WITH ranked AS (

    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY
                "processedBy",
                "skuName",
                CASE
                    WHEN "transactionType" IN ('PURCHASE','RECURRING','ChargebackReversed') THEN "paymentAmount"::numeric
                    ELSE 0 - ABS("paymentAmount"::numeric)
                END,
                "worldpayOrderCode",
                "invoice_id"
            ORDER BY "transactionDate"::DATE + "transactionTime"::TIME ASC
        ) AS "rank_id_number",

        CASE
            WHEN TRIM("serviceStartDate") ~ '^\d{2}/\d{2}/\d{4}$'
                THEN TO_CHAR(TO_DATE(TRIM("serviceStartDate"), 'MM/DD/YYYY'), 'DD.MM.YYYY')
            WHEN TRIM("serviceStartDate") ~ '^\d{2}-\d{2}-\d{4}$'
                THEN TO_CHAR(TO_DATE(TRIM("serviceStartDate"), 'DD-MM-YYYY'), 'DD.MM.YYYY')
            WHEN TRIM("serviceStartDate") ~ '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$'
                THEN TO_CHAR(TO_TIMESTAMP(TRIM("serviceStartDate"), 'YYYY-MM-DD HH24:MI:SS'), 'DD.MM.YYYY')
            WHEN TRIM("serviceStartDate") ~ '^\d{4}-\d{2}-\d{2}$'
                THEN TO_CHAR(TO_DATE(TRIM("serviceStartDate"), 'YYYY-MM-DD'), 'DD.MM.YYYY')
            -- new: ISO format, e.g. 2026-12-27T00:00:00.000Z
            WHEN TRIM("serviceStartDate") ~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}(:?\d{2})?)?$'
                THEN TO_CHAR(TO_DATE(LEFT(TRIM("serviceStartDate"), 10), 'YYYY-MM-DD'), 'DD.MM.YYYY')
        END AS "final_service_start_date",

       CASE
    WHEN TRIM("serviceEndDate") ~ '^\d{2}/\d{2}/\d{4}$'
        THEN TO_CHAR(TO_DATE(TRIM("serviceEndDate"), 'MM/DD/YYYY'), 'DD.MM.YYYY')
    WHEN TRIM("serviceEndDate") ~ '^\d{2}-\d{2}-\d{4}$'
        THEN TO_CHAR(TO_DATE(TRIM("serviceEndDate"), 'DD-MM-YYYY'), 'DD.MM.YYYY')
    WHEN TRIM("serviceEndDate") ~ '^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}(:?\d{2})?)?$'
        THEN TO_CHAR(
            REGEXP_REPLACE(TRIM("serviceEndDate"), '(Z|[+-]\d{2}(:?\d{2})?)$', '')::timestamp,
            'DD.MM.YYYY'
        )
    WHEN TRIM("serviceEndDate") ~ '^\d{4}-\d{2}-\d{2}$'
        THEN TO_CHAR(TO_DATE(TRIM("serviceEndDate"), 'YYYY-MM-DD'), 'DD.MM.YYYY')
END AS "final_service_end_date",

        -- uppercase; strip spaces, tabs, newlines, NBSP, quotes, brackets
        REGEXP_REPLACE(UPPER("productrecurrence"), '[^A-Z0-9_,]', '', 'g') AS "recurrence_norm"

    FROM {schema_name}.{table_name}
    WHERE service_start_date IS NOT NULL AND invoice_id IS NOT NULL AND "skuName" NOT LIKE (
        'Microdrama%'

)
),

final_report AS (

    SELECT
        rn.*,

        CASE
            WHEN rn."skuName" = 'in.startv.hotstar.premium.ca.quarterly.self' THEN '49933'
            WHEN rn."skuName" = 'HSPremium.CA.Year.4999' THEN '49934'
            WHEN rn."skuName" = 'HSPremium.CA.Year.4999.NEW' THEN '49934'
            ELSE NULL
        END AS "material_code",

        CASE rn."paymentGateway"
            WHEN 'ADYEN' THEN 50002612
            ELSE NULL
        END AS "gateway_name",

        CASE
            WHEN rn."transactionType" IN ('PURCHASE','RECURRING') THEN rn."paymentAmount"::numeric
            ELSE 0 - ABS(rn."paymentAmount"::numeric)
        END AS "final_amount",

        CASE
            WHEN rn."final_service_start_date" IS NULL
              OR rn."final_service_end_date" IS NULL THEN 'DATE_MISSING'
            WHEN TO_DATE(rn."final_service_end_date", 'DD.MM.YYYY')
               < TO_DATE(rn."final_service_start_date", 'DD.MM.YYYY') THEN 'END_BEFORE_START'
            WHEN rn."recurrence_norm" IS NULL
              OR rn."recurrence_norm" NOT IN
                 ('2_DAYS','7_DAYS','30_DAYS','MONTH','3_MONTHS','6_MONTHS','YEAR',
                  '30_DAYS,MONTH','MONTH,30_DAYS',
                  '30_DAYS,3_MONTHS','3_MONTHS,30_DAYS',
                  '30_DAYS,YEAR','YEAR,30_DAYS')
                THEN 'UNKNOWN_RECURRENCE'
            WHEN TO_DATE(rn."final_service_end_date", 'DD.MM.YYYY')
               - TO_DATE(rn."final_service_start_date", 'DD.MM.YYYY')
               < CASE rn."recurrence_norm"
                     WHEN '2_DAYS'   THEN 4
                     WHEN '7_DAYS'   THEN 10
                     WHEN '3_MONTHS' THEN 95
                     WHEN '6_MONTHS' THEN 190
                     WHEN 'YEAR'     THEN 375
                     ELSE 35   -- 30_DAYS, MONTH, all 30_DAYS combos
                 END
                THEN 'WITHIN_RANGE'
            ELSE 'OUT_OF_RANGE'
        END AS "recurrence_check",

        TO_DATE(rn."final_service_end_date", 'DD.MM.YYYY')
          - TO_DATE(rn."final_service_start_date", 'DD.MM.YYYY') AS "age"

    FROM ranked rn
)

SELECT *
FROM final_report
WHERE "recurrence_check" <> 'WITHIN_RANGE';