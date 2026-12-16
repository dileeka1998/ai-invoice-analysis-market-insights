import { Controller, Get, Header, Param, ParseUUIDPipe, Query, Req, UseGuards } from '@nestjs/common';
import { VerifiedQuery } from '../dto/verified-query.dto';
import { SessionGuard } from '../../auth/guards/session.guard';
import type { SignedInRequest } from '../../auth/session/session';
import { InvoicesService } from '../services/invoices.service';

@Controller('invoices')
@UseGuards(SessionGuard)
export class InvoicesController {
  constructor(private readonly invoices: InvoicesService) {}

  @Get('verified')
  @Header('Cache-Control', 'no-store')
  verified(@Req() request: SignedInRequest, @Query() query: VerifiedQuery) {
    return this.invoices.verified(request.session.userId, query);
  }

  @Get('verified/:id')
  @Header('Cache-Control', 'no-store')
  verifiedDetail(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string) {
    return this.invoices.verifiedDetail(request.session.userId, id);
  }

  @Get()
  @Header('Cache-Control', 'no-store')
  list(@Req() request: SignedInRequest) {
    return this.invoices.list(request.session.userId);
  }

  @Get(':id')
  @Header('Cache-Control', 'no-store')
  detail(@Req() request: SignedInRequest, @Param('id') id: string) {
    return this.invoices.detail(request.session.userId, id);
  }
}
