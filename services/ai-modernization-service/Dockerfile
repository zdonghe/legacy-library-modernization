# syntax=docker/dockerfile:1.7
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN groupadd --system app && useradd --system --gid app --create-home app
WORKDIR /app
COPY services/ai-modernization-service/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/ai-modernization-service/app app
COPY legacy legacy
COPY contracts contracts
COPY services services
COPY tests/eval tests/eval
COPY scripts/eval scripts/eval
ENV AI_REPO_ROOT=/app
USER app
EXPOSE 8085
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8085"]
