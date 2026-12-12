import { BadRequestException } from '@nestjs/common';
import type { InvoiceReview, ReviewField } from '../models/invoice-review';

const currencies = new Set(Intl.supportedValuesOf('currency'));
const moneyLabels = new Set(['amount_total_gross', 'amount_due', 'line_item_unit_price_gross', 'line_item_amount_gross']);

function currencyCodes(fields: ReviewField[]) {
  return new Set(fields.map(field => field.value.trim().toUpperCase()).filter(code => currencies.has(code)));
}

export function isGrandTotal(field: Pick<ReviewField, 'label' | 'printedLabel' | 'custom'>) {
  const label = field.custom?.scope === 'document' ? field.custom.printedLabel
    : field.label.startsWith('printed_') ? field.printedLabel : undefined;
  return field.label === 'amount_total_gross'
    || /^(?:grand total|invoice total|total(?:\s*\(including tax\))?)\s*[:=]?$/i.test(label?.trim() ?? '');
}

export function isInvoiceCurrency(field: Pick<ReviewField, 'label' | 'printedLabel'>) {
  return field.label === 'invoice_currency'
    || /^(?:(?:invoice|billing)\s+)?currency(?:\s+code)?\s*[:=]?$/i.test((field.printedLabel ?? field.label).trim());
}

export function reviewGuidance(headerFields: ReviewField[], lineItems: InvoiceReview['lineItems']) {
  const invoiceCodes = currencyCodes(headerFields.filter(isInvoiceCurrency));
  const payableCodes = currencyCodes(headerFields.filter(field => field.label === 'currency_code_amount_due'));
  const fields = [...headerFields, ...lineItems.flatMap(row => row.fields)];

  const amounts = fields.filter(field => field.value.trim() && (moneyLabels.has(field.label) || isGrandTotal(field)));
  const currencyUnresolved = amounts.some(field => {
    const printedCodes = new Set(`${field.value} ${field.printedLabel ?? ''}`.match(/\b[A-Z]{3}\b/g)
      ?.filter(code => currencies.has(code)));
    const explicitCodes = printedCodes.size ? printedCodes
      : field.label === 'amount_due' && payableCodes.size ? payableCodes : invoiceCodes;
    return explicitCodes.size !== 1;
  });
  const populated = headerFields.filter(field => field.value.trim());
  const grandTotalMissing = !populated.some(isGrandTotal);
  const missingAnalysisFields = [];
  if (!populated.some(field => field.label === 'vendor_name')) missingAnalysisFields.push('Vendor name');
  if (!populated.some(field => field.label === 'date_issue')) missingAnalysisFields.push('Invoice date');
  if (grandTotalMissing) missingAnalysisFields.push('Grand total');
  if (currencyUnresolved || (!amounts.length && invoiceCodes.size !== 1)) missingAnalysisFields.push('Currency');
  return { currencyUnresolved, grandTotalMissing, missingAnalysisFields };
}

export function requireAnalysisConfirmation(review: InvoiceReview, acknowledged?: boolean) {
  const missing = review.guidance.missingAnalysisFields;
  if (acknowledged === false && missing.length) {
    throw new BadRequestException({ code: 'ANALYSIS_FIELDS_INCOMPLETE', message: `Still missing: ${missing.join(', ')}.` });
  }
}

export function requireVerifiableFields(review: InvoiceReview, allowUnresolvedCurrency: boolean) {
  const fields = [...review.headerFields, ...review.lineItems.flatMap(row => row.fields)].filter(field => field.value.trim());
  if (!fields.length) throw new BadRequestException('Enter at least one source-backed value before verifying.');
  if (fields.some(field => !field.source && !field.manualSource && field.sourcePage === undefined)) {
    throw new BadRequestException('Link each populated manual value to its source page before verifying.');
  }
  const { currencyUnresolved } = review.guidance;
  if (currencyUnresolved && !allowUnresolvedCurrency) {
    throw new BadRequestException({ code: 'CURRENCY_UNRESOLVED', message: 'Currency still needs an explicit currency code.' });
  }
  return currencyUnresolved;
}
