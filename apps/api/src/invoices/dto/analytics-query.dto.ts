import { BadRequestException } from '@nestjs/common';
import { IsIn, IsOptional, IsString, MaxLength } from 'class-validator';
import { clean } from '../mappers/verified-invoice';
import { InvoiceFilters } from './verified-query.dto';

const metrics = ['supplier-spend', 'monthly-spend', 'invoice-volume', 'product-prices'] as const;
const supportedCurrencies = new Set(Intl.supportedValuesOf('currency'));

export class AnalyticsQuery extends InvoiceFilters {
  @IsIn(metrics)
  metric!: typeof metrics[number];

  @IsOptional() @IsString() @MaxLength(1000)
  product?: string;

  @IsOptional() @IsString() @MaxLength(100)
  unit?: string;
}

export function validateFilters({ metric, ...filters }: AnalyticsQuery) {
  if (filters.from && filters.to && filters.from > filters.to) {
    throw new BadRequestException('Choose an end date on or after the start date.');
  }
  if (filters.currency && !supportedCurrencies.has(filters.currency)) {
    throw new BadRequestException('Choose a supported currency code.');
  }
  if (metric !== 'product-prices' && (filters.product !== undefined || filters.unit !== undefined)) {
    throw new BadRequestException('Product and unit filters apply only to product prices.');
  }
  for (const name of ['supplier', 'product', 'unit'] as const) {
    const value = filters[name];
    if (value === undefined) continue;
    if (!clean(value)) throw new BadRequestException('Remove empty filters.');
    filters[name] = clean(value);
  }
  return filters;
}
