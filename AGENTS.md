# AGENTS.md — TelMatch

> Main engineering and product instruction for all AI coding agents working on TelMatch.
>
> Version: 2.0.0
> Project: TelMatch
> Platform: Telegram
> Architecture: Modular Monolith
> Status: Phase 1 (Public Bot) implemented — Phase 2 (Admin Bot) implemented, pending audit before production

---

# 1. PROJECT IDENTITY

## 1.1 Overview

TelMatch is a Telegram-based student social discovery platform for Telkom University students.

The product supports three interaction preferences:

1. Dating
2. Just Friend
3. Study Buddy

Dating is the primary product experience. Just Friend and Study Buddy are alternative discovery modes.

TelMatch uses two Telegram bots that share one backend, one PostgreSQL database, and one modular monolith:

1. Public Bot: `TelMatch_Bot` (Phase 1, implemented)
2. Admin Bot: `@TMADMN_bot` (Phase 2, implemented; pending audit before production)

Both bots share one backend, database, and private evidence storage. Complete Phase 2 audit and verification before production rollout; do not start Phase 3 work without explicit approval.

## 1.2 Product Philosophy

TelMatch should be simple, privacy-conscious, lightweight, maintainable, reliable, affordable to operate, and designed around Telegram interactions. Do not introduce features, profile attributes, or infrastructure that the product does not need.

## 1.3 Product Priorities

1. User privacy and safety.
2. Correct Telegram identity and account lifecycle.
3. Correct Campus Outfit verification lifecycle.
4. Correct profile management.
5. Reliable discovery.
6. Correct like and mutual matching behavior.
7. Good Telegram user experience.
8. Maintainable architecture.
9. Low operational cost.

---

# 2. ABSOLUTE PRODUCT RULES

## 2.1 Platform

- Telegram is the primary and only user-facing platform.
- Do not build a separate website, mobile app, or frontend framework.
- Use Telegram Bot API through aiogram 3 with long polling.
- Public Bot only in Phase 1.

## 2.2 Registration

- Users are identified by their Telegram account (`telegram_id`, unique).
- Registration does NOT use email verification or OTP.
- Do not reintroduce email verification, OTP flows, or SMTP configuration.
- One Telegram identity maps to one account.
- A valid Telegram username is required before completing a profile, using discovery, sending likes, or using Likes You. Show a clear username gate with a `Cek Username Lagi` action when missing; never silently allow features without it.
- Legacy `users.email` and `users.email_verified` columns may remain for data compatibility, but no active flow may read them for authorization.

## 2.3 User Profile — EXACTLY SEVEN FIELDS

Every user-facing profile must contain exactly these seven fields:

| No. | Field | Description |
|---|---|---|
| 1 | Foto | Telegram profile photo reference |
| 2 | Gender | M / F |
| 3 | Nama | Display name |
| 4 | Angkatan | Academic entry year |
| 5 | Fakultas | Faculty |
| 6 | Deskripsi | Short self-introduction (optional, may be empty) |
| 7 | Preferensi | Dating / Just Friend / Study Buddy |

These seven fields are final. Do not add, remove, rename, or replace any field without explicit owner approval.

Field rules:

- **Foto**: Telegram `file_id`; users can replace it; validate uploaded content.
- **Gender**: only `M` or `F`; if displaying labels use `Laki-laki` / `Perempuan`.
- **Nama**: display name, not legal name, length validated.
- **Angkatan**: academic entry year from configured years/range; not current semester.
- **Fakultas**: configured Telkom University faculty list.
- **Deskripsi**: optional, bounded length, escaped before display.
- **Preferensi**: only `dating`, `just_friend`, `study_buddy`; changeable at any time.

Forbidden additional profile fields: date of birth, age, relationship status, phone number, email, Telegram username, Telegram ID, height, weight, hobbies, interests, location, social media links, or other personal questions. Authentication and system metadata belong to their own entities, not profile fields.

## 2.4 Campus Outfit Verification

Campus Outfit Verification replaces the legacy KTM verification completely.

Photo requirements:

1. Telkom University uniform in red or white.
2. Peace pose ✌️.
3. The text "Telkom University" on the uniform must be visible.
4. The face may be visible or covered.
5. The photo is used only for internal manual review.

The photo is not definitive proof of active student status. Do not claim stronger verification guarantees.

Mandatory behavior:

