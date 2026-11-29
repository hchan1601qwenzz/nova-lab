"""Benchmark NOVA LAB with one genuine Streamlit WebSocket per virtual visitor."""

import argparse
import asyncio
import csv
import json
import platform
import re
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter, sleep
from urllib.parse import urlsplit, urlunsplit
from urllib.request import urlopen

import numpy as np
import psutil
from streamlit.proto.Alert_pb2 import Alert
from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg
from websockets.asyncio.client import connect

ROOT = Path(__file__).resolve().parents[1]
RESULT = {"dashboard": "Business Dashboard", "simulation": "Kết quả mô phỏng"}
EXECUTION = re.compile(r"Execution Time ([\d.]+) ms")
LIMIT = 25


@contextmanager
def local_server(port):
    url = f"http://127.0.0.1:{port}"
    command = [sys.executable, "-m", "streamlit", "run", "app.py", "--server.address", "127.0.0.1",
               "--server.port", str(port)]
    with subprocess.Popen(command, cwd=ROOT) as proc:
        try:
            expires = perf_counter() + LIMIT
            while perf_counter() < expires:
                if proc.poll() is not None:
                    raise RuntimeError(f"Streamlit exited with status {proc.returncode}.")
                try:
                    with urlopen(f"{url}/_stcore/health", timeout=1) as response:
                        if response.read() == b"ok":
                            break
                except OSError:
                    sleep(.2)
            else:
                raise TimeoutError("Streamlit did not become ready.")
            launcher = psutil.Process(proc.pid)
            descendants = launcher.children(recursive=True)
            yield url, descendants[-1] if descendants else launcher
        finally:
            if proc.poll() is None:
                for child in reversed(psutil.Process(proc.pid).children(recursive=True)):
                    try:
                        child.terminate()
                    except psutil.NoSuchProcess:
                        pass
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()


