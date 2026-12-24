# LocalizeHub

AI-powered localization for video games. Translate game text with placeholders, glossary terms, QA checks and Arabic RTL support kept intact.

- **Frontend:** Next.js (App Router) + TypeScript + Tailwind CSS
- **Backend:** FastAPI + SQLAlchemy + Alembic
- **Database:** SQLite for local use, PostgreSQL for production
- **Auth:** own JWT accounts, workspaces, roles and invites

## Features

- Upload game files in JSON, YAML, CSV, TXT, PO, XLIFF, RESX and Android/iOS XML.
- Edit translations in a fast editor with filters, autosave, bulk actions and keyboard shortcuts.
- Protect placeholders (`{name}`, `%s`, `%1$d`, `[[key]]`, `<tags>`) during edits.
- Glossary with case-insensitive term matching and enforcement.
- 20 QA rules: missing translation, placeholder mismatch, broken tags, terminology, length and Arabic-specific checks (RTL script, punctuation, digits, kashida, bidi).
- Arabic RTL preview with Arabic font, punctuation and digit normalization.
- AI translation jobs and suggestions (optional). Connect your own OpenAI-compatible, LibreTranslate or Google Cloud key in the workspace settings.
- Export back to the original format with only translated strings changed.

## نظرة عامة بالعربية

<div dir="rtl" align="right">

**LocalizeHub** منصة احترافية لتعريب ألعاب الفيديو وترجمتها. ارفع ملفات لعبتك، وترجم في محرر سريع، واحمِ المتغيرات ومعجم مصطلحاتك، ثم راجع الجودة وصدّر الملف بنفس الصيغة الأصلية.

- ارفع ملفات اللعبة بصيغ JSON وYAML وCSV وTXT وPO وXLIFF وRESX وXML.
- حرّر الترجمات في محرر سريع مع حفظ تلقائي وفلاتر وإجراءات جماعية واختصارات لوحة المفاتيح.
- حماية المتغيرات مثل `{name}` و`%s` و`%1$d` و`[[key]]` والوسوم من التعديل.
- معجم مصطلحات يفرض استخدام المصطلحات الصحيحة.
- 20 فحص جودة للنصوص الناقصة والمتغيرات والوسوم والطول وفحوص خاصة بالعربية (الاتجاه، الترقيم، الأرقام، الكشيدة).
- معاينة عربية بخط عربي واضح واتجاه صحيح.
- ترجمة واقتراحات بالذكاء الاصطناعي اختيارية عبر مفتاحك الخاص.
- تصدير الملف بنفس الصيغة الأصلية مع تغيير النصوص المترجمة فقط.

</div>

## Quick start

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env
```

Edit `backend/.env`:

- Set `SECRET_KEY` to a long random value.
- Keep `DEBUG=true` for local use. Emails are printed to the console, and sign-up, reset and invite links are also returned by the API.
- Set `DEFAULT_PLAN=studio` to evaluate all features without plan limits.

Start the API:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Tables are created on startup for SQLite. For PostgreSQL, use Alembic (below).

### 2. Frontend

```bash
cd frontend
bun install   # or npm install
cp ../.env.example .env.local   # only the NEXT_PUBLIC_API_URL line is used
bun run dev   # or npm run dev
```

Open `http://localhost:3000`.

### 3. First run

1. Register a new account.
2. With `DEBUG=true` and no SMTP, open the verify link shown on the page or in the backend log.
3. Create a project and upload a file. Sample JSON:

   ```json
   { "menu": { "play": "Play", "settings": "Settings" } }
   ```

4. Open the Editor, add a target language (for example Arabic `ar`), translate, run QA and export.

## Environment variables

