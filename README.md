# SmartChat AI – Intelligent General-Purpose AI Assistant

SmartChat AI is a full-stack conversational web application built with **Python**, **Flask**, **PostgreSQL**, and **Google's Gemini API** (via the official **Google Gen AI Python SDK** `google-genai`).

## Features
- **Natural-language conversations** with multi-turn context awareness
- **Persistent conversation history** stored in PostgreSQL (`conversations` and `messages` tables)
- **Assistant modes**: General, Programming Assistance, Text Summarization, Learning & Research, and Writing
- **Multilingual support**: Auto-detects the user's language or responds in a chosen language
- **Responsive web interface**: Mobile-friendly sidebar drawer, dark/light theme toggle, Markdown & code-block rendering with one-click copy

## Project Structure
- `app.py` — Flask application factory and REST API endpoints (`/api/chat`, `/api/conversations`, `/api/health`)
- `config.py` — Environment-driven configuration (`DATABASE_URL`, `GEMINI_API_KEY`, `GEMINI_MODEL`)
- `models.py` — SQLAlchemy models (`Conversation`, `Message`)
- `schema.sql` — PostgreSQL DDL schema for manual database provisioning
- `gemini_service.py` — Google Gen AI SDK (`google-genai`) wrapper with context building and mode/language system instructions
- `templates/index.html`, `static/css/style.css`, `static/js/app.js` — Responsive frontend UI
- `tests/test_app.py` — Automated pytest suite

## Setup & Running Locally

1. **Create and activate a virtual environment, then install dependencies:**
   ```powershell
   py -m venv .venv
   .venv\Scripts\pip.exe install -r requirements.txt
   ```

2. **Configure environment variables:**
   Copy `.env.example` to `.env` and set your `GEMINI_API_KEY` and PostgreSQL `DATABASE_URL`:
   ```env
   DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/smartchat_ai
   GEMINI_API_KEY=your-gemini-api-key-here
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```
   *(If `DATABASE_URL` is omitted, the app falls back to a local SQLite database `smartchat_dev.db` for quick local testing.)*

3. **Initialize PostgreSQL (if using PostgreSQL):**
   Create the `smartchat_ai` database and optionally run `schema.sql` (the app also runs `db.create_all()` on startup):
   ```powershell
   psql -U postgres -c "CREATE DATABASE smartchat_ai;"
   psql -U postgres -d smartchat_ai -f schema.sql
   ```

4. **Run the application:**
   ```powershell
   .venv\Scripts\python.exe app.py
   ```
   Open http://127.0.0.1:5000 in your browser.

5. **Run tests:**
   ```powershell
   .venv\Scripts\python.exe -m pytest -v
   ```

## Public Hosting

### Option 1: Expose Localhost Publicly (Quick Tunnel)
1. Start the production WSGI server on your machine:
   ```powershell
   $env:FLASK_ENV="production"
   .venv\Scripts\python.exe -m waitress --listen=127.0.0.1:5000 app:app
   ```
2. In a second terminal, create a free HTTPS public URL with Cloudflare Tunnel (`winget install Cloudflare.cloudflared`):
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:5000
   ```

### Option 2: Permanent Cloud Hosting (Render + PostgreSQL)
1. Push this repository to GitHub (`.env` is gitignored).
2. In [Render](https://render.com), click **New + -> Blueprint** and select your repo (`render.yaml` provisions the web service and a free PostgreSQL database automatically).
3. Enter your `GEMINI_API_KEY` when prompted and deploy.
