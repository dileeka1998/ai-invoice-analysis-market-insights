import write, { type CellObject, type Feature, type Row, type SheetOptions, type FileContent } from 'write-excel-file/universal-single-thread';
import type { Report, Section } from './report';

type Sheet = SheetOptions<FileContent> & { data: Row[] };
const navy = '#103847';
const teal = '#006955';
const muted = '#476373';
const rule = '#DCE9E9';
const numeric = /^-?(?:0|[1-9]\d*)(?:\.\d+)?$/;

// Use numeric cells for calculations, except where Excel would lose significant digits.
function valueCell(value: string | number, measured: boolean): CellObject {
  if (typeof value === 'number') return { value };
  if (measured && numeric.test(value)) {
    const trimmed = value.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
    const digits = trimmed.replace(/[-.]/g, '').replace(/^0+/, '');
    if (digits.length <= 15) {
      const places = Math.max(2, trimmed.split('.')[1]?.length ?? 0);
      return { value: Number(trimmed), format: '#,##0.' + '0'.repeat(places) };
    }
  }
  return { type: String, value };
}

export function dataSheet(rows: (string | number)[][]): Sheet {
  return {
    sheet: 'Data', stickyRowsCount: 1, orientation: 'landscape',
    autoFilter: { from: { row: 1, column: 1 }, to: { row: rows.length, column: rows[0].length } },
    columns: [30, 26, 48, 20, 50].map(width => ({ width })),
    data: rows.map((row, index) => row.map((value, column): CellObject => {
      if (!index) return { value: String(value), fontWeight: 'bold', backgroundColor: navy,
        textColor: '#FFFFFF', alignVertical: 'center', height: 24 };
      return { ...valueCell(value, column === 2 && !!row[3]), wrap: true, alignVertical: 'center',
        backgroundColor: index % 2 ? '#EFF7F5' : '#FFFFFF' };
    })),
  };
}

// Excel doesn't auto-fit merged cells. Allow space for explicit lines and long unbroken source IDs.
function height(text: string, width: number, line = 15) {
  const lines = text.split(/\r?\n/).reduce((count, part) => count + Math.max(1, Math.ceil(part.length / width)), 0);
  return Math.min(405, 5 + lines * line);
}

function band(value: string, size: number, color: string, backgroundColor = '#FFFFFF'): Row {
  return [{ value, type: String, columnSpan: 4, wrap: true, alignVertical: 'center', indent: 1,
    height: height(value, Math.floor(800 / size), size + 5), fontSize: size, fontWeight: 'bold',
    textColor: color, backgroundColor }, null, null, null];
}

const base = {
  alignVertical: 'center', bottomBorderColor: rule, bottomBorderStyle: 'thin',
  textColor: navy, indent: 1, wrap: true,
} as const;

function chartLimits(section: Section) {
  const limits = new Map<string, number>();
  if (section.bars) for (const [, value, unit] of section.rows) {
    if (!unit || !Number.isFinite(Number(value))) continue;
    const key = unit === 'invoice' ? 'invoices' : unit;
    limits.set(key, Math.max(limits.get(key) ?? 0, Math.abs(Number(value))));
  }
  return limits;
}

export function reportSheet(report: Report): Sheet {
  const time = new Date(report.savedAt).toLocaleString('en-GB', {
    dateStyle: 'medium', timeStyle: 'medium', timeZone: 'UTC',
  });
  const data: Row[] = [
    band(report.title.toUpperCase() + '    /    PRIVATE SNAPSHOT', 10, '#FFFFFF', navy),
    band(report.name, 19, navy),
    band('Saved ' + time + ' UTC     ·     Report ID   ' + report.id, 10, muted),
  ];
  const conditionalFormatting: NonNullable<Sheet['conditionalFormatting']> = [];
  for (const section of report.sections) {
    data.push(band(section.title, 12, teal, '#DFF2EC'));
    const limits = chartLimits(section);
    const first = data.length + 1;
    for (const [label, value, unit = '', detail = ''] of section.rows) {
      const selected = detail === 'Selected chart month';
      const style = selected ? { ...base, backgroundColor: '#EDFAF6', textColor: teal } : base;
      const caption = selected ? label + '  ·  Selected' : label;
      const key: CellObject = { ...style, value: caption, type: String,
        textColor: selected ? teal : muted, fontWeight: 'bold', height: height(caption, 22) };
      const cell = valueCell(value, !!unit);
      if (!unit && !detail) {
        data.push([key, { ...style, ...cell, align: 'left', columnSpan: 3,
          height: height(String(value), 61) }, null, null]);
        continue;
      }
      const limit = limits.get(unit === 'invoice' ? 'invoices' : unit);
      const bar = limit && Number.isFinite(Number(value)) ? Math.abs(Number(value)) / limit : undefined;
      const amount: CellObject = { ...style, ...cell, align: 'right', height: height(String(cell.value), 18) };
      // A formatted number wider than its cell displays as hashes in Excel.
      if (typeof amount.value === 'number' && String(value).replace(/(\.\d*?)0+$/, '$1').length > 17) {
        data.push([key, { ...style, value: String(value) + '  ' + unit + (detail ? '  ·  ' + detail : ''),
          columnSpan: 3, height: height(String(value) + unit + detail, 60) }, null, null]);
        continue;
      }
      data.push([key, amount, { ...style, value: unit, type: String, height: height(unit, 16) },
        bar === undefined ? { ...style, value: selected ? '' : detail, type: String, height: height(detail, 27) }
          : { ...style, value: bar, format: ';;;' }]);
      if (bar !== undefined && detail && !selected) {
        data.push([{ ...base, value: detail, type: String, columnSpan: 4, height: height(detail, 88),
          fontSize: 10, textColor: muted }, null, null, null]);
      }
    }
    if (limits.size) conditionalFormatting.push({
      cellRange: { from: { row: first, column: 4 }, to: { row: data.length, column: 4 } },
      dataBar: { color: teal, showValue: false },
    });
    data.push([{ value: '', height: 8 }]);
  }
  return { sheet: 'Report', data, showGridLines: false, conditionalFormatting,
    columns: [28, 23, 20, 33].map(width => ({ width })) };
}

// The writer exposes print scaling and fixed bar bounds through worksheet XML features.
const pageLayout: Feature<FileContent | string> = {
  files: { transform: { 'xl/worksheets/sheet{id}.xml': {
    transform(xml, options) {
      const sheet = xml.replace(/<worksheet [^>]+>/, '$&<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>');
      if (options.orientation === 'landscape') {
        return sheet.replace('<pageSetup ', '<pageSetup fitToWidth="1" fitToHeight="0" ');
      }
      // Values are scaled independently for each unit, with zero as the common baseline.
      return sheet.replaceAll('<cfvo type="min"/><cfvo type="max"/>',
        '<cfvo type="num" val="0"/><cfvo type="num" val="1"/>')
        .replace('</worksheet>', '<pageMargins left="0.5" right="0.5" top="0.5" bottom="0.5" header="0.2" footer="0.2"/>' +
          '<pageSetup paperSize="9" orientation="portrait" fitToWidth="1" fitToHeight="0"/></worksheet>');
    },
  } } },
};

export function workbook(report: Report, rows: (string | number)[][]) {
  return write([reportSheet(report), dataSheet(rows)], { fontFamily: 'Calibri', fontSize: 11, features: [pageLayout] }).toBlob();
}
