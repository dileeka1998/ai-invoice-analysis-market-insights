import { toInvoiceReview } from '../../review/mappers/invoice-review.mapper';
import type { ReviewField } from '../../review/models/invoice-review';
import { isGrandTotal, isInvoiceCurrency } from '../../review/utils/verification';
import type { VerifiedInvoice, VerifiedSource } from '../models/verified-invoice';

const symbolCodes: Record<string, string[]> = {
  '€': ['EUR'], '£': ['GBP'], '₹': ['INR'], '¥': ['JPY', 'CNY'],
  '$': ['USD', 'CAD', 'AUD', 'NZD', 'HKD', 'SGD', 'MXN', 'ARS', 'CLP', 'COP', 'TWD'],
};
const currencies = new Set(Intl.supportedValuesOf('currency'));
const months = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

export function clean(value: string) {
  return value.normalize('NFKC').trim().replace(/\s+/g, ' ');
}

export function supplierKey(value: string) {
  return clean(value).toLowerCase();
}

function calendar(year: string, month: number, day: number) {
  const iso = [year, String(month).padStart(2, '0'), String(day).padStart(2, '0')].join('-');
  const time = Date.parse(iso + 'T00:00:00Z');
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === iso ? iso : null;
}

export function issueDate(text: string) {
  const iso = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/.exec(text);
  if (iso) return calendar(iso[1], +iso[2], +iso[3]);
  const local = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/.exec(text);
  if (local) {
    const a = +local[1], b = +local[2];
    if (a !== b && a <= 12 && b <= 12) return null;
    return calendar(local[3], Math.min(a, b), Math.max(a, b));
  }
  const named = /^(?:(\d{1,2})[ -]([a-z]+)|([a-z]+) (\d{1,2})),?[ -](\d{4})$/i.exec(text);
  if (!named) return null;
  const name = (named[2] || named[3]).toLowerCase();
  const month = months.indexOf(name.slice(0, 3)) + 1;
  const full = new Date(Date.UTC(2000, month - 1, 1)).toLocaleString('en', { month: 'long', timeZone: 'UTC' });
  return name.length === 3 || name === full.toLowerCase()
    ? calendar(named[5], month, +(named[1] || named[4])) : null;
}

// An absent, invalid or conflicting value cannot silently become the first value or zero.
function one(values: (string | null)[]) {
  return values.length && values.every(value => value === values[0]) ? values[0] : null;
}

function decimal(text: string) {
  if (!/^[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,6})?$/.test(text)) return null;
  const [whole, fraction] = text.replace(/[,+-]/g, '').split('.');
  return (text.startsWith('-') ? '-' : '') + whole.replace(/^0+(?=\d)/, '') + (fraction ? '.' + fraction : '');
}

function code(value: string) {
  const upper = value.toUpperCase();
  return currencies.has(upper) ? upper : null;
}

function parseMoney(field: ReviewField) {
  const text = clean(field.value).toUpperCase();
  const match = /^(?:([A-Z]{3})\s*)?([€£$¥₹]?)\s*([+-]?[\d,.]+)(?:\s*([A-Z]{3}))?$/.exec(text);
  const label = field.printedLabel ?? field.custom?.printedLabel ?? '';
  const codes: (string | null)[] = (label.match(/\b[A-Z]{3}\b/g) ?? []).filter(word => currencies.has(word));
  if (match?.[1]) codes.push(code(match[1]));
  if (match?.[4]) codes.push(code(match[4]));
  return { value: match ? decimal(match[3]) : null, codes, symbol: match?.[2] };
}

function resolveCurrency(amounts: ReturnType<typeof parseMoney>[], fields: ReviewField[], fallback?: string | null) {
  const codes = [...fields.map(f => code(clean(f.value))), ...amounts.flatMap(a => a.codes)];
  const currency = codes.length ? one(codes) : fallback ?? null;
  if (!currency || amounts.some(a => a.symbol && !symbolCodes[a.symbol].includes(currency))) return null;
  return currency;
}

function single(fields: ReviewField[], label: string) {
  return one(fields.filter(f => f.label === label).map(f => clean(f.value)));
}

export function project(source: VerifiedSource) {
  const { id, filename, revision, verifiedAt, snapshot, headerFields, lineItems } = source;
  // Reuse review precedence for edited, added, cleared and printed values.
  const review = toInvoiceReview({ jobId: id, pageCount: 0, headerFields, lineItems }, snapshot, []);
  const populated = review.headerFields.filter(f => f.value.trim());
  const vendors = populated.filter(f => f.label === 'vendor_name').map(f => clean(f.value));
  const supplier = one(vendors.map(supplierKey)) ? vendors[0] : null;
  const dates = populated.filter(f => f.label === 'date_issue').map(f => issueDate(clean(f.value)));
  const issuedOn = one(dates);
  const totalFields = populated.filter(isGrandTotal);
  const totals = totalFields.map(parseMoney);
  const amount = one(totals.map(total => total.value));
  const currency = resolveCurrency(totals, populated.filter(isInvoiceCurrency));
  const issues: string[] = [];
  if (!supplier) issues.push('Supplier');
  if (!issuedOn) issues.push('Issue date');
  if (!amount) issues.push('Grand total');
  if (!currency || snapshot.currencyUnresolved) issues.push('Currency');
  const invoice: VerifiedInvoice = {
    id, filename, revision, verifiedAt: verifiedAt.toISOString(), number: single(populated, 'document_id'),
    supplier, issuedOn, amount, currency, issues,
  };
  return { invoice, rows: review.lineItems, totalFieldId: amount ? totalFields[0]?.id : undefined };
}

function isUnitField(field: ReviewField) {
  if (!field.custom) return field.label === 'line_item_units_of_measure';
  return field.custom.scope === 'line_item' && /^(?:unit|uom|unit of measure)$/i.test(clean(field.custom.printedLabel));
}

export function normalizedRows({ rows, invoice }: ReturnType<typeof project>) {
  return rows.map(row => {
    const fields = row.fields.filter(f => f.value.trim() && !f.custom);
    const prices = fields.filter(f => f.label === 'line_item_unit_price_gross').map(parseMoney);
    const totals = fields.filter(f => f.label === 'line_item_amount_gross').map(parseMoney);
    const codes = fields.filter(f => f.label === 'line_item_currency');
    const unitPrice = one(prices.map(price => price.value));
    const amount = one(totals.map(total => total.value));
    const rowCurrency = resolveCurrency([...prices, ...totals], codes, invoice.currency);
    const description = single(fields, 'line_item_description');
    // The reviewer can supply an explicit unit through the existing custom column editor.
    const unit = one(row.fields.filter(f => f.value.trim() && isUnitField(f)).map(f => clean(f.value)));
    const quantity = one(fields.filter(f => f.label === 'line_item_quantity').map(f => decimal(clean(f.value))));
    // Surface unparsed, competing and additional values without assigning them to a guessed column.
    const displayed = new Map([
      ['line_item_description', description], ['line_item_units_of_measure', unit],
      ['line_item_quantity', quantity], ['line_item_unit_price_gross', unitPrice],
      ['line_item_amount_gross', amount], ['line_item_currency', rowCurrency && (amount || unitPrice)],
    ]);
    const otherFields = row.fields.filter(f => f.value.trim() && (isUnitField(f) ? !unit : f.custom || !displayed.get(f.label)))
      .map(f => ({ id: f.id, label: f.label, printedLabel: f.custom?.printedLabel ?? f.printedLabel, value: f.value }));
    return { id: row.id, description, quantity, unit, currency: rowCurrency, unitPrice, amount, otherFields };
  });
}
