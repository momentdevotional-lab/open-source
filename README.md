# DON'T CARE — Independent AI Assistant

An independent, local-first AI assistant transformed from the open-source `nanoMuse` architecture under **GPL-3.0-or-later**.

<p align="center">
  <img src="assets/brand/dont-care-icon-1024.png" alt="DON'T CARE Anime Dragon Mascot" width="160" />
</p>

## Key Features

- **Anime-Inspired Light UI & Preserved Dragon Mascot**: Clean predominantly white/light theme with subtle electric indigo and cyan accents, new anime dragon mascot app icon across web, desktop, and Android, and the original animated dragon avatar preserved in chat (`web/public/avatars/dragon-*.{webp,mp4}` and `harness/dsh-nanomuse/assets/`).
- **Independent Local Account System (`nanomuse/auth/local_auth.py`)**:
  - Email address used strictly as a **local account identifier** (not email-verified; no verification email or external account server).
  - Memory-hard password hashing via `hashlib.scrypt` with random per-user 16-byte salt and constant-time verification (`hmac.compare_digest`).
  - Per-account isolated local directories (`memory`, `models`, `agents`, `mcp`, `oauth`, `chats`).
  - Escalating brute-force lockout after repeated failed attempts (5 attempts → 30s escalating cooldown up to 15 minutes).
  - Session tokens stored as SHA-256 digests; logout, password change, and full account deletion supported.
  - **Zero automatic cross-device sync.**
- **10 Configurable Model Profiles (`nanomuse/llm/model_profiles.py`)**:
  - Add, edit, remove, and select up to **10 model profiles per local user**.
  - Supports all 32 existing upstream providers (including **Alibaba Cloud Bailian / Qwen**, DeepSeek, OpenAI, Anthropic, Google Gemini, Groq, Mistral, OpenRouter, Ollama, LM Studio, vLLM, and Custom OpenAI-compatible endpoints) plus **NVIDIA NIM** (33 providers total).
  - API keys are stored locally and masked in public API responses (`abcd...wxyz`).
  - No internal token allowances, balances, subscriptions, or billing walls. External provider quotas and billing remain controlled by each provider.
- **NVIDIA API Orchestration (`nanomuse/llm/nvidia_orchestrator.py`)**:
  - First-class OpenAI-compatible integration for NVIDIA NIM (`https://integrate.api.nvidia.com/v1`).
  - Role-aware model routing with curated real NVIDIA NIM models (Llama 3.3 70B Instruct, Nemotron 70B Instruct, DeepSeek R1, Qwen 2.5 Coder 32B Instruct, Qwen 2.5 72B Instruct, Mixtral 8x22B Instruct).
  - Automatic fallback chain with exponential backoff on HTTP 408/429/5xx and timeout errors.
- **Five Specialized Configurable Agent Roles (`nanomuse/agent/roles.py`)**:
  1. **Chat Control Agent** (`chat_control`)
  2. **Terminal Control Agent** (`terminal_control`) — Sentinel approval required (cannot be disabled)
  3. **Coding Agent** (`coding`)
  4. **Research Agent** (`research`)
  5. **Automation Agent** (`automation`)
  - Each role has independent model profile assignment (same profile can serve multiple roles), independent system instructions, temperature, enabled flag, status/error reporting, and least-privilege tool allowlists.
- **Separate MCP Connections & App Integrations (OAuth)**:
  - Dedicated MCP server connection management (preserved from upstream runtime).
  - Separate app-specific OAuth integrations (including PKCE where supported).
- **Local Memory System**:
  - Preserved upstream SQLite/Markdown memory engine (`nanomuse/memory/`), accessible locally with search, inspection, editing, and deletion.
- **Original Creator Links, Promos & Allowances Removed**:
  - Removed GitHub star nudges (`StarNudge.tsx`), creator community promotional banner (`CommunityNotice.tsx`), internal token allowance/billing UI (`AllowanceWays.tsx`), creator brand imagery/promo video (`site/media/nanomuse-promo.mp4`), and creator desktop auto-update feed URL.

## Repository Layout

```text
nanomuse/               Python runtime + FastAPI server + new DON'T CARE modules
  auth/local_auth.py    Independent local-only account system (scrypt + SQLite)
  llm/model_profiles.py Up to 10 model profiles per local user
  llm/nvidia_orchestrator.py NVIDIA NIM API orchestration & fallback routing
  agent/roles.py        Five specialized configurable agent roles
  server/dontcare_api.py FastAPI router mounted at /api/*
web/                    Vite + React web console (white/light anime theme + LocalControlPanel)
harness/dsh-nanomuse/   Desktop plugin (TypeScript / React)
harness/desktop/        Electron shell (Windows / macOS / Linux)
android/                Android (Kotlin) & iOS (Swift) OpenMinis-based apps
assets/brand/           DON'T CARE anime dragon mascot icons
tests/                  Pytest unit & integration tests (including test_dontcare_features.py)
```

## Quick Start & Build Instructions

### 1. Python Runtime & API Server

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest tests/test_dontcare_features.py -v
```

### 2. Web Console (`web/`)

Requires Node.js 22+ (as specified in `web/package.json`):

```bash
cd web
npm ci
npm run check
npm run build
```

Built static files are output to `nanomuse/server/static/`.

### 3. Desktop App (`harness/`)

```bash
cd harness/dsh-nanomuse
pnpm install --frozen-lockfile && pnpm build && pnpm test
cd ../desktop
npm ci && npm run typecheck && npm test
```

### 4. Android App (`android/src/android/`)

Requires JDK 21, Android SDK CMake 3.22.1, NDK r27c, and Go 1.25+:

```bash
cd android/src/android
./gradlew :app:assembleDebug --console=plain --no-daemon
```

## API Endpoints Added (`/api/*`)

- `GET  /api/local-auth/status`
- `POST /api/local-auth/register`
- `POST /api/local-auth/login`
- `POST /api/local-auth/logout`
- `GET  /api/local-auth/me`
- `POST /api/local-auth/change-password`
- `DELETE /api/local-auth/account`
- `GET  /api/models/profiles`
- `POST /api/models/profiles`
- `PUT  /api/models/profiles/{profile_id}`
- `POST /api/models/profiles/{profile_id}/default`
- `DELETE /api/models/profiles/{profile_id}`
- `GET  /api/agents/roles`
- `PUT  /api/agents/roles/{role_id}`
- `POST /api/agents/roles/reset`
- `GET  /api/nvidia/catalog`
- `GET  /api/nvidia/status`
- `PUT  /api/nvidia/config`
- `PUT  /api/nvidia/routes/{role_id}`
- `POST /api/nvidia/orchestrate`

## Known Limitations

- **Web build toolchain**: The transformation environment runs Node v18.20.4 without preinstalled `node_modules`; `web/` targets Node 22+ and should be built with `npm ci && npm run build` in a Node 22 environment.
- **Android / Desktop packaging**: Native Android APK builds (JDK 21 / NDK r27c) and Electron desktop installers require their respective platform SDKs and were not compiled in this headless Linux environment.
- **Email verification**: Local accounts deliberately do **not** verify email ownership. Your email address is strictly a local identifier on the device.
- **Live external API calls**: External provider calls (including NVIDIA NIM, Qwen, OpenAI, Anthropic, Gemini) require your own valid API keys and are subject to each provider's quotas and pricing.

## License & Attributions

This project is licensed under **GPL-3.0-or-later**. See [`LICENSE`](LICENSE), [`NOTICE`](NOTICE), and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for preserved copyright notices, open-source licenses, and upstream attributions (`nanoMuse`, `OpenMinis`, and `DeepSeek Harness`).
