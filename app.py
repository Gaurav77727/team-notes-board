import logging
import os
import socket
import uuid
from datetime import datetime, timezone

import redis
from flask import Flask, abort, jsonify, redirect, render_template_string, request, url_for
from redis.backoff import ExponentialBackoff
from redis.retry import Retry
from werkzeug.exceptions import HTTPException

# ---------- Configuration (all values come from environment variables) ----------
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
MAX_NOTES = int(os.getenv("MAX_NOTES", "100"))
MAX_TEXT = 280
MAX_AUTHOR = 30

VISITS_KEY = "notesapp:visits"
INDEX_KEY = "notesapp:notes:index"

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("notesapp")

# ---------- Redis client (with timeouts and retry) ----------
r = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD,
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=2,
    health_check_interval=30,
    retry=Retry(ExponentialBackoff(cap=1, base=0.1), 3),
    retry_on_error=[redis.exceptions.ConnectionError, redis.exceptions.TimeoutError],
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024  # reject oversized requests

PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Team Notes Board</title>
<style>
  :root { --bg:#0f172a; --card:#1e293b; --line:#334155; --muted:#94a3b8;
          --text:#e2e8f0; --accent:#6366f1; --accent2:#22d3ee; --danger:#f43f5e; }
  * { box-sizing: border-box; }
  body { margin:0; min-height:100vh; color:var(--text);
         font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
         background: radial-gradient(1000px 500px at 10% -10%, #312e81 0%, transparent 60%),
                     radial-gradient(800px 400px at 100% 0%, #164e63 0%, transparent 55%),
                     var(--bg); }
  .wrap { max-width: 860px; margin: 0 auto; padding: 40px 20px 60px; }
  h1 { margin:0; font-size: 2rem; letter-spacing: -0.5px;
       background: linear-gradient(90deg, var(--accent), var(--accent2));
       -webkit-background-clip: text; background-clip: text; color: transparent; }
  .sub { color: var(--muted); margin: 6px 0 26px; }
  .stats { display:grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap:14px; margin-bottom:22px; }
  .card { background: rgba(30,41,59,.85); border:1px solid var(--line); border-radius:16px; padding:18px; }
  .stat .label { color: var(--muted); font-size:.8rem; text-transform: uppercase; letter-spacing:.08em; }
  .stat .value { font-size:1.7rem; font-weight:700; margin-top:6px; word-break: break-all; }
  .stat .value.small { font-size:1rem; font-weight:600; padding-top:10px; }
  form.add { display:grid; gap:12px; margin-bottom:26px; }
  input, textarea { width:100%; padding:12px 14px; border-radius:10px; border:1px solid var(--line);
                    background:#0b1220; color:var(--text); font: inherit; }
  input:focus, textarea:focus { outline:2px solid var(--accent); border-color:transparent; }
  textarea { min-height:90px; resize: vertical; }
  button { cursor:pointer; border:0; border-radius:10px; padding:12px 18px; font: inherit; font-weight:600; color:white;
           background: linear-gradient(90deg, var(--accent), #8b5cf6); }
  button:hover { filter: brightness(1.12); }
  .note { display:flex; justify-content:space-between; gap:14px; align-items:flex-start; margin-bottom:12px; }
  .note p { margin:0 0 8px; white-space: pre-wrap; word-break: break-word; line-height:1.5; }
  .meta { color:var(--muted); font-size:.82rem; }
  .meta b { color: var(--accent2); font-weight:600; }
  .del { background: transparent; border:1px solid var(--line); color: var(--muted); padding:6px 10px; font-weight:500; }
  .del:hover { border-color: var(--danger); color: var(--danger); filter:none; }
  .empty { text-align:center; color:var(--muted); padding:30px; }
  footer { margin-top:30px; text-align:center; color:var(--muted); font-size:.8rem; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Team Notes Board</h1>
  <p class="sub">Powered by Flask, Redis and Gunicorn. Running on Docker Compose.</p>

  <div class="stats">
    <div class="card stat"><div class="label">Page visits</div><div class="value">{{ visits }}</div></div>
    <div class="card stat"><div class="label">Notes stored</div><div class="value">{{ total }}</div></div>
    <div class="card stat"><div class="label">Served by</div><div class="value small">{{ host }}</div></div>
  </div>

  <form class="card add" method="post" action="{{ url_for('add_note') }}">
    <input name="author" maxlength="{{ max_author }}" placeholder="Your name (optional)">
    <textarea name="text" maxlength="{{ max_text }}" placeholder="Write a note... (max {{ max_text }} characters)" required></textarea>
    <button type="submit">Add note</button>
  </form>

  {% if notes %}
    {% for n in notes %}
      <div class="card note">
        <div>
          <p>{{ n.text }}</p>
          <div class="meta"><b>{{ n.author }}</b> &middot; {{ n.when }}</div>
        </div>
        <form method="post" action="{{ url_for('delete_note', note_id=n.id) }}">
          <button class="del" type="submit" title="Delete">Delete</button>
        </form>
      </div>
    {% endfor %}
  {% else %}
    <div class="card empty">No notes yet. Add the first one above.</div>
  {% endif %}

  <footer>Data is stored in Redis &middot; /healthz &middot; /readyz &middot; /api/stats</footer>
</div>
</body>
</html>
"""

ERROR_PAGE = """
<!doctype html><title>{{ code }}</title>
<body style="font-family:system-ui;background:#0f172a;color:#e2e8f0;display:grid;place-items:center;height:100vh;margin:0">
<div style="text-align:center"><h1 style="margin:0;font-size:3rem">{{ code }}</h1>
<p>{{ message }}</p><a style="color:#22d3ee" href="/">Back to home</a></div></body>
"""


def note_key(note_id: str) -> str:
    return f"notesapp:note:{note_id}"


def fmt_ts(value) -> str:
    try:
        return datetime.fromtimestamp(float(value), timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    except (TypeError, ValueError):
        return ""


# ---------- Security headers ----------
@app.after_request
def set_security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; form-action 'self'"
    )
    return resp


# ---------- Error handling ----------
@app.errorhandler(redis.exceptions.RedisError)
def handle_redis_error(exc):
    log.error("Redis error: %s", exc)
    return render_template_string(ERROR_PAGE, code=503, message="The database is temporarily unavailable. Please try again shortly."), 503


@app.errorhandler(HTTPException)
def handle_http_error(exc):
    return render_template_string(ERROR_PAGE, code=exc.code, message=exc.description), exc.code


# ---------- Health endpoints (used by Docker and Kubernetes probes) ----------
@app.get("/healthz")
def healthz():
    return jsonify(status="ok")  # liveness: the app process is alive


@app.get("/readyz")
def readyz():
    try:
        r.ping()
        return jsonify(status="ready")  # readiness: Redis is reachable too
    except redis.exceptions.RedisError:
        return jsonify(status="redis unavailable"), 503


@app.get("/api/stats")
def stats():
    return jsonify(
        visits=int(r.get(VISITS_KEY) or 0),
        notes=r.zcard(INDEX_KEY),
        host=socket.gethostname(),
    )


# ---------- Pages ----------
@app.get("/")
def index():
    visits = r.incr(VISITS_KEY)
    ids = r.zrevrange(INDEX_KEY, 0, 49)  # latest 50
    notes = []
    if ids:
        pipe = r.pipeline()
        for nid in ids:
            pipe.hgetall(note_key(nid))
        for data in pipe.execute():
            if data:
                data["when"] = fmt_ts(data.get("created"))
                notes.append(data)
    return render_template_string(
        PAGE,
        visits=visits,
        total=r.zcard(INDEX_KEY),
        notes=notes,
        host=socket.gethostname(),
        max_text=MAX_TEXT,
        max_author=MAX_AUTHOR,
    )


@app.post("/notes")
def add_note():
    text = (request.form.get("text") or "").strip()
    author = (request.form.get("author") or "").strip()[:MAX_AUTHOR] or "Anonymous"
    if not text:
        abort(400, description="Note cannot be empty.")
    if len(text) > MAX_TEXT:
        abort(400, description=f"Note must be {MAX_TEXT} characters or fewer.")

    note_id = uuid.uuid4().hex[:10]
    now = datetime.now(timezone.utc).timestamp()
    pipe = r.pipeline()
    pipe.hset(note_key(note_id), mapping={"id": note_id, "text": text, "author": author, "created": now})
    pipe.zadd(INDEX_KEY, {note_id: now})
    pipe.execute()

    # trim the oldest notes so Redis memory usage stays bounded
    overflow = r.zrange(INDEX_KEY, 0, -(MAX_NOTES + 1))
    if overflow:
        pipe = r.pipeline()
        for oid in overflow:
            pipe.delete(note_key(oid))
        pipe.zrem(INDEX_KEY, *overflow)
        pipe.execute()

    log.info("note added id=%s author=%s", note_id, author)
    return redirect(url_for("index"), code=303)


@app.post("/notes/<note_id>/delete")
def delete_note(note_id):
    pipe = r.pipeline()
    pipe.delete(note_key(note_id))
    pipe.zrem(INDEX_KEY, note_id)
    pipe.execute()
    log.info("note deleted id=%s", note_id)
    return redirect(url_for("index"), code=303)


if __name__ == "__main__":  # local development only; production runs under Gunicorn
    app.run(host="0.0.0.0", port=5000)