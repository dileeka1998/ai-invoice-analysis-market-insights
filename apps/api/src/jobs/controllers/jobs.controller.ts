import {
  Controller, Delete, Get, Header, Headers, HttpCode, Param, ParseUUIDPipe, Post, Query, Req, Res, UploadedFile,
  UseGuards, UseInterceptors,
} from '@nestjs/common';
import { FileInterceptor } from '@nestjs/platform-express';
import type { Response } from 'express';
import { OriginGuard } from '../../auth/guards/origin.guard';
import { SessionGuard } from '../../auth/guards/session.guard';
import type { SignedInRequest } from '../../auth/session/session';
import { JobPageDto } from '../dto/job-page.dto';
import { JobBriefService } from '../services/job-brief.service';
import { JobsService } from '../services/jobs.service';
import { MAX_UPLOAD_BYTES } from '../utils/upload-file';
import type { UploadedInvoice } from '../utils/upload-file';

@Controller('upload-jobs')
@UseGuards(SessionGuard)
export class JobsController {
  constructor(private readonly jobs: JobsService, private readonly briefs: JobBriefService) {}

  @Get()
  @Header('Cache-Control', 'no-store')
  list(@Req() request: SignedInRequest) {
    return this.jobs.list(request.session.userId);
  }

  @Get('page')
  @Header('Cache-Control', 'no-store')
  page(@Req() request: SignedInRequest, @Query() query: JobPageDto) {
    return this.jobs.page(request.session.userId, query);
  }

  @Get('pipelines')
  @Header('Cache-Control', 'no-store')
  pipelines() {
    return this.jobs.capabilities();
  }

  @Get(':id')
  @Header('Cache-Control', 'no-store')
  detail(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string) {
    return this.jobs.detail(request.session.userId, id);
  }

  @Delete(':id')
  @HttpCode(204)
  @Header('Cache-Control', 'no-store')
  @UseGuards(OriginGuard)
  remove(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string) {
    return this.jobs.remove(request.session.userId, id);
  }

  @Get(':id/extraction')
  @Header('Cache-Control', 'no-store')
  extraction(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string) {
    return this.jobs.extraction(request.session.userId, id);
  }

  @Post()
  @UseGuards(OriginGuard)
  @UseInterceptors(FileInterceptor('file', { limits: { fileSize: MAX_UPLOAD_BYTES + 1, files: 1, fields: 0, parts: 2 } }))
  @Header('Cache-Control', 'no-store')
  async upload(
    @Req() request: SignedInRequest,
    @Headers('idempotency-key') rawKey: string | undefined,
    @Headers('x-extraction-pipeline') pipeline: string | undefined,
    @Headers('x-compare-methods') compare: string | undefined,
    @UploadedFile() file: UploadedInvoice | undefined,
    @Res({ passthrough: true }) response: Response,
  ) {
    const key = await new ParseUUIDPipe({ version: '4' }).transform(rawKey ?? '', { type: 'custom' });
    const { job, created } = await this.jobs.enqueue(request.session.userId, key.toLowerCase(), file, pipeline, compare);
    response.status(created ? 201 : 200);
    return job;
  }

  @Post(':id/brief')
  @HttpCode(200)
  @UseGuards(OriginGuard)
  @Header('Cache-Control', 'no-store')
  async brief(@Req() request: SignedInRequest, @Param('id', new ParseUUIDPipe({ version: '4' })) id: string) {
    return this.briefs.compose(await this.jobs.detail(request.session.userId, id));
  }
}
