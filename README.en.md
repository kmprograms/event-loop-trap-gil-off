**🇵🇱 [Wersja polska](README.md)**

# Event Loop Trap & GIL-Off Demo

A hands-on demonstration of three traps that almost every FastAPI backend falls into:

1. **Event Loop Trap** — synchronous code inside `async def` blocks the entire server.
2. **ThreadPoolExecutor** — correctly offloads the event loop, but…
3. **GIL Lock** — CPU-bound Python in threads doesn't scale across cores.

The project uses **Python 3.14t (free-threaded)** so you can compare behavior with and without the GIL.

## Requirements

| Tool   | Version         |
|--------|-----------------|
| Python | 3.14t (no-GIL)  |
| uv     | ≥ 0.7           |

> **Tip:** To install free-threaded Python via `uv`:
> ```bash
> uv python install 3.14t
> ```

## Quick start

```bash
# Clone and setup
git clone <repo-url> && cd event-loop-trap-gil-off
uv sync

# Start the server
uv run uvicorn app.main:app --reload
```

The server starts at `http://127.0.0.1:8000`.

## Endpoints

### `GET /ping`

Health check. Always responds immediately — use it to verify the event loop is free.

### `GET /heavy-blocking`

**Trap #1.** `async def` + `time.sleep(5)` — blocks the event loop for 5 seconds. During that time `/ping` won't respond either.

```bash
# Terminal 1 — fire the heavy request
curl http://127.0.0.1:8000/heavy-blocking

# Terminal 2 — try ping in the meantime (hangs!)
curl http://127.0.0.1:8000/ping
```

### `GET /heavy-good`

**The correct approach.** Synchronous work runs on a `ThreadPoolExecutor`, keeping the event loop free.

```bash
# Terminal 1
curl http://127.0.0.1:8000/heavy-good

# Terminal 2 — ping responds instantly
curl http://127.0.0.1:8000/ping
```

### `GET /heavy-cpu?iterations=10000000`

**Trap #2 — the GIL.** Pure-Python CPU burn inside a `ThreadPoolExecutor`. With the GIL, 8 parallel requests take as long as 8 sequential ones. Without the GIL (Python 3.14t) — it scales across cores.

## Benchmark

The `scripts/cpu_bench.py` script automates the measurement:

```bash
uv run python scripts/cpu_bench.py --concurrency 8 --iterations 10_000_000
```

It prints a per-thread timing table followed by key metrics:

| Metric             | GIL ON       | GIL OFF (3.14t)     |
|--------------------|--------------|----------------------|
| T_single           | ~X ms        | ~X ms                |
| T_parallel (8 req) | ~8× T_single | ~1× T_single         |
| Parallel speedup   | ~1.0×        | ~N× (N ≈ cores)     |
| CPU efficiency     | ~12%         | ~80–100%             |

## Architecture

```
event-loop-trap-gil-off/
├── app/
│   ├── main.py            # FastAPI — endpoints & lifespan
│   └── agent_service.py   # ThreadPoolExecutor + CPU burn logic
├── scripts/
│   └── cpu_bench.py        # Benchmark client (httpx + rich)
├── pyproject.toml
└── uv.lock
```

### `AgentService`

Central class managing the thread pool (`ThreadPoolExecutor`):

- **`ainvoke_graph(query)`** — async wrapper that dispatches synchronous work to the thread pool via `loop.run_in_executor()`.
- **`acpu_burn(iterations)`** — simulates a CPU-bound workload (pure-Python `i * i` loop).
- **`shutdown()`** — graceful pool shutdown when the application closes.

## Key takeaways

### Event Loop Trap

`async def` + blocking code = frozen server. Fix: use `loop.run_in_executor()`, or declare the handler as plain `def` (sync) — FastAPI will then automatically run it on a thread pool.

### GIL & ThreadPoolExecutor

`ThreadPoolExecutor` fixes **responsiveness** (the event loop stays free), but **does not fix CPU parallelism**. With the GIL, CPU-bound threads execute serially — one GIL per process.

### Free-threaded Python (3.14t)

Python 3.14t disables the GIL. CPU-bound threads truly run in parallel. Same code, same architecture — but `parallel speedup` scales proportionally to the number of cores.

## Tech stack

- **[FastAPI](https://fastapi.tiangolo.com/)** — ASGI framework
- **[Uvicorn](https://www.uvicorn.org/)** — ASGI server
- **[httpx](https://www.python-httpx.org/)** — async HTTP client (benchmark)
- **[Rich](https://rich.readthedocs.io/)** — terminal table formatting
- **[uv](https://docs.astral.sh/uv/)** — dependency & environment management

## License

MIT
