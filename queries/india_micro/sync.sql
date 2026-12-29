WITH ranked AS (

        SELECT 
        *,
        ROW_NUMBER() OVER (PARTITION BY 
        "processedBy",
        "skuName",
        "paymentAmount",
        "worldpayOrderCode",
        "invoiceId"
        ORDER BY "transactionDate"::DATE + "transactionTime"::TIME ASC) as "rank_id_number",
        CASE 
        WHEN TRIM("serviceStartDate") ~ '^\d{2}/\d{2}/\d{4}$'
            THEN TO_CHAR(TO_DATE(TRIM("serviceStartDate"), 'MM/DD/YYYY'), 'DD.MM.YYYY')

        WHEN TRIM("serviceStartDate") ~ '^\d{2}-\d{2}-\d{4}$'
            THEN TO_CHAR(TO_DATE(TRIM("serviceStartDate"), 'DD-MM-YYYY'), 'DD.MM.YYYY')

        WHEN TRIM("serviceStartDate") ~ '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$'
                THEN TO_CHAR(TO_TIMESTAMP(TRIM("serviceStartDate"), 'YYYY-MM-DD HH24:MI:SS'), 'DD.MM.YYYY')

        WHEN TRIM("serviceStartDate") ~ '^\d{4}-\d{2}-\d{2}'
                THEN TO_CHAR(TO_DATE(TRIM("serviceStartDate"), 'YYYY-MM-DD'), 'DD.MM.YYYY')

        END as "final_service_start_date",
        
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
        REGEXP_REPLACE(UPPER("productrecurrence"), '[^A-Z0-9_,]', '', 'g') AS "recurrence_norm"

        FROM {schema_name}.{table_name}
        WHERE "skuName" LIKE (
        'Microdrama%'

        ) AND service_start_date IS NOT NULL AND invoice_id IS NOT NULL

        ),

        final_report AS (
                SELECT
                *,
                CASE 
                WHEN "skuName" = 'BBPS.IN.MobileLite.Annual' THEN '49905'
                    WHEN "skuName" = 'BBPS.IN.MobileLite.Monthly.Offline' THEN '49844'
                    WHEN "skuName" = 'BBPS.IN.MobileLite.Quarterly' THEN '49839'
                    WHEN "skuName" = 'BBPS.IN.Premium.Annual.2199' THEN '49817'
                    WHEN "skuName" = 'BBPS.IN.Premium.Quarterly' THEN '49988'
                    WHEN "skuName" = 'BBPS.IN.Premium.Quarterly.699' THEN '49833'
                    WHEN "skuName" = 'BBPS.IN.Super.Annual.1099' THEN '49903'
                    WHEN "skuName" = 'BBPS.IN.Super.Quarterly' THEN '49985'
                    WHEN "skuName" = 'BBPS.IN.Super.Quarterly.349' THEN '49815'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Monthly.30Days' THEN '49990'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Quarterly.30Days' THEN '49991'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Yearly.30Days' THEN '49986'
                    WHEN "skuName" = 'Bonanza.Premium.IN.Monthly.30Days.299' THEN '49818'
                    WHEN "skuName" = 'Bonanza.Premium.IN.Quarterly.30Days.699' THEN '49833'
                    WHEN "skuName" = 'Bonanza.Premium.IN.Yearly.30Days.2199' THEN '49817'
                    WHEN "skuName" = 'Bonanza.Super.IN.Monthly.30Days.149' THEN '49984'
                    WHEN "skuName" = 'Bonanza.Super.IN.Quarterly.30Days.349' THEN '49815'
                    WHEN "skuName" = 'Bonanza.Super.IN.Yearly.30Days.1099' THEN '49903'
                    WHEN "skuName" = 'HotstarMobile.AdsFree.IN.Year.699' THEN '49989'
                    WHEN "skuName" = 'HotstarMobile.IN.1Month.49' THEN '49981'
                    WHEN "skuName" = 'HotstarMobile.IN.1Month.79' THEN '49844'
                    WHEN "skuName" = 'HotstarMobile.IN.3Month.129' THEN '49807'
                    WHEN "skuName" = 'HotstarMobile.IN.3Month.149' THEN '49809'
                    WHEN "skuName" = 'HotstarPremium.IN.3Month.499' THEN '49988'
                    WHEN "skuName" = 'HotstarPremium.IN.3Month.549' THEN '49835'
                    WHEN "skuName" = 'HotstarPremium.IN.3Month.599' THEN '49865'
                    WHEN "skuName" = 'HotstarPremium.IN.3Month.699' THEN '49833'
                    WHEN "skuName" = 'HotstarPremium.IN.3Month.799' THEN '49834'
                    WHEN "skuName" = 'HotstarPremium.IN.Month.199' THEN '49925'
                    WHEN "skuName" = 'HotstarPremium.IN.Month.249' THEN '49864'
                    WHEN "skuName" = 'HotstarPremium.IN.Month.299' THEN '49992'
                    WHEN "skuName" = 'HotstarPremium.IN.Month.349' THEN '49814'
                    WHEN "skuName" = 'HotstarPremium.IN.Year.1499' THEN '49825'
                    WHEN "skuName" = 'HotstarPremium.IN.Year.1999' THEN '49832'
                    WHEN "skuName" = 'HotstarPremium.IN.Year.2199' THEN '49817'
                    WHEN "skuName" = 'HotstarPremium.IN.Year.2499' THEN '49819'
                    WHEN "skuName" = 'HotstarSuper.AdsFree.IN.Year.1099' THEN '49903'
                    WHEN "skuName" = 'HotstarSuper.IN.1Month.149' THEN '49984'
                    WHEN "skuName" = 'HotstarSuper.IN.1Month.179' THEN '49838'
                    WHEN "skuName" = 'HotstarSuper.IN.1Month.199' THEN '49925'
                    WHEN "skuName" = 'HotstarSuper.IN.1Month.99' THEN '49816'
                    WHEN "skuName" = 'HotstarSuper.IN.3Month.249' THEN '49823'
                    WHEN "skuName" = 'HotstarSuper.IN.3Month.299' THEN '49985'
                    WHEN "skuName" = 'HotstarSuper.IN.3Month.329' THEN '49837'
                    WHEN "skuName" = 'HotstarSuper.IN.3Month.349' THEN '49815'
                    WHEN "skuName" = 'HotstarSuper.IN.3Month.399' THEN '49824'
                    WHEN "skuName" = 'HotstarSuper.IN.Year.1099' THEN '49903'
                    WHEN "skuName" = 'HotstarSuper.IN.Year.1199' THEN '49829'
                    WHEN "skuName" = 'HotstarSuper.IN.Year.899' THEN '49846'
                    WHEN "skuName" = 'HotstarSuper.IN.Year.999' THEN '49828'
                    WHEN "skuName" = 'JHSContentAddon.IN.3Month.129' THEN '49807'
                    WHEN "skuName" = 'JHSContentAddon.IN.3Month.129' THEN '49807'
                    WHEN "skuName" = 'JHSContentAddon.IN.3Month.129,JHSMobileLite.IN.3Month.149' THEN '49809'
                    WHEN "skuName" = 'JHSContentAddon.IN.3Month.129,JHSMobileLite.IN.3Month.149' THEN '49809'
                    WHEN "skuName" = 'JHSContentAddon.IN.3Month.149' THEN '49809'
                    WHEN "skuName" = 'JHSContentAddon.IN.3Month.49' THEN '49927'
                    WHEN "skuName" = 'JHSContentAddon.IN.3Month.99' THEN '49810'
                    WHEN "skuName" = 'JHSContentAddon.IN.Month.29' THEN '49979'
                    WHEN "skuName" = 'JHSContentAddon.IN.Month.39' THEN '49963'
                    WHEN "skuName" = 'JHSContentAddon.IN.Month.49' THEN '49981'
                    WHEN "skuName" = 'JHSContentAddon.IN.Month.49' THEN '49981'
                    WHEN "skuName" = 'JHSContentAddon.IN.Month.49,JHSMobileLite.IN.Month.79' THEN '49844'
                    WHEN "skuName" = 'JHSContentAddon.IN.Month.49,JHSMobileLite.IN.Month.79' THEN '49844'
                    WHEN "skuName" = 'JHSContentAddon.IN.Month.59' THEN '49964'
                    WHEN "skuName" = 'JHSContentAddon.IN.Year.199' THEN '49901'
                    WHEN "skuName" = 'JHSContentAddon.IN.Year.399' THEN '49980'
                    WHEN "skuName" = 'JHSContentAddon.IN.Year.399' THEN '49980'
                    WHEN "skuName" = 'JHSContentAddon.IN.Year.399,JHSMobileLite.IN.Year.499' THEN '49980'
                    WHEN "skuName" = 'JHSContentAddon.IN.Year.399,JHSMobileLite.IN.Year.499' THEN '49980'
                    WHEN "skuName" = 'JHSContentAddon.IN.Year.499' THEN '49905'
                    WHEN "skuName" = 'JHSMobileLite.AdsFree.IN.3Month.249' THEN '49823'
                    WHEN "skuName" = 'JHSMobileLite.AdsFree.IN.Year.699' THEN '49989'
                    WHEN "skuName" = 'JHSMobileLite.IN.1Month.129' THEN '49936'
                    WHEN "skuName" = 'JHSMobileLite.IN.1Month.19' THEN '49926'
                    WHEN "skuName" = 'JHSMobileLite.IN.1Month.29' THEN '49979'
                    WHEN "skuName" = 'JHSMobileLite.IN.1Month.49' THEN '49981'
                    WHEN "skuName" = 'JHSMobileLite.IN.1Month.99' THEN '49816'
                    WHEN "skuName" = 'JHSMobileLite.IN.3Month.129' THEN '49807'
                    WHEN "skuName" = 'JHSMobileLite.IN.3Month.149' THEN '49809'
                    WHEN "skuName" = 'JHSMobileLite.IN.3Month.199' THEN '49813'
                    WHEN "skuName" = 'JHSMobileLite.IN.Month.79' THEN '49844'
                    WHEN "skuName" = 'JHSMobileLite.IN.Year.399' THEN '49980'
                    WHEN "skuName" = 'JHSMobileLite.IN.Year.499' THEN '49905'
                    WHEN "skuName" = 'Microdrama.IN.1Month.149.Recurring' THEN '149MD30'
                    WHEN "skuName" = 'Microdrama.IN.1Month.29.Recurring' THEN '029MD30'
                    WHEN "skuName" = 'Microdrama.IN.1Month.49.Recurring' THEN '049MD30'
                    WHEN "skuName" = 'Microdrama.IN.1Month.79.Recurring' THEN '079MD30'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.19' THEN '019MD07'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.29' THEN '029MD07'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.49' THEN '049MD07'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.9' THEN '009MD07'
                    WHEN "skuName" = 'TVOD.IN.2DAY.RENTAL' THEN '49993'
                    WHEN "skuName" = 'in.jiostar.mobile.lite.3month.android' THEN '49809'
                    WHEN "skuName" = 'in.jiostar.mobile.lite.annual.android' THEN '49905'
                    WHEN "skuName" = 'in.jiostar.mobile.lite.month.android' THEN '49844'
                    WHEN "skuName" = 'in.jiostar.premium.month.android' THEN '49818'
                    WHEN "skuName" = 'in.jiostar.super.month.android' THEN '49984'
                    WHEN "skuName" = 'in.startv.hotstar.mobile.annual.adsfree' THEN '49989'
                    WHEN "skuName" = 'in.startv.hotstar.prem.3mon.android.499' THEN '49988'
                    WHEN "skuName" = 'in.startv.hotstar.premium.annual.android' THEN '49817'
                    WHEN "skuName" = 'in.startv.hotstar.super.3mon.android.299' THEN '49985'
                    WHEN "skuName" = 'in.startv.hotstar.super.annual.android' THEN '49903'
                    WHEN "skuName" = 'Microdrama.IN.1Month.199' THEN '199MD30'
                    WHEN "skuName" = 'Microdrama.IN.1Month.29.Recurring' THEN '029MD30'
                    WHEN "skuName" = 'Microdrama.IN.1Month.49.Recurring' THEN '049MD30'
                    WHEN "skuName" = 'Microdrama.IN.1Month.79.Recurring' THEN '079MD30'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.19' THEN '019MD07'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.29' THEN '029MD07'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.49' THEN '049MD07'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.49.OneTime' THEN '049MD07'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.9' THEN '009MD07'
                    WHEN "skuName" = 'Microdrama.IN.1Month.299' THEN '299MD30'
                    WHEN "skuName" = 'Microdrama.IN.3Month.499' THEN '499MD180'
                    WHEN "skuName" = 'Microdrama.IN.3Month.699' THEN '699MD180'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.99' THEN '99MD07'

                    ELSE NULL
                END as "material_code",
                CASE "paymentGateway"
                    WHEN 'PAYU' THEN 10001675
                    WHEN 'PHONEPE' THEN 10003620
                    WHEN 'RAZORPAY' THEN 50001395
                    WHEN 'RAZOR' THEN 50001395
                    WHEN 'GOOGLE' THEN 10003088
                    WHEN 'PAYTM' THEN 10000673
                    WHEN 'BBPS' THEN 10006171
                    WHEN 'BILLDESK' THEN 50002188
                    ELSE NULL
                END AS "gateway_name",
                CASE
                    WHEN rn."transactionType" = 'REFUND'
                        THEN -ABS(ABS(rn."paymentAmount"::numeric) - rn."tax_amount"::numeric)
                    ELSE rn."hsBalance"::numeric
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
WHERE "recurrence_check" <> 'WITHIN_RANGE'

-- WITH ranked AS (

--     SELECT
--         *,
--         ROW_NUMBER() OVER (
--             PARTITION BY
--                 "processedBy",
--                 "skuName",
--                 CASE
--                     WHEN "transactionType" IN ('PURCHASE','RECURRING','ChargebackReversed') THEN "paymentAmount"::numeric
--                     ELSE 0 - ABS("paymentAmount"::numeric)
--                 END,
--                 "worldpayOrderCode",
--                 "invoice_id"
--             ORDER BY "transactionDate"::DATE + "transactionTime"::TIME ASC
--         ) AS "rank_id_number",

--         CASE
--             WHEN TRIM(service_start_date) ~ '^\d{2}/\d{2}/\d{4}$'
--                 THEN TO_CHAR(TO_DATE(TRIM(service_start_date), 'MM/DD/YYYY'), 'DD.MM.YYYY')
--             WHEN TRIM(service_start_date) ~ '^\d{2}-\d{2}-\d{4}$'
--                 THEN TO_CHAR(TO_DATE(TRIM(service_start_date), 'DD-MM-YYYY'), 'DD.MM.YYYY')
--             WHEN TRIM(service_start_date) ~ '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$'
--                 THEN TO_CHAR(TO_TIMESTAMP(TRIM(service_start_date), 'YYYY-MM-DD HH24:MI:SS'), 'DD.MM.YYYY')
--             WHEN TRIM(service_start_date) ~ '^\d{4}-\d{2}-\d{2}$'
--                 THEN TO_CHAR(TO_DATE(TRIM(service_start_date), 'YYYY-MM-DD'), 'DD.MM.YYYY')
--         END AS "final_service_start_date",

--         CASE
--             WHEN TRIM("serviceEndDate") ~ '^\d{2}/\d{2}/\d{4}$'
--                 THEN TO_CHAR(TO_DATE(TRIM("serviceEndDate"), 'MM/DD/YYYY'), 'DD.MM.YYYY')
--             WHEN TRIM("serviceEndDate") ~ '^\d{2}-\d{2}-\d{4}$'
--                 THEN TO_CHAR(TO_DATE(TRIM("serviceEndDate"), 'DD-MM-YYYY'), 'DD.MM.YYYY')
--             WHEN TRIM("serviceEndDate") ~ '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$'
--                 THEN TO_CHAR(TO_TIMESTAMP(TRIM("serviceEndDate"), 'YYYY-MM-DD HH24:MI:SS'), 'DD.MM.YYYY')
--             WHEN TRIM("serviceEndDate") ~ '^\d{4}-\d{2}-\d{2}$'
--                 THEN TO_CHAR(TO_DATE(TRIM("serviceEndDate"), 'YYYY-MM-DD'), 'DD.MM.YYYY')
--         END AS "final_service_end_date",

--         -- uppercase; strip spaces, tabs, newlines, NBSP, quotes, brackets
--         REGEXP_REPLACE(UPPER("productrecurrence"), '[^A-Z0-9_,]', '', 'g') AS "recurrence_norm"

--     FROM {schema_name}.{table_name}
--     WHERE service_start_date IS NOT NULL AND invoice_id IS NOT NULL AND WHERE "skuName" LIKE (
--         'Microdrama%'

-- )
-- ),

-- final_report AS (

--     SELECT
--         rn.*,

--         CASE
--             WHEN rn."skuName" = 'in.startv.hotstar.premium.ca.quarterly.self' THEN '49933'
--             WHEN rn."skuName" = 'HSPremium.CA.Year.4999' THEN '49934'
--             WHEN rn."skuName" = 'HSPremium.CA.Year.4999.NEW' THEN '49934'
--             ELSE NULL
--         END AS "material_code",

--         CASE rn."paymentGateway"
--             WHEN 'ADYEN' THEN 50002612
--             ELSE NULL
--         END AS "gateway_name",

--         CASE
--             WHEN rn."transactionType" IN ('PURCHASE','RECURRING') THEN rn."paymentAmount"::numeric
--             ELSE 0 - ABS(rn."paymentAmount"::numeric)
--         END AS "final_amount",

--         CASE
--             WHEN rn."final_service_start_date" IS NULL
--               OR rn."final_service_end_date" IS NULL THEN 'DATE_MISSING'
--             WHEN TO_DATE(rn."final_service_end_date", 'DD.MM.YYYY')
--                < TO_DATE(rn."final_service_start_date", 'DD.MM.YYYY') THEN 'END_BEFORE_START'
--             WHEN rn."recurrence_norm" IS NULL
--               OR rn."recurrence_norm" NOT IN
--                  ('2_DAYS','7_DAYS','30_DAYS','MONTH','3_MONTHS','6_MONTHS','YEAR',
--                   '30_DAYS,MONTH','MONTH,30_DAYS',
--                   '30_DAYS,3_MONTHS','3_MONTHS,30_DAYS',
--                   '30_DAYS,YEAR','YEAR,30_DAYS')
--                 THEN 'UNKNOWN_RECURRENCE'
--             WHEN TO_DATE(rn."final_service_end_date", 'DD.MM.YYYY')
--                - TO_DATE(rn."final_service_start_date", 'DD.MM.YYYY')
--                < CASE rn."recurrence_norm"
--                      WHEN '2_DAYS'   THEN 4
--                      WHEN '7_DAYS'   THEN 10
--                      WHEN '3_MONTHS' THEN 95
--                      WHEN '6_MONTHS' THEN 190
--                      WHEN 'YEAR'     THEN 375
--                      ELSE 35   -- 30_DAYS, MONTH, all 30_DAYS combos
--                  END
--                 THEN 'WITHIN_RANGE'
--             ELSE 'OUT_OF_RANGE'
--         END AS "recurrence_check",

--         TO_DATE(rn."final_service_end_date", 'DD.MM.YYYY')
--           - TO_DATE(rn."final_service_start_date", 'DD.MM.YYYY') AS "age"

--     FROM ranked rn
-- )

-- SELECT *
-- FROM final_report
-- WHERE "recurrence_check" <> 'WITHIN_RANGE';