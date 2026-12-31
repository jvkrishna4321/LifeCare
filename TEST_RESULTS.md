# Local verification — 27 December 2026

Environment: Python 3.12.16; Streamlit 1.45.1; Supabase Python SDK 2.15.1;
embedded PostgreSQL 16.2.

Command: `python -m pytest -q`

Result: **15 passed, 3 skipped, 0 failed**.

- 8 unit cases: exact decimal math, invalid amount rejection, role navigation,
  PDF generation, settings validation.
- 2 Streamlit AppTest cases: configuration warning and unconfigured API login
  screen.
- 4 role dashboard AppTest cases: mocked empty-record navigation across each
  role and its available module screens.
- 1 real PostgreSQL single-user case: six migrations, seed SQL, role injection
  prevention, patient ownership and clinical access helper checks, duplicate
  booking prevention, confirmation/token, consultation/prescription, inadequate
  stock rollback, dispensing, duplicate dispensing rejection, reconciled
  invoice, idempotent payment, overpayment rejection, audit and RLS/grant
  definitions. Auth claims are simulated; actual RLS is NOT verified in
  PostgreSQL single-user mode.
- 2 live Supabase Auth/API/RLS cases skipped: no Supabase local stack/CLI or
  test credentials available.
- 1 socket-based PostgreSQL RLS test skipped: environment denies socket
  creation. An initial attempt to start the socket server failed with
  PermissionError, not a schema or workflow failure.

Python compileall passed. Docker and Supabase CLI commands returned
command-not-found. No container build, health endpoint, real Auth login or
networked integration test was verified.

One upstream deprecation warning from gotrue (Supabase Python SDK dependency);
review and update dependency pins before production.

No code or image was published. No real patient data was used. No formal
healthcare compliance, security certification, vulnerability scan or
production-readiness claim is made.
