FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=America/Mexico_City HOME=/tmp
WORKDIR /app
RUN mkdir /data && chown 10001:10001 /data
COPY *.py ./
COPY public/ public/
USER 10001:10001
EXPOSE 18091
CMD ["python", "server.py", "--host", "0.0.0.0", "--port", "18091", "--db", "/data/turnolab.sqlite3"]
