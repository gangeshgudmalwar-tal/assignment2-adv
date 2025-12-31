FROM python:3.12-slim

WORKDIR /usr/src/app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV C_FORCE_ROOT=1

CMD ["celery", "-A", "src.app.worker.celery_app", "worker", "--loglevel=info", "--concurrency=1"]