- Bot explains purpose, requirements, access, storage, and deletion.
- User gives explicit consent before uploading.
- User uploads a Telegram photo; bot validates size, type (JPG/PNG/WEBP magic bytes), and download.
- Photo is stored in private application-managed storage with restricted permissions, never in the database and never at a public URL.
- Telegram `file_id` and photo contents are never logged.
- Status lifecycle: `PENDING_REVIEW`, `APPROVED`, `REJECTED`.
- Admin review is manual. Do NOT implement face recognition, biometric detection, or automatic pose/uniform/text validation.
- Both visible and covered faces must be accepted by the system.
- Rejected users can resubmit according to application rules.
- Legacy KTM tables, services, config, storage and documentation must be removed. Do not backfill legacy KTM `APPROVED` or legacy `email_verified=true` into Campus Outfit `APPROVED`. Existing users must complete Campus Outfit verification.
- Non-verification user data (profile, preferences, matches, likes, blocks, reports, interactions) must be preserved.
- Photo is deleted from application-managed storage after a successful committed decision or expiry. Telegram chat history copies are outside application control; document this plainly.
- If deletion fails, keep `storage_key` for retry/cleanup.

Evidence lifecycle ordering (mandatory):

1. Lock and load the submission row.
2. Validate status and admin authorization.
3. Record `APPROVED`/`REJECTED`, reviewer, timestamp, rejection reason.
4. Commit the database transaction.
5. After successful commit, delete evidence from private storage.
6. If deletion succeeds, clear `storage_key` in a second database transaction.
7. If deletion fails, keep `storage_key` so cleanup retry can delete it later.

Never delete evidence before the decision is committed. Expiry (`expire_stale_pending`) follows the same commit-then-delete ordering. `get_status()` must not skip cleanup of submissions that just expired.

Concurrency requirements:

- Use row-level locking for decisions and submissions.
- Prevent two admins from deciding the same submission concurrently.
- Decisions must be idempotent/safe for duplicate callbacks.
- Prevent duplicate pending submissions and duplicate evidence files.

## 2.5 Discovery Preferences and Filters

Users can configure partner search filters persisted per user:

- Partner faculty.
- Partner academic year (angkatan).
- Partner gender: Male / Female / Semua.
- Relationship intent: Study Buddy / Just Friend / Dating.

Filter rules:

- Empty filter list means "Semua" for that dimension.
- A missing filter row defaults to all faculties, all years, all genders, and the viewer's own profile preference.
- Validate filters against configured campus metadata and constants.
- Do not invent additional gender compatibility rules beyond the user-selected explicit filter.
- Discovery must exclude: self, inactive accounts, incomplete profiles, unapproved accounts, discovery-disabled users, blocked/blocking users, already liked/passed candidates, and candidates not matching effective filters.
- Do not display email, Telegram ID, or Telegram username in discovery.
- Avoid duplicate candidates and respect pagination/filtering.
- Repeated callbacks must be idempotent; never trust callback data as source of truth.

## 2.6 Like, Matching, and Contact Reveal

- Discovery provides exactly three primary actions: Love (like), Pass, and Love + Note (like with an optional short intro note persisted on the like, previewed/editable/cancellable before sending, max 200 chars).
- Pass prevents normal rediscovery.
- A mutual like creates one unique match transactionally.
- Prevent duplicate likes, duplicate matches, self-matching, and cross-block interactions.
- Match canonical pair (`user_one_id < user_two_id`) with unique constraint.
- Discovery preferences are search filters and continue to gate discovery recommendations and Discovery Love. They must not block explicit Love Back through Likes You: pressing Love on an incoming Like is explicit acceptance and creates a mutual Match even when relationship preferences differ, while self-like, block, account eligibility, duplicate-match, and transaction safeguards remain enforced.
- Notify both users of a new match with revealed usernames/chat links where available and incoming note; notification failure must never roll back a committed match.
- Users can view matches, open match details, see incoming notes, and unmatch with confirmation.
- When a match is active, opposite Telegram username is revealed automatically and chat link built if username exists. Unmatch or Block hides username/chat link and notes.
- Unmatch marks the match unmatched and does not delete existing likes. Block separately marks active matches unmatched and prevents future interactions.
- New likes notify the receiver neutrally (no sender identity) with `Mau lihat` and `Ngga dulu`. `Ngga dulu` must not create a Pass or Match and must not delete the like; the receiver can still open the profile and Love later. Notify only for genuinely new likes; duplicate likes/callbacks must not send duplicate notifications.
- Likes You lists pending incoming likes FIFO with pagination and excludes inactive/unapproved/sender-without-username, already passed, mutual/matched (including unmatched), and blocked pairs. Validate callbacks server-side; stale callbacks must be safe no-ops.
- Match detail must always use the latest Telegram username and build the chat link from it, never a stale stored copy.

