# Pinned offline image. No package installation step exists because every
# module in this package uses only the Python standard library, so the
# build stays reproducible with no network access after the base image
# has been pulled once.
FROM python:3.12.7-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY . .
CMD ["python3", "verify.py", "offline"]
