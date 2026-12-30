FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    TZ=America/Argentina/Buenos_Aires \
    PORTAL_HOST=0.0.0.0 PORTAL_PUERTO=9765 PORTAL_DB=/datos/portal.db

RUN useradd --uid 1000 --create-home portal && mkdir /datos && chown portal /datos
WORKDIR /app
COPY *.py ./
COPY web ./web
USER portal
VOLUME /datos
EXPOSE 9765
STOPSIGNAL SIGINT

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD ["python", "-c", "import os,urllib.request as u; u.urlopen(f\"http://127.0.0.1:{os.environ['PORTAL_PUERTO']}/icono.svg\", timeout=4)"]

CMD ["python", "app.py", "--sin-navegador"]
