import { DynamicModule, Module } from '@nestjs/common';
import { InvoiceReviewController } from './controllers/invoice-review.controller';
import { InvoiceReviewRepository } from './repositories/invoice-review.repository';
import { InvoiceReviewService } from './services/invoice-review.service';

@Module({})
export class InvoiceReviewModule {
  static register(auth: DynamicModule): DynamicModule {
    return {
      module: InvoiceReviewModule,
      imports: [auth],
      controllers: [InvoiceReviewController],
      providers: [InvoiceReviewService, InvoiceReviewRepository],
    };
  }
}
