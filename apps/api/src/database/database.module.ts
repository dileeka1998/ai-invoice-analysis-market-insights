import { DynamicModule, Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { DatabaseConfig } from '../config';
import { invoiceEntity } from '../invoices/entities/invoice.entity';
import { uploadJobEntity } from '../jobs/entities/upload-job.entity';
import { userEntity } from '../users/entities/user.entity';
import { ExtractionMethods1765584000004 } from './migrations/extraction-methods.migration';
import { ExtractedInvoices1765584000002 } from './migrations/extracted-invoices.migration';
import { InitialWorkspace1765584000000 } from './migrations/initial-workspace.migration';
import { InvoiceReviewRevisions1765584000003 } from './migrations/invoice-review-revisions.migration';
import { UploadJobs1765584000001 } from './migrations/upload-jobs.migration';
import { DemoSeeder } from './seeds/demo.seeder';
import { AnalyticsWorkspaces1765584000005 } from './migrations/analytics-workspaces.migration';
import { MarketData1765584000006 } from './migrations/market-data.migration';
import { ProductMappings1765584000007 } from './migrations/product-mappings.migration';
import { MarketReports1765584000008 } from './migrations/market-reports.migration';

@Module({})
export class DatabaseModule {
  static register(config: DatabaseConfig, demo: boolean): DynamicModule {
    return {
      module: DatabaseModule,
      imports: [TypeOrmModule.forRoot({
        type: 'mysql',
        host: config.host,
        port: config.port,
        username: config.username,
        password: config.password,
        database: config.database,
        extra: { allowPublicKeyRetrieval: config.allowPublicKeyRetrieval },
        charset: 'utf8mb4',
        timezone: 'Z',
        entities: [userEntity, invoiceEntity, uploadJobEntity],
        migrations: [InitialWorkspace1765584000000, UploadJobs1765584000001, ExtractedInvoices1765584000002,
          InvoiceReviewRevisions1765584000003, ExtractionMethods1765584000004, AnalyticsWorkspaces1765584000005,
          MarketData1765584000006, ProductMappings1765584000007, MarketReports1765584000008],
        migrationsRun: true,
        migrationsTransactionMode: 'none',
        synchronize: false,
        retryAttempts: 3,
        retryDelay: 1000,
      })],
      providers: demo ? [DemoSeeder] : [],
    };
  }
}
