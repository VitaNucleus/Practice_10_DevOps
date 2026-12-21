import os
import socket

import redis
from flask import Flask, Response

app = Flask(__name__)
cache = redis.Redis(
    host=os.getenv("REDIS_HOST", "redis"),
    port=6379,
    socket_connect_timeout=2,
    socket_timeout=2,
)

version = os.getenv("APP_VERSION", "dev")
environment = os.getenv("ENV", "unknown")
pod_name = os.getenv("POD_NAME") or socket.gethostname()


@app.get("/")
def index():
    count = cache.incr("hits")
    return Response(
        f"Hello World! Version: {version}. "
        f"Visits: {count}. Pod: {pod_name}. Env: {environment}\n",
        mimetype="text/plain",
    )


@app.get("/healthz")
def health():
    try:
        cache.ping()
    except redis.RedisError:
        return Response("redis unavailable\n", status=503, mimetype="text/plain")
    return Response("ok\n", mimetype="text/plain")


@app.get("/metrics")
def metrics():
    count = int(cache.get("hits") or 0)
    body = (
        "# HELP view_count Flask-Redis-App visit counter\n"
        "# TYPE view_count counter\n"
        f'view_count{{service="Flask-Redis-App"}} {count}\n'
    )
    return Response(body, content_type="text/plain; version=0.0.4")
