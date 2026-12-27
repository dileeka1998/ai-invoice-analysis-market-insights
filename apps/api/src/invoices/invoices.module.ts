import { DynamicModule, Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { AnalyticsController } from './controllers/analytics.controller';
import { AnalyticsService } from './services/analytics.service';
import { InvoicesController } from './controllers/invoices.controller';
import { invoiceEntity } from './entities/invoice.entity';
import { InvoicesRepository } from './repositories/invoices.repository';
import { MemoryInvoicesRepository } from './repositories/memory-invoices.repository';
import { MySqlInvoicesRepository } from './repositories/mysql-invoices.repository';
import { InvoicesService } from './services/invoices.service';
import { WorkspaceController } from './workspaces/workspace.controller';
import { WorkspaceService } from './workspaces/workspace.service';
import { MemoryWorkspaces, MysqlWorkspaces, WorkspaceRepository } from './workspaces/workspace.repository';

@Module({})
export class InvoicesModule {
  static register(useMysql: boolean, authModule: DynamicModule): DynamicModule {
    return {
      module: InvoicesModule,
      imports: useMysql ? [authModule, TypeOrmModule.forFeature([invoiceEntity])] : [authModule],
      controllers: [InvoicesController, AnalyticsController, WorkspaceController],
      providers: [
        AnalyticsService,
        InvoicesService,
        WorkspaceService,
        { provide: WorkspaceRepository, useClass: useMysql ? MysqlWorkspaces : MemoryWorkspaces },
        { provide: InvoicesRepository, useClass: useMysql ? MySqlInvoicesRepository : MemoryInvoicesRepository },
      ],
    };
  }
}
