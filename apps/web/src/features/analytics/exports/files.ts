import type { Report, ReportFormat } from './report';

const numeric = /^-?(?:0|[1-9]\d*)(?:\.\d+)?$/;

export function reportRows(report: Report) {
  const rows: (string | number)[][] = [
    ['Section', 'Item', 'Value', 'Unit', 'Details'],
    ['Report', 'Name', report.name, '', report.title],
    ['Report', 'Saved at', report.savedAt, '', ''],
    ['Report', 'ID', report.id, '', ''],
  ];
  for (const section of report.sections) {
    for (const [label, value, unit = '', detail = ''] of section.rows) {
      rows.push([section.title, label, value, unit, detail]);
    }
  }
  return rows;
}

function quote(value: string | number) {
  const raw = String(value);
  // Spreadsheet applications can evaluate formulas even inside quoted CSV fields.
  const safe = !numeric.test(raw) && /^\s*[=+\-@＝＋－＠]/u.test(raw) ? "'" + raw : raw;
  return '"' + safe.replaceAll('"', '""') + '"';
}

export function csv(report: Report) {
  return '\uFEFF' + reportRows(report).map(row => row.map(quote).join(',')).join('\r\n') + '\r\n';
}

export async function createFile(report: Report, format: Exclude<ReportFormat, 'html'>) {
  if (format === 'csv') return new Blob([csv(report)], { type: 'text/csv;charset=utf-8' });
  if (format === 'pdf') return (await import('./pdf')).pdf(report);
  const { workbook } = await import('./excel');
  return workbook(report, reportRows(report));
}
