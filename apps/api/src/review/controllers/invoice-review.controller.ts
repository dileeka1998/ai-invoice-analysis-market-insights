import { Body, Controller, Get, Header, HttpCode, Param, ParseUUIDPipe, Post, Put, Query, Req, StreamableFile, UseGuards } from '@nestjs/common';
import { OriginGuard } from '../../auth/guards/origin.guard';
import { SessionGuard } from '../../auth/guards/session.guard';
import type { SignedInRequest } from '../../auth/session/session';
import { ReviewRevisionDto, SaveReviewDto, VerifyReviewDto } from '../dto/save-review.dto';
import { InvoiceReviewService } from '../services/invoice-review.service';

@Controller('upload-jobs/:id/review')
@UseGuards(SessionGuard)
export class InvoiceReviewController {
  constructor(private readonly reviews: InvoiceReviewService) {}

  @Get()
  @Header('Cache-Control', 'no-store')
  read(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string) {
    return this.reviews.read(request.session.userId, id);
  }

  @Put()
  @Header('Cache-Control', 'no-store')
  @UseGuards(OriginGuard)
  save(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string,
    @Body() review: SaveReviewDto) {
    return this.reviews.save(request.session.userId, id, review);
  }

  @Post('verify')
  @HttpCode(200)
  @Header('Cache-Control', 'no-store')
  @UseGuards(OriginGuard)
  verify(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string,
    @Body() input: VerifyReviewDto) {
    return this.reviews.verify(request.session.userId, id, input.revision, input.allowUnresolvedCurrency,
      input.acknowledgeAnalysisWarnings);
  }

  @Post('reopen')
  @HttpCode(200)
  @Header('Cache-Control', 'no-store')
  @UseGuards(OriginGuard)
  reopen(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string,
    @Body() input: ReviewRevisionDto) {
    return this.reviews.reopen(request.session.userId, id, input.revision);
  }

  @Get('source-text')
  @Header('Cache-Control', 'no-store')
  sourceText(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string,
    @Query('page') page: unknown, @Query('region') region: unknown) {
    return this.reviews.sourceText(request.session.userId, id, page, region);
  }

  @Get('source')
  @Header('Cache-Control', 'no-store')
  @Header('X-Content-Type-Options', 'nosniff')
  async source(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string) {
    const source = await this.reviews.source(request.session.userId, id);
    return new StreamableFile(source.content, { type: source.mediaType, disposition: 'attachment' });
  }
}
