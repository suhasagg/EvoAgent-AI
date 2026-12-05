FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 EVO_DB=/data/evoagent.db
COPY pyproject.toml .
COPY evoagent ./evoagent
RUN pip install --no-cache-dir . && useradd --uid 10001 --create-home evo && mkdir /data && chown evo:evo /data
USER 10001
EXPOSE 8000
CMD ["uvicorn","evoagent.api:app","--host","0.0.0.0","--port","8000","--workers","1"]
