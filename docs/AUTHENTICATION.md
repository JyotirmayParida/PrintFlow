# Authentication and access control

## First use

Migrate the database and start both loopback servers as described in [Setup](SETUP.md).
Open http://127.0.0.1:5173/operator on the trusted shop computer. An empty
installation redirects to setup. Enter a printable shop name (up to 80
characters), a case-sensitive username (3–32 ASCII letters, digits, underscores,
dots or hyphens, beginning with a letter or digit) and a nonblank 15–256 character
passphrase. Sign in after setup. No default account exists. Complete setup before
allowing anyone else to use the laptop. Loopback identifies a machine, not a
Windows user.

```mermaid
flowchart LR
  Desk[Local operator browser] --> Vite[Loopback Vite proxy]
  Vite --> Guard[Check peer, Host and Origin]
  Guard --> CSRF[Verify POST token]
  CSRF --> Login[Argon2id login]
  Login --> Op[Operator session]
  Scan[Customer QR fragment] --> Join[Customer POST exchange]
  Join --> Ticket[Ticket and customer session]
  Op --> Store[(Private SQLite)]
  Ticket --> Store
  Op --> QR[Manage desk QR]
  Ticket --> Own[Read own ticket]
```

## Access matrix

All paths are relative to /api/v1. GET requests read state. POST requests require
a matching origin and CSRF header, including the pre-login and pre-join requests.

| Endpoints | Required authority |
| --- | --- |
| GET health, ready | Public service probes |
| GET operator/setup-status, operator/csrf | Local peer and allowed local Host |
| POST operator/setup | Local, first account only |
| POST operator/login | Local, valid passphrase |
| GET operator/me, operator/qr, operator/qr/image | Local, current operator session |
| POST operator/qr/generate, rotate, revoke | Local, current operator session |
| POST operator/logout | Local, clears this browser's operator session idempotently |
| GET customer/csrf | Allowed customer origin |
| POST customer/join | Allowed customer origin and active desk code |
| GET customer/me | Current customer session, ticket and active desk |
| POST customer/logout | Clears this browser's customer session idempotently |

Setup uses BEGIN IMMEDIATE, checks account absence and writes the active desk
name and singleton operator in one transaction. SQLite restricts the account id
to 1. A second setup returns 409. Invalid fields return 422 without echoing inputs.
Invalid credentials and expired sessions return 401. Origin, role boundary and QR
checks can return 403. The login limiter allows five attempts per 60-second window
across the single desk. Success clears the counter. Excess attempts return 429.
The in-process limiter resets on restart and assumes one Uvicorn worker.

## Secrets, cookies and CSRF

Argon2-cffi creates salted Argon2id hashes. Session values come from
secrets.token_urlsafe(32). SQLite records only SHA-256 digests of these random
values. A successful login replaces all previous operator sessions. Logout
records revocation and expires the relevant cookies. Customer sessions are independent.
No authentication credential is kept in JavaScript storage or returned as a session
field. Protect the private database and backups with Windows account permissions.

Cookies pf_operator and pf_customer are host-only, HttpOnly and SameSite Strict.
Their paths are /api/v1/operator and /api/v1/customer respectively. Cookie paths
limit transmission. Server-side role and expiry checks enforce access. HTTPS uses
Secure cookies. Production rejects plain HTTP for access routes. Local development
uses HTTP without Secure and is suitable only for a trusted computer. Cookies are
shared across ports on one host. Avoid untrusted services on the same machine.

Defaults are eight hours absolute and 30 minutes idle for the operator, and
30 minutes absolute for customers. Successful protected operator POST operations
refresh activity. Read-only GETs do not extend lifetime. Expiry is enforced on
requests. Previously rendered information can stay visible until navigation.
Sign out before leaving the desk.

Before each mutation the React client fetches GET /api/v1/{role}/csrf. The
bootstrap sets a random HttpOnly pf_nonce cookie scoped to that role if missing.
The response contains a short-lived-in-practice HMAC-SHA256 value bound to the
role, nonce and current session digest. The browser submits it as X-CSRF-Token
with JSON, never in the URL. The server compares it in constant time. Nonces
last one hour. Login changes the binding, logout clears the nonce, and a process
restart changes the signing key. A new bootstrap recovers without a persistent key.
Request logging includes only route templates, event and status. Access responses
use no-store. Do not enable URL, body, Cookie or header logging.

## Network boundary

Vite listens on 127.0.0.1:5173, rejects non-loopback socket peers before proxying,
preserves Host and disables CORS. Uvicorn on 127.0.0.1:8765 uses --no-proxy-headers
and --no-access-log. The operator guard checks the actual socket address, an
allowed local Host (127.0.0.1, localhost or [::1] with the development ports)
and the exact origin when supplied. POST requires Origin. Forwarded headers
confer no authority. The isolated test server also permits 127.0.0.1:15173 in test mode.
For future deployment keep operator routes on a loopback listener. Never expose
a proxy that forwards remote operator requests as local ones. An HTTPS listener
must preserve a trusted scheme. No reverse proxy trust is configured.

## Offline recovery

Only the Windows account controlling the database should have file access.
Stop the API, verify the configured database, then run in a private terminal

```powershell
.\.venv\Scripts\python.exe -m backend.reset_operator
```

Enter and confirm the replacement passphrase at the hidden prompts. This changes
the existing password and revokes operator sessions and active shop codes together.
Restart the server, sign in with the original username and generate a fresh QR.
Existing customer sessions retain their original expiry. If the username is lost,
the owner can inspect the username column locally using a private SQLite viewer.
Do not share the database or print its contents in logs. There is no remote reset.

See [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
and [CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).

## Phase 08 notification sessions

See [WebSocket security](REALTIME.md) for cookie scope, origin and peer checks, handshake
proof and ongoing expiry checks. Operator report and preferences routes require an active
desk session. Saving preferences requires CSRF. Session secrets never enter local storage.
The socket cannot approve orders. Sign-out offers pause when automatic mode is active.
