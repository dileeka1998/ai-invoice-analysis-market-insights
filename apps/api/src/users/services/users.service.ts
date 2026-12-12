import { Injectable } from '@nestjs/common';
import { toPublicUser } from '../mappers/user.mapper';
import { UsersRepository } from '../repositories/users.repository';

@Injectable()
export class UsersService {
  constructor(private readonly users: UsersRepository) {}

  findByEmail(email: string) {
    return this.users.findByEmail(email);
  }

  async findPublicById(id: string) {
    const user = await this.users.findById(id);
    return user ? toPublicUser(user) : null;
  }
}
