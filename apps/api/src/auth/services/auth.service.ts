import { Injectable, UnauthorizedException } from '@nestjs/common';
import { verifyPassword } from '../../common/utils/password';
import { toPublicUser } from '../../users/mappers/user.mapper';
import { UsersService } from '../../users/services/users.service';
import type { SignInDto } from '../dto/sign-in.dto';

@Injectable()
export class AuthService {
  constructor(private readonly users: UsersService) {}

  async current(userId: string) {
    const user = await this.users.findPublicById(userId);
    if (!user) throw new UnauthorizedException('Sign in to continue.');
    return user;
  }

  async authenticate({ email, password }: SignInDto) {
    const user = await this.users.findByEmail(email);
    if (!await verifyPassword(password, user?.passwordHash) || !user) {
      throw new UnauthorizedException('The email or password is incorrect.');
    }
    return { userId: user.id, user: toPublicUser(user) };
  }
}
