import type { Request } from 'express';
import type { Session } from 'express-session';

declare module 'express-session' {
  interface SessionData {
    userId: string;
  }
}

export const sessionCookie = 'invoice.sid';
export const cookieOptions = { httpOnly: true, sameSite: 'strict' as const, path: '/api' };

export type SignedInRequest = Request & { session: Request['session'] & { userId: string } };

export async function startSession(request: Request, userId: string): Promise<void> {
  await new Promise<void>((resolve, reject) => {
    request.session.regenerate(error => error ? reject(error) : resolve());
  });
  request.session.userId = userId;
  await new Promise<void>((resolve, reject) => {
    request.session.save(error => error ? reject(error) : resolve());
  });
}

export function endSession(session: Session): Promise<void> {
  return new Promise<void>((resolve, reject) => {
    session.destroy(error => error ? reject(error) : resolve());
  });
}
