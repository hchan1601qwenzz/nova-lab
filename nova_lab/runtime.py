"""Per-process limits for public simulation requests."""

import logging
import os
from contextlib import contextmanager
from threading import BoundedSemaphore
from time import monotonic

import psutil

from nova_lab.model import MAX_DRAWS, validate_run

LOG = logging.getLogger(__name__)


def env_int(name, default, minimum, maximum):
    try:
        return max(minimum, min(maximum, int(os.getenv(name, str(default)))))
    except ValueError:
        return default


CAP = env_int("NOVA_MAX_DRAWS", MAX_DRAWS, 5_000, MAX_DRAWS)
VISITOR_CAP = min(CAP, 10_000)
COOLDOWN = env_int("NOVA_COOLDOWN_SECONDS", 2, 1, 60)
PROCESS = psutil.Process()


class AdmissionError(RuntimeError):
    """A public resource limit prevented starting this simulation."""


def check_request(mode, draws, seed, last_run=None):
    validate_run(draws, seed)
    if mode not in {"Visitor Mode", "Presentation Mode", "Learning Mode"}:
        raise ValueError("Chế độ không hợp lệ.")
    cap = VISITOR_CAP if mode == "Visitor Mode" else CAP
    if draws > cap:
        raise ValueError(f"Chế độ này cho phép tối đa {cap:,} lượt.")
    now = monotonic()
    if last_run is not None and now - last_run < COOLDOWN:
        raise AdmissionError(f"Vui lòng chờ {COOLDOWN} giây giữa hai lần chạy.")
    return now


class SimulationGate:
    def __init__(self):
        workers = env_int("NOVA_SIM_WORKERS", 2, 1, 8)
        waiting = env_int("NOVA_QUEUE_SIZE", 32, 0, 64)
        self.capacity = BoundedSemaphore(workers + waiting)
        self.workers = BoundedSemaphore(workers)
        self.timeout = env_int("NOVA_TIMEOUT_SECONDS", 8, 1, 60)
        self.limit_bytes = env_int("NOVA_RSS_LIMIT_MB", 700, 128, 4096) * 1024**2

    def check_memory(self):
        rss = PROCESS.memory_info().rss
        if rss >= self.limit_bytes:
            LOG.warning("Simulation admission denied: process RSS=%d bytes", rss)
            raise AdmissionError("Máy chủ đang gần giới hạn RAM. Vui lòng thử lại sau.")
        return rss

    @contextmanager
    def slot(self):
        self.check_memory()
        if not self.capacity.acquire(blocking=False):
            raise AdmissionError("Hàng đợi mô phỏng đã đầy. Vui lòng thử lại sau.")
        deadline = monotonic() + self.timeout
        acquired = False
        try:
            acquired = self.workers.acquire(timeout=max(0, deadline - monotonic()))
            if not acquired:
                raise AdmissionError("Đã hết thời gian chờ máy chủ. Vui lòng thử lại.")
            self.check_memory()
            yield deadline
        finally:
            if acquired:
                self.workers.release()
            self.capacity.release()


GATE = SimulationGate()