def ws_details(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.query or parts.fragment:
        raise ValueError("Use an HTTP(S) base URL without query or fragment.")
    origin = f"{parts.scheme}://{parts.netloc}"
    websocket = urlunsplit(("wss" if parts.scheme == "https" else "ws", parts.netloc,
                            parts.path.rstrip("/") + "/_stcore/stream", "", ""))
    return websocket, origin


def rerun(module, button_id=None, page_hash=""):
    message = BackMsg()
    message.rerun_script.query_string = f"module={module}"
    message.rerun_script.page_script_hash = page_hash
    if button_id:
        message.rerun_script.widget_states.widgets.add(id=button_id, trigger_value=True)
    return message.SerializeToString()


async def receive_run(socket):
    details = {"headings": set(), "errors": [], "elapsed_ms": None, "button": None,
               "page": "", "session": ""}
    while True:
        packet = ForwardMsg.FromString(await socket.recv())
        if packet.HasField("new_session"):
            details["page"] = packet.new_session.page_script_hash
            details["session"] = packet.new_session.initialize.session_id
        if packet.HasField("delta") and packet.delta.HasField("new_element"):
            element = packet.delta.new_element
            if element.HasField("heading"):
                details["headings"].add(element.heading.body)
            if element.HasField("button") and element.button.label == "Run Simulation":
                details["button"] = element.button.id
            if element.HasField("exception"):
                details["errors"].append(element.exception.type or "Server exception")
            if element.HasField("alert") and element.alert.format in (Alert.ERROR, Alert.WARNING):
                details["errors"].append(element.alert.body)
            if element.HasField("markdown") and (match := EXECUTION.search(element.markdown.body)):
                details["elapsed_ms"] = float(match.group(1))
        if packet.HasField("script_finished"):
            if packet.script_finished == ForwardMsg.FINISHED_EARLY_FOR_RERUN:
                continue
            if packet.script_finished != ForwardMsg.FINISHED_SUCCESSFULLY:
                details["errors"].append("Script did not finish successfully")
            return details


async def visitor(url, case, ready, send_run):
    started = perf_counter()
    last_start = started
    load_ms = None
    sim_ms = None
    session = ""
    try:
        websocket, origin = ws_details(url)
        async with connect(websocket, origin=origin, subprotocols=["streamlit"],
                           open_timeout=LIMIT, close_timeout=2, max_size=8 * 1024**2) as socket:
            await socket.send(rerun(case))
            initial = await asyncio.wait_for(receive_run(socket), LIMIT)
            session = initial["session"]
            load_ms = (perf_counter() - started) * 1000
            ready.set()
            if initial["errors"]:
                raise RuntimeError("; ".join(initial["errors"]))
            outcome = initial
            if case == "simulation":
                if not initial["button"]:
                    raise RuntimeError("Simulation form was missing")
                await asyncio.wait_for(send_run.wait(), LIMIT + 2)
                last_start = perf_counter()
                await socket.send(rerun(case, initial["button"], initial["page"]))
                outcome = await asyncio.wait_for(receive_run(socket), LIMIT)
                sim_ms = outcome["elapsed_ms"]
            if RESULT[case] not in outcome["headings"] or outcome["errors"]:
                raise RuntimeError("; ".join(outcome["errors"]) or f"Missing {RESULT[case]}")
            if not session:
                raise RuntimeError("Streamlit session id was missing")
            error = ""
            latency = (perf_counter() - last_start) * 1000
    except Exception as exc:
        ready.set()
        latency = (perf_counter() - last_start) * 1000
        error = f"{type(exc).__name__}: {exc}"
    return {"response_ms": latency, "load_ms": load_ms, "simulation_ms": sim_ms, "error": error, "session": session}


async def wave(url, case, count, process):
    run = asyncio.Event()
    ready = [asyncio.Event() for _ in range(count)]
    cpu = []
    rss = []

    async def sample():
        process.cpu_percent(None)
        rss.append(process.memory_info().rss / 1024**2)
        while True:
            await asyncio.sleep(.1)
            cpu.append(process.cpu_percent(None))
            rss.append(process.memory_info().rss / 1024**2)

    monitor = asyncio.create_task(sample()) if process else None
    try:
        users = [asyncio.create_task(visitor(url, case, item, run)) for item in ready]
        await asyncio.gather(*(item.wait() for item in ready))
        run.set()
        result = await asyncio.gather(*users)
        ids = [row["session"] for row in result if row["session"]]
        if len(set(ids)) != len(ids):
            raise RuntimeError("Distinct WebSockets reused a Streamlit session id.")
        return result, cpu, rss
    finally:
        if monitor:
            cpu.append(process.cpu_percent(None))
            rss.append(process.memory_info().rss / 1024**2)
            monitor.cancel()


def metric(values):
    if not values:
        return {"mean": None, "p50": None, "p95": None}
    return {"mean": round(float(np.mean(values)), 2), "p50": round(float(np.quantile(values, .5)), 2),
            "p95": round(float(np.quantile(values, .95)), 2)}


async def measure(url, process, levels, repeats, settle_seconds):
    baseline = process.memory_info().rss / 1024**2 if process else None
    warm, _, _ = await wave(url, "dashboard", 1, process)
    if warm[0]["error"]:
        raise RuntimeError(f"Warm-up failed: {warm[0]['error']}")
    aggregates = []
    details = []
    for level in levels:
        for case in ("dashboard", "simulation"):
            rows, cpu, rss = [], [], []
            for rep in range(repeats):
                results, cpu_sample, rss_sample = await wave(url, case, level, process)
                for row in results:
                    row.pop("session")  # Session IDs belong in memory only.
                    rows.append({"concurrent": level, "case": case, "repeat": rep + 1, **row})
                cpu.extend(cpu_sample)
                rss.extend(rss_sample)
                await asyncio.sleep(.15)
            details.extend(rows)
            good = [row for row in rows if not row["error"]]
            summary = {"case": case, "concurrent": level, "samples": len(rows), "error_pct": round(100 * (1 - len(good) / len(rows)), 2),
                       "response_ms": metric([row["response_ms"] for row in good]),
                       "initial_load_ms": metric([row["load_ms"] for row in good if row["load_ms"] is not None]),
                       "simulation_ms": metric([row["simulation_ms"] for row in good if row["simulation_ms"] is not None]),
                       "cpu_peak_one_core_pct": round(max(cpu), 1) if cpu else None,
                       "rss_peak_mib": round(max(rss), 1) if rss else None}
            aggregates.append(summary)
            print(json.dumps(summary, ensure_ascii=False), flush=True)
    rss_immediate = process.memory_info().rss / 1024**2 if process else None
    if process and settle_seconds:
        await asyncio.sleep(settle_seconds)
    return {"started_with_rss_mib": baseline, "end_rss_mib": rss_immediate,
            "settled_rss_mib": process.memory_info().rss / 1024**2 if process else None,
            "settle_seconds": settle_seconds, "levels": aggregates}, details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Existing base URL of your authorized NOVA LAB deployment.")
    parser.add_argument("--port", type=int, default=8502, help="Port for an isolated local server.")
    parser.add_argument("--levels", nargs="+", type=int, default=[1, 5, 10, 20, 30, 50])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--settle", type=int, default=36, help="Seconds to wait for disconnected sessions to expire.")
    parser.add_argument("--out", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    if not 1 <= args.repeats <= 10 or not all(1 <= size <= 50 for size in args.levels) or not 0 <= args.settle <= 60:
        parser.error("Use levels 1–50, repeats 1–10, and settle 0–60 seconds.")
    if args.url:
        summary, details = asyncio.run(measure(args.url, None, args.levels, args.repeats, 0))
    else:
        with local_server(args.port) as (url, process):
            summary, details = asyncio.run(measure(url, process, args.levels, args.repeats, args.settle))
    context = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "target": args.url or "local loopback",
               "python": platform.python_version(), "platform": platform.system(), "logical_cores": psutil.cpu_count(),
               "system_ram_gib": round(psutil.virtual_memory().total / 1024**3, 2), "repeats": args.repeats}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "load_summary.json").write_text(json.dumps({**context, **summary}, ensure_ascii=False, indent=2), encoding="utf-8")
    with (args.out / "load_samples.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(details[0]))
        writer.writeheader()
        writer.writerows(details)


if __name__ == "__main__":
    main()