| Variable | Where | Notes |
| --- | --- | --- |
| `DATABASE_URL` | backend | `sqlite:///./localizehub.db` locally; `postgresql+psycopg2://user:pass@host:5432/localizehub` in production |
| `SECRET_KEY` | backend | Signs JWTs and encrypts stored AI keys. Use a long random value. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | backend | Session length, default 1440 |
| `DEBUG` | backend | `true` returns dev verify/reset/invite tokens and logs emails |
| `FRONTEND_URL` | backend | Used in email links |
| `BACKEND_URL` | backend | Public API URL |
| `CORS_ORIGINS` | backend | Comma-separated allowed origins |
| `MAX_UPLOAD_MB` | backend | Upload size limit, default 10 |
| `MAX_STRINGS_PER_PROJECT` | backend | Project string cap, default 50000 |
| `RATE_LIMIT_PER_MINUTE` | backend | Global per-IP limit, default 300 |
| `MAILJET_API_KEY`, `MAILJET_API_SECRET` | backend | Optional. Mailjet HTTPS email API keys (recommended on Render free) |
| `BREVO_API_KEY` | backend | Optional. Brevo HTTPS email API key |
| `SMTP_HOST` ... `SMTP_FROM` | backend | Optional. SMTP sending. Empty host and no Brevo key logs emails instead of sending |
| `DEFAULT_PLAN` | backend | Plan for new workspaces: `free`, `indie` or `studio` |
| `STRIPE_SECRET_KEY`, `STRIPE_PRICE_INDIE`, `STRIPE_PRICE_STUDIO` | backend | Optional. Billing checkout is disabled when unset |
| `OPENAI_API_KEY` | backend | Optional platform fallback AI key |
| `NEXT_PUBLIC_API_URL` | frontend | Public API URL, default `http://localhost:8000` |

## Database migrations (PostgreSQL)

```bash
cd backend
export DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/localizehub
alembic upgrade head
```

Create a new migration after model changes:

```bash
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```

## Tests

```bash
cd backend
python -m pytest -q
```

Tests cover auth, file parsers and serializers, placeholder protection, Arabic RTL checks, QA rules, export integrity, workspace permissions and API security. They use a temporary SQLite database and `DEBUG=true`.

## Deployment (free hosting)

One GitHub repository serves both apps:

| Part | Host | Free plan |
| --- | --- | --- |
| Frontend (Next.js) | Vercel | Hobby |
| Backend API (FastAPI) | Render | Free web service |
| Database (PostgreSQL) | Render Postgres or Neon | Free database |

`render.yaml` in the repo root defines the API service and the database. `backend/start.sh` runs `alembic upgrade head` and then starts uvicorn on `$PORT`.

### 1. Push the code to GitHub

```bash
cd localizehub
git init
git add .
git commit -m "LocalizeHub"
gh repo create localizehub --public --source . --push
```

Or create an empty repository on GitHub and push to it.

### 2. Backend on Render

