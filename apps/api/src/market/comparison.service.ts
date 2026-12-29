import { BadRequestException, ConflictException, Injectable, NotFoundException } from '@nestjs/common';
import { createHash } from 'node:crypto';
import { normalizedRows, project } from '../invoices/mappers/verified-invoice';
import type { VerifiedSource } from '../invoices/models/verified-invoice';
import { InvoicesRepository } from '../invoices/repositories/invoices.repository';
import { scaled } from '../invoices/services/spending';
import type { AluminiumConfirmation, ReleaseQuery, RowRef } from './comparison.dto';
import { MappingRepository } from './mapping.repository';
import { MarketData } from './market-data';
import { comparePrice, massUnit } from './price-comparison';

function purchases(record: VerifiedSource) {
  const reviewed = project(record);
  const { id, revision, supplier, issuedOn } = reviewed.invoice;
  return normalizedRows(reviewed).map(row => ({
    source: { id, revision, rowId: row.id }, filename: record.filename, supplier, issuedOn, description: row.description,
    unit: row.unit, unitPrice: row.unitPrice, currency: record.snapshot.currencyUnresolved ? null : row.currency,
    quantity: row.quantity, amount: row.amount,
  }));
}

type Purchase = ReturnType<typeof purchases>[number];

function target(records: VerifiedSource[], ref: RowRef) {
  const record = records.find(item => item.id === ref.id);
  if (!record || record.snapshot.status !== 'verified') throw new NotFoundException('Verified invoice unavailable.');
  if (record.revision !== ref.revision) throw new ConflictException('Review changed. Reload the verified invoice.');
  const rows = purchases(record).filter(item => item.source.rowId === ref.rowId);
  if (rows.length !== 1) throw new NotFoundException('Verified line item unavailable.');
  return rows[0];
}

const required = ['supplier', 'issuedOn', 'description', 'unit', 'currency', 'unitPrice'] as const;

function purchaseIssue(item: Purchase) {
  if (required.some(field => !item[field])) return 'incomplete-purchase';
  if (scaled(item.unitPrice!) <= 0n || (item.quantity && scaled(item.quantity) <= 0n)
      || (item.amount && scaled(item.amount) <= 0n)) return 'nonpositive-purchase';
}

function matchingIssue(item: Purchase, confirmation?: AluminiumConfirmation) {
  const issue = purchaseIssue(item);
  if (issue) return issue;
  const text = item.description!;
  // Require positive product evidence in the reviewed row as well as a human decision.
  if (!/\balumini?um\b/i.test(text) || !/\bingots?\b/i.test(text)
      || /\b(alloy|alloyed|scrap|recycled|secondary|sheet|frame|extrusion|foil|powder|billet|mou?ld|tool)s?\b/i.test(text)) {
    return 'unsupported-product';
  }
  if (confirmation && (confirmation.product !== 'primary-unalloyed-aluminium-ingot'
      || confirmation.marketComparable !== true || confirmation.priceBasisComparable !== true
      || !Number.isFinite(confirmation.purityPercent) || confirmation.purityPercent < 99.7
      || confirmation.purityPercent > 100 || !confirmation.evidence?.trim())) return 'invalid-confirmation';
  for (const match of text.matchAll(/(\d+(?:[.,]\d+)?)\s*%/g)) {
    const purity = Number(match[1].replace(',', '.'));
    if (purity < 99.7 || purity > 100 || (confirmation && purity !== confirmation.purityPercent)) {
      return 'incompatible-grade';
    }
  }
  if (!massUnit(item.unit!)) return 'unsupported-unit';
  if (item.currency !== 'USD' && item.currency !== 'LKR') return 'unsupported-currency';
  if (item.issuedOn! < '2005-01-01') return 'incompatible-price-basis';
}

// Earlier rows are evidence for review, never a substitute price for a gap.
function priorPurchases(records: VerifiedSource[], item: Purchase) {
  return records.filter(r => r.id !== item.source.id && r.snapshot.status === 'verified')
    .flatMap(purchases)
    .filter(p => !purchaseIssue(p) && p.issuedOn! < item.issuedOn! && p.description === item.description
      && p.currency === item.currency && p.unit === item.unit)
    .sort((a, b) => b.issuedOn!.localeCompare(a.issuedOn!) || a.source.id.localeCompare(b.source.id)
      || a.source.rowId - b.source.rowId);
}

@Injectable()
export class ComparisonService {
  constructor(private readonly invoices: InvoicesRepository, private readonly mappings: MappingRepository,
    private readonly market: MarketData) {}

  async change(owner: string, ref: RowRef, confirmation: AluminiumConfirmation | null) {
    const records = await this.invoices.verified(owner, { id: ref.id, includeLineItems: true });
    const item = target(records, ref);
    if (confirmation) {
      const reason = matchingIssue(item, confirmation);
      if (reason) throw new BadRequestException('Cannot confirm this row: ' + reason);
    }
    return this.mappings.change(owner, ref, confirmation);
  }

  async view(owner: string, ref: RowRef, releases: ReleaseQuery) {
    const result = await this.compare(owner, ref, releases);
    const version = createHash('sha256')
      .update(JSON.stringify([releases.commodity, releases.fx, result])).digest('hex');
    return { ...result, version };
  }

  async compare(owner: string, ref: RowRef, releases: ReleaseQuery) {
    const records = await this.invoices.verified(owner, { id: ref.id, includeLineItems: true });
    const item = target(records, ref);
    const mapping = await this.mappings.find(owner, ref);
    const month = item.issuedOn?.slice(0, 7) ?? null;
    const context = { item, month, mapping, missingFields: required.filter(field => !item[field]) };
    const fallback = async (reason: string) => {
      const history = purchaseIssue(item) ? [] :
        priorPurchases(await this.invoices.verified(owner, { includeLineItems: true }), item);
      return { ...context, status: history.length ? 'internal-history' : 'unavailable', reason,
        history, comparison: null };
    };

    const issue = matchingIssue(item, mapping?.confirmation);
    if (issue) return fallback(issue);
    if (!mapping) return fallback('confirmation-required');
    if (!releases.commodity) return fallback('commodity-snapshot-required');
    const commodity = await this.market.observation(releases.commodity, month!);
    if (commodity.series !== 'wb-aluminium' || commodity.unit !== 'metric tonne'
        || commodity.currency !== 'USD' || commodity.frequency !== 'monthly') {
      throw new BadRequestException('Choose a monthly aluminium snapshot in USD per metric tonne.');
    }
    if (!commodity.value) return { ...await fallback('commodity-month-missing'), commodity };
    let fx = null;
    if (item.currency === 'LKR') {
      if (!releases.fx) return { ...await fallback('fx-snapshot-required'), commodity };
      fx = await this.market.observation(releases.fx, month!);
      if (fx.series !== 'cbsl-lkr-per-usd' || fx.unit !== 'USD' || fx.currency !== 'LKR' || fx.frequency !== 'monthly') {
        throw new BadRequestException('Choose a CBSL monthly average in LKR per USD.');
      }
      if (!fx.value) return { ...await fallback('fx-month-missing'), commodity, fx };
    } else if (releases.fx) {
      throw new BadRequestException('A USD purchase needs no exchange rate.');
    }
    return { ...context, status: 'matched', commodity, fx,
      comparison: comparePrice(item.unitPrice!, massUnit(item.unit!)!, commodity.value, fx?.value ?? undefined),
      interpretation: 'Monthly reference only. A difference does not establish overcharging or savings.' };
  }
}
