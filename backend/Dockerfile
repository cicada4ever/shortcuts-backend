FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
RUN mkdir -p /app/generated
ENV SHORTCUT_OUTPUT_DIR=/app/generated
EXPOSE 8000
CMD ["sh", "-c", "uvicorn shortcut_studio.web:app --host 0.0.0.0 --port ${PORT:-10000}"]
