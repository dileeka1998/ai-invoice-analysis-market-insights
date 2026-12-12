import { DynamicModule, Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { userEntity } from './entities/user.entity';
import { MemoryUsersRepository } from './repositories/memory-users.repository';
import { MySqlUsersRepository } from './repositories/mysql-users.repository';
import { UsersRepository } from './repositories/users.repository';
import { UsersService } from './services/users.service';

@Module({})
export class UsersModule {
  static register(useMysql: boolean): DynamicModule {
    return {
      module: UsersModule,
      imports: useMysql ? [TypeOrmModule.forFeature([userEntity])] : [],
      providers: [
        UsersService,
        { provide: UsersRepository, useClass: useMysql ? MySqlUsersRepository : MemoryUsersRepository },
      ],
      exports: [UsersService],
    };
  }
}
