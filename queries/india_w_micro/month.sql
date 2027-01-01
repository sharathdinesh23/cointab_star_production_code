WITH ranked AS (

        SELECT 
        *,
        ROW_NUMBER() OVER (PARTITION BY 
        "processedBy",
        "skuName",
        "paymentAmount",
        "worldpayOrderCode"
        -- "invoice_id"
        ORDER BY "transactionDate"::DATE + "transactionTime"::TIME ASC) as "rank_id_number",
        CASE 
        WHEN TRIM(service_start_date) ~ '^\d{1,2}/\d{1,2}/\d{4}$'
            THEN TO_CHAR(TO_DATE(TRIM(service_start_date), 'MM/DD/YYYY'), 'DD.MM.YYYY')

        WHEN TRIM(service_start_date) ~ '^\d{1,2}-\d{1,2}-\d{4}$'
            THEN TO_CHAR(TO_DATE(TRIM(service_start_date), 'DD-MM-YYYY'), 'DD.MM.YYYY')

        WHEN TRIM(service_start_date) ~ '^\d{4}-\d{1,2}-\d{1,2} \d{1,2}:\d{1,2}:\d{1,2}$'
                THEN TO_CHAR(TO_TIMESTAMP(TRIM(service_start_date), 'YYYY-MM-DD HH24:MI:SS'), 'DD.MM.YYYY')

        WHEN TRIM(service_start_date) ~ '^\d{4}-\d{1,2}-\d{1,2}'
                THEN TO_CHAR(TO_DATE(TRIM(service_start_date), 'YYYY-MM-DD'), 'DD.MM.YYYY')

        ELSE NULL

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
END AS "final_service_end_date"

        FROM {schema_name}.{table_name}
        WHERE "skuName" NOT LIKE 'Micro%' AND "transactionType" IN ('PURCHASE','RECURRING','REFUND')
        AND service_start_date IS NOT NULL AND invoice_id IS NOT NULL 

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
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Monthly.30Days,JHSContentAddon.IN.Month.49' THEN '49981'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Monthly.30Days.99' THEN '49816'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Monthly.30Days.99,JHSContentAddon.IN.Month.49' THEN '49981'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Quarterly.30Days,JHSContentAddon.IN.3Month.129' THEN '49991'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Quarterly.30Days.199' THEN '49993'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Quarterly.30Days.199,JHSContentAddon.IN.3Month.129' THEN '49991'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Yearly.30Days,JHSContentAddon.IN.Year.399' THEN '49980'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Yearly.30Days.699' THEN '49989'
                    WHEN "skuName" = 'Bonanza.MobileLite.IN.Yearly.30Days.699,JHSContentAddon.IN.Year.399' THEN '49980'
                    WHEN "skuName" = 'Bonanza.Premium.IN.Monthly.30Days.399' THEN '49996'
                    WHEN "skuName" = 'Bonanza.Premium.IN.Quarterly.30Days.899' THEN '49990'
                    WHEN "skuName" = 'Bonanza.Premium.IN.Yearly.30Days.2999' THEN '49992'
                    WHEN "skuName" = 'Bonanza.Super.IN.Monthly.30Days.199' THEN '49925'
                    WHEN "skuName" = 'Bonanza.Super.IN.Quarterly.30Days.449' THEN '49995'
                    WHEN "skuName" = 'Bonanza.Super.IN.Yearly.30Days.1499' THEN '49825'
                    WHEN "skuName" = 'Bonanza.Upgrade.IN.Super.1Month' THEN '49997'
                    WHEN "skuName" = 'Bonanza.Upgrade.IN.Super.1Year' THEN '49998'
                    WHEN "skuName" = 'Bonanza.Upgrade.IN.Super.3Month' THEN '49999'
                    WHEN "skuName" = 'HotstarMobile.IN.Year.499' THEN '49905'
                    WHEN "skuName" = 'HotstarPremium.IN.3Month.899' THEN '49990'
                    WHEN "skuName" = 'HotstarPremium.IN.Month.399' THEN '49996'
                    WHEN "skuName" = 'HotstarPremium.IN.Year.2999' THEN '49992'
                    WHEN "skuName" = 'HotstarSuper.IN.3Month.449' THEN '49994'
                    WHEN "skuName" = 'HotstarSuper.IN.Year.1499' THEN '49825'
                    WHEN "skuName" = 'in.startv.hotstar.super.annual.adsfree' THEN '49903'
                    WHEN "skuName" = 'JHSContentAddon.IN.3Month.129,JHSMobileLite.IN.3Month.199' THEN '49993'
                    WHEN "skuName" = 'JHSContentAddon.IN.Month.49,JHSMobileLite.IN.Month.99' THEN '49816'
                    WHEN "skuName" = 'JHSContentAddon.IN.Year.399,JHSMobileLite.IN.Year.699' THEN '49989'
                    WHEN "skuName" = 'JHSMobileLite.IN.Month.99' THEN '49816'
                    WHEN "skuName" = 'JHSMobileLite.IN.Year.699' THEN '49989'
                    WHEN "skuName" = 'Microdrama.IN.1Month.199' THEN '199MD30'
                    WHEN "skuName" = 'Microdrama.IN.1Month.299' THEN '299MD30'
                    WHEN "skuName" = 'Microdrama.IN.3Month.499' THEN '499MD180'
                    WHEN "skuName" = 'Microdrama.IN.3Month.699' THEN '699MD180'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.49.OneTime' THEN '049MD07'
                    WHEN "skuName" = 'Microdrama.IN.7DAYS.99' THEN '99MD07'
                    WHEN "skuName" = 'Tvod.AllDevices.Plan' THEN 'TVOD2497'
                    WHEN "skuName" = 'HotstarPremium.IN.Year.1799' THEN '49831'
                    WHEN "skuName" = 'JHSMobileLite.IN.6Month.299' THEN '49904'
                    WHEN "skuName" = 'JHSMobileLite.IN.Year.199' THEN '49901'
                    WHEN "skuName" = 'JHSMobileLite.IN.Year.299' THEN '49982'
                    WHEN "skuName" = 'JHSMobileLite.IN.Year.599' THEN '49827' 
                    WHEN "skuName" = 'Tvod.AllDevices.Plan.Upgrade' THEN 'TVOD1007'
                    WHEN "skuName" = 'Tvod.Mobile.Plan' THEN 'TVOD1497'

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
                        THEN 0 - ABS(ABS(rn."paymentAmount"::numeric) - ABS(rn."tax_amount"::numeric))
                    ELSE rn."hsBalance"::numeric
                END AS "final_amount"
            FROM ranked rn

        ),	

        aggregated_report AS (
            SELECT
                "gateway_name",
                "material_code",
                "final_service_start_date",
                "final_service_end_date",
                "state",
                "transactionType",
                COUNT(*) AS order_quantity,
                SUM("final_amount") AS rate_amount
            FROM final_report
            WHERE final_report."rank_id_number" = 1
            GROUP BY
                "gateway_name",
                "material_code",
                "final_service_start_date",
                "final_service_end_date",
                "state","transactionType"

        ),


        final_summary AS (
        SELECT
            '' AS "UNIQUE IDENTIFIER",
            'ZSVD' AS "CONTRACT TYPE",
            1100 AS "SALES ORG",
            13 AS "DISTRIBUTION CHANNEL",
            '' AS "DIVISION",
            '' AS "SALES OFFICE",
            "gateway_name" AS "SOLD TO PARTY",
            '' AS "SHIP TO PARTY",
            '' AS "PO NUMBER",
            '' AS "PO DATE",
            'I001' AS "SALES REGION",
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
            'INR' AS "CURRENCY",
            '' AS "CONDITION VALUE",
            '' AS "RULE FOR ORIGIN",
            '' AS "RIGHTS",
            '' AS "COUNTRY",
            "state" AS "State"
        FROM aggregated_report
        ORDER BY "gateway_name" ASC, "final_service_start_date" ASC, "final_service_end_date" ASC
        )

        SELECT * 
        FROM final_summary
