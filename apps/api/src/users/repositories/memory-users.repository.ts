import { demoUsers } from '../fixtures/demo-users';
import { UsersRepository } from './users.repository';

export class MemoryUsersRepository extends UsersRepository {
  private readonly users = demoUsers();

  async findByEmail(email: string) {
    return this.users.find(user => user.email === email) ?? null;
  }

  async findById(id: string) {
    return this.users.find(user => user.id === id) ?? null;
  }
}
