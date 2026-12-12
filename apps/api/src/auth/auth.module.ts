import { DynamicModule, Module } from '@nestjs/common';
import { AuthController } from './controllers/auth.controller';
import { OriginGuard, PUBLIC_ORIGIN } from './guards/origin.guard';
import { SessionGuard } from './guards/session.guard';
import { AuthService } from './services/auth.service';

@Module({})
export class AuthModule {
  static register(publicOrigin: string, usersModule: DynamicModule): DynamicModule {
    return {
      module: AuthModule,
      imports: [usersModule],
      controllers: [AuthController],
      providers: [AuthService, OriginGuard, SessionGuard, { provide: PUBLIC_ORIGIN, useValue: publicOrigin }],
      exports: [OriginGuard, PUBLIC_ORIGIN, SessionGuard],
    };
  }
}
