export interface DatabaseConfig {
  host: string;
  port: number;
  username: string;
  password: string;
  database: string;
  allowPublicKeyRetrieval: boolean;
}

export interface AppConfig {
  host: string;
  port: number;
  publicOrigin: string;
  sessionSecret: string;
  demo: boolean;
  database?: DatabaseConfig;
}

function requireEnv(env: NodeJS.ProcessEnv, key: string): string {
  const value = env[key];
  if (!value) throw new Error(`Set ${key} before starting the API.`);
  return value;
}

function parsePort(value: string): number {
  const port = Number(value);
  if (!Number.isInteger(port) || port < 1 || port > 65_535) throw new Error('Invalid port.');
  return port;
}

export function loadConfig(env = process.env): AppConfig {
  const publicOrigin = new URL(env.PUBLIC_ORIGIN ?? 'http://127.0.0.1:5173');
  const sessionSecret = requireEnv(env, 'SESSION_SECRET');
  if (sessionSecret.length < 32) throw new Error('SESSION_SECRET needs at least 32 characters.');
  // APP-01 uses a local HTTP preview and a single process for session storage.
  if (publicOrigin.protocol !== 'http:' || !['127.0.0.1', 'localhost'].includes(publicOrigin.hostname)
      || publicOrigin.href !== `${publicOrigin.origin}/`) {
    throw new Error('Set PUBLIC_ORIGIN to a local HTTP origin.');
  }
  const store = env.APP_STORE ?? 'mysql';
  const demo = env.APP_DEMO_DATA === 'true';
  if (!['mysql', 'memory'].includes(store) || (store === 'memory' && !demo)) {
    throw new Error('Choose mysql or explicitly enable the fictional memory store.');
  }
  const dbHost = store === 'mysql' ? requireEnv(env, 'DB_HOST') : '';
  const allowPublicKeyRetrieval = env.DB_ALLOW_LOCAL_KEY_RETRIEVAL === 'true';
  if (allowPublicKeyRetrieval && !['mysql', '127.0.0.1', 'localhost'].includes(dbHost)) {
    throw new Error('Local MySQL key retrieval requires the Compose service or loopback.');
  }
  return {
    host: env.API_HOST ?? '127.0.0.1',
    port: parsePort(env.API_PORT ?? '3000'),
    publicOrigin: publicOrigin.origin,
    sessionSecret,
    demo,
    database: store === 'mysql' ? {
      host: dbHost,
      port: parsePort(env.DB_PORT ?? '3306'),
      username: requireEnv(env, 'DB_USER'),
      password: requireEnv(env, 'DB_PASSWORD'),
      database: requireEnv(env, 'DB_NAME'),
      allowPublicKeyRetrieval,
    } : undefined,
  };
}
