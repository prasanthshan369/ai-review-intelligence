# GBP Review Intelligence

## Setup

- [ ] Create and activate a Python 3.12 virtual environment (`.venv`)
- [ ] Install dependencies (`pip install -r requirements.txt -r requirements-dev.txt`)
- [ ] Copy `.env.example` to `.env` and fill in `GEMINI_API_KEY` and `DATABASE_URL`
- [ ] Start PostgreSQL (`docker compose up -d`)
- [ ] Run database migrations (`alembic upgrade head`)
- [ ] Start the FastAPI server (`uvicorn api.main:app --reload`)