## 2.7 Safety, Moderation, and Account Deletion

- Users can block others. Blocking removes the blocked account from discovery, prevents new likes/matches/interactions, and unmatches active matches.
- Users can report others with controlled category and optional explanation. Prevent duplicate open reports for the same pair and apply rate limits.
- Public Bot has no admin commands/callbacks or admin functionality. Admin functionality lives only in the separate Admin Bot (`@TMADMN_bot`), protected by chat-private + `ADMIN_TELEGRAM_IDS` middleware and Argon2id password login (`ADMIN_BOT_PASSWORD_HASH`) with sessions/lockout. Admin authorization is enforced in services, not only by hiding buttons; actions are logged.
- Users can delete their account via settings. Evidence files are deleted safely, and related DB rows cascade. A failed evidence deletion must not leave the account deleted while leaving orphaned evidence; fail and report clearly.
- No anonymous relay chat; contact reveal is limited to automatic username/chat link while a match is active.

---

# 3. TECHNOLOGY STACK

| Layer | Technology |
|---|---|
| Language | Python 3.12+ |
| Telegram framework | aiogram 3 |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2 async |
| Migrations | Alembic |
| Validation | Pydantic / Pydantic Settings |
| Testing | Pytest, pytest-asyncio |
| Lint | Ruff |
| Deployment | Docker, Docker Compose |
| Version control | Git |
| Packaging | pyproject.toml |

Do not introduce microservices, Kubernetes, Redis, paid AI APIs, web frontend, message brokers, unnecessary SaaS, or FastAPI without explicit owner approval. `SECRET_KEY` is not used by Phase 1; do not add unused secrets.

---

# 4. ARCHITECTURE

Modular Monolith with layered architecture:

- **Presentation (`app/bot/`)**: Telegram handlers, commands, callbacks, inline/reply keyboards, FSM states, user-facing messages. No complex business logic or direct SQL.
- **Application (`app/modules/*/service.py`)**: use cases, orchestration, transaction boundaries, authorization, validation.
- **Domain (`app/core/constants.py`, schemas, rules)**: enums, validation, business rules. Must not depend on aiogram.
- **Infrastructure (`app/database/`, `app/integrations/`, repositories)**: SQLAlchemy models/repositories, private file storage, external adapters.

Rules:

- Repositories contain data access only, no Telegram logic.
- Database access centralized.
- Avoid circular imports, dead code, unused dependencies.
- Use explicit exception handling and structured logging.
- Async I/O used correctly.
- Strong typing and small cohesive functions.
- The database is the source of truth; long-lived business data is never stored only in FSM memory.

## 4.1 Module Layout (actual)

```text
app/
  core/            config, database, logging, constants, exceptions
  database/        base, models
  integrations/    storage (private filesystem adapter)
  modules/
    authentication/  user identity, account lifecycle, deletion
    verification/    Campus Outfit submissions, review, evidence lifecycle
    profiles/        seven-field profile management, visibility
    discovery/       persistent filters and candidate query
    likes/           like/pass, mutual detection
    matching/        matches, active-match reveal, notes, unmatch
    moderation/      block, report
    administration/  admin stats, search/detail, reports review, moderation, verification decisions, audit logs
  bot/             Public Bot dispatcher, middlewares, handlers, keyboards, states, utils
  admin_bot/       @TMADMN_bot dispatcher, auth, admin/private-chat middleware, handlers, keyboards, states
```

Create modules only when needed; do not create empty abstractions just to match a tree.

## 4.2 Configuration

Use Pydantic Settings with `.env` (never commit `.env`). `.env.example` contains placeholders only. Relevant variables:

