import { randomBytes, scrypt, scryptSync, timingSafeEqual } from 'node:crypto';
import { promisify } from 'node:util';

const derive = promisify(scrypt);
const keyBytes = 64;

export function hashPassword(password: string): string {
  const salt = randomBytes(16).toString('hex');
  const key = scryptSync(password, salt, keyBytes);
  return `${salt}:${key.toString('hex')}`;
}

const dummyHash = hashPassword(randomBytes(32).toString('hex'));

export async function verifyPassword(password: string, savedHash?: string): Promise<boolean> {
  const [salt, expected] = (savedHash ?? dummyHash).split(':');
  const actual = await derive(password, salt, keyBytes) as Buffer;
  return timingSafeEqual(actual, Buffer.from(expected, 'hex')) && savedHash !== undefined;
}
