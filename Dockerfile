FROM node:22-bookworm-slim AS ui
WORKDIR /src
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 sitefolio && mkdir /data /browser_jobs && chown sitefolio /data /browser_jobs
COPY analyzer.py providers.py rank_admin.py technology.py browser_audit.py server.py workspace.py production.py ./
COPY --from=ui /src/out ./frontend/out
USER sitefolio
ENV HOST=0.0.0.0 PORT=8000 AUDIT_DB=/data/reports.sqlite3 PYTHONUNBUFFERED=1
EXPOSE 8000
VOLUME ["/data"]
HEALTHCHECK --interval=30s CMD python -c "from urllib.request import urlopen; urlopen('http://localhost:8000/healthz',timeout=4)"
CMD ["python","production.py"]
