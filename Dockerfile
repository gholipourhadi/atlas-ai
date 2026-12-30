FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY atlas ./atlas
RUN pip install --no-cache-dir '.[infra,observability]' && useradd --create-home atlas
USER atlas
EXPOSE 8000
CMD ["uvicorn", "atlas.api:app", "--host", "0.0.0.0", "--port", "8000"]
