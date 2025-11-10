from __future__ import annotations
import multiprocessing as mp
import subprocess
import signal
import sys
import os
import time
from pathlib import Path
from typing import Optional
from .db import (
    open_connection,
    pick_next_task,
    mark_task_done,
    handle_task_failure,
    ping_worker,
)
from .db import get_config_value

PID_FILE = Path(os.path.expanduser("~/.queuectl/worker_pids.txt"))

def run_worker_process(db_path: Optional[str] = None):
    conn = open_connection(Path(db_path) if db_path else None)
    pid = os.getpid()
    while True:
        ping_worker(conn, pid, "running")
        base = int(get_config_value(conn, "backoff_base", "2"))
        job_timeout = int(get_config_value(conn, "job_timeout", "0"))
        task = pick_next_task(conn, str(pid))
        if not task:
            time.sleep(float(get_config_value(conn, "poll_interval", "0.5")))
            continue
        task_id = task["id"]
        command = task["command"]
        start_time = time.time()
        try:
            result = subprocess.run(
                command, shell=True, capture_output=True, text=True, timeout=job_timeout if job_timeout > 0 else None
            )
            if result.returncode == 0:
                mark_task_done(conn, task_id, result.stdout.strip())
            else:
                handle_task_failure(conn, task_id, task["attempts"], task["max_retries"], base, result.stderr.strip())
        except subprocess.TimeoutExpired:
            handle_task_failure(conn, task_id, task["attempts"], task["max_retries"], base, "timeout")
        except Exception as e:
            handle_task_failure(conn, task["id"], task["attempts"], task["max_retries"], base, str(e))

def _launch_worker(db: Optional[str]):
    p = mp.Process(target=run_worker_process, args=(db,))
    p.start()
    return p.pid

def start_worker_pool(count: int = 1, db: Optional[str] = None):
    pids = []
    for _ in range(count):
        pid = _launch_worker(db)
        pids.append(pid)
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    with PID_FILE.open("w") as f:
        for pid in pids:
            f.write(f"{pid}\n")
    return pids

def stop_worker_pool():
    if not PID_FILE.exists():
        return
    pids = [int(line.strip()) for line in PID_FILE.read_text().splitlines() if line.strip()]
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    time.sleep(0.5)
    PID_FILE.unlink(missing_ok=True)
