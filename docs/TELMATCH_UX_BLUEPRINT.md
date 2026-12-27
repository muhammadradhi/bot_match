# TelMatch — LeoMatch UX Research & Redesign Blueprint

> **Status:** Historical research and target design; implementation completed — see `docs/TELMATCH_UX_FINAL_REPORT.md` for the actual final behavior and verification. Earlier audit findings and some inline-keyboard target sketches below describe the pre-implementation baseline and are superseded by the final ReplyKeyboard policy (only two authorized inline exceptions remain).  
> **Date:** 2026-12-24  
> **Target Audience:** OpenCode / Engineering Agent implementing the UX redesign  
> **Reference Product:** LeoMatch (`@leomatchbot`) via local screenshots in `contoh_ui_leo/`  
> **Goal:** *"LeoMatch-level simplicity, TelMatch-level functionality."*

---

## 1. Executive Summary

TelMatch already has a rich, well-structured backend covering all Phase 1 (Public Bot) and Phase 2 (Admin Bot) features, including Campus Outfit Verification, 7-field profiles, discovery filters, Love / Pass / Love + Note, active-match Telegram username reveal, Likes You queue, block/report moderation, account deletion, and a separate password-protected Admin Bot (`@TMADMN_bot`).

However, the **Telegram UX feels technical, fragmented, and fragile** compared to LeoMatch for five structural reasons discovered in the actual codebase:

1. **Split-keyboard mental model & redundant filler messages:** Telegram forbids attaching both `InlineKeyboardMarkup` and `ReplyKeyboardMarkup` to the same message. To work around this, TelMatch sends **two messages** per screen (e.g., photo + InlineKeyboard, followed by `"Gunakan tombol navigasi di bawah atau pilih aksi pada profil."` + 8-button `ReplyKeyboardMarkup`). Users must constantly jump between two button surfaces.
2. **State-scoped global navigation combined with dropped FSM states:** In the Public Bot, global navigation handlers (`Cari Profil`, `Match Saya`, `Profil Saya`, etc.) are registered only under `MenuStates.main`. Yet several transitions clear FSM state (`await state.clear()`) and call view functions **without passing `state=state`**, leaving FSM state as `None`. Pressing any navigation button or number `1–7` falls straight into `fallback.py`, which silently resets the user back to **Menu Utama** (**Bug A**).
3. **Message ↔ ReplyKeyboard contract violations:** Screens routinely tell the user to press buttons that are not on the visible `ReplyKeyboardMarkup` — most notably Profile Preview, which shows Inline buttons `Simpan Profil` / `Batal` while setting ReplyKeyboard to `Ubah Data` (**Bug B**) — and even worse, `Ubah Data` has no message handler at all.
4. **Missing handlers for rendered ReplyKeyboard buttons:** `matches_keyboard()` shows numeric buttons (`1`, `2`, ...) under `MenuStates.matches`, `block_list_keyboard()` shows numeric buttons + `Sebelumnya`/`Berikutnya`/`Kembali` under `MenuStates.blocks`, and `edit_menu_keyboard()` shows field buttons under `MenuStates.profile_edit`, **none of which have corresponding message handlers** in the current routers.
5. **Public Bot vs Admin Bot navigation inversion (**Bug E**):** Public Bot scopes navigation buttons tightly to `MenuStates.main` (breaking cross-page switching), while Admin Bot registers text navigation buttons (`Dashboard`, `Laporan`, etc.) with **no state filter** (stealing input from FSM prompts like rejection reasons and user search), mixes ReplyKeyboard main menu with InlineKeyboard main menu, and forgets `remove_keyboard()` on `/logout` and `adm:logout`.

This blueprint provides a **complete, implementation-ready UX redesign** that preserves **every TelMatch-specific product rule** (username gate, Campus Outfit Verification, 7-field profile, filters, Love + Note, active-match reveal, Unmatch vs Block, Likes You, moderation, account deletion, Admin Bot security) while adopting LeoMatch's **effortless single-surface navigation rhythm**.

### Scope & Limitations

- **No code, config, database, or Git state was modified.**
- **No Telegram bot was executed, and no manual Telegram interaction was performed.**
- **Direct access to `https://t.me/leomatchbot` was not attempted with user credentials.** All LeoMatch observations are grounded strictly in the six screenshots located in `/home/alek/BOT/contoh_ui_leo/`. Unshown LeoMatch flows (e.g., match list, settings, filters, report flow) are **not assumed** to exist in a specific form.
- An incidental backend/handler bug was spotted in `app/admin_bot/handlers/verification.py:257`: `send_main_menu(notifier_bot, result.telegram_id, app)` omits the required `user` parameter. Flagged in Section 9 for OpenCode to verify and fix.

### 1.2 Verified Findings vs Assumptions

| Category | Verified Fact (from source code or `contoh_ui_leo/`) | Assumption / Design Decision (for OpenCode) |
|---|---|---|
| **LeoMatch UX** | All 6 local JPEGs show: `/start` landing, My Profile + `[1 🚀][2][3][4][5]`, numeric age input with hidden bot keyboard, updated profile card, Discovery photo + `[❤️⭐][❤️][💌/📹][👎][💤]`, and Sleep menu + `[1 🚀][2][3][4]`. | Unshown LeoMatch screens (match list, filters, settings, reports) are **not** inferred; TelMatch designs for those screens adapt the same single-surface principle. |
| **Bug A (Match Saya)** | Verified in `start.py:173-203,224-334`, `matches.py:55-62,127-151`, `blocks.py:264-269`, `filters.py:245-247`, `profile.py:811-832`, and `fallback.py:40,77`. | *Assumption:* Owner observed Bug A after navigating through one of the `state=None` screens (or after wizard cancel `start.py:349-360`). Both paths produce the exact reported symptom. |
| **Bug B (Preview)** | Verified in `profile_flow.py:177-199` and `wizard.py:80-95`: split across ReplyKeyboard `[Ubah Data]` and InlineKeyboard `[Simpan Profil]/[Batal]`, with no `Ubah Data` message handler. | Using a single ReplyKeyboard `[Simpan Profil] [Ubah Data] [Batal]` is a **design decision**; existing `wz:confirm`/`wz:cancel`/`wz:pick` callbacks may be kept as deprecated no-breakage aliases or retired alongside tests. |
| **Bug C (Filler text)** | Verified verbatim in `discovery.py:79-83` and `likes.py:137-141,180-184`. | Moving Discovery actions to a single-row ReplyKeyboard is a **design decision** to eliminate the filler message cleanly. |
| **Username Gate** | Verified in `app/bot/utils/username_gate.py:28-33`: `send_username_required()` sends inline `Cek Username Lagi` without removing any previous ReplyKeyboard. | Sending `ReplyKeyboardRemove()` prior to or alongside the gate message is a **design decision** (requires a short notice message if attaching ReplyKeyboardRemove). |
| **MemoryStorage** | Verified in `app/bot/dispatcher.py:30` and `app/admin_bot/dispatcher.py:24`: both bots use `MemoryStorage()`. | Bot restarts wipe in-memory FSM state. Recovery guidance in Section 10.1 handles `state=None` without blindly hijacking text input. |

---

## 2. LeoMatch Reference Inventory

Location inspected: `/home/alek/BOT/contoh_ui_leo/`  
Archives/ZIP files: **None present.** Only 6 JPEG screenshots exist.

| # | Filename | Size | Screen Identified | Primary Control Surface |
|---|---|---|---|---|
| 1 | `WhatsApp Image 2026-12-24 at 16.35.39.jpeg` | 170 KB | Bot intro / pre-start landing | Telegram native `Start` button |
| 2 | `WhatsApp Image 2026-12-24 at 16.35.39 (1).jpeg` | 132 KB | My Profile view + numbered action menu | `ReplyKeyboardMarkup`: `[1 🚀] [2] [3] [4] [5]` |
| 3 | `WhatsApp Image 2026-12-24 at 16.35.39 (2).jpeg` | 133 KB | Profile edit input step (age prompt) | Standard OS numeric keyboard (no bot ReplyKeyboard) |
| 4 | `WhatsApp Image 2026-12-24 at 16.35.40.jpeg` | 141 KB | Updated My Profile confirmation + menu | `ReplyKeyboardMarkup`: `[1 🚀] [2] [3] [4] [5]` |
| 5 | `WhatsApp Image 2026-12-24 at 16.35.40 (1).jpeg` | 143 KB | Discovery candidate feed | `ReplyKeyboardMarkup`: `[❤️⭐] [❤️] [💌/📹] [👎] [💤]` |
| 6 | `WhatsApp Image 2026-12-24 at 16.35.40 (2).jpeg` | 153 KB | Discovery paused / Sleep menu | `ReplyKeyboardMarkup`: `[1 🚀] [2] [3] [4]` |

---

## 3. Screenshot-by-Screenshot Analysis

### Screenshot 1 — `WhatsApp Image 2026-12-24 at 16.35.39.jpeg`
- **Screen:** Pre-start Telegram bot landing (`Leo – match and meet ne...`, `12.737.606 monthly users`).
- **Visible content:** `"What can this bot do?"` with emoji strip (`👋🍰☕👫🍷🎉`) and `"Tap here to use this bot"`.
- **Visible controls:** Telegram native full-width `Start` button.
- **Takeaway:** Minimal, friendly, zero wall-of-text before starting.

