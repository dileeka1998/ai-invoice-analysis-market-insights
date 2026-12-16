# APP-01 Local application foundation

[Stage index](progress/README.md)

APP-01 starts the sign-in and invoice workspace. The seeded accounts and invoice records are fictional. The original API still provides these examples for access checks. The current [Invoices page](VERIFIED_INVOICES.md) reads verified uploads only.

## Service boundaries

| Directory | Service | Stage and responsibility |
| --- | --- | --- |
| `apps/web/` | React with Vite | APP-01 sign-in, invoice list, and invoice details |
| `apps/api/` | NestJS | APP-01 authentication, session and record permissions. APP-02 adds uploads and job APIs |
| `services/extraction/` | Python worker boundary | APP-03 connects jobs to OCR and LayoutLMv3 through the extraction contract |
| `research/` and `contracts/` | Evaluated extraction and shared schemas | Frozen research implementations and versioned data exchange |

The browser uses one origin for pages and API calls. In Compose, Nginx serves the React build and proxies `/api/` to NestJS. MySQL and the API stay on the Compose network. Only the browser entry point is published on the host loopback interface.

### NestJS feature modules

The root module wires database infrastructure and feature modules. Each feature contains the folders it uses. [NestJS feature modules](https://docs.nestjs.com/modules#feature-modules) · [NestJS TypeORM integration](https://docs.nestjs.com/techniques/database)

| Module | Responsibilities |
| --- | --- |
| `auth/` | Session controller, credential DTO, authentication service, cookie lifecycle, and guards |
| `users/` | User model, TypeORM entity, lookup service, repository adapters, and public user mapper |
| `invoices/` | Invoice controller, service, model, TypeORM entity, owner-scoped repository adapters, and public invoice mapper |
| `database/` | MySQL connection, migrations, and transactional demo seeding |

Controllers handle HTTP details and delegate to services. Services apply feature behavior through their repository interfaces. Feature modules choose the MySQL or memory adapters at startup. Response mappers select the fields the API returns, keeping password hashes and internal invoice ownership out of public payloads. Users currently has no public controller. Auth uses its exported service, and invoices uses the session guard exported by auth.

Request DTOs are classes with `class-validator` decorators, such as `@IsEmail()` in the sign-in DTO. The shared NestJS validation pipe checks DTOs, strips fields outside the declared DTO, and responds with HTTP 400 for invalid input. Sign-in normalizes email before validating it and preserves the password as entered. [NestJS request validation](https://docs.nestjs.com/techniques/validation)

### React frontend structure

| Directory under `apps/web/src/` | Responsibility |
| --- | --- |
| `app/` | App composition, session state shared across screens, and base styles |
| `features/auth/` | Sign-in form, auth styles, and session API calls |
| `features/invoices/` | Invoice workspace, semantic table, formatting, and invoice API calls |
| `shared/` | Same-origin HTTP client and reusable branding |

Each feature owns its view state and API calls. The app passes session state and sign-out actions to the features. Shared code has no dependency on a feature. [Thinking in React](https://react.dev/learn/thinking-in-react) · [Sharing state between components](https://react.dev/learn/sharing-state-between-components)

Reusable helpers live in a `utils/` folder at the narrowest scope that needs them. The API shares password hashing and verification through `common/utils/password.ts`. React keeps invoice formatting in `features/invoices/utils/format.ts`. Add a shared frontend `shared/utils/` folder when multiple features need the same helper. Keep mappers, API clients, and session behavior in their own layers.

Google Chrome's Modern Web Guidance informed keyboard focus when switching views, the responsive invoice table, and sign-in error handling. Run the installed CLI against the React source with `modern-web-guidance legacy-scan apps/web --json`. The static scan covers a subset of the guidance and complements browser checks of the sign-in and invoice flows. [Modern Web Guidance](https://developer.chrome.com/docs/modern-web-guidance)

## Why MySQL and TypeORM

MySQL 8.4 with TypeORM and the `mysql2` driver fits the relational workspace. An invoice has a foreign key to its owner and an index on owner and issue date. The API scopes invoice queries by the authenticated account ID. It stores currency separately and uses integer minor units for the invoice totals. The TypeORM migration creates the tables explicitly with automatic synchronization disabled. A Docker volume retains the database across container replacements. The application uses its own database user, and MySQL introduces a separate service to start and back up. [NestJS database integration](https://docs.nestjs.com/techniques/database) · [TypeORM MySQL driver](https://typeorm.io/docs/drivers/mysql/) · [TypeORM migration setup](https://typeorm.io/docs/migrations/setup/)

Local in-memory repositories use the same interfaces and fictional records for HTTP tests without MySQL. Compose runs the MySQL repositories. Session state is held in the single NestJS process, so restarting the API signs users out while invoices persist in MySQL. Sign-in and sign-out check the configured workspace origin. The session cookie is HTTP-only and SameSite Strict. This setup targets a loopback HTTP preview using fictional accounts.

The backend `User` model maps to the `users` table. It stores an ID, unique sign-in email, display name, and salted scrypt password hash. Public session responses contain the user's name and email. An invoice's `owner_id` references `users.id`.

The local Compose API opts into MySQL's RSA public-key retrieval on the internal database network for `caching_sha2_password`. The configuration also permits this opt-in for loopback MySQL checks. MySQL traffic on this local network uses no TLS.

## Run with Docker Desktop

From the repository root in PowerShell, create `.env` once with generated development secrets. The command preserves an existing file. If you already have an `.env`, compare it with `.env.example` and supply the required values.

```powershell
node -e "const {randomBytes}=require('node:crypto'); const fs=require('node:fs'); const template=fs.readFileSync('.env.example','utf8'); const content=template.replace(/^(SESSION_SECRET|DB_PASSWORD|MYSQL_ROOT_PASSWORD)=\r?$/gm, (_,key)=>key+'='+randomBytes(32).toString('hex')); try {fs.writeFileSync('.env',content,{flag:'wx'});} catch(error) {if(error.code!=='EEXIST') throw error;}"
docker compose up --build --detach --wait
```

Open [the local invoice workspace](http://127.0.0.1:8080). The default port is 8080. Set `WEB_PORT` in `.env` if that port is in use, then access the resulting URL using `127.0.0.1`.

| Demo account | Password | APP-01 API fixtures |
| --- | --- | --- |
| `alice@example.test` | `Invoice-Alice-2026!` | `INV-1001`, `INV-1002` |
| `bob@example.test` | `Invoice-Bob-2026!` | `INV-2001` |

Compose seeds these accounts when `APP_DEMO_DATA=true`. Use `docker compose stop` to stop the local services while retaining the database. Uploads, processing jobs, and the worker are subsequent stages.

## Verify access

Install dependencies and run the API checks against the in-memory adapter, then build the React app.

```powershell
npm --prefix apps/api ci
npm --prefix apps/web ci
npm --prefix apps/api test
npm --prefix apps/web run build
```

With the Compose stack running, point the same HTTP checks at the MySQL-backed app. They verify both owners, direct cross-account requests, unauthenticated requests, and sign-out invalidation.

```powershell
$env:APP01_TEST_URL = 'http://127.0.0.1:8080'
npm --prefix apps/api test
Remove-Item Env:APP01_TEST_URL
```

The implementation checks passed with the in-memory repositories and a separate native MySQL 8.0 instance. The browser checks covered both users, reload, invoice details, sign-out, and a 390 px viewport. The manual walkthrough used the Docker Compose stack with MySQL 8.4. Startup logs confirmed that MySQL created the workspace database and NestJS started successfully.

For a host-only run, set `APP_STORE=memory`, `APP_DEMO_DATA=true`, and `PUBLIC_ORIGIN=http://127.0.0.1:5173` in the API process environment. In separate terminals, build and run `npm --prefix apps/api run start:local` and `npm --prefix apps/web run dev`. The API reads `.env` for the session secret. Open [the Vite workspace](http://127.0.0.1:5173).
