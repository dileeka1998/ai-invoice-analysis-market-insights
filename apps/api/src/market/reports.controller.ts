import { Body, Controller, Delete, Get, Header, HttpCode, Param, ParseUUIDPipe, Post, Req,
  StreamableFile, UseGuards, ValidationPipe } from '@nestjs/common';
import { OriginGuard } from '../auth/guards/origin.guard';
import { SessionGuard } from '../auth/guards/session.guard';
import type { SignedInRequest } from '../auth/session/session';
import { MarketReportsService, SaveMarketReport } from './reports.service';
import { renderMarketReport } from './report';

const body = new ValidationPipe({
  expectedType: SaveMarketReport, transform: true, whitelist: true, forbidNonWhitelisted: true,
});
const uuid = new ParseUUIDPipe({ version: '4' });

@Controller('market/reports')
@UseGuards(SessionGuard)
export class MarketReportsController {
  constructor(private readonly reports: MarketReportsService) {}

  @Get()
  @Header('Cache-Control', 'no-store')
  list(@Req() request: SignedInRequest) {
    return this.reports.list(request.session.userId);
  }

  @Post()
  @UseGuards(OriginGuard)
  @Header('Cache-Control', 'no-store')
  save(@Req() request: SignedInRequest, @Body(body) input: Readonly<SaveMarketReport>) {
    return this.reports.save(request.session.userId, input);
  }

  @Get(':id')
  @Header('Cache-Control', 'no-store')
  open(@Req() request: SignedInRequest, @Param('id', uuid) id: string) {
    return this.reports.open(request.session.userId, id);
  }

  @Get(':id/report')
  @Header('Cache-Control', 'no-store')
  @Header('X-Content-Type-Options', 'nosniff')
  async download(@Req() request: SignedInRequest, @Param('id', uuid) id: string) {
    const item = await this.reports.open(request.session.userId, id);
    return new StreamableFile(Buffer.from(renderMarketReport(item)), {
      type: 'text/html; charset=utf-8', disposition: 'attachment; filename="market-report-' + item.id + '.html"',
    });
  }

  @Delete(':id')
  @UseGuards(OriginGuard)
  @HttpCode(204)
  remove(@Req() request: SignedInRequest, @Param('id', uuid) id: string) {
    return this.reports.remove(request.session.userId, id);
  }
}
