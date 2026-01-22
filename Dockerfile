FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py db.py ./

ENV DATABASE_PATH=/data/bot.db

CMD ["python", "bot.py"]
