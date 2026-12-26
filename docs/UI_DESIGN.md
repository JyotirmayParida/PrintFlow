# PrintFlow interface guide

## Audit and navigation

Baseline captures are under frontend/test-results/phase-08/baseline. A shared QR and orders
view restricted the width of the work area. Long headings and a separate ticket panel used
much of a phone's first viewport. The previous root emphasized developer diagnostics.
Loading and failure messages differed across panels.

Local / resolves setup state, then checks the operator session before showing protected
content. /operator/setup and /operator/login handle credentials. Normal links use real paths
and browser history. Reloads revalidate access. Vite serves the development SPA.
The compiled backend serves the same routes, with the customer listener limited to
customer paths, assets and customer APIs. LAN / redirects to /join.

| Operator path | Use |
| --- | --- |
| /operator | Daily completed value, current counts, latest five orders, virtual printer, projected queue, activity and QR shortcut |
| /operator/orders | Filter by ID, filename, ticket, date, status and mode. Use the filename to open details and audit events |
| /operator/queue | Choose policy, inspect projections, change priorities and dispatch work |
| /operator/qr | Generate, rotate, revoke, download or print the current onboarding code |
| /operator/analytics | Inspect real submission and completion cohorts |
| /operator/settings | Edit rates, shop name, appearance, simulation parameters and policy |
| /operator/status | Test service connectivity, readiness and scheduler availability |

Manual print uses a modal confirmation. Cancellation and automatic activation require
confirmation. Signing out during automatic operation offers pause or continuation.
An active render can finish in either case. Download links are operator-only.
Credentials in the QR expire, and restart can require rotation. Treat PNGs and paper codes
as sensitive until revoked. Print CSS hides the controls.

## Customer workflow

Scan /join with the QR fragment. The entry module removes the fragment before rendering.
A successful join opens /customer with the current ticket and session expiry. Choose or
drop a PDF, configure pages, mode and copies, review the server quote and confirm. Editing
preferences clears the displayed quote. A repeated confirmation uses the same draft and quote.
A loss of connectivity never automatically resubmits. Check My orders before starting over.
The View order link opens /customer/orders/{id}. The owner-scoped API supplies progress.
The list is at /customer/orders. Ending the session clears the authenticated screen.

## Presentation

Local Inter Variable, Lucide icons and a teal desk mark use navy text on white and slate.
Amber, blue, green, red and neutral pills retain visible status labels. Tabular figures,
compact rows and a details drawer keep long filenames accessible. Sidebar labels collapse
on desktop. At 900 pixels and below a menu opens the navigation. Order rows wrap into
cards and wide queue data scrolls within its table. Phone actions have a 45 px minimum
height. Focus rings, native controls, dialog Escape handling and reduced motion are supported.

The appearance control selects system, dark or light and stores only the appearance preference.
The bootstrap applies it before the first React render. A local profile has independent preferences.
To inspect masked captures run the browser checks described in SETUP and then tests/previews.mjs.
No physical device or full accessibility certification is implied by Chrome viewport tests.
