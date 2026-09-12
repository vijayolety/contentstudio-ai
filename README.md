# From Ideas to Publish-Ready Content: An AI-Powered Content Studio

> Transform a topic into a complete AI-generated video — through a guided, stage-by-stage pipeline.

Users fill out a content brief, then the platform chains AI models together to produce content variations, a structured script, a scene-by-scene storyboard, and finally per-scene avatar videos that are merged into a final MP4.

---

## How the Pipeline Works

The project moves through 7 stages, tracked as a numeric stage on each `Project` record.

| Stage | Tab | What happens |
|-------|-----|-------------|
| 0–1 | Content Studio | User fills a canvas (topic, audience, tone, platform). Two content variations are generated and scored by the AI. |
| 2 | Script | The selected variation is expanded into a structured script: hook → intro → body → climax → CTA → outro. Individual sections can be AI-regenerated inline. |
| 3 | Storyboard | The approved script is sent to a **Celery background task** that runs a **LangGraph** graph. The AI breaks the script into scenes, each with `voice_text`, `visual_prompt`, `avatar_action`, and `camera_direction`. The user can edit, reorder, and delete scenes. |
| 4–5 | Voice & Avatar | The user picks a HeyGen voice and avatar, sets aspect ratio and quality. A second Celery/LangGraph task calls **HeyGen v2** to generate a short avatar video for every scene in parallel. |
| 6 | Video Review | The frontend polls HeyGen for video status every 5 seconds. Completed scene videos are shown inline for review. |
| 7 | Delivery | Completed scene videos are downloaded and merged with **moviepy**. The final MP4 and a ZIP package (script + storyboard JSON + audio + video) are available for download. |

---

## Architecture

```
frontend/                   Next.js 16 App Router + React 19
  src/app/(auth)/           Login · Register · Verify email
  src/app/(dashboard)/      Projects · Assets · Settings · Project pipeline
  src/components/pipeline/  ContentStudio · ScriptEditor · StoryboardEditor
                            VoiceAvatarSelector · VideoReview · DeliveryTab
  src/hooks/                TanStack Query hooks for every API operation
  src/stores/auth.ts        Zustand: user session, login/logout
  src/lib/api.ts            Fetch client: JWT headers, auto token refresh on 401

backend/
  app/api/v1/endpoints/     auth · workspaces · projects · pipeline
                            ai_preferences · assets · digital_humans · health
  app/core/                 Config (pydantic-settings) · Security · Logging · Exceptions
  app/gateway/              AI Gateway: provider-agnostic routing + fallback
    base.py                 AIProvider ABC · AIResponse · cost table · PROVIDER_MODELS
    router.py               AIGateway: primary → retry / switch-model fallback
    providers/              gemini · openai · anthropic · heygen · elevenlabs
  app/workflow/
    state.py                PipelineGraphState TypedDict (full pipeline state)
    graph.py                LangGraph StateGraph: generate_storyboard → wait_for_user
                                                   generate_assets → END
    nodes.py                generate_storyboard · generate_assets (calls HeyGen)
    tasks.py                Celery shared tasks wrapping async graph execution
                            Uses AsyncPostgresSaver for resumable checkpointing
  app/services/             Auth · Pipeline · AI Preferences · Assets · Dashboard
  app/repositories/         Generic async CRUD base · User · Project · Workspace · etc.
  app/models/               User · Workspace · WorkspaceMember · Project
                            PipelineRun · AIPreference · AvatarAsset · BrandKit
                            RefreshToken · AuditLog
  app/middleware/           Rate limit (Redis) · Correlation ID · Request logging · CORS
  app/db/                   Async session factory · Alembic migrations
```

---

## Tech Stack

| Concern | Choice |
|---------|--------|
| Frontend framework | Next.js 16 (App Router), React 19 |
| Styling | Tailwind CSS 4, shadcn/ui, Lucide icons |
| Frontend state | Zustand (auth), TanStack Query v5 (server state) |
| Backend framework | FastAPI, Python 3.11 |
| ORM / DB | async SQLAlchemy 2, PostgreSQL 16, Alembic |
| Cache / queue broker | Redis 7 |
| Task queue | Celery |
| AI orchestration | LangGraph (with Postgres checkpointer) |
| Text generation | Google Gemini, OpenAI, Anthropic (user-supplied keys) |
| Avatar video | HeyGen v2 / v3 API |
| Voice | HeyGen built-in TTS (+ ElevenLabs in assets service) |
| Video assembly | moviepy + ffmpeg |
| Storage | S3-compatible (Cloudflare R2 or AWS S3) |

