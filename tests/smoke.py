
import json, os, time, subprocess, sys, tempfile, pathlib

def run(cmd):
    print("+", cmd)
    return subprocess.run(cmd, shell=True, check=True, text=True, capture_output=True).stdout

# ensure package is importable (editable install assumed)
print("Python:", sys.version)

# Start workers
print("Starting 2 workers...")
print(run("queuectl worker start --count 2"))

# Enqueue jobs
print(run("queuectl enqueue '{\"id\":\"ok1\",\"command\":\"echo ok1\"}'"))
print(run("queuectl enqueue '{\"id\":\"bad1\",\"command\":\"not_a_real_cmd\",\"max_retries\":2}'"))

# Status
print(run("queuectl status"))

# Allow time for retries
print("Sleeping to allow retries...")
time.sleep(10)

# Show DLQ
print(run("queuectl dlq list || true"))

# Stop workers
print(run("queuectl worker stop"))
