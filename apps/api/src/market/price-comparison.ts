import { scaled } from '../invoices/services/spending';

export function massUnit(unit: string) {
  // The exponent is the number of decimal places for one unit in metric tonnes.
  switch (unit.toLowerCase()) {
    case 't': case 'tonne': case 'tonnes': case 'metric ton': case 'metric tons':
    case 'metric tonne': case 'metric tonnes': return { name: 't', exponent: 0 };
    case 'kg': case 'kgs': case 'kilogram': case 'kilograms': return { name: 'kg', exponent: 3 };
    case 'g': case 'gram': case 'grams': return { name: 'g', exponent: 6 };
    default: return null;
  }
}

function decimal(value: bigint, places: number) {
  const digits = (value < 0n ? -value : value).toString().padStart(places + 1, '0');
  const fraction = digits.slice(-places).replace(/0+$/, '').padEnd(2, '0');
  return (value < 0n ? '-' : '') + digits.slice(0, -places) + '.' + fraction;
}

// Imported prices and rates carry ten decimal places. Keep the full product
// through unit conversion and subtraction, even for sub-cent prices per gram.
function marketValue(text: string) {
  if (!/^\d{1,14}(\.\d{1,10})?$/.test(text)) throw Error('Invalid market decimal.');
  const [whole, fraction = ''] = text.split('.');
  const amount = BigInt(whole + fraction.padEnd(10, '0'));
  if (amount <= 0n) throw Error('Market reference must be positive.');
  return amount;
}

export function comparePrice(invoicePrice: string, unit: NonNullable<ReturnType<typeof massUnit>>,
  usdPerTonne: string, lkrPerUsd?: string) {
  const places = 20 + unit.exponent;
  const benchmark = marketValue(usdPerTonne) * marketValue(lkrPerUsd ?? '1');
  const difference = scaled(invoicePrice) * 10n ** BigInt(places - 6) - benchmark;
  const magnitude = difference < 0n ? -difference : difference;
  // Round only the percentage, to two places with ties away from zero.
  const percent = (magnitude * 10_000n + benchmark / 2n) / benchmark;
  return {
    unit: unit.name, currency: lkrPerUsd === undefined ? 'USD' : 'LKR',
    unitsPerTonne: 10 ** unit.exponent,
    referencePrice: decimal(benchmark, places), difference: decimal(difference, places),
    differencePercent: decimal(difference < 0n ? -percent : percent, 2),
  };
}
