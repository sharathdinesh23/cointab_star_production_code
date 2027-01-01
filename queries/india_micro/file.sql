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
                WHERE "skuName" LIKE 'Microdrama%' 
            )

                SELECT
                source_name,
                MIN(CASE WHEN "transactionType" <> 'REFUND' THEN "invoice_id"::numeric END) as minimum_invoice_id,
                MAX(CASE WHEN "transactionType" <> 'REFUND' THEN "invoice_id"::numeric END) as maximum_invoice_id,
                (MAX(CASE WHEN "transactionType" <> 'REFUND' THEN "invoice_id"::numeric END)) - (MIN(CASE WHEN "transactionType" <> 'REFUND' THEN "invoice_id"::numeric END)) + 1 as "max_invoice-min_invoice",
                SUM(CASE WHEN "transactionType" <> 'REFUND' THEN 1 ELSE 0 END) as payment_count,
                SUM(CASE WHEN "transactionType" = 'REFUND' THEN 1 ELSE 0 END ) as refund_count,
                SUM(CASE WHEN "transactionType" <> 'REFUND' THEN "hsBalance"::numeric ELSE 0 END ) as "paymentAmount",
                SUM(CASE WHEN "transactionType" = 'REFUND' THEN 0 - ABS(ABS("paymentAmount"::numeric) - ABS("taxAmount"::numeric)) ELSE 0 END ) as refund_amount,
                (MAX(CASE WHEN "transactionType" <> 'REFUND' THEN "invoice_id"::numeric END) - (MIN(CASE WHEN "transactionType" <> 'REFUND' THEN "invoice_id"::numeric END)) + 1) - (SUM(CASE WHEN "transactionType" <> 'REFUND' THEN 1 ELSE 0 END)) as difference_invoices
                FROM ranked 
                WHERE "rank_id_number" = 1
                GROUP BY source_name