1. Open the [Render Dashboard](https://dashboard.render.com), click **New → Blueprint**, and pick the repository.
2. Render reads `render.yaml` and plans the free web service `localizehub-api` and the free database `localizehub-db`.
3. Fill in the prompted values:
   - `FRONTEND_URL`: your Vercel URL, for example `https://localizehub.vercel.app`
   - `BACKEND_URL`: `https://localizehub-api.onrender.com`
   - `CORS_ORIGINS`: the same as `FRONTEND_URL`
4. Click **Apply**. When the deploy ends, open `https://localizehub-api.onrender.com/api/health`.

`SECRET_KEY` is generated by Render. `DEBUG` is `false`, so dev links are never returned by the API.

Free Render limits: the API sleeps after 15 idle minutes and wakes in about one minute. A free Render Postgres database expires 30 days after creation. For a database with no expiry, create a free project at [Neon](https://neon.tech) and set `DATABASE_URL` on the Render service to the Neon connection string. The app accepts `postgres://`, `postgresql://` and `postgresql+psycopg2://` URLs.

### 3. Frontend on Vercel

1. Open [vercel.com/new](https://vercel.com/new) and import the same repository.
2. Set **Root Directory** to `frontend`. Keep the detected Next.js build settings.
3. Add the environment variable `NEXT_PUBLIC_API_URL` with the Render URL, for example `https://localizehub-api.onrender.com`.
4. Click **Deploy**. Vercel installs with `bun.lock` and runs `next build`.
5. If the Vercel URL is not the value you gave Render, update `FRONTEND_URL` and `CORS_ORIGINS` on Render and redeploy the service.

Each push to the default branch redeploys both apps.

### Email on the hosted app

With `DEBUG=false` and no email settings, sign-up, reset and invite links are written to the Render log only. Users cannot open them.

**Important:** Render free web services block outbound traffic on SMTP ports `25`, `465` and `587` (see [Render docs](https://render.com/docs/outbound-connections)). Plain SMTP cannot work on the free plan. Use an email provider's HTTPS API on port 443 instead.

LocalizeHub supports two HTTPS email APIs. Pick one:

- **Mailjet** (recommended): free plan with 6,000 emails per month, 200 per day, no credit card. Single sender address verification, no domain needed.
- **Brevo**: free plan with 300 emails per day. Some new accounts must wait for Brevo account approval before sending.

#### Option A: Mailjet

1. Create a free account at [mailjet.com](https://www.mailjet.com) (no card needed).
2. Open **Account Settings → Senders & Domains** (https://app.mailjet.com/account/sender). Click **Add a domain or sender address → Add a sender address** and enter the address you will send from (a Gmail address you own is fine). Click the link in the Mailjet email to validate it. Your sign-up email is validated automatically.
3. Open **API Key Management** (https://app.mailjet.com/account/api_keys). Copy the **API Key** and the **Secret Key**. Both exist from sign-up.
4. On the Render service, open **Environment** and add:

| Variable | Value |
| --- | --- |
| `MAILJET_API_KEY` | the Mailjet API Key |
| `MAILJET_API_SECRET` | the Mailjet Secret Key |
| `SMTP_FROM` | `LocalizeHub <the validated sender address>` |

5. Save. Render restarts the API. Open `https://localizehub-api.onrender.com/api/health`. It shows `"email":"mailjet"` when the keys are loaded.
6. Register a test account. The verify email arrives in the inbox. If it does not, open **Logs** and look for `Mailjet API rejected` or `Failed to send email`.

#### Option B: Brevo

1. Create a free Brevo account. Open the activation email that Brevo sends you.
2. In Brevo, open **Senders, Domains & Dedicated IPs → Senders** and add and verify the address you will send from.
3. Open **SMTP & API → API keys** (https://app.brevo.com/settings/keys/api). Click **Generate a new API key**, copy the key (`xkeysib-...`), and store it.
4. On the Render service, open **Environment** and add:

| Variable | Value |
| --- | --- |
| `BREVO_API_KEY` | the Brevo API key (`xkeysib-...`) |
| `SMTP_FROM` | `LocalizeHub <the verified sender address>` |

5. Save. Render restarts the API. `/api/health` shows `"email":"brevo"` when the key is loaded.

#### Notes

- Provider order: `BREVO_API_KEY`, then `MAILJET_API_KEY` + `MAILJET_API_SECRET`, then SMTP.
- SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`) still works locally and on hosts that allow port 587 (not Render free).
- The provider checks the sender. If `SMTP_FROM` uses an address you did not validate, the email is rejected.
- The link in each email uses `FRONTEND_URL`. Keep it equal to your Vercel URL.
- Invite links expire after 7 days, reset links after 60 minutes, verify links after 24 hours.
- Already registered before email worked? Open the login page, enter your email and password, then click **Send a new verification link**.

### Other hosts

The API is a standard FastAPI app. On Railway, Fly.io or a VPS use the same start command from `backend`: `sh start.sh`.

### Payments (optional)

Checkout uses Stripe only when `STRIPE_SECRET_KEY`, `STRIPE_PRICE_INDIE` and `STRIPE_PRICE_STUDIO` are set. Without them the billing endpoint returns `billing_not_configured` and the app stays fully usable on the free plan. Plan limits can be changed with `PLAN_LIMITS_JSON` (JSON object keyed by plan name).

## Known limits

- YAML export writes valid YAML but does not keep comments or key order styling from the source.
- CSV export writes one text column per row; extra columns are not kept.
- Excel (XLSX) and Unreal binary formats are not supported.
- AI translation needs a provider key. Without one, the editor shows a clear error. No AI output is simulated.
- The rate limiter keeps counters in memory, so limits are per process. Use one worker or a shared store for strict limits.
- Emails are only sent when SMTP is configured.
- The first account in a workspace is its owner. Invites require the invited user to open the invite link.
