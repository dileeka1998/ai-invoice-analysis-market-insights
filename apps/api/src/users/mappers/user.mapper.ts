import { User } from '../models/user';

export function toPublicUser(user: User) {
  return { name: user.name, email: user.email };
}
