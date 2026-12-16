export function fieldLabel(fieldId: string, printedLabel?: string) {
  if (printedLabel) return printedLabel;
  if (fieldId === 'invoice_currency') return 'Currency';
  if (fieldId === 'amount_total_gross') return 'Grand total';
  if (fieldId === 'date_issue') return 'Invoice date';

  const caption = fieldId.replace(/^line_item_/, '').replaceAll('_', ' ');
  return caption.charAt(0).toUpperCase() + caption.slice(1);
}
