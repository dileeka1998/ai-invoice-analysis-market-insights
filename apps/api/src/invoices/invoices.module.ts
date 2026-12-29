import { DynamicModule, Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { MarketController } from '../market/market.controller';
import { MarketData } from '../market/market-data';
import { ComparisonController } from '../market/comparison.controller';
import { ComparisonService } from '../market/comparison.service';
import { MappingRepository } from '../market/mapping.repository';
import { MarketReportsController } from '../market/reports.controller';
import { MarketReportRepository, MarketReportsService, MysqlMarketReports } from '../market/reports.service';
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
      controllers: [InvoicesController, AnalyticsController, WorkspaceController, MarketController, ComparisonController,
        MarketReportsController],
      providers: [
        MarketData,
        MappingRepository,
        ComparisonService,
        MarketReportsService,
        { provide: MarketReportRepository, useClass: useMysql ? MysqlMarketReports : MemoryWorkspaces },
        AnalyticsService,
        InvoicesService,
        WorkspaceService,
        { provide: WorkspaceRepository, useClass: useMysql ? MysqlWorkspaces : MemoryWorkspaces },
        { provide: InvoicesRepository, useClass: useMysql ? MySqlInvoicesRepository : MemoryInvoicesRepository },
      ],
    };
  }
}
