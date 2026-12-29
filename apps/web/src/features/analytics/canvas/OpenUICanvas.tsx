import { createContext, useContext, useState } from 'react';
import type { ReactNode } from 'react';
import { createLibrary, defineComponent, Renderer } from '@openuidev/react-lang';
import { z } from 'zod/v4';
import { canvasNames, canvasProgram, type CanvasPanel } from './layout';
import type { CanvasProps } from './ReportCanvas';

const Reports = createContext<CanvasProps['panels'] | null>(null);

function report(name: CanvasPanel) {
  return defineComponent({
    name, description: canvasNames[name], props: z.object({}),
    component: function Report() {
      const panels = useContext(Reports);
      if (!panels) throw new Error('Missing report data.');
      return <>{panels[name]}</>;
    },
  });
}

const monthly = report('MonthlySpend');
const suppliers = report('SupplierSpend');
const volume = report('InvoiceVolume');
const prices = report('UnitPrices');
const comparison = report('MarketComparison');
const reference = report('MarketReference');
const history = report('MarketHistory');
const canvas = defineComponent({
  name: 'AnalyticsCanvas', description: 'Arrange verified invoice reports in the selected order.',
  props: z.object({ items: z.array(z.union([monthly.ref, suppliers.ref, volume.ref, prices.ref,
    comparison.ref, reference.ref, history.ref])) }),
  component: ({ props, renderNode }) =>
    <div className="dashboard-grid" data-renderer="openui">{renderNode(props.items)}</div>,
});
const library = createLibrary({ root: 'AnalyticsCanvas',
  components: [canvas, monthly, suppliers, volume, prices, comparison, reference, history] });

export default function OpenUICanvas({ layout, panels, fallback }: CanvasProps & { fallback: ReactNode }) {
  const [invalid, setInvalid] = useState(false);
  if (invalid) return fallback;
  return <Reports.Provider value={panels}>
    <Renderer library={library} response={canvasProgram(layout)} publishObservability={false}
      onError={errors => { if (errors.length) setInvalid(true); }} />
  </Reports.Provider>;
}
