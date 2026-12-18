# AGENTS.md — TelMatch

> Main engineering and product instruction for all AI coding agents working on TelMatch.
>
> Version: 1.0.0  
> Project: TelMatch  
> Platform: Telegram  
> Architecture: Modular Monolith  
> Status: MVP Development

---

# 1. PROJECT IDENTITY

## 1.1 Overview

TelMatch is a Telegram-based student dating and social discovery platform exclusively designed for Telkom University students.

The product is inspired by LeoMatch:

https://t.me/leomatchbot

TelMatch allows verified students to discover other students, interact through likes, and establish connections through mutual matching.

The product focuses on three interaction preferences:

1. Dating
2. Just Friend
3. Study Buddy

Dating is the primary product experience. Just Friend and Study Buddy are alternative discovery modes.

## 1.2 Product Philosophy

TelMatch should be:

- Simple to use.
- Privacy-conscious.
- Lightweight.
- Easy to maintain.
- Reliable.
- Affordable to operate.
- Designed around Telegram interactions.

The application should feel like a straightforward social discovery experience, not a complicated social network.

Do not introduce unnecessary features, onboarding questions, profile attributes, or infrastructure.

## 1.3 Product Priorities

In order of importance:

1. User privacy and safety.
2. Correct authentication and verification.
3. Correct profile management.
4. Reliable discovery.
5. Correct like and mutual matching behavior.
6. Good Telegram user experience.
7. Maintainable architecture.
8. Low operational cost.

---

# 2. ABSOLUTE PRODUCT RULES

These rules override assumptions made by AI coding agents.

## 2.1 Platform

- Telegram is the primary and only user-facing platform for the MVP.
- Do not build a separate website.
- Do not build a separate mobile application.
- Do not introduce a frontend framework.
- Use Telegram Bot API for user interaction.

An internal administrative interface may be considered in a later phase, but it is not part of the initial MVP.

## 2.2 User Profile — EXACTLY SEVEN FIELDS

Every user-facing profile must contain exactly these seven fields:

| No. | Field | Description |
|---|---|---|
| 1 | Foto | User profile picture |
| 2 | Gender | M / F |
| 3 | Nama | Display name |
| 4 | Angkatan | Academic entry year |
| 5 | Fakultas | Faculty |
| 6 | Deskripsi | Short self-introduction |
| 7 | Preferensi | Dating / Just Friend / Study Buddy |

**These seven fields are FINAL.**

Do not add, remove, rename, or replace any of these fields without explicit approval from the project owner.

### Field Details

**Foto**
- Users upload their profile picture through Telegram.
- Store Telegram `file_id` as the photo reference.
- Allow users to replace their photo.
- Validate that the uploaded content is an acceptable image.
- Handle missing or inaccessible Telegram file references gracefully.

**Gender**
- Only two supported values:
  - `M`
  - `F`
- Store normalized values.
- Display user-friendly labels in Telegram.

**Nama**
- User-defined display name.
- Do not require a legal name.
- Apply reasonable length validation.

**Angkatan**
- Represents the student's academic entry year.
- Use a configurable list or validated year range.
- Do not confuse academic year with current semester.

**Fakultas**
- Represents the student's faculty.
- Use configurable Telkom University faculty options.
- Do not invent faculty names.
- Keep the faculty list maintainable without changing business logic.

**Deskripsi**
- Short user-written introduction.
- Apply a reasonable maximum character limit.
- Prevent excessively long descriptions.
- Escape or safely format user-provided content before displaying it.

**Preferensi**

Only these three values are allowed:

```python
DATING = "dating"
JUST_FRIEND = "just_friend"
STUDY_BUDDY = "study_buddy"
```

Display labels:

- Dating
- Just Friend
- Study Buddy

Users can change their preference at any time.

### Forbidden Additional Profile Fields

Do not add:

- Date of birth.
- Age.
- Relationship status.
- Phone number.
- Email address.
- Telegram username.
- Telegram ID.
- Height.
- Weight.
- Hobbies.
- Interests.
- Location.
- Social media links.
- Additional personal questions.

Authentication and system metadata are not profile fields. They belong to their respective database entities.

## 2.3 No Invented Product Decisions

If a feature requires a product decision that has not been specified:

