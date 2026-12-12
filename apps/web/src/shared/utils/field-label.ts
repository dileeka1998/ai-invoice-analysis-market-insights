export function fieldLabel(fieldId: string, printedLabel?: string) {
  if (printedLabel) return printedLabel;

  const caption = fieldId.replace(/^line_item_/, '').replaceAll('_', ' ');
  return caption.charAt(0).toUpperCase() + caption.slice(1);
}
