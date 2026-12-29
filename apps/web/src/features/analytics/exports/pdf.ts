import pdfMake from 'pdfmake/build/pdfmake';
import fonts from 'pdfmake/build/vfs_fonts';
import type { Content, TableCell } from 'pdfmake/interfaces';
import type { Report } from './report';
import { observationLabel } from '../market/market';

pdfMake.addVirtualFileSystem(fonts);

function wrap(value: string | number) {
  return String(value).replace(/\S{32}/gu, '$&\u200b');
}

export function pdf(report: Report) {
  const teal = '#006955';
  const sections: Content[] = report.sections.map(section => {
    // Keep each currency on its own scale. Only bar lengths use floating point.
    const limits = new Map<string, number>();
    if (section.bars) for (const [, value, unit = ''] of section.rows) {
      if (Number.isFinite(Number(value))) limits.set(unit, Math.max(limits.get(unit) ?? 0, Math.abs(Number(value))));
    }
    function display(value: string | number, unit = ''): Content {
      const numeric = typeof value === 'string' && /^-?\d+(\.\d+)?$/.test(value);
      const label = unit && numeric ? observationLabel(value, '') : wrap(value);
      const amount = { text: label + (unit ? '  ' + wrap(unit) : '') };
      const limit = limits.get(unit);
      if (!limit || !Number.isFinite(Number(value)) || Number(value) === 0) return amount;
      return { columns: [amount, { width: 125, canvas: [
        { type: 'rect', x: 0, y: 3, w: 125, h: 5, color: '#E5F3EF' },
        { type: 'rect', x: 0, y: 3, w: Math.abs(Number(value)) / limit * 125, h: 5,
          color: Number(value) < 0 ? '#A44927' : teal },
      ] }] };
    }
    return {
      margin: [0, 10, 0, 0],
      table: {
        widths: [140, '*'], headerRows: 1, keepWithHeaderRows: 1,
        body: [
          [{ text: section.title, bold: true, colSpan: 2, fillColor: '#E5F3EF', color: teal, fontSize: 11 }, ''],
          ...section.rows.map(([label, value, unit, detail]): TableCell[] => [
            { text: wrap(label), bold: true, color: '#385766' },
            { stack: [display(value, unit),
              ...(detail ? [{ text: wrap(detail), fontSize: 8, color: '#496370' }] : [])] },
          ]),
        ],
      },
      layout: {
        hLineWidth: () => 0.5, vLineWidth: () => 0, hLineColor: () => '#DCE7E8',
        paddingTop: () => 3, paddingBottom: () => 3, paddingLeft: () => 8, paddingRight: () => 8,
      },
    };
  });
  return pdfMake.createPdf({
    info: { title: report.name, subject: report.title },
    pageSize: 'A4', pageMargins: [38, 35, 38, 40],
    defaultStyle: { fontSize: 10, color: '#123341', lineHeight: 1.1 },
    content: [
      { text: report.title.toUpperCase() + '   /   PRIVATE SNAPSHOT', color: teal, bold: true, fontSize: 9 },
      { text: wrap(report.name), margin: [0, 6, 0, 4], fontSize: 21, bold: true },
      { text: 'Saved ' + new Date(report.savedAt).toLocaleString('en-GB', {
        dateStyle: 'medium', timeStyle: 'medium', timeZone: 'UTC',
      }) + ' UTC', color: '#496370' },
      ...sections,
    ],
    footer: (page, total) => ({
      margin: [38, 14, 38, 0], fontSize: 8, color: '#496370',
      columns: [{ text: 'Report ' + report.id }, { text: page + ' / ' + total, alignment: 'right' }],
    }),
  }).getBlob();
}
