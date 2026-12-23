# FitGuard

FitGuard is an AI-powered fitness logbook and coaching dashboard. Record meals,
water, and workouts; review daily nutrition totals; update fitness targets; and
receive scheduled Telegram reminders.

## Live app

- **Dashboard:** <https://fitguard.vercel.app/>
- **Telegram bot:** <https://t.me/sugam_fitguard_bot>

The website is hosted separately from the API. The frontend defaults to
`https://fitguard.onrender.com` for its backend API; set `VITE_API_BASE` if your
backend is hosted at a different URL.

## Features

- AI-assisted food and macro logging, water tracking, and workout logging.
- Personalized calorie, protein, and water targets based on profile details.
- A dashboard with daily totals, logs, workouts, and reminder controls.
- Meal check-ins and hydration reminders sent through Telegram.
- A fitness Q&A coach with basic health and training guardrails.

## Architecture

```mermaid
flowchart TD
    Dashboard["Dashboard<br/>Vite"] -->|load user dashboard| Frontend["Web app entry<br/>main.jsx"]
    Frontend -->|source dashboard| FitView["FitNote dashboard<br/>App.tsx"]

    subgraph FrontendArea["DASHBOARD"]
        FitView
        Frontend
    end

    FitView -->|loads and updates FitNote data| API["FastAPI service<br/>main.py"]
    Dashboard -->|send requests| API

    API -->|cooking coaching| Groq["Coaching workflow<br/>groq.py"]
    API -->|coaching and requests| Gemini["Request schemas<br/>schemas.py"]
    API -->|route and vectorize requests| Fitness["Fitness/AI services<br/>services.py"]

    subgraph CoachingArea["COACHING AND LOGGING"]
        Groq
        Gemini
        Fitness
    end

    API -->|classify and add macros| Groq
    Groq -->|generates coaching and status logs| LLM["LLM service"]

    API -->|read/write user records| Supabase[("Supabase")]
    API -->|polling and scheduled reminders| TelegramBot["Telegram bot<br/>telegram_bot.py"]
    API -->|start reminders| Scheduler["Telegram scheduler"]

    subgraph ReminderArea["REMINDERS"]
        TelegramBot
        Scheduler
    end

    TelegramBot -->|sends meal and hydration polling| TelegramBotRuntime["Telegram bot"]
    TelegramBot -->|sends replies and web messages| TelegramAPI["Telegram API"]
    Scheduler -->|send Telegram messages| TelegramAPI

    API -->|store profiles and logs| Supabase
    Fitness -->|user-profile and request records| Supabase

    Dashboard -->|renders| Frontend
```

## How to start the Telegram bot

### Use the hosted bot

1. Open <https://t.me/sugam_fitguard_bot> in Telegram and press **Start**, or
   send `/start`.
2. The bot replies with your FitGuard ID, in the form
   `telegram:<your-chat-id>`.
3. Open <https://fitguard.vercel.app/>, enter that full ID in the ID field, and
   select **Load Card**. Keep the ID private; it identifies your dashboard
   profile.
4. Log meals, water, and workouts through the dashboard. The bot is currently
   used for `/start` and scheduled reminders; other messages sent to it direct
   you back to the dashboard.

### Run the bot locally

The bot is not a separate command or process. FastAPI starts Telegram
long-polling and the reminder scheduler when the backend starts. To run it
locally:

1. Create a Telegram bot with [@BotFather](https://t.me/BotFather) using
   `/newbot`, then copy the token it gives you.
2. Configure the backend environment variables (see below), including
   `TELEGRAM_BOT_TOKEN` and `DASHBOARD_URL`.
3. Start the backend with `uvicorn main:app --reload --port 8002`.
4. Open your bot in Telegram and send `/start`. The token must belong to the
   bot you opened.

This project uses Telegram's `getUpdates` long-polling API. Do not configure a
Telegram webhook for the same bot while running this backend.

## Local development

### Requirements

- Python 3.10+
- Node.js and npm
- A Supabase project
- A Groq API key
- A Telegram bot token for bot messaging and reminders

### 1. Configure Supabase

In the Supabase SQL Editor, run
[`backend/migrations/20261222162130_create_fitguard_tables.sql`](backend/migrations/20261222162130_create_fitguard_tables.sql).
It creates the `fit_users`, `fit_logs`, and `fit_workouts` tables used by the
application.

### 2. Configure and run the backend

Create `backend/.env` with the following values:

```dotenv
SUPABASE_URL=https://YOUR_PROJECT_ID.supabase.co
SUPABASE_SERVICE_KEY=YOUR_SUPABASE_SERVICE_ROLE_KEY
GROQ_API_KEY_1=YOUR_GROQ_API_KEY
# Optional additional Groq keys for model routing:
# GROQ_API_KEY_2=
# GROQ_API_KEY_3=
# GROQ_API_KEY_4=
# Optional Gemini fallback for the primary model:
# GEMINI_API_KEY=
TELEGRAM_BOT_TOKEN=YOUR_TELEGRAM_BOT_TOKEN
DASHBOARD_URL=http://localhost:5173
```

Keep the Supabase service-role key and all API keys private. Do not put backend
secrets in frontend variables or commit `.env` files.

Install dependencies and run the API from the `backend` directory:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8002
```

The API health check is <http://localhost:8002/api/health>, and interactive
API documentation is available at <http://localhost:8002/docs>.

### 3. Configure and run the frontend

Create `frontend/.env.local`:

```dotenv
VITE_API_BASE=http://localhost:8002
```

Then, in a separate terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open the Vite URL shown in the terminal (normally
<http://localhost:5173/>). Start the bot with `/start` before loading your
Telegram ID in the dashboard.

## Deployment notes

- Deploy the `frontend` directory to Vercel and set the build-time variable
  `VITE_API_BASE` to the public URL of your backend API.
- Deploy `backend` as a separate, persistent Python web service. Set the
  backend variables listed above on that service, and set `DASHBOARD_URL` to
  the public dashboard URL.
- Run the backend with `uvicorn main:app --host 0.0.0.0 --port $PORT` (use the
  port variable provided by your hosting platform).
- Keep at least one backend instance running: Telegram polling and scheduled
  reminders run inside the FastAPI process.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Backend health check |
| `GET` | `/api/dashboard?phone=<id>` | Load a user's profile and daily records |
| `PATCH` | `/api/settings?phone=<id>` | Update profile targets and reminder settings |
| `POST` | `/api/chat` | Process a dashboard message through the coaching pipeline |