---

## Quick Start

### Prerequisites

- Node.js 20+
- Python 3.11+
- Docker & Docker Compose

### 1. Environment

```bash
cp .env.example backend/.env
# Edit backend/.env — see Environment Variables section below
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > frontend/.env.local
```

### 2. Start PostgreSQL + Redis

```bash
docker compose up -d
```

Starts `acs-postgres` on port 5432 and `acs-redis` on port 6379.

### 3. Backend API

```bash
cd backend
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Swagger UI at `http://localhost:8000/docs` (disabled in production).

### 4. Celery Worker

Required for storyboard and avatar video generation (stages 3–5).

```bash
# In a second terminal
cd backend
celery -A app.worker.celery_app worker --loglevel=info
```

### 5. Frontend

```bash
cd frontend
npm install
npm run dev
```

App at `http://localhost:3000`.

**Mobile recording:** Run the dev server with `-H 0.0.0.0` and open the app on your machine's LAN IP so mobile devices on the same WiFi can reach it:

```bash
npm run dev -- -H 0.0.0.0
# Then open http://192.168.x.x:3000 on your phone
```

---

## Environment Variables

Copy `backend/.env.example` to `backend/.env` and fill in:

```env
# Required
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/ai_content_studio
REDIS_URL=redis://localhost:6379/0
JWT_SECRET_KEY=<random 32+ char secret>
ENCRYPTION_KEY=<Fernet key — generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">

# Email (for OTP verification)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=<app password>
SMTP_FROM_EMAIL=noreply@yourdomain.com

# Storage (Cloudflare R2 or S3-compatible)
S3_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com
S3_ACCESS_KEY_ID=<key>
S3_SECRET_ACCESS_KEY=<secret>
S3_BUCKET_NAME=ai-content-studio

# Optional
ENVIRONMENT=development   # development | staging | production
RATE_LIMIT_PER_MINUTE=60
```

**AI provider keys are not in `.env`.** Each user adds their own Gemini, OpenAI, Anthropic, and HeyGen API keys in the Settings page. They are stored Fernet-encrypted in the database per user.

---

## API Reference

Base path: `/api/v1`

Pipeline paths use the prefix: `/workspaces/{workspace_id}/projects/{project_id}/pipeline`

### Auth

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/auth/register` | Create account, sends OTP email |
| `POST` | `/auth/verify-email` | Verify OTP |
| `POST` | `/auth/resend-otp` | Resend OTP |
| `POST` | `/auth/login` | Returns `access_token` + `refresh_token` |
| `POST` | `/auth/refresh` | Rotate token pair |
| `POST` | `/auth/logout` | Revoke all refresh tokens |
| `GET` | `/auth/me` | Current user profile |

### Workspaces & Projects

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/workspaces` | Create workspace |
| `GET` | `/workspaces` | List user's workspaces |
| `GET` | `/workspaces/{id}` | Get workspace |
| `POST` | `/workspaces/{id}/projects` | Create project |
| `GET` | `/workspaces/{id}/projects` | List projects |
| `GET` | `/workspaces/{id}/projects/{pid}` | Get project |
| `PATCH` | `/workspaces/{id}/projects/{pid}` | Update project |
| `DELETE` | `/workspaces/{id}/projects/{pid}` | Soft-delete project |

### AI Preferences (Settings)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/ai/preferences` | Get user's AI routing config |
| `PUT` | `/ai/preferences` | Save provider keys + routing preferences |
| `GET` | `/ai/providers` | List available providers and their models |

### Pipeline

