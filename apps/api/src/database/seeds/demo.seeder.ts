import { Injectable, OnModuleInit } from '@nestjs/common';
import { DataSource } from 'typeorm';
import { invoiceEntity } from '../../invoices/entities/invoice.entity';
import { demoInvoices } from '../../invoices/fixtures/demo-invoices';
import { userEntity } from '../../users/entities/user.entity';
import { demoUsers } from '../../users/fixtures/demo-users';

@Injectable()
export class DemoSeeder implements OnModuleInit {
  constructor(private readonly dataSource: DataSource) {}

  async onModuleInit(): Promise<void> {
    await this.dataSource.transaction(async manager => {
      const users = manager.getRepository(userEntity);
      const invoices = manager.getRepository(invoiceEntity);
      for (const user of demoUsers()) {
        if (!await users.existsBy({ id: user.id })) await users.insert(user);
      }
      for (const invoice of demoInvoices) {
        if (!await invoices.existsBy({ id: invoice.id })) await invoices.insert(invoice);
      }
    });
  }
}