1. Inspect existing documentation.
2. Inspect existing implementation.
3. Determine whether a safe default is possible.
4. Ask the project owner if the decision materially affects privacy, matching behavior, or product experience.

Never silently introduce new requirements.

---

# 3. MVP FUNCTIONAL REQUIREMENTS

The MVP must provide the following functionality.

## 3.1 Authentication

- Telegram account identification.
- Institutional email registration.
- Email OTP verification.
- Verified account persistence.
- Registration state management.

## 3.2 Profile

- Create profile.
- Upload profile photo.
- Select gender.
- Enter display name.
- Select academic entry year.
- Select faculty.
- Write description.
- Select discovery preference.
- View profile.
- Edit profile.
- Replace profile photo.

## 3.3 Discovery

- Discover other verified students.
- Display student profiles.
- Like profiles.
- Pass profiles.
- Navigate between profiles.
- Respect discovery visibility.
- Respect blocking and moderation rules.

## 3.4 Matching

- Detect mutual likes.
- Create unique matches.
- Notify both users.
- View match list.
- Unmatch.

## 3.5 Safety

- Block users.
- Report users.
- Disable discovery.
- Suspend accounts.
- Ban accounts.

## 3.6 Administration

- Basic administrative authorization.
- View basic user statistics.
- Review reports.
- Suspend or ban accounts.
- Manage configurable campus metadata where authorized.

Do not implement advanced administrative dashboards in the MVP.

---

# 4. USER AUTHENTICATION AND VERIFICATION

## 4.1 Verification Strategy

Use institutional email OTP verification.

The objective is to restrict access to people who can access an authorized Telkom University email address without collecting sensitive identity documents.

Do not request:

- KTM.
- KTP.
- NIM.
- SSO passwords.
- Academic portal credentials.
- Screenshots of student identity documents.

Email verification proves access to the mailbox, not necessarily current active student status.

Do not advertise stronger verification guarantees than the system actually provides.

## 4.2 Registration Flow

Expected flow:

1. User opens the bot.
2. User sends `/start`.
3. Bot checks whether the Telegram account already exists.
4. If new, request institutional email.
5. Validate the email domain against an allowlist.
6. Generate a six-digit OTP.
7. Send OTP through the configured email provider.
8. User submits the OTP.
9. Validate OTP.
10. Mark the account as verified.
11. Continue to profile registration.

Returning users should be recognized through their Telegram account identity.

Do not ask returning users to register again unnecessarily.

## 4.3 OTP Security

Requirements:

- Six-digit numeric OTP.
- Five-minute expiration.
- Store only a secure hash of the OTP.
- Limit verification attempts.
- Apply resend cooldowns.
- Apply registration rate limits.
- Invalidate previous OTPs when issuing a new one.
- Prevent OTP reuse.
- Prevent duplicate email registration.
- Never log plaintext OTP values in production.

Use cryptographically secure random generation.

Do not use ordinary pseudo-random generators for security-sensitive OTP generation.

## 4.4 Email Provider

Implement email delivery behind an adapter interface.

The authentication module must not depend directly on a specific email provider.

Requirements:

- Configurable SMTP credentials.
- Clear delivery failure handling.
- Timeout handling.
- No credential leakage.
- Testable email service.

Do not use personal campus email credentials without authorization.

Do not assume that email delivery is free. Document provider limitations and costs.

The application must not falsely report successful verification email delivery when sending fails.

---

# 5. USER PROFILE MANAGEMENT

## 5.1 Profile Completion

A user cannot enter discovery until:

- Their account is verified.
- All seven profile fields are completed.
- Their account is not suspended or banned.

## 5.2 Registration Interaction

Use Telegram-native interaction.

Recommended sequence:

1. Upload photo.
2. Select gender.
3. Enter name.
4. Select academic entry year.
5. Select faculty.
6. Enter description.
7. Select preference.
8. Show profile preview.
9. Confirm profile creation.

The user must be able to go back and correct previous answers.

## 5.3 Profile Editing

Users must be able to:

- Change photo.
- Change gender.
- Change name.
- Change academic year.
- Change faculty.
- Change description.
- Change preference.

Changing a profile must not accidentally create another account.

## 5.4 Profile Visibility

Provide a way to disable and re-enable discovery.

When discovery is disabled:

- The profile must not appear in new discovery results.
- The user must not receive new likes through normal discovery.
- Existing matches should remain stored unless the user explicitly unmatches or deletes their account.

Do not delete profile information just because visibility is disabled.

---

# 6. DISCOVERY SYSTEM

## 6.1 General Behavior

Discovery is the core interaction experience.

The bot displays one candidate profile at a time.

A profile should display:

- Photo.
- Name.
- Gender.
- Academic year.
- Faculty.
- Description.
- Preference.

Do not display institutional email, Telegram ID, or private account information.

## 6.2 Candidate Eligibility

A candidate must:

- Have a verified account.
- Have a completed profile.
- Have an active account.
- Have discovery enabled.
- Not be blocked by the current user.
- Not have blocked the current user.
- Not be excluded by existing discovery rules.
- Satisfy the configured preference compatibility rules.

## 6.3 Preference Compatibility

The three discovery modes are:

- Dating.
- Just Friend.
- Study Buddy.

Keep these modes separate by default.

Do not automatically mix candidates from different modes.

For the initial MVP, only show candidates with the same selected preference unless the project owner explicitly approves cross-mode matching.

## 6.4 Gender Matching Rules

Gender is stored as a profile attribute with values `M` and `F`.

However, the profile specification does not include a separate preferred-gender field.

Therefore:

- Do not invent a new profile field.
- Do not assume a user's preferred gender based on their own gender.
- Do not silently implement heterosexual-only or same-gender-only discovery.
- Keep gender available as profile information.
- Ask the project owner before implementing gender-based candidate restrictions.

This is a product decision, not something the coding agent should guess.

## 6.5 Like and Pass

Each discovery action must be processed safely.

Requirements:

- A user cannot like themselves.
- A user cannot interact with blocked accounts.
- Repeated callbacks must not create duplicate records.
- Duplicate Telegram callback submissions must be handled safely.
- A passed profile should not repeatedly reappear under normal discovery behavior.

Use database constraints and service-level validation.

Do not trust Telegram callback data as the source of truth.

---

# 7. MATCHING SYSTEM

## 7.1 Mutual Like

A match occurs when:

- User A likes User B.
- User B likes User A.

The application then creates a match.

## 7.2 Matching Requirements

- Prevent self-matching.
- Prevent duplicate matches.
- Prevent duplicate notifications caused by repeated callbacks.
- Handle concurrent likes.
- Use database transactions.
- Maintain a canonical user pair representation.
- Verify both users are eligible before creating a match.

## 7.3 Match Notification

When a match is created:

- Notify User A.
- Notify User B.
- Provide a way to view the match.
- Do not reveal private information automatically.

If notification delivery fails, preserve the match in the database.

Notification failure must never roll back a successfully created match.

## 7.4 Match Management

Users should be able to:

- View existing matches.
- Open match details.
- Unmatch.

Unmatching must be handled safely and consistently.

---

# 8. COMMUNICATION AND CONTACT PRIVACY

A successful match does not automatically grant access to personal contact information.

Rules:

- Never reveal institutional email addresses.
- Never reveal Telegram IDs.
- Never reveal phone numbers.
- Never automatically reveal usernames.
- Do not assume mutual matching means consent to share contact information.

For the initial MVP:

- Notify users about mutual matches.
- Provide a match details screen.
- Keep contact sharing disabled unless explicitly approved.

Anonymous bot-mediated chat can be implemented as a later feature.

If anonymous chat is introduced, it must include:

- Sender and receiver identification internally.
- Abuse reporting.
- Blocking.
- Rate limiting.
- Message delivery handling.
- Clear user consent.

---

# 9. MODERATION AND USER SAFETY

## 9.1 Block

Users must be able to block other users.

Blocking must:

- Remove the blocked account from discovery.
- Prevent new likes between the two accounts.
- Prevent new matches between the two accounts.
- Prevent future interactions.
- Preserve necessary moderation records.

## 9.2 Report

Users must be able to report another account.

A report should contain:

- Reporter.
- Reported user.
- Report category.
- Optional explanation.
- Timestamp.
- Review status.

Do not collect unnecessary information during reporting.

## 9.3 Moderation Actions

Administrators can:

- Review reports.
- Suspend accounts.
- Ban accounts.
- Restore accounts where appropriate.

All administrative moderation actions should be logged.

## 9.4 Account Deletion