All paths relative to `.../pipeline`:

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/status` | Full pipeline state — reconstructs all stage results from `PipelineRun` records |
| `POST` | `/suggest-key-points` | AI-suggest key points for a topic |
| `POST` | `/content` | Generate 2 content variations (stage 1) |
| `POST` | `/script` | Generate structured script from selected variation (stage 2) |
| `POST` | `/script/regenerate-section` | Regenerate one script section inline |
| `POST` | `/regenerate` | Regenerate content or script stage with guidance |
| `POST` | `/storyboard` | Kick off storyboard generation (Celery → LangGraph, stage 3) |
| `POST` | `/storyboard/save` | Save manual storyboard edits without AI |
| `POST` | `/storyboard/regenerate-scene` | AI-regenerate a single scene |
| `POST` | `/assets` | Kick off avatar video generation (Celery → LangGraph → HeyGen, stages 4–5) |
| `GET` | `/voices` | List available HeyGen voices |
| `POST` | `/voices/clone` | Upload audio sample to clone a voice |
| `GET` | `/videos/status` | Poll HeyGen for per-scene video status |
| `POST` | `/merge` | Download + merge all scene videos into a final MP4 (stage 7) |
| `GET` | `/video` | Stream the merged final video |
| `GET` | `/package` | Download ZIP: script + storyboard + audio + video |

### Assets (workspace-scoped)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/assets/voices` | List ElevenLabs voices |
| `POST` | `/assets/voices/clone` | Clone a voice (ElevenLabs) |
| `GET` | `/assets/avatars` | List HeyGen avatar looks (custom + public) |
| `POST` | `/assets/avatars` | Create custom avatar (photo / digital twin / prompt) |
| `GET` | `/assets/avatars/custom` | List workspace's saved custom avatars |
| `GET` | `/assets/brand-kits` | List brand kits |
| `POST` | `/assets/brand-kits` | Create brand kit |
| `PUT` | `/assets/brand-kits/{id}` | Update brand kit |
| `DELETE` | `/assets/brand-kits/{id}` | Delete brand kit |

---

## AI Gateway

The gateway (`backend/app/gateway/`) provides a single `generate()` interface across all text providers. Every call goes through `AIGateway`:

1. Checks `task_overrides` in the user's `AIPreference` (e.g. "use GPT-4o for script tasks")
2. Falls back to the user's `default_provider` / `default_model`
3. On failure: if `fallback_enabled`:
   - `"retry"` — exponential backoff retries on the same provider
   - `"switch_model"` — switches to `fallback_provider` / `fallback_model`

Cost tracking uses a built-in cost table ($/1M tokens) and is recorded per `PipelineRun`.

Supported text providers: `gemini`, `openai`, `anthropic`  
Supported video/avatar provider: `heygen` (does not support text generation)

---

## Data Models

| Model | Key fields |
|-------|------------|
| `User` | email, password_hash (bcrypt), is_verified, otp_code |
| `Workspace` | name, slug, owner_id, settings (JSONB) |
| `WorkspaceMember` | workspace_id, user_id, role (owner/admin/member/viewer) |
| `Project` | workspace_id, status, current_stage (0–7), canvas_data (JSONB), langgraph_thread_id |
| `PipelineRun` | project_id, stage, provider, model, input_tokens, output_tokens, cost_usd, latency_ms, status, input_data/output_data (JSONB) |
| `AIPreference` | user_id, default_provider/model, fallback config, provider_keys_encrypted (Fernet), task_overrides (JSONB), custom_models (JSONB) |
| `AvatarAsset` | workspace_id, heygen_avatar_id, heygen_group_id, avatar_type (photo/digital_twin/prompt), status |
| `BrandKit` | workspace_id, name, colors/fonts/logos (JSON) |
| `RefreshToken` | user_id, token_hash, expires_at, revoked_at |
| `AuditLog` | user_id, action, resource_type, resource_id, metadata |

All models inherit `BaseModel`: UUID primary key, `created_at`, `updated_at`, `deleted_at` (soft delete).

---

## Deployment

See [`docs/RAILWAY_DEPLOYMENT.md`](docs/RAILWAY_DEPLOYMENT.md) for Railway deployment instructions.

The `railway.json` and `backend/Dockerfile` / `frontend/Dockerfile` are included.

In production:
- Swagger UI is disabled (`docs_url=None`)
- CORS uses `CORS_ORIGINS` from env (not the wildcard regex used in development)
- Set `ENVIRONMENT=production`

---

## License

MIT
