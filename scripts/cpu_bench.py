import argparse
import asyncio
import os
import statistics
import sys
import time
from dataclasses import dataclass

import httpx
from rich.console import Console
from rich.table import Table

BASE_URL = "http://127.0.0.1:8000"
console = Console()


@dataclass
class Call:
    idx: int
    client_ms: float
    server_cpu_ms: float
    worker_thread: str


async def one_call(client: httpx.AsyncClient, idx: int, iterations: int) -> Call:
    t0 = time.perf_counter()
    r = await client.get(f"{BASE_URL}/heavy-cpu",
                          params={"iterations": iterations}, timeout=120.0)
    dt_ms = (time.perf_counter() - t0) * 1000
    data = r.json()
    return Call(idx, dt_ms, float(data.get("cpu_time_ms", 0.0)),
                 str(data.get("worker_thread", "?")))


async def fire_n(concurrency: int, iterations: int) -> tuple[list[Call], float]:
    async def go(idx: int) -> Call:
        async with httpx.AsyncClient() as c:
            return await one_call(c, idx, iterations)

    wall_start = time.perf_counter()
    results = await asyncio.gather(*[go(i) for i in range(concurrency)])
    return results, (time.perf_counter() - wall_start) * 1000


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--iterations", type=int, default=10_000_000)
    args = parser.parse_args()

    gil_on = sys._is_gil_enabled()
    console.print(
        f"[bold]GIL vs no-GIL benchmark[/]\n"
        f"python:      [cyan]{sys.version.split()[0]}[/]  "
        f"(GIL [bold]{'OFF' if not gil_on else 'ON'}[/])\n"
        f"cores:       {os.cpu_count()}\n"
        f"concurrency: {args.concurrency}\n"
    )

    # Warmup
    async with httpx.AsyncClient() as c:
        await one_call(c, -1, args.iterations)

    # Baseline (mediana z 3 powtorzen)
    baselines = []
    async with httpx.AsyncClient() as c:
        for i in range(3):
            baselines.append(await one_call(c, i, args.iterations))
    t_single_ms = statistics.median(b.client_ms for b in baselines)

    # Parallel
    calls, wall_ms = await fire_n(args.concurrency, args.iterations)

    # Table
    table = Table(show_header=True, header_style="bold")
    table.add_column("#", justify="right")
    table.add_column("worker thread")
    table.add_column("client ms", justify="right")
    for c in calls:
        table.add_row(str(c.idx), c.worker_thread, f"{c.client_ms:>8.1f}")
    console.print(table)

    parallel_speedup = (t_single_ms * args.concurrency) / wall_ms
    cpu_efficiency = parallel_speedup / args.concurrency
    console.rule("[bold green]Wynik")
    console.print(f"T_single (1 req):  {t_single_ms:.1f} ms")
    console.print(f"T_parallel ({args.concurrency} req): {wall_ms:.1f} ms")
    console.print(f"[bold]parallel speedup: {parallel_speedup:.2f}x[/]")
    console.print(f"CPU efficiency:   {cpu_efficiency * 100:.1f}%")


if __name__ == "__main__":
    asyncio.run(main())