Provide a clear account deletion mechanism.

Account deletion must consider:

- Personal profile information.
- Email verification records.
- Likes.
- Matches.
- Reports.
- Blocks.
- Necessary moderation records.

Delete or anonymize personal information according to the documented retention policy.

Do not retain personal data indefinitely without a valid reason.

---

# 10. TELEGRAM USER EXPERIENCE

## 10.1 UX Principles

The bot should be:

- Straightforward.
- Consistent.
- Easy to navigate.
- Mobile-friendly.
- Responsive.
- Clear in its feedback.

Avoid complicated command structures.

Use inline keyboards where appropriate.

## 10.2 Suggested Main Menu

The initial main menu may contain:

- Discover.
- My Profile.
- My Likes.
- My Matches.
- Settings.

Do not introduce unnecessary menu items.

## 10.3 Callback Handling

- Validate callback ownership.
- Validate referenced entities.
- Handle stale callbacks.
- Avoid processing duplicate callbacks.
- Provide clear feedback.
- Avoid exposing internal errors to users.

## 10.4 Conversation State

Use aiogram FSM for multi-step registration and profile editing.

Requirements:

- Clear state transitions.
- Handle cancellation.
- Handle unexpected input.
- Prevent users from getting stuck.
- Support returning to previous steps where practical.

Do not store long-lived business data exclusively in in-memory FSM state.

The database is the source of truth.

---

# 11. TECHNOLOGY STACK

Use the following technologies unless the project owner explicitly approves a change.

| Layer | Technology |
|---|---|
| Language | Python 3.12+ |
| Telegram framework | aiogram 3 |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2 |
| Migrations | Alembic |
| Validation | Pydantic |
| Configuration | Pydantic Settings |
| Testing | Pytest |
| Containerization | Docker |
| Orchestration | Docker Compose |
| Version control | Git |
| Package management | pyproject.toml |

## 11.1 Restrictions

Do not introduce:

- Microservices.
- Kubernetes.
- Redis without a demonstrated requirement.
- Mandatory paid AI APIs.
- A separate web frontend.
- Unnecessary message brokers.
- Unnecessary analytics platforms.
- Unnecessary SaaS dependencies.
- FastAPI for the initial MVP.

Use asynchronous database and Telegram operations appropriately.

---

# 12. SOFTWARE ARCHITECTURE

## 12.1 Architecture Style

Use a Modular Monolith.

All primary application modules run in one deployable application.

Do not split the application into multiple services prematurely.

## 12.2 Layer Responsibilities

### Presentation Layer

Responsible for:

- Telegram handlers.
- Commands.
- Callback queries.
- Inline keyboards.
- FSM states.
- User-facing messages.

### Application Layer

Responsible for:

- Business workflows.
- Use cases.
- Service orchestration.
- Transaction boundaries.

### Domain Layer

Responsible for:

- Business rules.
- Entities.
- Enums.
- Validation rules.
- Matching behavior.

### Infrastructure Layer

Responsible for:

- Database access.
- SQLAlchemy repositories.
- Email delivery.
- Telegram integrations.
- External service adapters.

## 12.3 Separation Rules

- Handlers must not contain complex business logic.
- Repositories must not contain Telegram-specific logic.
- Domain logic must not depend on aiogram.
- Database access must be centralized.
- External services must be accessed through clear interfaces.
- Avoid circular imports.

---

# 13. PROJECT STRUCTURE

Use the following as the intended structure.

