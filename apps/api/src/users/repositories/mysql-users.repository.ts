import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { userEntity } from '../entities/user.entity';
import { User } from '../models/user';
import { UsersRepository } from './users.repository';

@Injectable()
export class MySqlUsersRepository extends UsersRepository {
  constructor(@InjectRepository(userEntity) private readonly users: Repository<User>) { super(); }

  findByEmail(email: string) {
    return this.users.findOneBy({ email });
  }

  findById(id: string) {
    return this.users.findOneBy({ id });
  }
}
