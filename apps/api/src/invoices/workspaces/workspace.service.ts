import { BadRequestException, ConflictException, Injectable, NotFoundException } from '@nestjs/common';
import { randomUUID } from 'node:crypto';
import { AnalyticsService } from '../services/analytics.service';
import { validateFilters } from '../dto/analytics-query.dto';
import { WorkspaceRepository } from './workspace.repository';
import { seriesKey } from './workspace';
import type { SaveWorkspace, Workspace } from './workspace';

@Injectable()
export class WorkspaceService {
  constructor(private readonly repository: WorkspaceRepository, private readonly analytics: AnalyticsService) {}

  list(owner: string) {
    return this.repository.list(owner);
  }

  async save(owner: string, input: SaveWorkspace) {
    const filters = validateFilters({ ...input.filters, metric: 'supplier-spend' });
    const data = await this.analytics.dashboard(owner, filters);
    if (input.version !== data.version) {
      throw new ConflictException('The verified data changed. Refresh analytics and review the results before saving.');
    }
    // Preserve the visible default series too, even if new products appear later.
    const series = input.series || (data.prices.length ? seriesKey(data.prices[0]) : '');
    if (series && !data.prices.some(price => seriesKey(price) === series)) {
      throw new BadRequestException('Select an available price series or clear the filters before saving.');
    }
    const item: Workspace = {
      id: randomUUID(), name: input.name.trim(), savedAt: new Date().toISOString(),
      snapshot: { filters, layout: input.layout, table: input.table, series, data },
    };
    await this.repository.insert(owner, item);
    return item;
  }

  async open(owner: string, id: string) {
    const item = await this.repository.find(owner, id);
    if (!item) throw new NotFoundException('Saved workspace unavailable.');
    return item;
  }

  async remove(owner: string, id: string) {
    if (!await this.repository.remove(owner, id)) throw new NotFoundException('Saved workspace unavailable.');
  }
}
