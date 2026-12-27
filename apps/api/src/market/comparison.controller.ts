import { Body, Controller, Delete, Get, Header, HttpCode, Param, Put, Query, Req, UseGuards, ValidationPipe } from '@nestjs/common';
import { SessionGuard } from '../auth/guards/session.guard';
import { OriginGuard } from '../auth/guards/origin.guard';
import type { SignedInRequest } from '../auth/session/session';
import { AluminiumConfirmation, ReleaseQuery, RowParams } from './comparison.dto';
import { ComparisonService } from './comparison.service';

const strict = (expectedType: typeof RowParams | typeof AluminiumConfirmation | typeof ReleaseQuery) =>
  new ValidationPipe({ expectedType, transform: true, whitelist: true, forbidNonWhitelisted: true });

function reference(params: RowParams) {
  return { id: params.id.toLowerCase(), revision: Number(params.revision), rowId: Number(params.rowId) };
}

@Controller('market')
@UseGuards(SessionGuard)
export class ComparisonController {
  constructor(private readonly comparisons: ComparisonService) {}

  @Get('comparisons/:id/:revision/:rowId')
  @Header('Cache-Control', 'no-store')
  compare(@Req() request: SignedInRequest, @Param(strict(RowParams)) params: Readonly<RowParams>,
    @Query(strict(ReleaseQuery)) releases: Readonly<ReleaseQuery>) {
    return this.comparisons.compare(request.session.userId, reference(params), releases);
  }

  @Put('mappings/:id/:revision/:rowId')
  @UseGuards(OriginGuard)
  @Header('Cache-Control', 'no-store')
  confirm(@Req() request: SignedInRequest, @Param(strict(RowParams)) params: Readonly<RowParams>,
    @Body(strict(AluminiumConfirmation)) confirmation: Readonly<AluminiumConfirmation>) {
    return this.comparisons.change(request.session.userId, reference(params), confirmation);
  }

  @Delete('mappings/:id/:revision/:rowId')
  @UseGuards(OriginGuard)
  @HttpCode(204)
  async revoke(@Req() request: SignedInRequest, @Param(strict(RowParams)) params: Readonly<RowParams>) {
    await this.comparisons.change(request.session.userId, reference(params), null);
  }
}
