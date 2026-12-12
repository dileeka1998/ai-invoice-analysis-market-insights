import { CanActivate, ExecutionContext, ForbiddenException, Inject, Injectable } from '@nestjs/common';
import type { Request } from 'express';

export const PUBLIC_ORIGIN = Symbol('PUBLIC_ORIGIN');

@Injectable()
export class OriginGuard implements CanActivate {
  constructor(@Inject(PUBLIC_ORIGIN) private readonly publicOrigin: string) {}

  canActivate(context: ExecutionContext): boolean {
    const request = context.switchToHttp().getRequest<Request>();
    if (request.get('origin') !== this.publicOrigin) {
      throw new ForbiddenException('This request must come from the workspace origin.');
    }
    return true;
  }
}
