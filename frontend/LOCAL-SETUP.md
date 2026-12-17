# Browser configuration and local checks

The web client uses `/api/v1` on its own origin by default. Vite's dev and preview
servers forward `/api` to `http://127.0.0.1:8000`; start the existing FastAPI backend
there before using the app. No remote API or paid service is required for these browser tests.

```sh
npm ci
npm run test:browser-contracts
npm run build
npm run dev
```

For a different local backend port, copy `.env.example` in this directory to
`.env.local` and change `DEV_API_PROXY_TARGET`. For a deployed app, a same-origin
reverse proxy is simplest: point `/api` to FastAPI. When browser and API have
different origins, set `VITE_API_BASE_URL` to the API base including `/api/v1`
and set backend `CORS_ALLOWED_ORIGINS` to the exact front-end origin. Do not put
secrets in Vite variables; they are visible in the public bundle.

Production requires HTTPS, `COOKIE_SECURE=True`, and a unique session signing key
of at least 32 characters. Keep cookie `SameSite=lax` for same-site traffic where
possible. Truly cross-site cookies need `COOKIE_SAMESITE=none` and can be blocked
by browser privacy settings; the current app is best deployed same-origin.
Verify login and logout on the actual chosen host before release. Logout clears
the browser session cookie and local query state; it does not revoke an already
issued cookie elsewhere before its expiry. Decide if server-side revocation is
required before wider deployment.

The browser contract tests use synthetic Axios responses. The backend browser
contract tests exercise models and FastAPI response handling without reading or
writing a database; run them with isolated test settings, not a production
environment.

To exercise the real app in a local browser with synthetic API responses, use
Node 22+ and a locally installed Chromium or Google Chrome for Testing executable.
Optional `CHROMIUM_BIN` points to that executable; otherwise the command uses
`chromium` on PATH. Then run `npm run test:browser-smoke`. It creates a disposable
browser profile and uses loopback only. It does not sign in to a real account.
