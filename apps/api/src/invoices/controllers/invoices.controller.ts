import { Controller, Get, Header, Param, Req, UseGuards } from '@nestjs/common';
import { SessionGuard } from '../../auth/guards/session.guard';
import type { SignedInRequest } from '../../auth/session/session';
import { InvoicesService } from '../services/invoices.service';

@Controller('invoices')
@UseGuards(SessionGuard)
export class InvoicesController {
  constructor(private readonly invoices: InvoicesService) {}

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