- `APP_ENV`, `APP_NAME`, `LOG_LEVEL`
- `BOT_TOKEN` (Public Bot; also used by Admin Bot for user notifications)
- `ADMIN_BOT_TOKEN` (separate Admin Bot `@TMADMN_bot`, required to start Admin Bot)
- `ADMIN_BOT_PASSWORD_HASH` (Argon2id hash; required to start/login Admin Bot; never plaintext)
- `ADMIN_BOT_SESSION_TTL_MINUTES`, `ADMIN_BOT_MAX_LOGIN_ATTEMPTS`, `ADMIN_BOT_LOCKOUT_MINUTES`
- `DATABASE_URL`
- `ADMIN_TELEGRAM_IDS`
- `ACADEMIC_YEARS`, `ACADEMIC_YEAR_MIN`, `ACADEMIC_YEAR_MAX`
- `FACULTIES`
- `DISCOVERY_PAGE_SIZE`
- `LIKE_MAX_PER_MINUTE`, `REPORT_MAX_PER_HOUR`
- `CAMPUS_OUTFIT_PENDING_TTL_HOURS`
- `CAMPUS_OUTFIT_PRIVATE_DIR`
- `CAMPUS_OUTFIT_MAX_PHOTO_BYTES`
- Compose database variables `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`

Validate required configuration at startup and fail clearly when missing.

---

# 5. DATABASE

Core entities:

1. `User`
2. `Profile`
3. `CampusOutfitVerification`
4. `DiscoveryFilter`
5. `Like`
6. `Pass`
7. `Match`
8. `Block`
9. `Report`
10. `AdminAuditLog`

Security/integrity requirements:

- Use foreign keys, unique constraints, check constraints, indexes, and timezone-aware timestamps.
- Use transactions and row locking where concurrency matters.
- Store normalized emails if legacy columns exist; do not build active features on them.
- Never store evidence photo binary or Telegram file URL in the database. Store only opaque `storage_key`.
- Migrations only through Alembic. Never edit an already-applied migration or manually alter production schema.
- Phase 1 migrations: initial schema, legacy KTM/filter/consent migration, and `c1d2e3f4a5b6_campus_outfit_verification.py` which creates `campus_outfit_verifications` and drops `ktm_verifications` without backfill.
- Migration `f6a7b8c9d0e1_love_note_contact_reveal.py` adds `likes.note` with a 200-character check and drops match consent columns (downgrade restores consent columns and drops `likes.note`).
- Migration `e5f6a7b8c9d0_admin_audit_logs.py` creates/drops `admin_audit_logs` for verification decisions, report moderation, and user moderation audit trail.
- Evidence lifecycle: committed decision before deletion; clear `storage_key` in a second transaction after confirmed deletion; retain on failure for retry.

---

# 6. SECURITY AND PRIVACY

- Never hardcode or commit credentials, tokens, SMTP passwords, database passwords, or `.env` contents.
- Never log plaintext secrets, evidence contents, Telegram file URLs, or unnecessary private data. `storage_key` may only be logged on cleanup failure for operator action.
- Validate all user-controlled input.
- Validate ownership and authorization on every sensitive operation.
- Enforce rate limits on abuse-prone actions (OTP-free registration abuse, likes, reports).
- Private storage: directory permission `0700`, file permission `0600`, random storage keys, magic-byte validation, size limits, path traversal protection, atomic creation, safe idempotent deletion.
- No public URL for evidence.
- Never expose internal identifiers or stack traces to Telegram users.
- Notification failures must not undo successful DB mutations.
- Database failures must not be silently swallowed.

---

# 7. TESTING AND QUALITY

Use Pytest with isolated test database. Never run destructive tests against production.

Test categories required:

- **Unit**: config, admin auth/password hash/session/lockout, profile validation, filter validation, username normalization, input validation.
- **Integration**: registration identity, consent/photo submission, pending/approved/rejected statuses, resubmission, admin authorization, decision-before-delete ordering, deletion failure retention and retry, expiry, concurrent decisions, duplicate submissions, legacy no-backfill, profile, filters, discovery, like/pass, Love + Note persistence, matching, active-match username reveal, unmatch/block reveal revocation, report, moderation, account deletion, cascades.
- **Functional**: full Public Bot journeys from `/start`, consent/upload, status, approval/rejection, profile wizard/edit, filters, discovery, Love/Pass/Love + Note with preview/edit/cancel, match notification, automatic username reveal, unmatch/block confirmation, report, no admin features, numeric navigation, account deletion; Admin Bot login/logout/wrong password lockout/password deletion, dashboard, numbered navigation, verification review, reports, users, activity.
- **Migration**: fresh upgrade to head, upgrade/downgrade/upgrade on a separate test database, constraints/indexes, seed idempotency.

Rules:

- Do not claim tests passed without running them.
- Do not weaken assertions or delete tests to make the suite pass.
- Run lint (`ruff check app scripts tests`) and the full test suite after changes.
- Keep documentation synchronized with actual implementation.