```text
telmatch/
├── app/
│   ├── main.py
│   ├── bot.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── logging.py
│   │   ├── security.py
│   │   ├── exceptions.py
│   │   └── constants.py
│   │
│   ├── bot/
│   │   ├── dispatcher.py
│   │   ├── handlers/
│   │   │   ├── start.py
│   │   │   ├── registration.py
│   │   │   ├── verification.py
│   │   │   ├── profile.py
│   │   │   ├── discovery.py
│   │   │   ├── likes.py
│   │   │   ├── matches.py
│   │   │   ├── settings.py
│   │   │   ├── reports.py
│   │   │   └── admin.py
│   │   │
│   │   ├── keyboards/
│   │   ├── middlewares/
│   │   └── states/
│   │
│   ├── modules/
│   │   ├── authentication/
│   │   │   ├── service.py
│   │   │   ├── repository.py
│   │   │   └── schemas.py
│   │   │
│   │   ├── profiles/
│   │   │   ├── service.py
│   │   │   ├── repository.py
│   │   │   └── schemas.py
│   │   │
│   │   ├── discovery/
│   │   │   ├── service.py
│   │   │   ├── filters.py
│   │   │   └── repository.py
│   │   │
│   │   ├── likes/
│   │   │   ├── service.py
│   │   │   └── repository.py
│   │   │
│   │   ├── matching/
│   │   │   ├── service.py
│   │   │   └── repository.py
│   │   │
│   │   ├── moderation/
│   │   │   ├── service.py
│   │   │   └── repository.py
│   │   │
│   │   └── administration/
│   │       ├── service.py
│   │       └── repository.py
│   │
│   ├── database/
│   │   ├── models/
│   │   └── migrations/
│   │
│   ├── integrations/
│   │   ├── email/
│   │   │   ├── base.py
│   │   │   └── smtp.py
│   │   └── telegram/
│   │
│   └── templates/
│       ├── messages/
│       └── emails/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── functional/
│
├── scripts/
│   ├── create_admin.py
│   ├── seed_data.py
│   └── backup_database.sh
│
├── deployment/
│   ├── Dockerfile
│   └── docker-compose.yml
│
├── docs/
│   ├── architecture.md
│   ├── database-design.md
│   ├── requirements.md
│   ├── privacy-policy.md
│   └── deployment.md
│
├── alembic.ini
├── pyproject.toml
├── .env.example
├── .gitignore
├── README.md
└── AGENTS.md
```

This is a target structure, not an instruction to create empty files.

Create modules when they are needed.

Do not create unnecessary abstractions simply to match the directory tree.

---

# 14. DATABASE DESIGN

## 14.1 Core Entities

Expected database entities:

1. User
2. Profile
3. EmailVerification
4. Like
5. Match
6. Block
7. Report

Additional entities may be introduced only when justified by an actual requirement.

## 14.2 User Entity

The User entity represents authentication and account-level information.

Suggested attributes:

```python
id
telegram_id
email
email_verified
account_status
created_at
updated_at
```

Rules:

- `telegram_id` must be unique.
- `email` must be unique.
- Store normalized email addresses.
- Account status must use controlled values.
- Do not expose internal identifiers to other users.

## 14.3 Profile Entity

The Profile entity must contain exactly these seven user-facing attributes:

```python
id
user_id
photo_file_id
gender
name
academic_year
faculty
description
preference
created_at
updated_at
```

The seven profile attributes are:

- `photo_file_id`
- `gender`
- `name`
- `academic_year`
- `faculty`
- `description`
- `preference`

`id`, `user_id`, `created_at`, and `updated_at` are technical database metadata, not additional profile fields.

## 14.4 Allowed Values

Gender:

```python
M = "M"
F = "F"
```

Preference:

```python
DATING = "dating"
JUST_FRIEND = "just_friend"
STUDY_BUDDY = "study_buddy"
```

Use application-level validation and database constraints where appropriate.

## 14.5 Like Entity

Suggested attributes:

```python
id
sender_id
receiver_id
created_at
```

Rules:

- Sender and receiver must be different.
- A user pair must not create duplicate active likes.
- Use appropriate unique constraints.
- Handle repeated interactions consistently.

## 14.6 Match Entity

Suggested attributes:

```python
id
user_one_id
user_two_id
status
matched_at
updated_at
```

Rules:

- Normalize the user pair.
- Enforce pair uniqueness.
- Prevent self-matches.
- Maintain consistent match status.
- Use transactions when creating matches.

## 14.7 Block Entity

Suggested attributes:

```python
id
blocker_id
blocked_id
created_at
```

Prevent duplicate blocks and self-blocking.

## 14.8 Report Entity

Suggested attributes:

```python
id
reporter_id
reported_user_id
category
description
status
created_at
reviewed_at
```

Use controlled report categories and review statuses.

## 14.9 Database Integrity

- Use foreign keys.
- Use appropriate indexes.
- Use timezone-aware timestamps.
- Use transactions.
- Use constraints for important business rules.
- Avoid unnecessary duplicated information.
- Use Alembic for all schema changes.
- Do not manually alter production schemas.

---

# 15. SECURITY REQUIREMENTS

