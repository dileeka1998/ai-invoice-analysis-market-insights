import { EntitySchema } from 'typeorm';
import { User } from '../models/user';

export const userEntity = new EntitySchema<User>({
  name: 'User',
  tableName: 'users',
  columns: {
    id: { type: 'varchar', length: 36, primary: true },
    email: { type: 'varchar', length: 254, unique: true },
    name: { type: 'varchar', length: 100 },
    passwordHash: { name: 'password_hash', type: 'varchar', length: 200 },
  },
});
