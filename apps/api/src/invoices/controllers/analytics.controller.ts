import { Controller, Get, Header, Query, Req, UseGuards, ValidationPipe } from '@nestjs/common';
import { SessionGuard } from '../../auth/guards/session.guard';
import type { SignedInRequest } from '../../auth/session/session';
import { AnalyticsQuery } from '../dto/analytics-query.dto';
import { InvoiceFilters } from '../dto/verified-query.dto';
import { AnalyticsService } from '../services/analytics.service';

// Reject unsupported filters instead of silently broadening an analysis.
const strictQuery = (expectedType: typeof InvoiceFilters) => new ValidationPipe({
  expectedType, transform: true, whitelist: true, forbidNonWhitelisted: true,
});

@Controller('analytics')
@UseGuards(SessionGuard)
export class AnalyticsController {
  constructor(private readonly analytics: AnalyticsService) {}

  @Get()
  @Header('Cache-Control', 'no-store')
  report(@Req() request: SignedInRequest, @Query(strictQuery(AnalyticsQuery)) query: Readonly<AnalyticsQuery>) {
    return this.analytics.report(request.session.userId, query);
  }

  @Get('dashboard')
  @Header('Cache-Control', 'no-store')
  dashboard(@Req() request: SignedInRequest, @Query(strictQuery(InvoiceFilters)) query: Readonly<InvoiceFilters>) {
    return this.analytics.dashboard(request.session.userId, query);
  }
}
