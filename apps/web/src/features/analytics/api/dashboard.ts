import { request } from '../../../shared/api/client';

export const initialFilters = { supplier: '', currency: '', from: '', to: '' };
export type DashboardFilters = typeof initialFilters;

export interface Contribution {
  id: string;
  revision: number;
  rowId?: number;
}

export interface Price {
  sources: (Contribution & { rowId: number })[];
  issuedOn: string;
  product: string;
  unit: string;
  supplier: string;
  currency: string;
  unitPrice: string;
}

export function seriesKey(price: Price) {
  return JSON.stringify([price.product, price.supplier, price.unit, price.currency]);
}

interface Spending {
  sources: Contribution[];
  currency: string;
  total: string;
  label: string;
  count: number;
}

export interface Exclusions {
  count: number;
  reasons: Record<string, number>;
}

export interface Dashboard {
  version: string;
  suppliers: string[];
  currencies: string[];
  verified: number;
  totals: { currency: string; total: string; sources: Contribution[] }[];
  monthly: Spending[];
  bySupplier: Spending[];
  volume: { month: string; count: number; sources: Contribution[] }[];
  prices: Price[];
  excluded: { spending: Exclusions; prices: Exclusions };
}

export function getDashboard(filters: DashboardFilters, signal: AbortSignal) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
  return request<Dashboard>('analytics/dashboard?' + params, { signal });
}
