import { DynamicModule, Module } from '@nestjs/common';
import { AuthModule } from './auth/auth.module';
import { AppConfig } from './config';
import { DatabaseModule } from './database/database.module';
import { HealthController } from './health/health.controller';
import { InvoicesModule } from './invoices/invoices.module';
import { JobsModule } from './jobs/jobs.module';
import { MarketController } from './market/market.controller';
import { InvoiceReviewModule } from './review/invoice-review.module';
import { UsersModule } from './users/users.module';

@Module({})
export class AppModule {
  static register(config: AppConfig): DynamicModule {
    const useMysql = Boolean(config.database);
    const users = UsersModule.register(useMysql);
    const auth = AuthModule.register(config.publicOrigin, users);
    const invoices = InvoicesModule.register(useMysql, auth);

    return {
      module: AppModule,
      imports: [
        ...(config.database ? [DatabaseModule.register(config.database, config.demo)] : []),
        auth,
        invoices,
        JobsModule.register(useMysql, auth),
        InvoiceReviewModule.register(auth),
      ],
      controllers: [HealthController, MarketController],
    };
  }
}
