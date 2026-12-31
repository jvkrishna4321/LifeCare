# LifeCare+ — local hospital management pilot

Python 3.12 / Streamlit / Supabase PostgreSQL. All demo data is fictional.
Vercel staging configuration is included. No public deployment has been verified. This is a
development pilot, not an independently certified healthcare system.

## 1. Start local Supabase

Install Python 3.12, Docker Engine/Desktop with Compose, and the Supabase CLI
from their official distribution channels. Run these commands from this
directory (the extracted LifeCare folder):

```bash
supabase start
supabase db reset
supabase status
```

**Warning:** db reset destroys and recreates the local project database. Never
point these commands at any database containing real records. The CLI applies
all migrations in `supabase/migrations` and then `supabase/seed.sql`.

Copy `.env.example` to `.env`. Set SUPABASE_URL to the local API URL and
SUPABASE_ANON_KEY and SUPABASE_SERVICE_ROLE_KEY to the corresponding keys
displayed by local `supabase status`. Set DEMO_PASSWORD to a unique password
of 12+ characters. Do not commit or share the .env file. The service role key
in .env is for offline scripts. The create-doctor Edge Function uses its own Supabase runtime credentials. Keep the service key out of the Streamlit container.
For Windows PowerShell use `Copy-Item .env.example .env`.

## 2. Install and provision demo users

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python scripts/setup_demo_users.py
python -m streamlit run app.py --server.address 127.0.0.1
```

On macOS and Linux, use `./scripts/run_local.sh` for subsequent launches. It uses the project virtual environment even when Conda is active.
Windows activation: `.venv\Scripts\Activate.ps1`.

Open http://localhost:8501. Four demo accounts use the password you set:

| Role | Email |
|---|---|
| Admin | admin@lifecare.example |
| Doctor | doctor@lifecare.example |
| Receptionist | receptionist@lifecare.example |
| Patient | patient@lifecare.example |

Demo initialization creates departments, one doctor and weekly schedule, sample
patients, medicines, batches, one future appointment and four linked accounts.
It is safe to rerun locally; it resets the demo users' passwords to DEMO_PASSWORD.
The doctor login is linked by the script. For other local staff accounts, run
`python scripts/manage_account.py create staff@example.com --role doctor --name "Demo Doctor"`
and link the login to a doctor record in the admin interface. For a local
password reset, run `python scripts/manage_account.py reset staff@example.com`.
Passwords are prompted interactively. Authenticated users can change their
password in the sidebar. Public email recovery is not configured.

### Add a doctor with an individual login

For an existing local database, run `supabase migration up --local` after updating.
If the local stack was already running when the function was added, run
`supabase functions serve create-doctor` in a separate terminal and leave it open.

1. Sign in as admin and open **Doctors & schedules → Doctors → Add doctor**. Turn on **Create a new login**.
2. Enter the doctor's name, unique email, initial password (12+ characters),
   specialization, department and fee. Choose working days, hours and slot length.
3. Select **Add doctor and create login**. The login is confirmed locally without an email.
   Share the initial credentials privately. Ask the doctor to use **Change password**
   in the sidebar after signing in. This change is voluntary.
4. Use **Generate slots** for each bookable date. Use **Weekly schedules** to
   customize individual days. Inactive doctors cannot access assigned visits,
   but the active flag does not disable authentication.
5. For an existing doctor login, use **Doctors → Add doctor** or **Edit doctor** and select **Doctor login** instead.

### Remove a doctor account or department

As admin, open **Doctors & schedules**. Under **Doctors → Delete doctor**, select the doctor, type the exact name and
confirm. Save any edits before starting deletion. Resolve booked and confirmed
visits first. Deletion removes the linked login, schedules and unused slots.
Completed and cancelled visits keep their inactive doctor record. An unlinked
doctor without visits can be removed with **Delete doctor**.

Under **Departments**, choose **Department to delete**, expand **Delete department**
and confirm the exact name. Reassign all doctors first, including inactive ones.
Deleting a department never deletes doctors.

## 3. Local workflows

1. Admin: create/edit departments, doctors, schedules and medicine catalog;
   generate available slots for particular dates; close/reopen unbooked slots;
   receive stock with batch expiry.
2. Reception: register a fictional patient, book a slot, confirm and issue a
   queue token. Patient accounts may register their own patient profile and
   book/reschedule/cancel their own visits.
3. Doctor: use confirmed visit list and clinical history; record diagnosis,
   notes and optional prescription directions and quantities. Complete visit.
4. Reception/admin: verify patient/prescription, dispense a full item; earliest
   unexpired batch is consumed first. Inadequate stock rolls back the operation.
5. Reception/admin: issue bill once visit is completed and every prescribed
   item is dispensed. Record partial or full payments, download PDF statement.
6. Admin: reports, stock alerts, user list and mutation-audit history.
   Patients see their own visits, clinical records, bills and PDF statements.

Default currency INR; visit calendar and stock expiry use Asia/Kolkata.
This pilot records external cash/card/UPI/bank payments; it does not process
payments, prescribe drugs automatically, or support refunds, insurance or tax
accounting. Dispensing is recorded by authorized staff, not automated clinical
advice. Staff-created walk-in profiles are not automatically linked to online
accounts; verify identity and use supervised database administration if linking
is needed. Schedule edits affect newly generated slots; explicitly close old
unbooked slots. The clinical record is append-only in this version: correction
and reconciliation workflows need operational review before real use.

## 4. Local Docker

Keep the Supabase stack running separately. Set the public anon key in .env.
Docker Compose maps only the application port to loopback and passes only
the URL and anon key, not the service role key.

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs lifecare
docker compose down
```