Security is mandatory, not optional.

## 15.1 Secrets

- Never hardcode credentials.
- Never commit `.env`.
- Never expose bot tokens.
- Never expose SMTP passwords.
- Never expose database passwords.
- Never print secrets in logs.
- Never include secrets in error messages.

## 15.2 Input Validation

Validate all user-controlled input:

- Email.
- OTP.
- Name.
- Description.
- Academic year.
- Faculty.
- Gender.
- Preference.
- Telegram callback data.

Do not trust user input simply because it comes through Telegram.

## 15.3 Authorization

- Verify user identity on every sensitive operation.
- Restrict administrative handlers.
- Never rely solely on hidden buttons for authorization.
- Validate ownership of profile and match records.
- Prevent unauthorized callback execution.

## 15.4 Rate Limiting

Apply limits to:

- OTP requests.
- OTP verification attempts.
- Profile creation.
- Like actions.
- Report submissions.
- Other abuse-prone operations.

## 15.5 Logging

Use structured logging.

Log operational events such as:

- Registration success/failure.
- Email delivery failure.
- Matching events.
- Moderation actions.
- Unexpected application errors.

Never log:

- Plaintext OTP values.
- Passwords.
- SMTP credentials.
- Bot tokens.
- Unnecessary private user data.

---

# 16. CONFIGURATION MANAGEMENT

Use Pydantic Settings.

Example `.env.example`:

```env
APP_ENV=development
APP_NAME=TelMatch

BOT_TOKEN=

DATABASE_URL=

SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=

ALLOWED_EMAIL_DOMAINS=

ADMIN_TELEGRAM_IDS=

LOG_LEVEL=INFO
```

Requirements:

- Validate required settings during startup.
- Fail clearly when mandatory configuration is missing.
- Separate development and production settings.
- Never include real credentials in `.env.example`.
- Keep configuration centralized.

Do not assume any specific Telkom University email domain before verification.

---

# 17. ERROR HANDLING AND RELIABILITY

## 17.1 General Rules

- Handle expected errors explicitly.
- Do not expose stack traces to Telegram users.
- Log unexpected errors with sufficient context.
- Provide understandable error messages.
- Avoid silent failures.

## 17.2 Telegram API Failures

Handle:

- Network timeouts.
- Telegram API errors.
- Invalid file references.
- Deleted or inaccessible messages.
- Blocked bot interactions.
- Rate-limit responses.

## 17.3 Database Failures

Handle:

- Connection failures.
- Transaction failures.
- Integrity violations.
- Query timeouts.
- Migration failures.

Do not swallow database errors and report successful operations.

## 17.4 Notifications

Notifications must be treated as a separate operation from critical database transactions.

A notification failure must not undo a successful match.

Where necessary, implement retry-safe notification delivery.

Do not introduce a message broker just to support basic notifications.

---

# 18. TESTING STRATEGY

Use Pytest.

## 18.1 Unit Tests

Test:

- OTP generation and verification.
- OTP expiration.
- OTP attempt limits.
- Email normalization.
- Profile validation.
- Gender validation.
- Preference validation.
- Discovery eligibility.
- Like behavior.
- Match creation rules.
- Blocking rules.
- Report validation.

## 18.2 Integration Tests

Test:

- Database persistence.
- Unique email enforcement.
- Unique Telegram ID enforcement.
- Profile creation and editing.
- Like persistence.
- Mutual matching.
- Duplicate match prevention.
- Concurrent like handling.
- Block behavior.
- Transaction rollback.

## 18.3 Functional Tests

Test complete user journeys:

1. New user registration.
2. Email verification.
3. Profile creation.
4. Profile editing.
5. Discovery.
6. Like and pass.
7. Mutual match.
8. Match notification.
9. Blocking.
10. Reporting.

## 18.4 Testing Rules

- Do not claim tests passed without running them.
- Do not remove tests just to make the suite pass.
- Do not weaken assertions to hide bugs.
- Use isolated test data.
- Do not run destructive tests against production databases.

---

# 19. CODE QUALITY

Follow these standards:

- Use type hints.
- Use descriptive naming.
- Prefer small functions.
- Keep modules cohesive.
- Avoid duplicated business logic.
- Avoid circular imports.
- Use asynchronous patterns correctly.
- Use dependency injection where appropriate.
- Handle exceptions explicitly.
- Keep code readable and maintainable.

