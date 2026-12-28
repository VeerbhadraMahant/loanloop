# Contributing to LoanLoop

Thanks for helping. Bug reports, fixes, documentation and language reviews are all welcome. By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Where help is most useful

- **Native-speaker review** of Bengali, Gujarati, Kannada, Malayalam, Punjabi, Tamil and Telugu. Their wording is machine-written and marked beta. Start with [i18n/README.md](i18n/README.md) and the notes in [docs/i18n-review/](docs/i18n-review/).
- **Bugs**, with steps that reproduce them on the synthetic personas.
- **Security findings.** Report these privately, as described in [SECURITY.md](SECURITY.md).

For a new feature, a new dependency or a change to the security model, open an issue first so the approach can be agreed before you build it.

## Set up

Follow [Getting started](README.md#getting-started) in the README. You can run every automated test without a Gnani or Sarvam key, because the tests fake those services.

## Make a change

1. Fork the repository and branch from `main`. Name the branch for the work, for example `fix/emi-date-readback` or `docs/deploy-steps`.
2. Keep the change focused. Match the style of the code around it.
3. Add or update a test for any change in behaviour. For a bug, write the failing test first.
4. Run the checks below.
5. Open a pull request against `main` and fill in the template. Say what you tested and what you did not.

Write commit messages as a short sentence that says what the commit does, for example `Serialise actions per call with a Redis lock`.

## Run the checks

CI runs all of these on every pull request.

| Area | From | Command |
|---|---|---|
| Gateway | `gateway/` | `uv run pytest -q` |
| Voice service | `gateway/` | `uv run pytest ../voice/tests -q` |
| Tools | `gateway/` | `uv run pytest ../tools -q` |
| Web lint | `web/` | `npm run lint` |
| Web types | `web/` | `npx tsc --noEmit` |
| Web unit tests | `web/` | `node --test tests/unit/*.test.mjs` |
| Web build | `web/` | `npm run build` |

The gateway tests need Postgres and Redis (`docker compose up -d`) and an `ENCRYPTION_KEY` in `gateway/.env`. They use their own database (`loanloop_test`) and Redis database 15, so your demo data is left alone.

## Rules that are not negotiable

These protect the point of the project. A pull request that breaks one will not be merged.

- **Synthetic data only.** No real people, account numbers or bank branding, including in tests, screenshots and issues.
- **No secrets in Git.** Keys and tokens belong in `gateway/.env`, `web/.env.local` or `.env.local`, which are ignored.
- **Security is enforced in code, not in the prompt.** Tiers, masking, secret scrubbing and read-back checks live in the gateway.
- **Masked values only** in API responses, logs and dashboards. Full details go only to the registered phone, which is the mock SMS inbox here.
- **Spoken figures come from the gateway.** Never let the LLM compute or invent an amount, date or reference number.

## Common tasks

**Add a gateway action**

1. Write the handler in `gateway/app/routes/actions/` and its sentences in `gateway/app/speak/templates/`.
2. Set its minimum tier in `gateway/app/security/tiers.py`.
3. Describe it for the LLM in `agent/actions.json`.
4. Test the success path, the tier refusal and the masking.

**Change a translation**

1. Edit `i18n/<code>.json`. Keep every `{placeholder}` exactly as it is.
2. Run the gateway tests, which validate the language files.

**Change an environment variable**

Update `.env.example` (or `web/.env.example`), `render.yaml` and [docs/DEPLOY.md](docs/DEPLOY.md) in the same pull request.

## License

Contributions are accepted under the project's [MIT License](LICENSE).
