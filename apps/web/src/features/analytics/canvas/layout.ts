export const panelNames = {
  MonthlySpend: 'Monthly spending',
  SupplierSpend: 'Spending by supplier',
  InvoiceVolume: 'Invoice volume',
  UnitPrices: 'Unit prices',
} as const;

export type Panel = keyof typeof panelNames;
export type Layout = readonly Panel[];
export const defaultLayout: Layout = Object.keys(panelNames) as Panel[];

export const marketLayout = ['MarketComparison', 'MarketReference', 'MarketHistory'] as const;
export const canvasNames = {
  ...panelNames,
  MarketComparison: 'Purchase comparison',
  MarketReference: 'Aluminium benchmark',
  MarketHistory: 'Earlier purchases',
} as const;
export type CanvasPanel = keyof typeof canvasNames;

export function togglePanel(layout: Layout, panel: Panel): Layout {
  if (!layout.includes(panel)) return [...layout, panel];
  return layout.length === 1 ? layout : layout.filter(item => item !== panel);
}

export function movePanel(layout: Layout, panel: Panel, direction: -1 | 1): Layout {
  const index = layout.indexOf(panel);
  const next = index + direction;
  if (index < 0 || next < 0 || next >= layout.length) return layout;
  const updated = [...layout];
  [updated[index], updated[next]] = [updated[next], updated[index]];
  return updated;
}

// The program contains registered component names only. Data stays in React.
export function canvasProgram(layout: readonly CanvasPanel[]) {
  const market = layout.length === marketLayout.length && marketLayout.every((name, i) => layout[i] === name);
  if (!market && (!layout.length || new Set(layout).size !== layout.length ||
      layout.some(panel => !Object.hasOwn(panelNames, panel)))) {
    throw new Error('Invalid report layout.');
  }
  return 'root = AnalyticsCanvas([' + layout.map(panel => panel + '()').join(', ') + '])';
}
