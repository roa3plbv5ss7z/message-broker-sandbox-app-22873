# Pinned multi stage image. The Redis driver installs from the
# committed lockfile, then only the workspace and instruction file
# enter the runtime stages for a clean offline rebuild.
FROM python:3.12.7-slim-bookworm AS deps
WORKDIR /app
COPY requirements.lock ./requirements.lock
RUN pip install --no-cache-dir -r requirements.lock

FROM python:3.12.7-slim-bookworm AS runner
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=3200
COPY --from=deps /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY workspace/ ./workspace/
COPY instruction.md ./instruction.md
EXPOSE 3200
CMD ["python3", "-B", "workspace/scripts/boot.py"]

FROM python:3.12.7-slim-bookworm AS verify
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=deps /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY workspace/ ./workspace/
COPY instruction.md ./instruction.md
CMD ["python3", "-B", "-m", "unittest", "discover", "-s", "/verify_tests", "-t", "/verify_tests", "-v"]