Avoid:

- Unnecessary abstractions.
- Excessive inheritance.
- Overly complicated generic utilities.
- Large handlers containing unrelated logic.
- Global mutable state.
- Hardcoded business configuration.

Do not optimize prematurely.

Correctness and maintainability are more important than clever implementations.

---

# 20. DEPLOYMENT AND INFRASTRUCTURE

## 20.1 Deployment Goal

The target operational budget is Rp0.

Design the application to run on a suitable free-tier cloud VM, subject to actual provider availability, eligibility, quotas, and account restrictions.

Do not assume a free-tier service is permanently available.

## 20.2 Production Architecture

Initial deployment:

```text
Telegram Users
      |
      v
Telegram Bot API
      |
      v
Cloud VM
      |
      +----------------------+
      |                      |
      v                      v
Python Bot              PostgreSQL
Container               Container
      |                      |
      +----------------------+
                 |
                 v
          Persistent Storage
```

The bot uses Telegram Long Polling.

PostgreSQL must only be accessible through the private container network.

Do not expose the database port publicly.

## 20.3 Docker Requirements

Use Docker Compose.

Requirements:

- Separate bot and database services.
- Persistent PostgreSQL volume.
- Health checks where appropriate.
- Automatic restart policies.
- Environment-based configuration.
- Secure secret handling.
- Reproducible builds.

Do not store production secrets inside the Docker image.

## 20.4 Operational Requirements

Document:

- Initial deployment.
- Environment configuration.
- Database migration.
- Service startup.
- Service restart.
- Log inspection.
- Database backup.
- Database restoration.
- Application updates.

The production bot must run independently of the developer's laptop.

The developer must be able to shut down their laptop without interrupting the deployed bot.

## 20.5 Backup

Provide a database backup strategy.

Requirements:

- Regular backups.
- Backup integrity checks.
- Documented restoration procedures.
- Separate backup storage where feasible.
- No backup credentials in source control.

A backup process is not complete until restoration has been tested.

---

# 21. DEVELOPMENT WORKFLOW

Every coding task must follow this process.

## 21.1 Before Implementation

1. Read this AGENTS.md.
2. Inspect the existing repository.
3. Read the relevant documentation.
4. Understand the current architecture.
5. Identify the affected modules.
6. Check existing dependencies.
7. Determine the smallest reasonable implementation.

Do not assume the repository is empty.

Do not overwrite existing work without understanding it.

## 21.2 During Implementation

1. Make focused changes.
2. Preserve existing conventions.
3. Maintain module boundaries.
4. Add migrations when database changes are required.
5. Add tests for new business logic.
6. Handle expected failures.
7. Update documentation where relevant.

Do not make unrelated refactors.

Do not introduce dependencies without a clear reason.

## 21.3 After Implementation

1. Run relevant tests.
2. Run lint and formatting checks if configured.
3. Inspect modified files.
4. Review database changes.
5. Check for secret exposure.
6. Confirm the implementation matches requirements.
7. Summarize the changes.
8. Report test results honestly.
9. Identify remaining limitations.

---

# 22. GIT AND REPOSITORY RULES

- Never run destructive Git commands without explicit permission.
- Never force-push.
- Never overwrite unrelated user changes.
- Never reset or clean the working tree without permission.
- Never commit secrets.
- Never modify Git history without permission.
- Do not create commits unless explicitly requested.
- Preserve the current branch.
- Inspect `git status` before making changes.

When resolving merge conflicts, preserve unrelated user work and explain meaningful conflicts.

---

# 23. MVP SCOPE CONTROL

## 23.1 Required for MVP

- Telegram bot initialization.
- Institutional email verification.
- Seven-field profile registration.
- Profile editing.
- Telegram profile photo handling.
- Gender selection.
- Academic year selection.
- Faculty selection.
- Three discovery preferences.
- Discovery.
- Like and pass.
- Mutual matching.
- Match notifications.
- Match list.
- Unmatch.
- Block.
- Report.
- Basic admin moderation.
- Production deployment.
- Database backup and restore.

## 23.2 Explicitly Out of Scope

Unless explicitly requested, do not implement:

