FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv/telmatch

RUN groupadd --system app && useradd --system --gid app --home-dir /srv/telmatch app

COPY pyproject.toml README.md ./
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
COPY scripts ./scripts

RUN pip install --upgrade pip && pip install . \
    && mkdir -p /srv/telmatch/var/private/campus_outfit \
    && chown -R app:app /srv/telmatch

USER app

CMD ["python", "-m", "app.main"]
