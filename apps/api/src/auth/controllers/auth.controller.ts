import { Body, Controller, Get, Header, HttpCode, Post, Req, Res, UseGuards } from '@nestjs/common';
import type { Request, Response } from 'express';
import { SignInDto } from '../dto/sign-in.dto';
import { OriginGuard } from '../guards/origin.guard';
import { SessionGuard } from '../guards/session.guard';
import { AuthService } from '../services/auth.service';
import { cookieOptions, endSession, sessionCookie, startSession } from '../session/session';
import type { SignedInRequest } from '../session/session';

@Controller('session')
export class AuthController {
  constructor(private readonly auth: AuthService) {}

  @Get()
  @UseGuards(SessionGuard)
  @Header('Cache-Control', 'no-store')
  current(@Req() request: SignedInRequest) {
    return this.auth.current(request.session.userId);
  }

  @Post()
  @HttpCode(200)
  @UseGuards(OriginGuard)
  @Header('Cache-Control', 'no-store')
  async signIn(@Body() credentials: SignInDto, @Req() request: Request) {
    const { userId, user } = await this.auth.authenticate(credentials);
    await startSession(request, userId);
    return user;
  }

  @Post('sign-out')
  @HttpCode(204)
  @UseGuards(OriginGuard)
  @Header('Cache-Control', 'no-store')
  async signOut(@Req() request: Request, @Res({ passthrough: true }) response: Response) {
    await endSession(request.session);
    response.clearCookie(sessionCookie, cookieOptions);
  }
}