If needed, set SUPABASE_DOCKER_URL to the host-reachable local API address;
the default is http://host.docker.internal:54321. Do not expose the database
or app on a public network. The Dockerfile runs as non-root and supplies a
Streamlit health check. No registry publication is performed.

## 5. Tests

```bash
python -m pytest -q
# Optional PostgreSQL embedded test dependency (Linux amd64 bundle):
python -m pip install -r requirements-db-test.txt
python -m pytest -q tests/test_postgres_single.py
# Full Supabase Auth + API + RLS + workflow, local isolated data only:
RUN_SUPABASE_TESTS=1 python -m pytest -q tests/test_integration.py
# Optional separate socket-based PostgreSQL RLS checks
RUN_SOCKET_PG_TESTS=1 python -m pytest -q tests/test_postgres.py
```

On Windows set environment flags via `$env:RUN_SUPABASE_TESTS="1"`.
Full integration tests mutate fictional seeded data; reset/reprovision a
disposable local stack first. AppTest uses mocked data for role navigation;
it is not a live authentication test. Single-user PostgreSQL exercises the
actual migrations and RPC operations with simulated auth.uid() claims and
checks policy/grant definitions and explicit access helpers, but PostgreSQL
single-user mode bypasses real RLS enforcement: run the full Supabase suite.

## Source map

- app.py — Streamlit login, session, role navigation
- lifecare/auth.py — Supabase login, signup and role navigation
- lifecare/config.py — settings and local timezone
- lifecare/repository.py — user-scoped queries / RPC
- lifecare/ui.py — module screens, dedicated role dashboards, reporting
- lifecare/money.py and pdf.py — exact decimal handling and PDF statement
- supabase/migrations/ — schema, constraints, RLS, audit, transactions
- supabase/seed.sql — fictional seed data
- scripts/ — offline test account creation and reset
- tests/ — unit, Streamlit AppTest, PostgreSQL and live integration checks
- Dockerfile / docker-compose.yml — local container setup

## Vercel staging with Supabase Cloud

Use a separate empty Supabase Cloud staging project and fictional records only.
Keep the local auth settings and demo seed off the cloud project.

1. Sign in with the Supabase CLI. Run `supabase link --project-ref YOUR_STAGING_REF`.
   Verify the target and inspect `supabase db push --dry-run` before applying
   `supabase db push`. Deploy `supabase functions deploy create-doctor --project-ref YOUR_STAGING_REF`.
2. Configure verified email, recovery and allowed redirect URLs in Supabase Auth.
   Provision a verified test administrator through a trusted administrator.
3. Link the project root to Vercel. Enable Fluid compute and restrict preview access.
   Set Preview environment variables `PORT=8501`, `SUPABASE_URL` (HTTPS staging URL)
   and `SUPABASE_ANON_KEY` (staging anon key). Keep service credentials off Vercel.
4. Run `vercel deploy` for a preview. Check `/_stcore/health`, then test login,
   doctor creation and role isolation in separate browsers. Test reconnects
   across the function duration limit with unsaved forms and PDF downloads.
   Block release on lost work, duplicate submissions or broken sessions.

See [Container Runtime](https://vercel.com/docs/functions/runtimes/container)
and [WebSocket limits](https://vercel.com/docs/functions/websockets).

## Before release

See TEST_RESULTS.md. Live Supabase auth/API and RLS checks, container build,
concurrent multi-client tests, accessibility checks, dependency and image
scanning, backups/restoration, read-access audit, clinical amendment workflow,
privacy/legal review and user acceptance are still required. Mutation auditing
does not log every clinical read. Do not enter real patient information.
The local auth configuration intentionally disables email confirmation for the
fictional test accounts; configure verified email, secure recovery, MFA where
appropriate, HTTPS, session policy and rate limits for any future production
setup. No claim of regulatory compliance is made. Deployment and formal
project documentation are deferred until you approve the local pilot.
