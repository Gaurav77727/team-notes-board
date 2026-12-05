# Team Notes Board

A small, production-minded web application where team members can post, view and delete short notes. Built with Flask and Redis, served by Gunicorn, and packaged with Docker Compose.

This project is part of my hands-on journey into Docker and Kubernetes.

## Features

- Add and delete notes (max 280 characters, latest 100 notes kept)
- Page visit counter and notes counter, stored in Redis
- Shows the container hostname that served the request (useful when running multiple replicas)
- Liveness and readiness endpoints for Docker and Kubernetes probes
- Data survives restarts through a persistent Redis volume

## Tech stack

| Component | Purpose |
|---|---|
| Flask (Python 3.12) | Web application |
| Redis 7 | Data storage |
| Gunicorn | Production WSGI server |
| Docker / Docker Compose | Packaging and local orchestration |

## Quick start

Requirements: Docker with the Compose plugin.

```bash
git clone https://github.com/Gaurav77727/team-notes-board.git
cd team-notes-board
docker compose up -d --build
```

Open <http://localhost:5000>.

See the [Docker Compose command reference](#docker-compose-command-reference) below for everything else.

## Docker Compose command reference

Run all commands from the project folder (where `docker-compose.yml` lives).

### Start and build

```bash
docker compose up -d --build     # build images and start in the background
docker compose up -d             # start without rebuilding
docker compose up                # start in the foreground (logs in terminal, Ctrl+C to stop)
docker compose build             # build images only
docker compose build --no-cache  # rebuild from scratch, ignoring the cache
docker compose pull              # pull the latest versions of ready-made images (redis)
```

### Stop, restart and remove

```bash
docker compose stop              # stop containers, keep them
docker compose start             # start stopped containers
docker compose restart           # restart all services
docker compose restart web       # restart a single service
docker compose down              # stop and remove containers and network (volume is kept)
docker compose down -v           # also delete volumes, which erases the stored notes
docker compose down --rmi local  # also remove images built by this project
docker compose rm -f             # remove stopped containers
```

### Inspect and debug

```bash
docker compose ps                # services, state and health
docker compose ps -a             # include stopped containers
docker compose logs              # logs of all services
docker compose logs -f web       # follow the web logs live
docker compose logs --tail 50 web  # last 50 log lines of web
docker compose top               # processes running in each container
docker compose images            # images used by the services
docker compose config            # validate and print the final merged configuration
docker compose ls                # list Compose projects on this machine
```

### Run commands inside containers

```bash
docker compose exec web sh                          # open a shell in the web container
docker compose exec redis redis-cli                 # open the Redis CLI
docker compose exec redis redis-cli GET notesapp:visits         # read the visit counter
docker compose exec redis redis-cli ZCARD notesapp:notes:index  # count stored notes
docker compose run --rm web python --version        # one-off container, removed afterwards
```

### Scale, options and cleanup

```bash
docker compose up -d --scale web=3   # run 3 web containers (remove the fixed "5000:5000" host port first, or they will conflict)
docker compose -p my-project up -d   # use a custom project name (prefix of container, network and volume names)
docker compose --env-file .env up -d # load variables from a specific env file
```

```bash
docker volume ls                 # list volumes
docker volume rm <volume-name>   # delete a volume
docker image prune               # remove dangling images
docker system df                 # disk used by Docker
docker system prune              # remove unused containers, networks and dangling images
```

### Quick health checks

```bash
curl localhost:5000/healthz      # liveness
curl localhost:5000/readyz       # readiness (checks Redis)
curl localhost:5000/api/stats    # visits, notes count and hostname
```

### Typical workflows

| Goal | Commands |
|---|---|
| First run | `docker compose up -d --build` |
| After changing `app.py` | `docker compose up -d --build` |
| Something is wrong | `docker compose ps`, then `docker compose logs -f web` |
| Restart with data kept | `docker compose down`, then `docker compose up -d` |
| Fresh start with empty data | `docker compose down -v`, then `docker compose up -d --build` |

## Endpoints

| Path | Method | Description |
|---|---|---|
| `/` | GET | Notes board UI |
| `/notes` | POST | Add a note |
| `/notes/<id>/delete` | POST | Delete a note |
| `/healthz` | GET | Liveness probe (app process is alive) |
| `/readyz` | GET | Readiness probe (Redis is reachable) |
| `/api/stats` | GET | JSON with visits, notes count and hostname |

## Configuration

All settings are environment variables.

| Variable | Default | Description |
|---|---|---|
| `REDIS_HOST` | `redis` | Redis hostname |
| `REDIS_PORT` | `6379` | Redis port |
| `REDIS_PASSWORD` | none | Redis password, if enabled |
| `MAX_NOTES` | `100` | Maximum number of notes kept |
| `LOG_LEVEL` | `INFO` | Python log level |

## Production-minded practices

- Runs as a non-root user inside the container
- Docker `HEALTHCHECK` for the web service and Redis
- Web service starts only after Redis is healthy; both restart automatically
- Redis is not published to the host and is only reachable on the private Compose network
- Redis persistence enabled (AOF) with a named volume
- Redis client with timeouts and retry with backoff
- Input validation, request size limit and security headers
- Pinned dependency versions

## Project structure

```
team-notes-board/
├── app.py               # Flask application
├── requirements.txt     # Python dependencies
├── Dockerfile           # Image definition
├── docker-compose.yml   # Web + Redis services
└── .dockerignore
```

## Not included yet

This is a learning project. For a real deployment you would also add HTTPS (reverse proxy or ingress), authentication, CSRF protection, a Redis password and monitoring.

## Roadmap

- Deploy to Kubernetes (Deployment, Service, probes, ConfigMap and Secret)
- Spread replicas with pod anti-affinity or topology spread constraints
- CI pipeline to build and scan the image

## License

MIT, see [LICENSE](LICENSE).