### Screenshot 2 — `WhatsApp Image 2026-12-24 at 16.35.39 (1).jpeg`
- **Screen:** My Profile card + numbered profile menu (timestamp `16:33`).
- **Visible content:**
  - Photo message with single-line caption: `ar, 20, Bandung – jaspren seru co`
  - Immediately followed by compact text menu:
    ```text
    1. Lihat profil.
    2. Isi profil baru.
    3. Ubah foto/video.
    4. Ubah teks profil.
    ***
    5. Aktifkan Premium, tetap di atas ⭐.
    ```
- **Visible controls:**
  - Single horizontal row `ReplyKeyboardMarkup`: `[1 🚀] [2] [3] [4] [5]`
  - **Zero** `InlineKeyboardMarkup` buttons.
  - Persistent Telegram `≡ Menu` button at bottom-left.
- **Takeaway:** Every numbered line in the message maps 1-to-1 to a compact button on the **same single row**. The user reads `1..5` and taps `1..5` without moving eyes between two button areas.

### Screenshot 3 — `WhatsApp Image 2026-12-24 at 16.35.39 (2).jpeg`
- **Screen:** Text/number input step triggered by tapping `2` (`Isi profil baru`).
- **Visible content:**
  - User outgoing message: `2`
  - Bot reply:
    ```text
    Umur kamu berapa?

    ⚠️ Profil dengan usia yang tidak akurat dapat dibatasi
    ```
- **Visible controls:** Bot ReplyKeyboard is **removed/hidden**; standard OS numeric keypad is open with `18` typed.
- **Takeaway:** During free-text input steps, the bot **gets out of the way**. No stale previous-screen buttons compete with the input field.

### Screenshot 4 — `WhatsApp Image 2026-12-24 at 16.35.40.jpeg`
- **Screen:** Post-edit profile confirmation (timestamp `16:34`).
- **Visible content:** Updated photo + caption (`ar, 18, Bandung`) and the exact same 1–5 menu.
- **Visible controls:** `[1 🚀] [2] [3] [4] [5]` ReplyKeyboard restored immediately.
- **Takeaway:** Loop closes cleanly. No `"Memuat profil..."` noise, no `"Ringkasan perubahan: ..."` extra bubbles before the card.

### Screenshot 5 — `WhatsApp Image 2026-12-24 at 16.35.40 (1).jpeg`
- **Screen:** Discovery browsing feed (timestamp `16:34–16:35`).
- **Visible content:**
  - Previous candidate caption visible (`Lizzie, 18, Bandung – haii.. main roblox yuk?`)
  - User's tapped heart button rendered as an outgoing animated red emoji message (`❤️` / teardrop)
  - Next candidate photo card appears immediately (`Gatau, 18, Bandung – Cece 19 bdg`)
- **Visible controls:**
  - Single horizontal row `ReplyKeyboardMarkup`: `[❤️⭐] [❤️] [💌/📹] [👎] [💤]`
  - **Zero** `InlineKeyboardMarkup` buttons attached to candidate photos.
- **Takeaway:** Ultra-fast thumb-zone interaction. One tap = instant visual feedback in chat history + immediate next candidate. No filler instruction message needed!

### Screenshot 6 — `WhatsApp Image 2026-12-24 at 16.35.40 (2).jpeg`
- **Screen:** Sleep / Pause Discovery menu (timestamp `16:35`).
- **Visible content:**
  - User tapped `💤` (visible as outgoing blue icon animation)
  - Bot sends:
    ```text
    Tunggu sampai seseorang melihat profil kamu
    ```
    followed by:
    ```text
    1. Lihat profil.
    2. Profilku.
    3. Aku udah nggak ingin mencari siapa pun lagi.
    ***
    4. Aktifkan Premium, tetap di atas ⭐.
    ```
- **Visible controls:** Single horizontal row `ReplyKeyboardMarkup`: `[1 🚀] [2] [3] [4]`.
- **Takeaway:** When the mode changes from Discovery to Paused Menu, the ReplyKeyboard **immediately morphs** from 5 icon buttons to 4 numbered buttons matching the exact 4 options in the message.

---

## 4. Reconstructed LeoMatch User Journey

```mermaid
flowchart LR
    A["/start Landing"] --> B["My Profile + Menu 1-5"]
    B -->|"Tap 2"| C["Input Step (Keyboard Hidden)"]
    C -->|"Submit"| B
    B -->|"Tap 1 🚀"| D["Discovery Feed (Icon Row)"]
    D -->|"Tap ❤️ / 💌 / 👎"| D
    D -->|"Tap 💤"| E["Paused Menu 1-4"]
    E -->|"Tap 1 🚀"| D
    E -->|"Tap 2"| B
```

*Note: Only transitions evidenced in `contoh_ui_leo/` are included above. Other LeoMatch features (likes inbox, matches, settings, safety) are not present in the local screenshots.*

---

## 5. LeoMatch UX Principles (Adapted for TelMatch)

