import { request } from '../../../shared/api/client';

export interface User {
  name: string;
  email: string;
}

export function getSession(signal: AbortSignal) {
  return request<User>('session', { signal });
}

export function signIn(email: string, password: string) {
  return request<User>('session', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
}

export function signOut() {
  return request<void>('session/sign-out', { method: 'POST' });
}
