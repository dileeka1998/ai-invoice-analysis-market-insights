import 'reflect-metadata';
import { createApplication } from './app';
import { loadConfig } from './config';

async function start() {
  const config = loadConfig();
  const app = await createApplication(config);
  app.enableShutdownHooks();
  await app.listen(config.port, config.host);
}

void start().catch((error: unknown) => {
  console.error(error instanceof Error ? error.message : 'API startup failed.');
  process.exitCode = 1;
});