---

# 8. DEPLOYMENT

- Target: free-tier cloud VM with Docker Compose, subject to provider availability/quotas.
- Separate `db`, `bot` (Public Bot), and `admin_bot` (`@TMADMN_bot`) services; PostgreSQL private to internal Docker network; no published DB port.
- Persistent `postgres_data` volume; private `campus_outfit_private` volume for temporary evidence.
- Health checks, restart policies, environment-based secrets, reproducible builds.
- `bot` container runs `alembic upgrade head` before `python -m app.main`; `admin_bot` waits for `bot` health and runs `python -m app.admin_bot.main`. Admin Bot requires `ADMIN_BOT_TOKEN`, non-empty `ADMIN_TELEGRAM_IDS`, and valid `ADMIN_BOT_PASSWORD_HASH`; Public Bot token is used only to send user notifications.
- Structured JSON logging; graceful shutdown.
- Database backup with integrity verification and tested restore procedure. Evidence volume is not backed up. Never use `docker compose down -v` unless intentionally deleting data and with explicit approval.
- Production must run independently of the developer laptop.
- Do not run destructive migrations on production without backup and explicit approval.

---

# 9. WORKING RULES FOR AI AGENTS

1. Read this file and inspect the repository before changing anything.
2. Check `git status`; preserve uncommitted work from previous sessions and unrelated user changes.
3. Do not run destructive Git commands, reset, clean, or force-push. Do not commit or push unless explicitly asked.
4. Do not display `.env` contents or credentials.
5. Maintain Phase 1 and Phase 2 behavior; do not start Phase 3 work or bypass the Phase 2 audit before production.
6. Do not invent product decisions that affect privacy, gender compatibility, verification, contact sharing, or retention. If ambiguous, choose the safest implementation and document it, or ask the owner when it materially affects the product.
7. Never silently reintroduce KTM, email OTP verification, or removed features.
8. Keep changes focused; avoid unrelated refactors and unnecessary abstractions.
9. Verify with actual tests and lint before reporting completion.
10. Report remaining limitations honestly.

---

# 10. PHASE STATUS

## Phase 1 — Public Bot (implemented)

Implemented scope:

- Telegram registration/identity (no email/OTP).
- Campus Outfit Verification with explicit consent, private evidence storage, manual review lifecycle, expiry/cleanup, admin decision backend.
- Seven-field profile wizard/view/edit, optional description, discovery visibility toggle.
- Persistent discovery filters (faculty, angkatan, gender, preference).
- Discovery with Love/Pass/Love + Note, mutual matching, notifications, match list, automatic active-match username/chat reveal (always latest username), unmatch.
- Username requirement gate (`Cek Username Lagi`) for profile completion and all main features.
- Likes You incoming like notifications (`Mau lihat`/`Ngga dulu`), FIFO paginated pending queue, profile view with Love/Pass, duplicate-notification suppression, and safe stale callbacks.
- Block, report, account deletion; no admin functionality in Public Bot.
- Docker deployment files, backup/restore scripts, documentation.

## Phase 2 — Admin Bot (implemented, pending audit)

Implemented scope:

- Separate Admin Bot process (`app.admin_bot.main`) using `ADMIN_BOT_TOKEN`; shared backend, PostgreSQL, and evidence storage.
- Server-side admin authorization in middleware and services; private-chat-only handling for `ADMIN_TELEGRAM_IDS`; Argon2id password login via `ADMIN_BOT_PASSWORD_HASH`, in-memory session TTL, failed-attempt lockout, and password message deletion.
- Context-aware numbered navigation with next-action keyboards across Public and Admin Bot; Love/Pass/Love + Note discovery, match reveal, Unmatch/Block distinction.
- Dashboard statistics; Campus Outfit review queue/detail/evidence, approve/reject with rejection reason, user notifications via Public Bot token, commit-before-delete evidence lifecycle.
- Report management (status filters, detail, dismiss/suspend/ban), user search/detail (Telegram ID/profile name), suspend/ban/restore, and recent admin audit activity.
- `admin_audit_logs` persistence for verification decisions, report review, and user moderation, with migration `e5f6a7b8c9d0`.
- Phase 2 integration, functional, and startup tests; Docker Compose Admin Bot service and documentation updates.

Phase 2 production rollout requires all checks green and audit. Do not create Phase 3 or split phases without a real technical reason.
