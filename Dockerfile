FROM node:24-alpine AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir 'pip>=26.2,<27' && pip install --no-cache-dir -r requirements.txt
RUN groupadd -r app && useradd -r -g app app
COPY backend/app ./backend/app
COPY --from=frontend /build/dist ./frontend/dist
RUN mkdir -p /app/data && chown -R app:app /app/data
USER app
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:create_app --factory --app-dir backend --host 0.0.0.0 --port ${PORT:-8000}"]
