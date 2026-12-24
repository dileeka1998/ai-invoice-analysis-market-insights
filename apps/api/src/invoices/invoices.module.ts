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

@Module({})
export class InvoicesModule {
  static register(useMysql: boolean, authModule: DynamicModule): DynamicModule {
    return {
      module: InvoicesModule,
      imports: useMysql ? [authModule, TypeOrmModule.forFeature([invoiceEntity])] : [authModule],
      controllers: [InvoicesController, AnalyticsController],
      providers: [
        AnalyticsService,
        InvoicesService,
        { provide: InvoicesRepository, useClass: useMysql ? MySqlInvoicesRepository : MemoryInvoicesRepository },
      ],
    };
  }
}
