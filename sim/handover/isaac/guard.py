"""Run one Isaac command without ever starving another GPU job: check before, watch while it runs, kill only our child.

  python3 guard.py --report memory.json [--timeout-s 3600] -- COMMAND ...

Refuses to start without enough free GPU memory and RAM or when an Isaac of ours already runs; kills its own child's
process group as soon as the whole GPU passes the limit or free RAM falls under the floor. Stdlib and nvidia-smi only.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time

LIMITS = {"start_gpu_free_mib": 12288,  # owner's rule: a training shares the GPU
          "start_ram_free_mib": 25600,
          "stop_gpu_used_mib": 20000,   # the training's own guard fires at 22000
          "stop_ram_free_mib": 8000}    # and at 5000 of free RAM
OWN_MARK = "issac_venv"                 # nvidia-smi process names of our Isaac


def start_refusal(gpu_free, ram_free, own_running, limits=LIMITS):
    """Why Isaac must not start now, or None."""
    if own_running:
        return f"an Isaac of ours already runs (pid {own_running})"
    if gpu_free < limits["start_gpu_free_mib"]:
        return f"only {gpu_free} MiB of GPU memory free, need {limits['start_gpu_free_mib']}"
    if ram_free < limits["start_ram_free_mib"]:
        return f"only {ram_free} MiB of RAM available, need {limits['start_ram_free_mib']}"
    return None


def stop_reason(gpu_used, ram_free, limits=LIMITS):
    """Why the running Isaac must be stopped now, or None."""
    if gpu_used > limits["stop_gpu_used_mib"]:
        return f"GPU memory {gpu_used} MiB passed {limits['stop_gpu_used_mib']}"
    if ram_free < limits["stop_ram_free_mib"]:
        return f"available RAM {ram_free} MiB fell under {limits['stop_ram_free_mib']}"
    return None


def _smi(query):
    out = subprocess.run(["nvidia-smi", query, "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=30,
                         check=True).stdout
    return [[cell.strip() for cell in line.split(",")] for line in out.splitlines() if line.strip()]


def gpu_memory():
    """(used, free) MiB of the first GPU, all processes."""
    used, free = _smi("--query-gpu=memory.used,memory.free")[0]
    return int(used), int(free)


def own_gpu_mib():
    """(pid, MiB) summed over GPU processes that run from our Isaac environment."""
    rows = [r for r in _smi("--query-compute-apps=pid,used_memory,process_name") if OWN_MARK in r[-1]]
    return (rows[0][0] if rows else None), sum(int(r[1]) for r in rows if r[1].isdigit())


def ram_available_mib():
    with open("/proc/meminfo") as f:
        return next(int(line.split()[1]) // 1024 for line in f if line.startswith("MemAvailable"))


def run(command, report, timeout_s):
    used, free = gpu_memory()
    ram = ram_available_mib()
    refusal = start_refusal(free, ram, own_gpu_mib()[0])
    stats = {"start_gpu_used_mib": used, "start_gpu_free_mib": free, "start_ram_free_mib": ram, "refused": refusal}
    if refusal:
        _write(report, stats)
        print(f"guard: not started: {refusal}", flush=True)
        return 3
    print(f"guard: start (GPU {used} used / {free} free MiB, RAM {ram} MiB available)", flush=True)
    child, started = subprocess.Popen(command, start_new_session=True), time.time()
    stats.update(peak_gpu_used_mib=used, peak_own_gpu_mib=0, min_ram_free_mib=ram, stopped=None)
    try:
        while child.poll() is None:
            used, ram, own = gpu_memory()[0], ram_available_mib(), own_gpu_mib()[1]
            stats["peak_gpu_used_mib"] = max(stats["peak_gpu_used_mib"], used)
            stats["peak_own_gpu_mib"] = max(stats["peak_own_gpu_mib"], own)
            stats["min_ram_free_mib"] = min(stats["min_ram_free_mib"], ram)
            reason = stop_reason(used, ram) or (f"ran over {timeout_s} s" if time.time() - started > timeout_s else None)
            if reason:
                stats["stopped"] = reason
                print(f"guard: stopping our Isaac: {reason}", flush=True)
                break
            time.sleep(1.0)
    finally:
        if child.poll() is None:  # only the group this guard started
            os.killpg(child.pid, signal.SIGKILL)
        child.wait()
        stats.update(seconds=round(time.time() - started, 1), exit=child.returncode)
        _write(report, stats)
    print(f"guard: done {json.dumps(stats)}", flush=True)
    return 4 if stats["stopped"] else child.returncode


def _write(path, stats):
    if path:
        with open(path, "w") as f:
            json.dump(stats, f, indent=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--report", help="write the memory figures here (json)")
    parser.add_argument("--timeout-s", type=float, default=3600)
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- COMMAND ...")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("no command")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so the finally block still kills the child
    sys.exit(run(command, args.report, args.timeout_s))


if __name__ == "__main__":
    main()
