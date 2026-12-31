FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && groupadd -g 10001 lifecare && useradd -u 10001 -g lifecare -m lifecare
COPY --chown=lifecare:lifecare app.py .
COPY --chown=lifecare:lifecare lifecare ./lifecare
COPY --chown=lifecare:lifecare .streamlit/config.toml ./.streamlit/config.toml
USER lifecare
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)"
CMD ["streamlit","run","app.py","--server.address=0.0.0.0","--server.port=8501"]
