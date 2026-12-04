"""Keep the laptop responsive while the AI models run.

* Only one heavy AI job (background removal, garment analysis, styled-look
  rendering) runs at a time; other requests wait their turn instead of all
  fighting for the CPU and memory at once.
* The models use at most half of the CPU cores.
* Async endpoints hand heavy work to a worker thread, so the server keeps
  answering the phone (no frozen event loop, no dropped connections).
"""
from __future__ import annotations

import os
import threading
from contextlib import contextmanager

from starlette.concurrency import run_in_threadpool

ML_THREADS = max(1, (os.cpu_count() or 2) // 2)
# Read by onnxruntime (rembg) and PyTorch when they start.
os.environ.setdefault("OMP_NUM_THREADS", str(ML_THREADS))
os.environ.setdefault("MKL_NUM_THREADS", str(ML_THREADS))

_GATE = threading.RLock()  # re-entrant: a heavy job may call another heavy helper


def limit_torch_threads() -> None:
    try:
        import torch

        torch.set_num_threads(ML_THREADS)
    except Exception:
        pass


@contextmanager
def heavy():
    with _GATE:
        yield


async def run_heavy(function, *args, **kwargs):
    def job():
        with _GATE:
            return function(*args, **kwargs)

    return await run_in_threadpool(job)