| Principle | How LeoMatch Does It | How TelMatch Should Adopt It |
|---|---|---|
| **1. One Primary Surface per Screen** | ReplyKeyboard owns screen/mode actions; no competing Inline row. | **Use ReplyKeyboard for navigation & primary screen actions.** Reserve InlineKeyboard strictly for **object-specific contextual actions** (open Telegram chat URL, confirm destructive actions, paginate long lists, approve/reject specific IDs). |
| **2. Strict 1-to-1 Message ↔ Keyboard Contract** | Every numbered menu `1..N` has exact buttons `1..N`. | Never display an instruction asking the user to tap a button that is not on the active ReplyKeyboard (or clearly on the message's InlineKeyboard). |
| **3. Zero Filler Instruction Messages** | Discovery card shows photo + caption only; icons are self-explanatory. | Eliminate `"Gunakan tombol navigasi di bawah atau pilih aksi pada profil."` and `"Memuat profil..."` spam bubbles. |
| **4. Clean Input Mode** | Text/number prompts hide menu buttons (`ReplyKeyboardRemove`). | Free-text prompts (Name, Description, Love Note, Rejection Reason, User Search) show only `[Batal]` (or `[Lewati] [Batal]`) so stale navigation buttons never distract or collide. |
| **5. Immediate Feedback & Tight Loops** | Edit finishes → immediately show updated card + menu. | Keep confirmation brief (1 line) and land directly on the target screen with its matching FSM state and keyboard. |
| **6. Compact Numeric Rows** | `[1 🚀] [2] [3] [4] [5]` fits cleanly on one mobile row. | Prefer compact numeric rows for menus with numbered text (`1`–`7` or `1`–`5` in 1–2 rows) or short unambiguous labels, never bloated 8-button vertical grids. |
| **7. Predictable Back / Home** | `💤` returns from feed to compact menu. | Every sub-page has a clear `Kembali` / `Menu Utama` destination that **always** works and **always** sets the correct FSM state. |
| **8. Preserve Tel-U Differentiators** | N/A | **Keep** Campus Outfit Verification, username gate, 7-field profile, persistent filters, Love + Note preview/edit/cancel, active-match username reveal, Unmatch vs Block distinction, Likes You FIFO queue, report categories, account deletion, and Admin Bot security. |

---

## 6. Current TelMatch UX Inventory

### 6.1 Public Bot — Complete Page & Control Audit

| Page | Bot Message | ReplyKeyboard | InlineKeyboard | Handler | FSM State | Expected Destination | Findings |
|---|---|---|---|---|---|---|---|
| **Start / Entry** | `route_onboarding()` branches by username/verification/profile | Varies by branch | `username_required_keyboard()` (`Cek Username Lagi`) when missing username | `start.py:handle_start` (`CommandStart`), `handle_start_text` (`StateFilter(None)`) | `None` → branch state | Username gate / Verification / Wizard / Main Menu | `handle_start_text` only matches `StateFilter(None)`; tapping `"Start"` in any leftover state fails into fallback. |
| **Username Gate** | Username requirement prompt | *(unchanged — **stale**)* | `Cek Username Lagi` (`username:check`) | `username.py:handle_username_check` | *(not cleared on direct call from some places)* | Re-run onboarding | Previous ReplyKeyboard stays visible when gate triggers. |
| **Verification Consent** | `CONSENT_TEXT` (long, thorough, required by rules) | `verification_consent_keyboard()`: `[Saya Setuju]`, `[Batal]` | None | `verification.py:handle_consent` | `CampusOutfitVerificationStates.waiting_consent` | Photo upload step / Cancel | Clean match between message and keyboard. |
| **Verification Photo** | `PHOTO_INSTRUCTIONS` | `verification_photo_keyboard()`: `[Batal]` | None | `verification.py:handle_campus_outfit_photo` | `CampusOutfitVerificationStates.waiting_photo` | Pending review status | Clean. Sends `"Ringkasan: ..."` + pending message with `remove_keyboard()`. |
| **Verification Status** | Status, timestamps, rejection reason | *(unchanged / removed)* | `Ajukan Verifikasi` / `Ajukan Ulang` (`verify:start`), `Cek Status` (`verify:status`), `Menu Utama` (`menu:home`) | `verification.py:handle_status_command`, `handle_status_callback` | `None` (cleared) | Intro / Status refresh / Main Menu | Acceptable Inline actions; message should stay consistent. |
| **Profile Wizard (7 steps)** | `STEP_PROMPTS[step]` | `wizard_step_keyboard()` (options + `[Kembali] [Batal]`) | Legacy `wz:gender/year/faculty/pref` callbacks still active | `profile.py:handle_wizard_*` | `ProfileWizardStates.waiting_*` | Next missing step → Preview | **Bug:** On invalid gender/preference input, `profile.py:309,403` replies with `edit_step_keyboard()` (drops `Kembali` button!). |
| **Profile Wizard Preview** | `"Ringkasan pilihan profil ... Tekan Ubah Data ..."` + photo `"Preview Profil"` | `wizard_preview_nav_keyboard()`: **`[Ubah Data]`** | `wizard_preview_keyboard()`: **`[Simpan Profil]`, `[Batal]`** | `wz:confirm`, `wz:cancel` (Inline only) | `ProfileWizardStates.preview` | Save → Main Menu / Cancel → Main Menu / Edit → Pick | **Bug B (CRITICAL):** Split keyboard across 2 messages. **NO message handler exists for `Ubah Data` in `ProfileWizardStates.preview`!** Tapping it hits `fallback.py:40` error! |
| **Profile Wizard Pick** | `"Pilih data yang ingin diubah:"` | `wizard_pick_keyboard()` (7 fields + `Kembali ke Preview` + `Batal`) | None | **MISSING** | `ProfileWizardStates.preview` (never sets `pick`!) | Chosen field step | `handle_wizard_callback(wz:pick)` doesn't set `ProfileWizardStates.pick` and **zero message handlers exist for `ProfileWizardStates.pick`**. |
| **Main Menu** | `"Menu Utama TelMatch\n\nPilih menu di bawah ini (ketik angka 1-7 atau tekan tombol): ..."` | `main_menu_keyboard()`: `[1][2]`, `[3][4]`, `[5][6]`, `[7]` | None | `start.py:handle_main_menu_number`, `handle_*_label` | `MenuStates.main` | Pages 1–7 | **Bug A (CRITICAL):** Works *only* when state == `MenuStates.main`. Cancel wizard (`start.py:356`) sends `main_menu_keyboard()` with `state.clear()` (`None`), breaking the very next number tap! |
| **Discovery** | Photo + caption + **filler message** `"Gunakan tombol navigasi di bawah atau pilih aksi pada profil."` | `discovery_nav_keyboard()` (8-button full nav grid!) | `candidate_keyboard()`: `Love`, `Pass`, `Love + Note`, `Blokir`, `Menu Utama`, `Laporkan` | `disc:like:`, `disc:pass:`, `disc:lovenote:`, `disc:block:`, `disc:report:` | **`None` when entered from Main Menu!** (`state` not passed in `start.py:176,230`) | Next candidate / Love Note / Report / Nav | **Bug A + C + D:** Filler message, 2 competing keyboards, `state=None` breaks ALL ReplyKeyboard nav buttons! |
| **Love + Note** | Prompt text / Preview text | *(stale previous keyboard — not removed!)* | `Batal` (`ln:cancel:`) / `Kirim`, `Ubah Pesan`, `Batal` | `discovery.py:handle_love_note_*` | `LoveNoteStates.waiting_note` / `confirm` | Next candidate / Match notification | **Bug D:** Previous 8-button nav ReplyKeyboard stays visible while typing note! Also `ln:send:` calls `send_next_candidate(..., state=None)`. |
| **Search Filters** | `"Filter Pencarian"` summary + numbered list `1-4` | `filters_menu_keyboard()`: `[1][2]`, `[3][4]`, `[Reset Filter][Mulai Cari]`, `[Menu Utama]` | Legacy `menu:filters:cat:`, `filters:reset` | `filters.py:handle_filter_*_number`, `handle_filters_*` | `MenuStates.filters` / `DiscoveryFilterStates.waiting_*` | Sub-picker / Discovery / Main Menu | Good numeric menu pattern! However, `handle_filters_start_filter` calls `send_next_candidate(..., state=None)` → breaks Discovery nav! |
| **My Profile** | Photo + 7-field caption | `profile_keyboard()` (9 buttons: `Edit Profil` + 8-button nav grid!) | None | **MISSING handlers for `Edit Profil`, `Match Saya`, `Likes You`, `Daftar Blokir`, `Filter Pencarian`, `Profil Saya`** | **`None` when entered from Main Menu!** (`start.py:183,263`) | Edit Menu / Nav | **CRITICAL:** `profile.py` only handles `Menu Utama`, `Cari Profil`, `Pengaturan` under `MenuStates.profile`. And `send_profile_view` is called without `state=state`! |
| **Edit Profile Menu** | `"Edit Profil\n\nPilih data yang ingin diubah:"` | `edit_menu_keyboard()` (7 fields + `Kembali ke Profil`) | None | **MISSING** | `MenuStates.profile_edit` | Selected edit step / Profile view | `profile.py` has **zero message handlers** for `MenuStates.profile_edit`! |
| **Edit Profile Field** | Prompt for chosen field | `edit_step_keyboard()` | Legacy `editval:*` callbacks | `profile.py:handle_edit_*` | `ProfileEditStates.waiting_*` | Save → `send_profile_view` (without `state=state`!) | `_finish_edit` & `_cancel_edit` don't pass `state=state` to `send_profile_view`. |
| **My Matches (List)** | `"Match Saya\n\nPilih nomor match di bawah..."` | `matches_keyboard()`: `[1][2]`, `[Cari Profil][Menu Utama]` *(Empty: `next_actions_keyboard()`)* | None | **MISSING numeric handler!** Only handles `Menu Utama`, `Cari Profil`, `Likes You` | `MenuStates.matches` *(Empty: `MenuStates.main` with wrong keyboard!)* | Match detail | **CRITICAL:** Tapping `1`, `2`, ... does nothing (hits `fallback.py:40`). When empty, sets `MenuStates.main` while showing `[Cari Profil] [Menu Utama]` instead of `main_menu_keyboard()`! |
| **Match Detail** | Photo + caption + `@username` + incoming note | *(stale list keyboard)* | `Buka Chat @username` (URL), `Unmatch`, `Blokir` | `match:view:`, `match:unmatch_ask:`, `match:unmatch:`, `match:block_ask:`, `match:block:` | *(unchanged)* | Telegram chat URL / Confirm / Next actions | Inline URL + confirm buttons are semantically **right**. Only missing consistent ReplyKeyboard nav below. |
| **Likes You (List)** | `"Likes You\n\nHalaman X/Y..."` + **filler message** | `likes_nav_keyboard()` (8-button nav grid) | `Mau lihat (N)`, `Sebelumnya`/`Lanjut` | `likes:page:`, `likes:view:`, `likes:nope:` | **`None` when entered from Main Menu!** (`start.py:196,302`) | Like profile / Page / Nav | **Bug A + C + D:** Filler message + `state=None` breaks all nav buttons! |
| **Likes You (Profile)** | Photo + caption + note + **filler message** | `like_profile_nav_keyboard()` (`Kembali ke Daftar` + 8-button grid) | `Love`, `Pass` | `likes:love:`, `likes:pass:` | `MenuStates.like_profile` | Match / Back to list | **Bug C:** Filler message + **zero message handlers exist for `MenuStates.like_profile`** (not even `Kembali ke Daftar`!). |
| **Block List** | `"Daftar Blokir\n\nPilih nomor pengguna..."` | `block_list_keyboard()`: `[1][2]`, `[Sebelumnya][Berikutnya]`, `[Kembali][Menu Utama]` *(Empty: `back_to_menu_keyboard()`)* | None | **MISSING numeric, paging, and `Kembali` handlers!** Only handles `Menu Utama` & `Cari Profil` | `MenuStates.blocks` *(Empty: `MenuStates.main` with wrong keyboard!)* | Blocked user detail | **CRITICAL:** Tapping `1`, `2`, `Sebelumnya`, `Berikutnya`, or `Kembali` hits `fallback.py:40`! |
| **Settings** | `"Pengaturan\n\nVisibilitas discovery: ..."` | *(stale previous keyboard or removed!)* | `Sembunyikan/Tampilkan di Discovery`, `Hapus Akun` | `settings:toggle_discovery`, `settings:delete_ask` | **`None`** (`show_settings` doesn't accept `state`!) | Toggle / Delete confirm | **Bug D:** No ReplyKeyboard on Settings (either removed with `"Memuat pengaturan..."` or stale from previous screen). |
| **Account Deletion** | Permanent delete warning | *(unchanged)* | `Ya, Hapus Akun`, `Batal` | `settings:delete_confirm`, `menu:settings` | `None` | Post-delete keyboard (`Buat Akun Baru`, `Nanti Saja`) | Clean confirmation flow; `Batal` should return cleanly to Settings. |
| **Report Flow** | `"Pilih alasan laporan:\n1..5"` → description prompt | `report_categories_keyboard()`: `[1][2]`, `[3][4]`, `[5]`, `[Batal][Menu Utama]` → `remove_keyboard()` | `Lewati`, `Batal` (description step) | `reports.py:handle_report_*` | `ReportStates.waiting_category` / `waiting_description` | Main Menu | Cancel/finish sends `main_menu_keyboard()` properly with `MenuStates.main`. Clean! |

### 6.2 Admin Bot (`@TMADMN_bot`) — Complete Page & Control Audit

| Page | Bot Message | ReplyKeyboard | InlineKeyboard | Handler | FSM State | Expected Destination | Findings |
|---|---|---|---|---|---|---|---|
| **Login Required** | `"Sesi admin belum masuk atau sudah berakhir..."` | `login_keyboard()`: `[Login Admin]` | None | `middleware.py`, `auth.py:handle_login_admin_text` | `None` | Password prompt | Consistent. |
| **Password Entry** | `"Kirim kata sandi admin..."` | *(unchanged — `Login Admin` stays visible)* | None | `middleware.py` (intercepts pending login, deletes password msg) | `None` (in-memory auth pending) | Main Menu | Should hide ReplyKeyboard (`remove_keyboard()`) during password input. |
| **Login Success** | `"Login berhasil.\n\nKetik angka 1-5 atau tekan tombol menu admin:"` | `admin_reply_keyboard()` (6 text buttons, **NO numbers**) | None | `middleware.py:135-138` | `AdminMenuStates.main` | Menu 1–5 | **Bug E:** Copy says `"Ketik angka 1-5"` without listing items 1–5 or showing numeric buttons! |
| **Main Menu (via `/menu` or `/start`)** | `"Panel Admin TelMatch\n\n1. Dashboard ... 5. Aktivitas Admin"` | `admin_reply_keyboard()` (6 full-text rows) | None | `menu.py:send_admin_menu` | `AdminMenuStates.main` | Sub-screens | Large 6-row ReplyKeyboard eats ~45% of mobile screen height. |
| **Main Menu (via `adm:menu` / `/cancel` / `fallback`)** | Same `_MENU_TEXT` | *(unchanged — **stale** `admin_reply_keyboard()`!)* | **`main_menu_keyboard()`** (same 5 items + `Logout Admin`!) | `menu.py:handle_admin_menu_callback`, `handle_admin_cancel`, `fallback.py` | `AdminMenuStates.main` | Sub-screens | **Bug E (CRITICAL):** Shows **two identical menus** simultaneously (Inline + ReplyKeyboard)! |
| **Dashboard** | Stats summary | *(unchanged — `admin_reply_keyboard()`)* | `Kembali ke Menu` (`adm:menu`) | `menu.py:handle_admin_dashboard*` | `None` (cleared) | Main Menu | Clean data display. Redundant `Kembali ke Menu` Inline button if ReplyKeyboard persists. |
| **Verification Queue** | Paginated list `#id — Telegram ID` | *(unchanged)* | `Tinjau #id`, `Sebelumnya`/`Berikutnya`, `Segarkan`, `Kembali ke Menu` | `verification.py:handle_verification_list` | `None` | Detail view | Inline buttons per item ID are semantically **ideal**. |
| **Verification Detail** | Evidence photo + metadata | *(unchanged)* | `Setujui`, `Tolak`, `Kembali ke Antrean`, `Kembali ke Menu` | `verification.py:handle_verification_view`, `approve`, `reject_prompt` | `None` / `AdminVerificationStates.waiting_rejection_reason` | Queue reload | **Incidental bug:** Line 257 calls `send_main_menu(notifier_bot, result.telegram_id, app)` missing required `user` arg! |
| **Rejection Reason** | `"Kirim alasan penolakan..."` | *(unchanged — **stale** 6-row menu!)* | `Batal` (`adm:vfy:list:{page}`) | `verification.py:handle_rejection_reason` | `AdminVerificationStates.waiting_rejection_reason` | Queue reload | **Bug E:** Unscoped ReplyKeyboard handlers (`Dashboard`, `Laporan`, etc.) intercept input if typed during this prompt! |
| **Reports List** | Reports filtered by status | *(unchanged)* | Report items, `Sebelumnya`/`Berikutnya`, `Terbuka`/`Ditindak`/`Ditolak`, `Kembali ke Menu` | `reports.py:handle_report_list` | `None` | Report detail | Well-structured Inline filters & paging. |
| **Report Detail** | Full report metadata | *(unchanged)* | `Suspend`, `Ban`, `Tolak` (if open), `Kembali ke Daftar`, `Kembali ke Menu` | `reports.py:handle_report_view`, `handle_report_action` | `None` | Action reload | Clean. Consider confirmation dialog for `Suspend`/`Ban` from report detail to match User Management. |
| **User Management Menu** | Search prompt intro | *(unchanged)* | `Cari Pengguna`, `Kembali ke Menu` | `users.py:handle_user_menu` | `None` | Search prompt | Clean, though extra tap before searching. |
| **User Search Prompt** | `"Kirim Telegram ID atau nama profil..."` | *(unchanged — **stale**!)* | `Batal` (`adm:usr:menu`) | `users.py:handle_user_search_query` | `AdminUserStates.waiting_search` | Search results | Should hide admin menu ReplyKeyboard while typing search query. |
| **User Detail & Moderation** | Account + profile + report history | *(unchanged)* | `Suspend`/`Ban`/`Pulihkan` (with confirm step), `Cari Pengguna`, `Kembali ke Menu` | `users.py:handle_user_*` | `None` | Confirm → updated detail | Safe confirmation step. Good! |
| **Audit Logs (Activity)** | Recent audit entries | *(unchanged)* | `Sebelumnya`/`Berikutnya`, `Kembali ke Menu` | `activity.py:handle_activity_list` | `None` | Main Menu | Clean read-only paginated log. |
| **Logout** | `"Logout berhasil..."` | `Logout Admin` text → `remove_keyboard()`. `/logout` & `adm:logout` → **NOT removed!** | None | `auth.py:handle_logout_*`, `menu.py:handle_admin_logout_text` | `None` | Login screen | **Bug D + E:** Inconsistent cleanup leaves stale admin menu buttons after `/logout` or Inline `adm:logout`. |

---

## 7. Public Bot Navigation Map (Current vs Target)

### Current (Broken Paths Highlighted)
```mermaid
flowchart TD
    MM["Main Menu (MenuStates.main)"]
    MM -->|"1 (sets state=None!)"| DISC["Discovery + Filler Msg"]
    MM -->|"2"| FILT["Filters (MenuStates.filters)"]
    MM -->|"3 (sets state=None!)"| PROF["My Profile"]
    MM -->|"4"| MATCH["Match Saya (MenuStates.matches)"]
    MM -->|"5 (sets state=None!)"| LIKES["Likes You + Filler Msg"]
    MM -->|"6"| BLK["Block List (MenuStates.blocks)"]
    MM -->|"7 (sets state=None!)"| SET["Settings"]

    DISC -.->|"Any ReplyKey btn (state=None)"| FB["fallback.py -> Menu Utama!"]
    PROF -.->|"Any ReplyKey btn (state=None)"| FB
    LIKES -.->|"Any ReplyKey btn (state=None)"| FB
    SET -.->|"Any ReplyKey btn (state=None)"| FB
    MATCH -.->|"Tap '1'/'2' (no handler!)"| FB
    BLK -.->|"Tap '1'/'Kembali' (no handler!)"| FB
    FILT -->|"Mulai Cari (state=None!)"| DISC
```

### Target (Clean LeoMatch-Style Rhythm)
```mermaid
flowchart TD
    START["/start"] --> GATE["Username Gate (if missing)"]
    GATE -->|"Cek Username Lagi"| VFY["Campus Outfit Verification"]
    VFY -->|"Approved"| WIZ["7-Field Profile Wizard"]
    WIZ -->|"Preview (1 Keyboard)"| MM["Main Menu (1-7 Compact Rows)"]

    MM -->|"1"| DISC["Discovery (Single Icon Row)"]
    DISC -->|"❤️ / 👎"| DISC
    DISC -->|"💌"| LN["Love + Note Input -> Preview"]
    LN -->|"Kirim / Batal"| DISC
    DISC -->|"🏠 Menu"| MM

    MM -->|"2"| FILT["Filters (1-4 Numeric Menu)"]
    FILT -->|"1-4"| FPICK["Multi-select -> Selesai"]
    FPICK --> FILT
    FILT -->|"Mulai Cari"| DISC
    FILT -->|"Menu Utama"| MM

    MM -->|"3"| PROF["My Profile (1-3 Numeric Menu)"]
    PROF -->|"2 Edit"| PEDIT["Edit Field Picker"]
    PEDIT --> PROF

    MM -->|"4"| MATCH["Match Saya (1-N Numeric Menu)"]
    MATCH -->|"1-N"| MDET["Match Detail + Inline Chat URL/Unmatch/Block"]
    MDET -->|"Kembali ke Daftar"| MATCH

    MM -->|"5"| LIKES["Likes You (Inline Queue + Nav Row)"]
    LIKES -->|"Mau lihat"| LPROF["Like Profile (Inline Love/Pass)"]

    MM -->|"6"| BLK["Daftar Blokir (1-N Numeric Menu)"]
    BLK -->|"1-N"| BDET["Blocked Detail + Inline Buka Blokir"]

    MM -->|"7"| SET["Pengaturan (1-2 Numeric Menu)"]
    SET -->|"Hapus Akun"| DEL["Confirm Delete (Inline)"]
```

---

## 8. Admin Bot Navigation Map (Target)

```mermaid
flowchart TD
    LOGIN["Login Gate ([Login Admin])"] -->|"Tap"| PWD["Password Prompt (No Menu Keyboard)"]
    PWD -->|"Valid"| AMENU["Admin Main Menu (Compact 1-5 + Logout)"]
    AMENU -->|"1"| DASH["Dashboard"]
    AMENU -->|"2"| VQ["Verification Queue (Inline items + paging)"]
    VQ -->|"Tinjau #id"| VD["Verification Detail (Inline Setujui / Tolak)"]
    VD -->|"Tolak"| VREJ["Rejection Reason Prompt (No Menu Keyboard)"]
    VREJ --> VQ
    AMENU -->|"3"| REP["Reports List (Inline status tabs + items)"]
    REP -->|"View"| RD["Report Detail (Inline Suspend / Ban / Tolak)"]
    AMENU -->|"4"| USR["User Management (Search Prompt)"]
    USR -->|"Query"| URES["Results -> User Detail (Inline Confirm Actions)"]
    AMENU -->|"5"| ACT["Audit Logs (Inline paging)"]
    AMENU -->|"Logout"| LOGIN
```

---

## 9. Detailed Bug Root Causes (Bugs A–E + Incidental)

### Bug A — `4. Match Saya` unexpectedly returns to Menu Utama
- **Root cause (primary):** Multiple navigation handlers call `await state.clear()` and then invoke view senders **without passing `state=state`**:
  - `app/bot/handlers/start.py:173-176` (`discover` → `send_next_candidate(..., )` omits `state`)
  - `app/bot/handlers/start.py:181-183` (`profile` → `send_profile_view(..., )` omits `state`)
  - `app/bot/handlers/start.py:190-196` (`likes` → `send_incoming_likes_list(..., )` omits `state`)
  - `app/bot/handlers/start.py:201-203` (`settings` → `show_settings()` accepts no `state` param)
  - Same omission in `handle_discover_label`, `handle_profile_label`, `handle_likes_label`, `handle_settings_label`, `matches.py:127-151`, `blocks.py:264-269`, `filters.py:245-247`, `profile.py:811-832`.
  - Also `start.py:349-360` (`handle_wizard_cancel_label`) clears state without setting `MenuStates.main` while sending `main_menu_keyboard()`.
- **Exact failure path:** User's FSM state becomes `None`. When user sends `4` or `Match Saya`, no `MenuStates.main` handler matches. The update falls through to `app/bot/handlers/fallback.py:handle_unmatched_message`, where `current_state is not None` (line 40) is `False`, so line 77 executes `await send_main_menu(...)` — silently returning the user to Menu Utama!
- **Secondary Match Saya bug:** Even once inside `MenuStates.matches`, `app/bot/handlers/matches.py` has **no handler for numeric text (`1`, `2`, ...)** matching the numeric `matches_keyboard()`. Tapping a match number hits `fallback.py:40`.
- **Tertiary bug:** Empty match list (`matches.py:55-62`) sets `MenuStates.main` while sending `next_actions_keyboard()` (`[Cari Profil]`, `[Menu Utama]`), not `main_menu_keyboard()`.

### Bug B — Message asks for `Simpan Profil` / `Batal`, ReplyKeyboard shows `Ubah Data`
- **Root cause:** In `app/bot/utils/profile_flow.py:177-199` (`show_preview`), the flow sends **two separate messages**:
  1. Text message with `wizard_preview_nav_keyboard()` (`app/bot/keyboards/wizard.py:89-95`), containing **only `[Ubah Data]`**.
  2. Photo message with `wizard_preview_keyboard()` (`app/bot/keyboards/wizard.py:80-86`), an **InlineKeyboard** containing **`[Simpan Profil]`** and **`[Batal]`**.
- **Broken handler:** `app/bot/handlers/profile.py` has **no message handler** for `ProfileWizardStates.preview` + `F.text == EDIT_WIZARD_LABEL` (`"Ubah Data"`). Tapping `Ubah Data` hits `fallback.py:40` and displays `"Gunakan tombol pada pesan sebelumnya, atau ketik /start untuk memulai ulang."`.
- **Fix:** Use ONE cohesive action set on the preview screen: ReplyKeyboard `[Simpan Profil] [Ubah Data] [Batal]` matching the exact numbered/labeled summary message (or photo caption + matching ReplyKeyboard with no competing InlineKeyboard).

### Bug C — Confusing filler navigation instructions
- **Exact locations:**
  - `app/bot/handlers/discovery.py:79-83`: `"Gunakan tombol navigasi di bawah atau pilih aksi pada profil."`
  - `app/bot/handlers/likes.py:180-184`: `"Gunakan tombol navigasi di bawah atau pilih aksi pada profil."`
  - `app/bot/handlers/likes.py:137-141`: `"Gunakan tombol navigasi di bawah atau pilih Mau lihat pada daftar."`
- **Root cause:** Workaround for Telegram not allowing InlineKeyboard + ReplyKeyboard on the same photo message. Every single card emits a second noisy text bubble just to keep the 8-button `navigation_reply_keyboard()` pinned.
- **Fix:** Move Discovery primary actions directly onto a single-row ReplyKeyboard (just like LeoMatch!) and attach it directly to the candidate photo message—eliminating the second filler message entirely.

### Bug D — Stale ReplyKeyboards persisting across transitions
- **Root causes:**
  1. Calling `await state.clear()` never removes a client's active `ReplyKeyboardMarkup`.
  2. Screens like Settings (`settings.py:show_settings`), Love + Note input (`discovery.py:_send_love_note_prompt`), Match Detail (`matches.py:send_match_detail`), Username Gate (`username_gate.py`), and Admin Bot password/rejection/search prompts do not replace or remove the previous screen's ReplyKeyboard.
  3. Empty-state views (`matches.py:55`, `blocks.py:129`) set `MenuStates.main` with non-main ReplyKeyboards.
  4. Admin Bot `/logout` (`auth.py:52`) and `adm:logout` (`auth.py:87`) omit `remove_keyboard()` / `login_keyboard()`.
- **Fix:** Enforce a strict screen-rendering helper rule: **every top-level screen transition MUST explicitly set both (a) FSM state and (b) matching `reply_markup` (or `ReplyKeyboardRemove()` for pure free-text/inline-only prompts).**

### Bug E — Public Bot and Admin Bot navigation inconsistency
| Dimension | Public Bot | Admin Bot | Unified Target Standard |
|---|---|---|---|
| **Main menu control** | ReplyKeyboard `[1..7]` | Mixed: ReplyKeyboard (6 text buttons) on `/start`/`/menu`, **InlineKeyboard** (`1..5`) on `adm:menu`/`/cancel`/`fallback` | **ReplyKeyboard only** for main menu (`1..5` + `Logout`), single source of truth |
| **Global nav scoping** | Strictly `MenuStates.main` (breaks elsewhere!) | **Unscoped** (steals input during rejection reason & user search!) | **Shared navigation router** active ONLY in browsing/menu states, explicitly excluded from free-text input FSM states |
| **Input prompts** | Some remove keyboard, Love + Note does not | Rejection reason, search, and password prompts keep 6-row menu visible | Always hide menu keyboard (`[Batal]` or `ReplyKeyboardRemove()`) |
| **Logout/Cancel cleanup** | Wizard cancel forgets `MenuStates.main` | `/logout` & `adm:logout` forget `remove_keyboard()` | Always transition via single helper setting state + keyboard |

### Incidental Bug Found During Audit (Non-UX)
- `app/admin_bot/handlers/verification.py:257`:
  ```python
  await send_main_menu(notifier_bot, result.telegram_id, app)
  ```
  `app/bot/utils/navigation.py:18` requires a 4th positional argument `user: User`. This will raise `TypeError` if an already-profiled user is approved in the Admin Bot. Flagged for OpenCode to inspect and fix separately.

---

## 10. Proposed Final UX Architecture

### 10.1 Core Interaction Rules
1. **ReplyKeyboard = Mode & Navigation.** Single compact row(s) at the bottom of Telegram for: Main Menu, Discovery actions, Filter menu, Profile menu, Matches list, Blocks list, Settings menu, Admin Main Menu.
2. **InlineKeyboard = Object-Scoped Contextual Actions.** Used only when tied to a specific entity/ID or URL:
   - `Buka Chat @username` (Telegram URL button — impossible on ReplyKeyboard)
   - `Cek Username Lagi`, `Ajukan Ulang`, `Cek Status` (verification/gate)
   - Destructive confirmations (`Ya, Hapus Akun`, `Ya, Unmatch`, `Ya, Blokir`, `Konfirmasi Unblock`, `Ya, Suspend/Ban/Pulihkan`)
   - Entity actions in Admin Bot (`Tinjau #id`, `Setujui`/`Tolak` specific submission, `Suspend`/`Ban`/`Tolak` specific report, status filter tabs, audit log paging)
   - Incoming Like queue items (`Mau lihat`, `Ngga dulu`) and `Love`/`Pass` on a specific incoming like
3. **One Central, Allowlisted Navigation Policy (NO Blind Global Handler).**
   - **Never** register an unscoped global text handler like `@router.message(F.text == "Match Saya")` or `@router.message(F.text == "Dashboard")` without a `StateFilter`. That would hijack user input during free-text prompts.
   - Instead, define an explicit **browsing-state allowlist** per bot:
     - **`PUBLIC_NAV_STATES`**: `MenuStates.main`, `MenuStates.discover`, `MenuStates.likes`, `MenuStates.like_profile`, `MenuStates.profile`, `MenuStates.profile_edit`, `MenuStates.settings`, `MenuStates.filters`, `MenuStates.matches`, `MenuStates.match_detail`, `MenuStates.blocks`, `MenuStates.block_detail`.
     - **Explicitly EXCLUDED (Public Bot input/wizard states):** all `CampusOutfitVerificationStates.*`, all `ProfileWizardStates.*`, all `ProfileEditStates.*`, all `DiscoveryFilterStates.*`, all `LoveNoteStates.*`, all `ReportStates.*`. Within these states, only that flow's own `[Batal]` / `[Kembali]` / `[Lewati]` / `[Selesai]` controls are active.
     - **`ADMIN_NAV_STATES`**: `AdminMenuStates.main` (and any dedicated browsing states added for dashboard/queue/reports/users/activity if OpenCode introduces them).
     - **Explicitly EXCLUDED (Admin Bot input states):** `AdminVerificationStates.waiting_rejection_reason`, `AdminUserStates.waiting_search`, and pending-password login in `AdminAuthorizationMiddleware`.
   - **Router precedence:** Feature-specific input routers (verification, profile wizard/edit, filters, love note, reports) MUST stay registered **before** any shared browsing-navigation router and **before** `fallback.router`.
4. **Always Use State-Coupled Renderers & Safe `MemoryStorage` Recovery.**
   - Both dispatchers currently use `MemoryStorage()` (`app/bot/dispatcher.py:30`, `app/admin_bot/dispatcher.py:24`). A restart wipes FSM state to `None`.
   - Make `state: FSMContext` a **required** parameter on `send_next_candidate`, `send_profile_view`, `send_incoming_likes_list`, `show_settings`, `send_matches_list`, `send_block_list`, and `send_filters_summary` (use separate stateless helpers only for cross-process Admin→Public notifications).
   - **Safe `state=None` handling in `fallback.py`:** If an approved, profiled user sends an **exact known ReplyKeyboard nav label** (e.g., `Match Saya` or `🏠`) while `state is None` (after a restart), `fallback.py` may dispatch to that exact screen **and re-establish its FSM state**. For arbitrary unknown text while `state is None`, continue sending Main Menu. Never hijack arbitrary text or digits into a guessed screen.
5. **Legacy Callback Compatibility:**
   - Existing `wz:confirm`, `wz:cancel`, `wz:pick`, `editval:*`, and `disc:*` inline callbacks are currently referenced in handlers/tests. OpenCode should keep existing backend services untouched; if retiring inline keyboards on Wizard Preview or Discovery, either (a) keep legacy callback handlers as safe, validated compatibility shims until tests are updated, or (b) update the corresponding functional tests in the same change set. Do **not** weaken test assertions.

### 10.2 Compact Label & Layout Conventions
- **Public Bot Main Menu:** Compact numbered grid matching text `1–7`:
  - Row 1: `[1] [2] [3] [4]`
  - Row 2: `[5] [6] [7]`
  - *(Why numeric rows? Identical to LeoMatch Screenshots 2, 4, 6 — minimal thumb travel, zero wrapping on narrow Android/iOS screens, 100% 1-to-1 match with the text legend `1..7`!)*
- **Discovery Row (LeoMatch-inspired single row!):**
  - `[💗] [👎] [💌] [⋯] [🏠]`
    - `💗` = Love
    - `👎` = Pass
    - `💌` = Love + Note (opens clean text input step with `[Batal]`)
    - `⋯` = Opsi (`Blokir` / `Laporkan` / `Filter` sub-menu for current candidate — keeps Discovery clean while preserving safety!)
    - `🏠` = Menu Utama
  - **Attached directly to the candidate photo message.** Zero filler second message!
- **Admin Bot Main Menu:** Compact numbered rows matching text `1–5`:
  - Row 1: `[1] [2] [3]`
  - Row 2: `[4] [5] [Logout]`
  - Saves ~70% vertical screen height compared to the current 6-row full-text ReplyKeyboard.

---

## 11. Page-by-Page Keyboard Specifications

### 11.1 Public Bot

#### 1. Onboarding & Campus Outfit Verification
- **Missing Username Gate**
  - **Message:** Clear explanation of why Telegram username is needed + how to set it in Telegram Settings.
  - **ReplyKeyboard:** `ReplyKeyboardRemove()`
  - **InlineKeyboard:** `[Cek Username Lagi]` (`username:check`)
  - **FSM State:** `None`
- **Consent Screen**
  - **Message:** Existing `CONSENT_TEXT` (mandatory privacy/storage disclosure).
  - **ReplyKeyboard:** `[Saya Setuju] [Batal]`
  - **InlineKeyboard:** None
  - **FSM State:** `CampusOutfitVerificationStates.waiting_consent`
  - **Handler:** `verification.py:handle_consent`
- **Photo Upload**
  - **Message:** Shortened `PHOTO_INSTRUCTIONS` (red/white uniform, peace pose, visible "Telkom University", face optional).
  - **ReplyKeyboard:** `[Batal]`
  - **InlineKeyboard:** None
  - **FSM State:** `CampusOutfitVerificationStates.waiting_photo`
- **Status Screen**
  - **Message:** Status label + timestamps + rejection reason (if rejected).
  - **ReplyKeyboard:** `ReplyKeyboardRemove()`
  - **InlineKeyboard:** `Ajukan Ulang` (if rejected) / `Cek Status` (if pending) / `Lanjut` (if approved)
  - **FSM State:** `None`

#### 2. Main Menu
- **Message:**
  ```text
  TelMatch — Menu Utama

  1. Cari Profil
  2. Filter Pencarian
  3. Profil Saya
  4. Match Saya
  5. Likes You
  6. Daftar Blokir
  7. Pengaturan
  ```
- **ReplyKeyboard:**
  - `[1] [2] [3] [4]`
  - `[5] [6] [7]`
- **InlineKeyboard:** None
- **FSM State:** `MenuStates.main`
- **Destination:** `1`→Discovery, `2`→Filters, `3`→My Profile, `4`→My Matches, `5`→Likes You, `6`→Block List, `7`→Settings.

#### 3. Discovery
- **Message:** Photo + clean caption (`Nama, Angkatan\nFakultas\nGender • Preferensi\n\nDeskripsi`). **NO second filler message.**
- **ReplyKeyboard:** `[💗] [👎] [💌] [⋯] [🏠]` *(save current `candidate_user_id` in FSM data!)*
- **InlineKeyboard:** None
- **FSM State:** `MenuStates.discover` (with `{"candidate_user_id": <int>}`)
- **Button Destinations:**
  - `💗` → Like current candidate; if mutual match, send match notification; otherwise show next candidate immediately.
  - `👎` → Pass current candidate; show next candidate immediately.
  - `💌` → Enter `LoveNoteStates.waiting_note` (ReplyKeyboard `[Batal]`). After text → Preview (ReplyKeyboard `[Kirim] [Ubah] [Batal]`).
  - `⋯` → Show candidate options (ReplyKeyboard `[🚫 Blokir] [⚠️ Laporkan] [🔍 Filter] [Kembali]`).
  - `🏠` → `send_main_menu`.
- **Empty State:** `"Belum ada profil baru saat ini. Coba ubah filter atau cek lagi nanti."` with ReplyKeyboard `[Filter] [Menu Utama]` (FSM `MenuStates.discover`).
- **Stale Protection:** Always validate `candidate_user_id` exists in FSM data and re-validate eligibility server-side in `likes_service` / `moderation_service`.

#### 4. Search Filters
- **Message:**
  ```text
  Filter Pencarian

  Fakultas: {faculties}
  Angkatan: {years}
  Gender: {genders}
  Preferensi: {preferences}

  1. Fakultas
  2. Angkatan
  3. Gender
  4. Preferensi
  ```
- **ReplyKeyboard:**
  - `[1] [2] [3] [4]`
  - `[Reset] [Mulai Cari] [🏠 Menu]`
- **InlineKeyboard:** None
- **FSM State:** `MenuStates.filters`
- **Sub-picker (`1–4`):** Existing multi-select `filter_keyboard()` with `[Selesai] [Kembali]`. Works well already!

#### 5. My Profile (and Wizard Preview)
- **Wizard Preview (Fixes Bug B!):**
  - **Message:** Photo + caption + `"Cek kembali profil kamu sebelum disimpan."`
  - **ReplyKeyboard:** `[Simpan Profil] [Ubah Data] [Batal]`
  - **InlineKeyboard:** None *(single surface!)*
  - **FSM State:** `ProfileWizardStates.preview`
  - **Handlers:**
    - `Simpan Profil` → create profile → `send_main_menu`
    - `Ubah Data` → set `ProfileWizardStates.pick` + `wizard_pick_keyboard()` (register all 7 field handlers + `Kembali ke Preview` + `Batal`!)
    - `Batal` → cancel wizard → `send_main_menu`
- **My Profile View:**
  - **Message:** Photo + 7-field caption + compact menu:
    ```text
    1. Edit Profil
    2. Cari Profil
    3. Menu Utama
    ```
  - **ReplyKeyboard:** `[1] [2] [3]`
  - **InlineKeyboard:** None
  - **FSM State:** `MenuStates.profile`
- **Edit Profile Menu:**
  - **Message:** `"Pilih data yang ingin diubah:"`
  - **ReplyKeyboard:** `edit_menu_keyboard()` (7 fields + `Kembali ke Profil`)
  - **FSM State:** `MenuStates.profile_edit` — **register handlers for all 7 field buttons + `Kembali ke Profil`!**

#### 6. My Matches
- **Message (non-empty):**
  ```text
  Match Saya

  1. {Name 1}
  2. {Name 2}
  ...
  ```
- **ReplyKeyboard:** Numeric buttons `[1] [2] ...` (up to 4 per row) + `[Cari Profil] [🏠 Menu]`
- **InlineKeyboard:** None
- **FSM State:** `MenuStates.matches` (with `{"match_ids": [...]}`)
- **Missing Handler to Add:** `MenuStates.matches` + `F.text.regexp(r"^\d+$")` → map index to `match_ids[index - 1]` → open Match Detail!
- **Match Detail:**
  - **Message:** Photo + profile + `@username` + incoming note (if active).
  - **ReplyKeyboard:** `[Kembali ke Daftar] [🏠 Menu]`
  - **InlineKeyboard:** `[💬 Buka Chat @username]` (URL), `[💔 Unmatch] [🚫 Blokir]` (triggers confirm inline).
  - **FSM State:** `MenuStates.match_detail`
- **Empty State:** `"Belum ada match. Yuk mulai cari profil baru!"` with ReplyKeyboard `[Cari Profil] [🏠 Menu]` and FSM `MenuStates.matches` (NOT `MenuStates.main` with wrong keyboard!).

#### 7. Likes You
- **List Message:**
  ```text
  Likes You ({total} menunggu • Hal {page+1}/{total_pages})

  Pilih Mau lihat untuk membuka profil.
  ```
- **ReplyKeyboard:** `[Cari Profil] [🏠 Menu]` *(no 8-button grid, no filler message!)*
- **InlineKeyboard:** `Mau lihat (1..N)` + `⬅️`/`➡️` pagination.
- **FSM State:** `MenuStates.likes`
- **Incoming Like Profile:**
  - **Message:** Photo + caption + optional incoming note. **NO filler message!**
  - **ReplyKeyboard:** `[Kembali ke Daftar] [🏠 Menu]`
  - **InlineKeyboard:** `[💗 Love] [👎 Pass]`
  - **FSM State:** `MenuStates.like_profile` — **add handler for `Kembali ke Daftar` and `🏠 Menu`!**

#### 8. Block List
- **Message:** Paginated list `1..N` with `"Pilih nomor untuk melihat detail atau membuka blokir."`
- **ReplyKeyboard:** Numeric `[1] [2] ...` + paging `[Sebelumnya][Berikutnya]` (when needed) + `[🏠 Menu]`
- **InlineKeyboard:** None
- **FSM State:** `MenuStates.blocks` (with `{"blocked_ids": [...], "page": page}`)
- **Missing Handlers to Add:** numeric selection `1..N`, `Sebelumnya`, `Berikutnya`, `Kembali`.
- **Blocked User Detail:**
  - **ReplyKeyboard:** `[Kembali ke Daftar] [🏠 Menu]`
  - **InlineKeyboard:** `[Buka Blokir]` → confirmation inline `[Konfirmasi Unblock] [Batal]`.
- **Empty State:** `"Belum ada pengguna yang kamu blokir."` with ReplyKeyboard `[🏠 Menu]` and FSM `MenuStates.blocks`.

#### 9. Settings
- **Message:**
  ```text
  Pengaturan

  Visibilitas discovery: {Aktif/Nonaktif}

  1. {Sembunyikan/Tampilkan} di Discovery
  2. Hapus Akun
  3. Menu Utama
  ```
- **ReplyKeyboard:** `[1] [2] [3]`
- **InlineKeyboard:** None
- **FSM State:** `MenuStates.settings`
- **Handler:** `1` toggles discovery and refreshes Settings; `2` opens Account Deletion confirm; `3` returns to Main Menu.

#### 10. Account Deletion
- **Message:** Permanent deletion warning explaining cascaded deletion.
- **ReplyKeyboard:** `ReplyKeyboardRemove()`
- **InlineKeyboard:** `[Ya, Hapus Akun] [Batal]`
- **Post-delete:** Existing `post_delete_keyboard()` (`[Buat Akun Baru] [Nanti Saja]`) with `state.clear()`.

---

### 11.2 Admin Bot (`@TMADMN_bot`)

#### 1. Admin Login
- **Unauthenticated:** ReplyKeyboard `[Login Admin]` (unchanged).
- **Pending Password:** ReplyKeyboard `ReplyKeyboardRemove()` + prompt `"Kirim kata sandi admin. Pesan akan dihapus otomatis. Ketik /cancel untuk batal."`

#### 2. Admin Main Menu & Dashboard
- **Main Menu Message (ONE single template used everywhere — `/start`, `/menu`, `adm:menu`, `/cancel`, `fallback`):**
  ```text
  Panel Admin TelMatch

  1. Dashboard
  2. Verifikasi Campus Outfit
  3. Laporan
  4. Manajemen Pengguna
  5. Aktivitas Admin
  ```
- **ReplyKeyboard:**
  - `[1] [2] [3]`
  - `[4] [5] [Logout]`
- **InlineKeyboard:** **None** on Main Menu (eliminates duplicate Inline+Reply menu!).
- **FSM State:** `AdminMenuStates.main`
- **Dashboard:**
  - **ReplyKeyboard:** Admin Main Menu `[1][2][3]` / `[4][5][Logout]`.
  - **InlineKeyboard:** None (user navigates directly using the persistent ReplyKeyboard).
  - **FSM State:** `AdminMenuStates.main`.

#### 3–4. Verification Queue & Detail
- **Queue:**
  - **ReplyKeyboard:** Admin Main Menu `[1][2][3]` / `[4][5][Logout]`.
  - **InlineKeyboard:** `Tinjau #id`, `Sebelumnya`/`Berikutnya`, `Segarkan` (object-scoped queue actions).
  - **FSM State:** `AdminMenuStates.main`.
- **Detail:**
  - **ReplyKeyboard:** Admin Main Menu `[1][2][3]` / `[4][5][Logout]`.
  - **InlineKeyboard:** `[Setujui] [Tolak]`, `[Kembali ke Antrean]`.
  - **FSM State:** `AdminMenuStates.main`.
- **Rejection Reason Input:**
  - **ReplyKeyboard:** `ReplyKeyboardRemove()` (hide menu completely while typing).
  - **InlineKeyboard:** `[Batal]` (`adm:vfy:list:{page}`).
  - **FSM State:** `AdminVerificationStates.waiting_rejection_reason` (excluded from `ADMIN_NAV_STATES`).

#### 5. Reports
- **List:**
  - **ReplyKeyboard:** Admin Main Menu `[1][2][3]` / `[4][5][Logout]`.
  - **InlineKeyboard:** Status tabs (`Terbuka`/`Ditindak`/`Ditolak`), item buttons, `Sebelumnya`/`Berikutnya`.
  - **FSM State:** `AdminMenuStates.main`.
- **Detail:**
  - **ReplyKeyboard:** Admin Main Menu `[1][2][3]` / `[4][5][Logout]`.
  - **InlineKeyboard:** `Suspend`/`Ban`/`Tolak` (add confirmation step for `Suspend`/`Ban` to match User Management), `[Kembali ke Daftar]`.
  - **FSM State:** `AdminMenuStates.main`.

#### 6–7. User Management & Block/Restore
- **Menu:**
  - **ReplyKeyboard:** Admin Main Menu `[1][2][3]` / `[4][5][Logout]`.
  - **InlineKeyboard:** `[Cari Pengguna]`.
  - **FSM State:** `AdminMenuStates.main`.
- **Search Prompt:**
  - **ReplyKeyboard:** `ReplyKeyboardRemove()` (hide menu completely while typing).
  - **InlineKeyboard:** `[Batal]` (`adm:usr:menu`).
  - **FSM State:** `AdminUserStates.waiting_search` (excluded from `ADMIN_NAV_STATES`).
- **Results / Detail / Confirm:**
  - **ReplyKeyboard:** Admin Main Menu `[1][2][3]` / `[4][5][Logout]`.
  - **InlineKeyboard:** Existing confirmation flow (`Ya, Suspend`/`Ya, Ban`/`Ya, Pulihkan`/`Batal`).
  - **FSM State:** `AdminMenuStates.main`.

#### 8. Audit Logs
- **List:**
  - **ReplyKeyboard:** Admin Main Menu `[1][2][3]` / `[4][5][Logout]`.
  - **InlineKeyboard:** `Sebelumnya`/`Berikutnya`.
  - **FSM State:** `AdminMenuStates.main`.

#### 9. Logout
- **All logout paths** (`/logout`, `Logout` ReplyKeyboard button, any future callback) call a single `perform_admin_logout()` helper that clears auth session, clears FSM state, and sends `login_keyboard()` (`[Login Admin]`).

---

## 12. Implementation Priority

| Priority | Scope | Why First |
|---|---|---|
| **P0 — Critical Bug Fixes** | Fix Bug A (pass `state` everywhere, stop `state=None` fallback loop), add missing handlers for `MenuStates.matches`, `MenuStates.blocks`, `MenuStates.profile_edit`, `MenuStates.like_profile`, `ProfileWizardStates.preview`/`pick`, fix `handle_wizard_cancel_label` state, fix `admin_bot/handlers/verification.py:257` missing `user` arg. | Broken buttons and silent redirects destroy basic usability right now. |
| **P1 — Keyboard Consistency** | Fix Bug B (single-surface Wizard Preview), Bug C (Discovery single-row icon ReplyKeyboard, remove filler messages), Bug D (remove/replace ReplyKeyboard on every free-text input & logout), standardize empty states. | Directly delivers LeoMatch-level clarity and removes message clutter. |
| **P2 — Admin Bot Alignment** | Unify Admin Main Menu to single ReplyKeyboard `[1][2][3]` / `[4][5][Logout]`, remove duplicate Inline main menu, scope text shortcuts out of FSM input states, unify logout helper. | Fixes Bug E and makes both bots feel like one cohesive product. |
| **P3 — Polish & Copy** | Tighten copy across onboarding, status, settings, and errors; add concise confirmation lines without noisy `"Memuat..."` messages. | Finishes the conversational, non-technical tone. |

---

## 13. Files OpenCode Needs to Modify

### Public Bot
- `app/core/constants.py` — compact nav/action labels (keep existing labels as constants or aliases where tests assert them).
- `app/bot/keyboards/common.py` — compact `main_menu_keyboard()` (`[1..4]/[5..7]`), remove oversized 8-button `navigation_reply_keyboard()`.
- `app/bot/keyboards/discovery.py` — single-row Discovery icon ReplyKeyboard + candidate options keyboard; simplify `likes`/`match` keyboards.
- `app/bot/keyboards/wizard.py` — unified `wizard_preview_reply_keyboard()` (`Simpan Profil`, `Ubah Data`, `Batal`).
- `app/bot/keyboards/moderation.py` — align `block_list_keyboard()` with handler labels.
- `app/bot/keyboards/reply.py` — ensure clean `remove_keyboard()` / `[Batal]` keyboards for input steps.
- `app/bot/utils/profile_flow.py` — require `state`, update `show_preview()` to single message + matching ReplyKeyboard, keep `send_edit_menu()` setting `MenuStates.profile_edit`.
- `app/bot/handlers/start.py` — pass `state=state` on every branch; fix `handle_wizard_cancel_label` to set `MenuStates.main`.
- `app/bot/handlers/discovery.py` — require `state`, store `candidate_user_id` in FSM data, handle Discovery ReplyKeyboard icon taps + Love + Note + `⋯` options, remove filler message.
- `app/bot/handlers/matches.py` — add numeric handler for `MenuStates.matches`, `Kembali ke Daftar` for `MenuStates.match_detail`, fix empty state keyboard/state.
- `app/bot/handlers/blocks.py` — add numeric, `Sebelumnya`, `Berikutnya`, `Kembali` handlers for `MenuStates.blocks`, fix empty state keyboard/state.
- `app/bot/handlers/likes.py` — require `state`, remove filler messages, add `MenuStates.like_profile` nav handlers.
- `app/bot/handlers/profile.py` — add handlers for `ProfileWizardStates.preview`, `ProfileWizardStates.pick`, `MenuStates.profile`, `MenuStates.profile_edit`; fix `edit_step_keyboard` losing `Kembali` on wizard errors.
- `app/bot/handlers/settings.py` — accept `state`, set `MenuStates.settings`, add `1–3` numeric handlers.
- `app/bot/handlers/filters.py` — pass `state=state` into `send_next_candidate`.
- `app/bot/handlers/fallback.py` — avoid silently redirecting active users away from valid screens on transient input errors.

### Admin Bot
- `app/admin_bot/keyboards.py` — replace 6-row `admin_reply_keyboard()` with compact `[1][2][3]` / `[4][5][Logout]`; retire duplicate Inline main menu.
- `app/admin_bot/middleware.py` — send `remove_keyboard()` during password entry; send full menu text with `login` success.
- `app/admin_bot/handlers/auth.py` — unify logout to clear session/state and send `login_keyboard()`.
- `app/admin_bot/handlers/menu.py` — unify `/menu`, `adm:menu`, `/cancel` onto `send_admin_menu()`; exclude global shortcuts during `AdminVerificationStates.waiting_rejection_reason` and `AdminUserStates.waiting_search`.
- `app/admin_bot/handlers/verification.py` — hide ReplyKeyboard during rejection reason prompt; **fix line 257 missing `user` argument**.
- `app/admin_bot/handlers/users.py` — hide ReplyKeyboard during user search prompt.
- `app/admin_bot/handlers/fallback.py` — return unified `send_admin_menu()` instead of duplicate Inline menu.

---

## 14. Automated Test Scenarios

OpenCode should add/update pytest unit & functional tests covering:
1. **Main Menu Routing:** Every option `1–7` sets the **expected non-`None` FSM state** and sends the matching ReplyKeyboard.
2. **Bug A Regression:** Navigate `Main Menu → Discovery → Match Saya`, `Main Menu → Profile → Match Saya`, `Main Menu → Likes You → Match Saya`, `Main Menu → Settings → Match Saya`; assert each opens Match Saya (never falls back to Menu Utama).
3. **Matches Numeric Selection:** With 2 matches, send `"1"` in `MenuStates.matches` → opens Match Detail #1.
4. **Empty States:** Empty Matches and Empty Block List keep consistent state + keyboard (never `MenuStates.main` with `[Cari Profil] [Menu Utama]`).
5. **Bug B Regression:** Reaching `ProfileWizardStates.preview` sends **one** action keyboard containing `Simpan Profil`, `Ubah Data`, `Batal`. Tapping `Ubah Data` opens `ProfileWizardStates.pick`; selecting a field edits it and returns to preview; tapping `Simpan Profil` saves and opens Main Menu.
6. **Bug C Regression:** Discovery photo message attaches the single-row icon ReplyKeyboard directly and does **not** emit `"Gunakan tombol navigasi di bawah atau pilih aksi pada profil."`.
7. **Input Mode Isolation:** During `LoveNoteStates.waiting_note`, `AdminVerificationStates.waiting_rejection_reason`, and `AdminUserStates.waiting_search`, typing `"1"`, `"Dashboard"`, or `"Match Saya"` is treated as input (or rejected cleanly), **not** hijacked by navigation.
8. **Blocks Handlers:** Numeric selection, `Sebelumnya`, `Berikutnya`, and `Kembali` all work in `MenuStates.blocks`.
9. **Admin Bot Menu Parity:** `/start`, `/menu`, `/cancel`, `adm:menu`, and fallback all send the exact same single ReplyKeyboard menu (no duplicate Inline main menu).
10. **Admin Logout Consistency:** `/logout` and `Logout` button both clear session and replace keyboard with `login_keyboard()`.
11. **Admin Approval Fix:** Approving an already-profiled user in Admin Bot calls `send_main_menu` without `TypeError`.

---

## 15. Manual Telegram QA Checklist

*(To be executed by the owner on a real Telegram mobile client after implementation — NOT yet performed.)*

- [ ] New account: `/start` → username gate (if missing) → `Cek Username Lagi` → Campus Outfit consent → photo upload → pending status.
- [ ] Profile wizard completes 7 fields → preview shows **one** clear keyboard (`Simpan Profil`, `Ubah Data`, `Batal`) with no mismatched message.
- [ ] Tap `Ubah Data` → change any field → returns to updated preview → `Simpan Profil` → Main Menu `1–7`.
- [ ] Discovery shows candidate photo + single-row icon keyboard directly below, **with zero filler instruction messages**.
- [ ] Tap `💗`, `👎`, `💌` (type note, verify stale nav keyboard is gone, preview, edit, cancel, send), `⋯` (Blokir / Laporkan / Filter).
- [ ] From Discovery, Profile, Likes You, Filters, Settings, navigate directly to `Match Saya` — never bounces unexpectedly to Main Menu.
- [ ] Open Match Saya with 1+ matches → tap `1` → Match Detail shows `@username` + `Buka Chat` URL + `Unmatch`/`Blokir`.
- [ ] Open Likes You → `Mau lihat` → `Kembali ke Daftar` works cleanly.
- [ ] Open Daftar Blokir → tap `1`, paging, `Kembali`, `Buka Blokir`.
- [ ] Open Pengaturan → toggle Discovery visibility → Hapus Akun cancel/confirm.
- [ ] Admin Bot: Login → password message deleted → keyboard cleanly switches to compact `1–5` + `Logout`.
- [ ] Admin Bot: `/cancel`, `Kembali ke Menu`, invalid text all show ONE menu (never duplicate Inline + Reply menus).
- [ ] Admin Bot: During rejection reason and user search, typing `"Dashboard"` does not hijack the prompt.
- [ ] Admin Bot: `/logout` and `Logout` button both remove the admin menu keyboard and show `[Login Admin]`.
