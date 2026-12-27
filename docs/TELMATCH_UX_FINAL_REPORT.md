# TelMatch UX Final Report (ReplyKeyboard Standardization)

## Scope Completed

### Keyboard Policy

- All interactive user-facing actions in the Public Bot and Admin Bot now use contextual `ReplyKeyboardMarkup` screens.
- Exactly two authorized InlineKeyboard surfaces remain, implemented in `app/bot/keyboards/discovery.py`:
  1. `match_notification_keyboard()` — the chat URL button on a successful Match notification when the partner has a username.
  2. `chat_open_keyboard()` — the match-detail chat prompt, containing the chat URL button and the `Bukan chat dengan @username` decline callback.
- Telegram limitations are handled without extra inline buttons: one message cannot carry both inline and reply keyboards, and reply keyboard buttons cannot be URL buttons.
- No other inline keyboard is constructed by application code. The unit policy test parses all `app/**/*.py` files to enforce this.

### Public Bot

- Main menu remains the compact numeric ReplyKeyboard `1 2 3 4` / `5 6 7`; profile and settings use their contextual `1 2 3` ReplyKeyboards.
- Discovery candidate actions (`💗`, `👎`, `💌`, `⋯`, `🏠`), options (`🚫 Blokir`, `⚠️ Laporkan`, `🔍 Filter`, `Kembali`), Love + Note input/preview, empty state, and filters all use ReplyKeyboards.
- Liker profiles and incoming-like notifications use ReplyKeyboards:
  - Incoming Like: `💗 Mau lihat` and `🙈 Ngga dulu`; `Ngga dulu` does not create a Pass or Match and does not delete the Like.
  - Likes You lists are numbered with paging and `Cari Profil` / `Menu Utama`; the prompt reads `Pilih nomor Like untuk membuka profil pengirimnya.`
  - Liker profile: `💗 Love`, `👎 Pass`, `↩️ Kembali ke Daftar`, `🏠 Menu Utama`.
- Match flows use ReplyKeyboards:
  - Match success sends the authorized inline chat URL (when available) and a separate ReplyKeyboard with `Lihat Match`, `Cari Profil`, `Menu Utama`.
  - Match detail ReplyKeyboard carries `💬 Buka Chat`, `💔 Unmatch`, `🚫 Blokir`, `Kembali ke Daftar`, `Menu Utama`.
  - `💬 Buka Chat` sends the authorized inline prompt; declining acknowledges without changing data and returns to detail.
  - Unmatch and Block confirmations use ReplyKeyboard `Ya, Unmatch` / `Batal` and `Ya, Blokir Pengguna` / `Batal`.
- Campus Outfit consent/resubmission/status actions, username gate (`Cek Username Lagi`), reports, blocks/unblock, and settings/delete confirmations use ReplyKeyboards. Account deletion uses `Ya, Hapus Akun` / `Batal`; post-delete uses `Buat Akun Baru` / `Nanti Saja`.
- Global notification/status actions are registered through `app/bot/handlers/actions.py`, before the fallback handler, without intercepting free-text wizard input.
- Removed duplicate success messages after Unmatch and Block in `app/bot/handlers/matches.py`.

### Admin Bot

- Login uses ReplyKeyboard `Batal Login`; after login the descriptive ReplyKeyboard is `[Verifikasi][Laporan]` / `[Cari User][Dashboard]` / `[Aktivitas][Logout]`.
- Menu-label handlers are state-scoped to non-input states, so `Dashboard` can still be typed as a rejection reason or search query.
- Verification queue is numbered with paging and `Segarkan` / `Kembali ke Menu`; detail uses `Setujui` / `Tolak` / `Kembali ke Antrean`; rejection reason input uses ReplyKeyboard `Batal`.
- Reports use numbered lists, status tabs, detail actions `Suspend` / `Ban` / `Tolak`, and confirmation `Ya, Suspend` / `Ya, Ban` / `Batal`.
- User search uses a `Batal` input keyboard when active. Results are numbered; detail provides `Suspend` / `Ban` / `Pulihkan`, `Cari Pengguna`, and `Kembali ke Menu` with confirmations as ReplyKeyboards.
- Activity and logout are ReplyKeyboard screens; all logout paths reset the keyboard to `Login Admin`.
- Legacy callback handlers remain as validated compatibility shims where useful and do not render unauthorized inline keyboards.

### Preserved Behavior

- No database schema or Alembic migrations were changed.
- No `.env`, credentials, tokens, or secrets were read, printed, or modified.
- Existing Campus Outfit lifecycle, seven-field profile, filters/discovery, likes/matching, username reveal, unmatch/block/report moderation, account deletion, Admin password lockout, and audit logging behavior were preserved.
- Existing functional tests were updated for the ReplyKeyboard labels without weakening server-side behavior assertions.

## Files Changed (source/tests/docs)

- Core labels/states: `app/core/constants.py`, `app/bot/states/registration.py`, `app/admin_bot/states.py`.
- Public keyboards and handlers: `app/bot/keyboards/common.py`, `discovery.py`, `moderation.py`, `wizard.py`, `reply.py`; `app/bot/handlers/start.py`, `actions.py`, `verification.py`, `likes.py`, `matches.py`, `blocks.py`, `settings.py`, `reports.py`, `discovery.py`, `filters.py`, `profile.py`, `navigation.py`, `fallback.py`; `app/bot/dispatcher.py`; `app/bot/utils/notifications.py`, `profile_flow.py`, `username_gate.py`.
- Admin keyboards and handlers: `app/admin_bot/keyboards.py`, `navigation.py`, `middleware.py`, `handlers/auth.py`, `menu.py`, `verification.py`, `reports.py`, `users.py`, `activity.py`, `fallback.py`.
- Tests: `tests/unit/test_keyboard_policy.py` (new), `tests/unit/test_phase5_improvements.py`, `tests/unit/test_round3_features.py`, `tests/functional/test_bot_flows.py`, `tests/functional/test_admin_bot.py`.
- Docs: `docs/MANUAL_QA_PLAYBOOK.md`, this report, and synchronized README/architecture/requirements/deployment notes.

## Automated Verification

- Command: `.venv/bin/python -m pytest -q`
- Database: isolated temporary PostgreSQL at `127.0.0.1:55432/telmatch_test`; the application database at `127.0.0.1:5432` was not touched.
- Result: **223 passed**.
- Lint: `.venv/bin/python -m ruff check app scripts tests` → **All checks passed**.
- Coverage added/updated for:
  - AST enforcement that only the two authorized inline keyboard builders exist;
  - URL/decline payloads and primary public ReplyKeyboard builders;
  - Public verification, settings/delete, matches/chat/unmatch/block, incoming likes, like-profile lifecycle, blocks, and username gate;
  - Admin login cancel, descriptive menu routing, verification list/detail/reject/cancel, report tabs/detail/confirmation/cancel, user search/detail/confirmation/cancel, and activity;
  - Existing server-side security, lifecycle, duplicate-callback, and idempotency assertions.

Warnings observed in pytest output are Python 3.14 / `pytest-asyncio` deprecation and unregistered-mark warnings, not test failures.

## Limitations / Remaining Manual Steps

- Manual Telegram QA and live bot startup were not performed in this environment. Follow `docs/MANUAL_QA_PLAYBOOK.md` on real devices for the final check.
- Docker is unavailable in this environment; deployment/container checks were not run.
- Phase 2 Admin Bot production rollout remains pending the owner's audit/approval per `AGENTS.md`.
- Final readiness status: **READY FOR MANUAL QA**. No automated blocking defects remain.
