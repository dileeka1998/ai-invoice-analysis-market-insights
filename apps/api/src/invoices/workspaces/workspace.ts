import { Type } from 'class-transformer';
import { ArrayMaxSize, ArrayNotEmpty, ArrayUnique, IsArray, IsBoolean, IsIn, IsObject, IsString,
  Matches, MaxLength, ValidateNested } from 'class-validator';
import type { AnalyticsService } from '../services/analytics.service';
import { InvoiceFilters } from '../dto/verified-query.dto';

export const panelNames = {
  MonthlySpend: 'Monthly spending',
  SupplierSpend: 'Spending by supplier',
  InvoiceVolume: 'Invoice volume',
  UnitPrices: 'Unit prices',
};

export class SaveWorkspace {
  @IsString() @Matches(/\S/) @MaxLength(100)
  name!: string;

  @IsObject() @ValidateNested() @Type(() => InvoiceFilters)
  filters!: InvoiceFilters;

  @IsArray() @ArrayNotEmpty() @ArrayMaxSize(4) @ArrayUnique() @IsIn(Object.keys(panelNames), { each: true })
  layout!: (keyof typeof panelNames)[];

  @IsBoolean()
  table!: boolean;

  @IsString() @MaxLength(16000)
  series!: string;

  @Matches(/^[0-9a-f]{64}$/)
  version!: string;
}

export type Dashboard = Awaited<ReturnType<AnalyticsService['dashboard']>>;
export type WorkspaceSummary = { id: string; name: string; savedAt: string };
export type Workspace = WorkspaceSummary & {
  snapshot: Pick<SaveWorkspace, 'filters' | 'layout' | 'table' | 'series'> & { data: Dashboard };
};

export function seriesKey(price: Dashboard['prices'][number]) {
  return JSON.stringify([price.product, price.supplier, price.unit, price.currency]);
}