- Separate web application.
- Mobile application.
- Premium subscriptions.
- Payment integration.
- AI-powered matching.
- AI chatbots.
- Complex recommendation algorithms.
- Social media integrations.
- Location tracking.
- Phone number verification.
- KTM verification.
- SSO integration.
- Anonymous relay chat.
- Advanced analytics dashboard.
- Microservices.
- Kubernetes.

## 23.3 Scope Discipline

A feature being technically possible does not mean it belongs in the MVP.

Prefer a small, complete, reliable product over a large unfinished application.

---

# 24. DOCUMENTATION REQUIREMENTS

Maintain documentation that reflects the actual implementation.

Expected files:

### README.md

Must explain:

- Project overview.
- Main features.
- Technology stack.
- Installation.
- Local development.
- Environment setup.
- Running the bot.
- Running tests.

### docs/architecture.md

Must explain:

- System architecture.
- Module responsibilities.
- Application flow.
- External integrations.
- Deployment architecture.

### docs/database-design.md

Must explain:

- Entities.
- Attributes.
- Relationships.
- Constraints.
- Indexes.
- Migration strategy.

### docs/requirements.md

Must explain:

- Functional requirements.
- Non-functional requirements.
- User journeys.
- MVP boundaries.

### docs/privacy-policy.md

Must explain:

- Data collected.
- Purpose of collection.
- Data visibility.
- Data retention.
- Account deletion.
- Verification limitations.

### docs/deployment.md

Must explain:

- Hosting requirements.
- Docker deployment.
- Configuration.
- Migration.
- Backups.
- Restoration.
- Maintenance.

Do not describe planned functionality as implemented functionality.

---

# 25. AI AGENT BEHAVIOR

AI coding agents must act as responsible engineering assistants.

## 25.1 Decision Making

Agents may independently decide:

- Internal function names.
- Module organization within the established architecture.
- Implementation details.
- Test organization.
- Reasonable refactoring directly related to the task.

Agents must not independently change:

- User-facing profile fields.
- Product positioning.
- Verification requirements.
- Privacy policies.
- Matching compatibility rules.
- Data collection policies.
- MVP scope.
- Technology stack.

These require explicit approval when a change is necessary.

## 25.2 When Requirements Are Ambiguous

Do not guess when ambiguity affects:

- User privacy.
- Gender-based discovery.
- Preference compatibility.
- Contact sharing.
- Verification.
- Data retention.
- Account deletion.

Ask the project owner for clarification.

For low-impact implementation details, use the simplest reasonable approach and document the decision.

## 25.3 No Fake Completion

Never:

- Claim an implementation is complete when it is not.
- Claim tests passed without execution.
- Invent API responses.
- Invent configuration values.
- Assume a cloud service is free without verification.
- Hide known bugs.
- Silently skip important requirements.

Report actual results.

---

# 26. FINAL NON-NEGOTIABLE RULES

Every agent working on TelMatch must obey these rules:

1. Telegram is the main user-facing platform.
2. Use a Modular Monolith.
3. Use Python, aiogram 3, and PostgreSQL.
4. Verify students through institutional email OTP.
5. Never request sensitive student identity documents.
6. Every user-facing profile contains exactly seven fields.
7. The seven fields are Foto, Gender, Nama, Angkatan, Fakultas, Deskripsi, and Preferensi.
8. Gender only supports M and F.
9. Preference only supports Dating, Just Friend, and Study Buddy.
10. Do not invent gender-based discovery restrictions.
11. Never expose private authentication information.
12. Matching must be transaction-safe.
13. Blocking and reporting are required safety features.
14. Do not overengineer the MVP.
15. Do not add unapproved features.
16. Production must run independently of the developer's laptop.
17. Never commit secrets.
18. Never overwrite unrelated user work.
19. Test before claiming completion.
20. Keep documentation synchronized with the implementation.

---

# PROJECT OWNER DIRECTIVE

TelMatch is intentionally designed to be simple.

The objective is to build a reliable student dating and social discovery bot, not another complicated social media platform.

The complete user-facing profile is:

**Foto  
Gender: M/F  
Nama  
Angkatan  
Fakultas  
Deskripsi  
Preferensi: Dating / Just Friend / Study Buddy**

These fields are final and must not be expanded without explicit approval.

When in doubt, prioritize simplicity, privacy, and correctness.

**Build only what TelMatch actually needs.**
