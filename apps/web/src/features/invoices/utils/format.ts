const dateFormat = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });

export function formatDate(date: string | null) {
  return date ? dateFormat.format(new Date(date + 'T00:00:00Z')) : '—';
}

// Keep decimal strings exact, even for large totals and fractional unit prices.
export function formatAmount(amount: string | null, currency: string | null) {
  if (!amount) return '—';
  const [whole, fraction = ''] = amount.split('.');
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return (currency ? currency + ' ' : '') + grouped + '.' + fraction.padEnd(2, '0');
}
