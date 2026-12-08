"""Shared DATA-05 field lists for the rules and model extractors."""

HEADER_LABELS = (
    'document_id', 'vendor_name', 'date_issue', 'amount_total_gross', 'amount_due',
    'currency_code_amount_due',
)

DESCRIPTION, QUANTITY, PRICE, AMOUNT = (
    'line_item_description', 'line_item_quantity',
    'line_item_unit_price_gross', 'line_item_amount_gross',
)
LINE_ITEM_LABELS = (DESCRIPTION, QUANTITY, PRICE, AMOUNT)
