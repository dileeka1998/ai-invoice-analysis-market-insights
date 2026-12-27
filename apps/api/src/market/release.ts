import { createHash } from 'node:crypto';

export const monthPattern = /^(19|20)\d{2}-(0[1-9]|1[012])$/;
const digest = (text: string) => createHash('sha256').update(text).digest('hex');

function exactFields(value: unknown, keys: string): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value)
    && Object.keys(value).sort().join(',') === keys;
}

function calendarDate(value: string) {
  if (!/^(19|20)\d{2}-\d{2}-\d{2}$/.test(value)) return false;
  const time = Date.parse(value);
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value;
}

function monthNumber(month: string) {
  return Number(month.slice(0, 4)) * 12 + Number(month.slice(5)) - 1;
}

function monthLabel(index: number) {
  return Math.floor(index / 12) + '-' + String(index % 12 + 1).padStart(2, '0');
}

// Validate the operator's input again before opening a database connection.
export function parseRelease(input: unknown, today = new Date().toISOString().slice(0, 10)) {
  if (!exactFields(input, 'bulletin,format,points,release,retrieved,series,sha256')) throw Error('Unexpected import fields.');
  const { series, format, sha256, release, retrieved, points, bulletin } = input;
  if (format !== 1 || (series !== 'wb-aluminium' && series !== 'cbsl-lkr-per-usd')
      || typeof sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(sha256)) {
    throw Error('Invalid series, format or source checksum.');
  }
  const bank = series === 'wb-aluminium';
  if (typeof retrieved !== 'string' || !calendarDate(retrieved) || retrieved > today
      || typeof release !== 'string' || !(bank ? calendarDate(release) : monthPattern.test(release))
      || release > retrieved) throw Error('Invalid release or retrieval date.');
  const prefix = 'MEI_' + release.replace('-', '');
  if (bank ? bulletin !== null : bulletin !== prefix + '_e.pdf' && bulletin !== prefix + '_er.pdf') {
    throw Error('Bulletin must match the selected release.');
  }
  if (!Array.isArray(points) || !points.length || points.length > 2400) throw Error('Invalid observation count.');
  const seen = new Set<string>();
  const observations = points.map(point => {
    if (!exactFields(point, 'month,value')) throw Error('Unexpected observation fields.');
    const { month, value } = point;
    if (typeof month !== 'string' || !monthPattern.test(month) || seen.has(month)
        || month > release.slice(0, 7) || (bank && month === release.slice(0, 7))) {
      throw Error('Invalid, duplicate or out-of-period month.');
    }
    if (typeof value !== 'string' || !/^(0|[1-9]\d{0,13})(\.\d{1,10})?$/.test(value) || !/[1-9]/.test(value)) {
      throw Error('Expected a positive decimal string at ' + month);
    }
    seen.add(month);
    return { month, value };
  }).sort((a, b) => a.month.localeCompare(b.month));
  const first = observations[0].month;
  const last = observations[observations.length - 1].month;
  const missing = [];
  for (let i = monthNumber(first); i <= monthNumber(last); i++) {
    const month = monthLabel(i);
    if (!seen.has(month)) missing.push(month);
  }
  const url = bank
    ? 'https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx'
    : 'https://www.cbsl.gov.lk/sites/default/files/cbslweb_documents/statistics/mei/' + bulletin;
  // Re-reading the same release on a later day must not create a new snapshot.
  const id = digest(JSON.stringify([format, series, release, url, sha256, observations]));
  return { id, format, series, release, retrieved, sha256, url, observations,
    coverage: { first, last, count: observations.length, missing } };
}

export type Release = ReturnType<typeof parseRelease>;
