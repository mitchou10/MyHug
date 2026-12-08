# Authentication

The backend is a BFF: the browser never sees a token. `/api/auth/login` sends it to the identity provider
(authorization code + PKCE), `/api/auth/callback` trades the code for tokens that stay in a server-side session,
and the browser only holds an opaque HttpOnly cookie. Non-browser clients can send `Authorization: Bearer <token>`.

| Route | Role |
| --- | --- |
| `GET /api/auth/login?redirect=/path` | start the login (only internal paths are accepted) |
| `GET /api/auth/callback` | end of the login, creates the session |
| `GET /api/auth/me` | the current user (`401` when logged out) |
| `POST /api/auth/logout` | ends the session, returns the provider's `logout_url` |

In a route: `async def route(user: CurrentUser)` (`from app.auth.deps import CurrentUser`).

Nothing in the code is tied to Keycloak. It speaks standard OIDC through [Authlib](https://authlib.org) and is
configured by `OIDC_*` variables (see `backend/app/config.py`); Keycloak only appears in `docker-compose.yaml`
and `docker/keycloak/realm-app.json` (user `dev` / `dev`). To use another provider, change `OIDC_ISSUER`, the client
credentials and, if the provider names them differently, `OIDC_ROLES_CLAIM` / `OIDC_GROUPS_CLAIM`
(dotted path for nested claims, e.g. `realm_access.roles`).

- `AUTH_MODE=full-access` disables authentication: every request is a fixed dev user (no provider needed, used by tests).
- Sessions live in memory (`app/auth/session.py`): implement the `SessionStore` protocol on Redis or a database
  before running several replicas.

## Access tokens (programs)

A program (a script, a notebook, the SDK) has no session, so a person makes it an **access token** on the
*Access tokens* page (sidebar), and the program sends `Authorization: Bearer mh_...`.

- **Shown once.** The token is only in the answer to its creation; the database keeps its SHA-256 (the token is long and
  random, so a slow hash is not needed) and its first characters, to recognise it in the list. Lose it: revoke it and
  make another. `TOKENS_MAX_ACTIVE` (20) tokens at most per person.
- **A scope, `read` or `write`** (`write` includes `read`), and an optional expiry (1 to 365 days). A `read` token is
  refused (`403`) on every route that changes something, except trying a model (`POST .../predict`, which changes nothing).
- **No scope per dataset or model.** A token has the rights its owner has on the data, looked up at every call: take
  the owner off a model and their tokens lose it at once.
- **Never an administrator**, even if the owner is. And **no token can make, list or revoke tokens, change the profile
  or call `/api/auth/*`**: those need a login, so a stolen token cannot make others or change who the person is.
- A revoked, expired or unknown token is a `401` that says nothing more. A wrong `mh_` token is not rescued by a session
  cookie or by the identity provider's tokens (which still work as before for anything that does not start with `mh_`).
- `TOKEN_RATE_PER_MINUTE` (600) calls a minute per token (counted in Redis, a `429` after that), `last_used_at` is written
  at most once a minute, and each call leaves one log line `token=<id> GET /api/... -> 200` on the `app.tokens` logger:
  never the token. Revoke from the page or `DELETE /api/tokens/{id}`.
- Not in `AUTH_MODE=full-access`: the dev user needs no token there.

## Login page theme

The Keycloak login page is restyled like the frontend: `docker/keycloak/themes/app/login/` extends Keycloak's
login theme with a small CSS. The colors, radius and font are the frontend's (`frontend/src/style.css`), copied by
`node docker/keycloak/sync-theme.mjs`: run it after changing the frontend's theme. The realm uses it
(`"loginTheme": "app"` in `realm-app.json`) and `docker-compose.yaml` mounts the folder, with Keycloak's theme cache
off so that a CSS edit shows up on reload.

The realm is only imported when it does not exist yet: on an already running Keycloak, recreate it
(`docker compose down && docker compose up -d`) or pick the theme in the admin console
(Realm settings → Themes → Login theme: `app`). Other providers have their own way to theme the login page: this
folder is specific to Keycloak and can be dropped with it.
