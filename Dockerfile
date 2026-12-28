FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MEND_HOST=0.0.0.0 \
    MEND_PORT=8000 \
    MEND_DATABASE_PATH=/data/mend.sqlite3

WORKDIR /app

RUN groupadd --system mend && useradd --system --gid mend --home-dir /app mend \
    && mkdir -p /data && chown -R mend:mend /app /data

COPY pyproject.toml README.md ./
COPY src ./src

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir .

USER mend

EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=3).read()" || exit 1

CMD ["python", "-m", "mend_maintenance_exchange_and_neighbourhood_directory"]
