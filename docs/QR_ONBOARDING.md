# QR onboarding

Sign in locally at /operator, choose Generate QR, then select Open customer link
to simulate a scan on the same laptop. Use separate browser profiles for distinct
customers. A second tab in the same profile shares the customer session. The
operator can display the PNG or save it from the authenticated image endpoint.
Treat the QR and its link as private invitations.

```mermaid
stateDiagram-v2
  [*] --> Inactive
  Inactive --> Active : Generate
  Active --> Active : Join creates independent ticket
  Active --> Active : Rotate replaces credential
  Active --> Inactive : Revoke or expire
  Active --> DisplayLost : Server restart
  DisplayLost --> Active : Rotate
  DisplayLost --> Inactive : Revoke or expire
```

The QR contains only a configured origin, /join and a random onboarding value
in the fragment. The browser removes the fragment using history.replaceState
before sending the value in the CSRF-protected JSON POST to /api/v1/customer/join.
Fragments stay out of normal HTTP request targets. A QR reader, browser history
sync or copied link can still expose the invitation. Rotate it if disclosed.
Use the current code again if the exchange is interrupted.

The backend checks the digest, expiry, revocation and desk availability. It
creates the anonymous ticket and customer session in one transaction. A display
number cannot authenticate anyone. GET /api/v1/customer/me derives ownership
from the session. Order access is scoped to the current ticket. Outputs are operator-only.
A duplicate join with an active session returns the existing ticket. A concurrent
duplicate with the same pre-session nonce is rejected by its unique digest.
The join limiter allows 20 requests per peer per 60 seconds in one server process.
A shared proxy can group users under one limit. No names or contact details are
required. Use End session before sharing a browser.

The default QR lifetime is 24 hours. One unrevoked credential is permitted per
desk. SQLite stores its digest. The raw value stays in the server process for
authenticated display. The image endpoint produces a black-on-white PNG with
a four-module quiet zone. After restart a previously displayed QR can still
join until expiry or revocation. Its digest cannot recover the original image.
Rotate explicitly to redisplay a new code. Revocation and rotation prevent
new joins from the old code. Previously issued customer sessions remain valid
until logout, expiry or loss of desk availability.

## Network settings

The default http://127.0.0.1:5173 QR is for local Vite development.
For phones follow [LAN setup](LAN_SETUP.md). The explicit LAN launcher
binds two addresses and overrides PRINTFLOW_CUSTOMER_ORIGIN for its process
with the selected private HTTP origin on 8765. Changing .env alone cannot
start a listener. The desk shows the configured origin separately from
the invitation. If Wi-Fi changes, restart and rotate the code. A QR contains
a private fragment. Do not send it through logs, chats or issue reports.

The HTTP demo requires a trusted network and synthetic files. Production
continues to require HTTPS. Phone QR readers must preserve the fragment.
Opening /join directly checks connectivity without issuing a ticket.
