import { ValidationPipe } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import session from 'express-session';
import { AppModule } from './app.module';
import { cookieOptions, sessionCookie } from './auth/session/session';
import { AppConfig } from './config';

export async function createApplication(config: AppConfig, test = false) {
  const app = await NestFactory.create(AppModule.register(config), { logger: test ? false : ['log', 'error', 'warn'] });
  app.setGlobalPrefix('api');
  app.useGlobalPipes(new ValidationPipe({ transform: true, whitelist: true, stopAtFirstError: true }));
  app.use(session({
    name: sessionCookie,
    secret: config.sessionSecret,
    resave: false,
    saveUninitialized: false,
    cookie: { ...cookieOptions, maxAge: 2 * 60 * 60 * 1000 },
  }));
  return app;
}
