# Invoice field mapping

Review draft for contract 0.1.0, prepared on 26 November 2026. Raw `fieldtype` values retain DocILE names. This table defines representation choices, not the final research target-label set or a trained model's supported capabilities.

| Invoice concept | Raw DocILE label | Normalised kind | Important rule |
| --- | --- | --- | --- |
| Invoice number | document_id | text | Preserve leading zeros; do not confuse with transport document_id |
| Supplier | vendor_name | text | Preserve the raw prediction separately |
| Supplier address | vendor_address | text | No assumption that it identifies a unique supplier |
| Issue date | date_issue | date | YYYY-MM-DD only after resolving the source format |
| Due date | date_due | date | Do not infer it from the issue date without an explicit rule |
| Gross invoice total | amount_total_gross | money | Distinct from amount due and net total |
| Net invoice total | amount_total_net | money | Before-tax meaning must remain distinct |
| Total tax | amount_total_tax | money | Do not replace absent tax with zero |
| Outstanding amount | amount_due | money | Does not automatically equal invoice gross total |
| Paid amount | amount_paid | money | Retain independently when available |
| Currency | currency_code_amount_due | currency | Uppercase three-letter code; ambiguous symbols stay unresolved |
| Purchase/service description | line_item_description | text | Fields remain grouped by line_item_id |
| Quantity | line_item_quantity | decimal | Missing is not zero; preserve fractional quantities |
| Unit of measure | line_item_units_of_measure | text | Do not silently equate packs, units and weights |
| Net/gross unit price | line_item_unit_price_net / line_item_unit_price_gross | money | Preserve price basis |
| Net/gross row amount | line_item_amount_net / line_item_amount_gross | money | Preserve price basis and row identity |
| Row currency | line_item_currency | currency | Do not assume it equals document currency when evidence differs |
| Row date | line_item_date | date | Original text and page location remain in extraction |
| Tax detail amounts | tax_detail_net / tax_detail_tax / tax_detail_gross | money | Preserve each amount separately |
| Tax/discount rates | tax_detail_rate / line_item_tax_rate / line_item_discount_rate | decimal | Use percentage points after an explicit parsing policy; 15 means 15 percent, not 0.15 |
| Row tax/discount amount | line_item_tax / line_item_discount_amount | money | Do not confuse a rate with a currency amount |
| Weight | line_item_weight | decimal | Unit interpretation needs its own application rule |
| Other identifiers/descriptions | Remaining label slugs | text | Identifier strings, including leading zeros, remain text |

The normalised date/money representation is separate from the original field text used for research. A locale-aware normaliser is not implemented in DATA-03. Use null when a date, currency or number cannot be resolved; do not manufacture an answer from an ambiguous source.

Header labels live in header_fields; labels beginning line_item_ live in line-item groups. The schema accepts stable label slugs to preserve research observations beyond this table. The evaluator's supported label list and any restricted-label score must still be fixed and reported before final testing. The transport is not a closed enumeration of all benchmark labels.

Money and decimal values are strings such as "2000.00", "0" or "-12.50". Commas, scientific notation, NaN and Infinity are not accepted in normalised numbers. Negative values are representable; their business admissibility belongs to later rules. Raw text such as "2,000.00" is retained unchanged. Unknown currency is null; an uppercase code's structural validity does not verify its existence or suitability.

Example semantics: a fictional invoice may show a gross total of 11,500.00 and an amount due of 8,000.00. Keep both. Do not infer a payment, discount or reconciliation result from the difference alone.

Source definition: [DocILE field representation](https://github.com/rossumai/docile/blob/main/docile/dataset/field.py). Actual training label coverage remains recorded privately in training_profile.json and summarised in DATA_PILOT.md.
