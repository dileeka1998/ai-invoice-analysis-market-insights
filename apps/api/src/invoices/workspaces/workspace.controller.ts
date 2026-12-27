import { Body, Controller, Delete, Get, Header, HttpCode, Param, ParseUUIDPipe, Post, Req,
  StreamableFile, UseGuards, ValidationPipe } from '@nestjs/common';
import { OriginGuard } from '../../auth/guards/origin.guard';
import { SessionGuard } from '../../auth/guards/session.guard';
import type { SignedInRequest } from '../../auth/session/session';
import { SaveWorkspace } from './workspace';
import { WorkspaceService } from './workspace.service';
import { renderReport } from './report';

const strictBody = new ValidationPipe({
  expectedType: SaveWorkspace, transform: true, whitelist: true, forbidNonWhitelisted: true,
});
const uuid = new ParseUUIDPipe({ version: '4' });

@Controller('analytics/workspaces')
@UseGuards(SessionGuard)
export class WorkspaceController {
  constructor(private readonly workspaces: WorkspaceService) {}

  @Get()
  @Header('Cache-Control', 'no-store')
  list(@Req() request: SignedInRequest) {
    return this.workspaces.list(request.session.userId);
  }

  @Post()
  @UseGuards(OriginGuard)
  @Header('Cache-Control', 'no-store')
  save(@Req() request: SignedInRequest, @Body(strictBody) body: Readonly<SaveWorkspace>) {
    return this.workspaces.save(request.session.userId, body);
  }

  @Get(':id')
  @Header('Cache-Control', 'no-store')
  open(@Req() request: SignedInRequest, @Param('id', uuid) id: string) {
    return this.workspaces.open(request.session.userId, id);
  }

  @Get(':id/report')
  @Header('Cache-Control', 'no-store')
  @Header('X-Content-Type-Options', 'nosniff')
  async report(@Req() request: SignedInRequest, @Param('id', uuid) id: string) {
    const item = await this.workspaces.open(request.session.userId, id);
    return new StreamableFile(Buffer.from(renderReport(item)), {
      type: 'text/html; charset=utf-8',
      disposition: 'attachment; filename="invoice-report-' + item.id + '.html"',
    });
  }

  @Delete(':id')
  @UseGuards(OriginGuard)
  @HttpCode(204)
  remove(@Req() request: SignedInRequest, @Param('id', uuid) id: string) {
    return this.workspaces.remove(request.session.userId, id);
  }
}
