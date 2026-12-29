import { BadRequestException, ConflictException, Injectable, NotFoundException } from '@nestjs/common';
import { IsInt, IsString, IsUUID, Matches, Max, MaxLength, Min, ValidateIf } from 'class-validator';
import { randomUUID } from 'node:crypto';
import type { WorkspaceSummary } from '../invoices/workspaces/workspace';
import { MysqlWorkspaces, WorkspaceRepository } from '../invoices/workspaces/workspace.repository';
import { ReleaseQuery } from './comparison.dto';
import { ComparisonService } from './comparison.service';
import { MarketData } from './market-data';
import { monthPattern } from './release';

export class SaveMarketReport extends ReleaseQuery {
  @IsString() @Matches(/\S/) @MaxLength(100)
  name!: string;

  @IsUUID('4')
  id!: string;

  @IsInt() @Min(1) @Max(999999999)
  revision!: number;

  @IsInt() @Min(0) @Max(999999999)
  rowId!: number;

  @Matches(/^[a-f0-9]{64}$/)
  version!: string;

  @ValidateIf((_, value) => value !== undefined) @Matches(monthPattern)
  end?: string;

  @ValidateIf((_, value) => value !== undefined) @Matches(monthPattern)
  selected?: string;
}

type Observation = Awaited<ReturnType<MarketData['observation']>>;
export type MarketReport = WorkspaceSummary & {
  snapshot: {
    result: Awaited<ReturnType<ComparisonService['view']>>;
    aluminium?: Observation;
    rate?: Awaited<ReturnType<MarketData['release']>>;
    trend: { month: string; value: string | null }[];
    selected?: string;
  };
};

export abstract class MarketReportRepository extends WorkspaceRepository<MarketReport> {}

@Injectable()
export class MysqlMarketReports extends MysqlWorkspaces<MarketReport> {
  protected readonly table = 'market_reports';
}

@Injectable()
export class MarketReportsService {
  constructor(private readonly reports: MarketReportRepository, private readonly comparisons: ComparisonService,
    private readonly market: MarketData) {}

  list(owner: string) {
    return this.reports.list(owner);
  }

  async open(owner: string, id: string) {
    const report = await this.reports.find(owner, id);
    if (!report) throw new NotFoundException('Saved market report unavailable.');
    return report;
  }

  async remove(owner: string, id: string) {
    if (!await this.reports.remove(owner, id)) throw new NotFoundException('Saved market report unavailable.');
  }

  async save(owner: string, input: SaveMarketReport) {
    const { revision, rowId, commodity, fx, end, selected } = input;
    const ref = { id: input.id.toLowerCase(), revision, rowId };
    const result = await this.comparisons.view(owner, ref, { commodity, fx });
    if (result.version !== input.version) {
      throw new ConflictException('The comparison changed. Refresh Market insights before saving.');
    }
    const snapshot: MarketReport['snapshot'] = { result, trend: [] };
    // The chart may be on a different month from the comparison, even for an incomplete row.
    if (commodity) {
      if (!end || !selected) throw new BadRequestException('Select the chart window and month.');
      const release = await this.market.observation(commodity, end);
      const { first, last } = release.coverage;
      if (release.series !== 'wb-aluminium' || end < first || end > last) {
        throw new BadRequestException('Choose a month within the aluminium release.');
      }
      const date = new Date(end + '-01T00:00:00Z');
      const months = Array.from({ length: 6 }, (_, i) =>
        new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() - 5 + i, 1)).toISOString().slice(0, 7))
        .filter(month => month >= first);
      if (!months.includes(selected)) throw new BadRequestException('Select a month in the chart window.');
      snapshot.aluminium = release;
      snapshot.selected = selected;
      snapshot.trend = await Promise.all(months.map(async month => {
        const point = month === end ? release : await this.market.observation(commodity, month);
        return { month, value: point.value };
      }));
    } else if (end || selected) {
      throw new BadRequestException('Choose a release for the chart.');
    }
    if (fx) {
      if (result.item.currency !== 'LKR') throw new BadRequestException('Only LKR purchases use an exchange rate.');
      const rate = await this.market.release(fx);
      if (rate.series !== 'cbsl-lkr-per-usd') throw new BadRequestException('Choose a CBSL release.');
      snapshot.rate = rate;
    }
    const report = { id: randomUUID(), savedAt: new Date().toISOString(), name: input.name.trim(), snapshot };
    await this.reports.insert(owner, report);
    return report;
  }
}
