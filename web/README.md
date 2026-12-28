# LoanLoop web app

The Next.js front end: the landing page, the customer's mock bank app and voice calls, and the bank and engineer panels. To run the whole project, see the [main README](../README.md#getting-started).

## Run it

The gateway (`:8000`) and the voice service (`:8100`) must be running for the panels to work.

```bash
cp .env.example .env.local
npm ci
npm run dev
```

Open <http://localhost:3000>.

## Pages

| Path | Panel |
|---|---|
| `/` | Landing page and panel picker |
| `/user/*`, `/phone`, `/call` | Customer |
| `/bank/*`, `/staff`, `/ops`, `/collections`, `/call/outbound/*` | Bank |
| `/dev`, `/metrics`, `/test-cases` | Engineer |

[`proxy.ts`](proxy.ts) checks the session and role on every page and blocks unknown paths. A new page must be added to its table, or it returns 404. The browser never calls the backends directly: `/gw/*` goes to the gateway and `/vx/*` to the voice service.

## Check it

```bash
npm run lint
npx tsc --noEmit
node --test tests/unit/*.test.mjs
npm run build
```

The other files in `tests/` run against a live copy. Set `SMOKE_URL` if it is not on `http://localhost:3000`.

This project uses Next.js 16, which differs from earlier versions. Read [AGENTS.md](AGENTS.md) before changing framework code.
