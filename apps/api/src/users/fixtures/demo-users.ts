import { hashPassword } from '../../common/utils/password';
import { User } from '../models/user';

export function demoUsers(): User[] {
  return [
    { id: 'alice', email: 'alice@example.test', name: 'Alice Morgan', passwordHash: hashPassword('Invoice-Alice-2026!') },
    { id: 'bob', email: 'bob@example.test', name: 'Bob Silva', passwordHash: hashPassword('Invoice-Bob-2026!') },
  ];
}
