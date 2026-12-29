import { request, requestResponse } from '../../../shared/api/client';
import { seriesKey, type Dashboard, type DashboardFilters, type Price } from './dashboard';
import type { Layout } from '../canvas/layout';
import type { ReportFormat } from '../exports/report';

export interface WorkspaceSummary {
  id: string;
  name: string;
  savedAt: string;
}

export interface ViewSettings {
  layout: Layout;
  series: string;
  table: boolean;
  filters: Partial<DashboardFilters>;
}

export interface SavedWorkspace extends WorkspaceSummary {
  snapshot: ViewSettings & { data: Dashboard };
}

const path = 'analytics/workspaces';

export function snapshotSeries(layout: Layout, selected: string, prices: Price[] = []) {
  if (!selected || !prices.length) return '';
  // A visible stale selection needs review. A hidden one can use the current default.
  if (layout.includes('UnitPrices') || prices.some(price => seriesKey(price) === selected)) return selected;
  return '';
}

export function listWorkspaces(signal: AbortSignal) {
  return request<WorkspaceSummary[]>(path, { signal });
}

export function saveWorkspace(name: string, settings: ViewSettings, version: string) {
  const filters = Object.fromEntries(Object.entries(settings.filters).filter(([, value]) => value));
  return request<SavedWorkspace>(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, ...settings, filters, version }),
  });
}

export function openWorkspace(id: string) {
  return request<SavedWorkspace>(path + '/' + encodeURIComponent(id));
}

export function removeWorkspace(id: string) {
  return request<void>(path + '/' + encodeURIComponent(id), { method: 'DELETE' });
}

export async function downloadReport(id: string, format: ReportFormat) {
  return downloadFile(path, id, 'invoice-report-', format, async () => {
    const { analyticsReport } = await import('../exports/report');
    return analyticsReport(await openWorkspace(id));
  });
}

export async function downloadFile(endpoint: string, id: string, prefix: string, format: ReportFormat,
  load: () => Promise<import('../exports/report').Report>) {
  const blob = format === 'html'
    ? await (await requestResponse(endpoint + '/' + encodeURIComponent(id) + '/report')).blob()
    : await (await import('../exports/files')).createFile(await load(), format);
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = prefix + id + '.' + format;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 30000);
}
