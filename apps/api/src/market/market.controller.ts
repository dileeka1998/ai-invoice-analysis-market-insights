import { Controller, Get, Header, Param, UseGuards } from '@nestjs/common';
import { SessionGuard } from '../auth/guards/session.guard';
import { MarketData } from './market-data';

@Controller('market')
@UseGuards(SessionGuard)
export class MarketController {
  constructor(private readonly data: MarketData) {}

  @Get('series')
  @Header('Cache-Control', 'no-store')
  list() {
    return this.data.list();
  }

  @Get('snapshots/:id/:month')
  @Header('Cache-Control', 'no-store')
  observation(@Param('id') id: string, @Param('month') month: string) {
    return this.data.observation(id, month);
  }
}
