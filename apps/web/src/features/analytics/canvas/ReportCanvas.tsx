import { Component, Fragment, lazy, Suspense } from 'react';
import type { ReactNode } from 'react';
import type { CanvasPanel, Layout, marketLayout, Panel } from './layout';

const OpenUICanvas = lazy(() => import('./OpenUICanvas'));

export type CanvasProps = (
  | { layout: Layout; panels: Record<Panel, ReactNode> }
  | { layout: typeof marketLayout; panels: Record<typeof marketLayout[number], ReactNode> }
) & { panels: Partial<Record<CanvasPanel, ReactNode>> };

function StandardCanvas({ layout, panels }: CanvasProps) {
  return <div className="dashboard-grid" data-renderer="standard">
    {layout.map(panel => <Fragment key={panel}>{panels[panel]}</Fragment>)}
  </div>;
}

class CanvasBoundary extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

export function ReportCanvas(props: CanvasProps) {
  const fallback = <StandardCanvas {...props} />;
  return <CanvasBoundary fallback={fallback}>
    <Suspense fallback={fallback}><OpenUICanvas {...props} fallback={fallback} /></Suspense>
  </CanvasBoundary>;
}
