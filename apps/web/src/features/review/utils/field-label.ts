const labels: Record<string, string> = {
  document_id: 'Invoice number',
  vendor_name: 'Vendor name',
  date_issue: 'Issue date',
  amount_total_gross: 'Gross total',
  amount_due: 'Amount due',
  currency_code_amount_due: 'Currency',
  line_item_description: 'Description',
  line_item_quantity: 'Quantity',
  line_item_unit_price_gross: 'Gross unit price',
  line_item_amount_gross: 'Gross amount',
};

export function fieldLabel(label: string) {
  return labels[label] ?? label.replaceAll('_', ' ');
}
