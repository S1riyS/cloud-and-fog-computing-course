#!/usr/bin/env python3
"""Нагрузка для варианта C: CPU и память одновременно, остановка после первой жертвы QoS."""
import json
import logging
import os
import subprocess
import threading
import time

# Настройка логирования для автоматического валидатора
LOG_FILENAME = "execution_metrics.log"
CHUNK_MB = 128
MAX_CHUNKS = 52
HOLD_SEC = 8
OOM_HOLD_SEC = 3
MIN_AVAILABLE_MB = 256
KUBECTL_EVERY_CHUNKS = 4
KUBECTL_TIMEOUT_SEC = 4
KUBECONFIG_IN_NODE = "/var/lib/microshift/resources/kubeadmin/kubeconfig"
WATCHED_PODS = (
    "qos-guaranteed-pod",
    "qos-burstable-pod",
    "qos-besteffort-pod",
)
WORKLOAD_MARKERS = {
    "qos-guaranteed-pod": "Guaranteed started",
    "qos-burstable-pod": "Burstable started",
    "qos-besteffort-pod": "BestEffort started",
}

logging.basicConfig(
    filename=LOG_FILENAME,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    encoding="utf-8",
)


def kubectl_env():
    env = os.environ.copy()
    if os.path.exists(KUBECONFIG_IN_NODE):
        env["KUBECONFIG"] = KUBECONFIG_IN_NODE
    return env


def run_kubectl(args):
    try:
        completed = subprocess.run(
            ["kubectl", f"--request-timeout={KUBECTL_TIMEOUT_SEC}s", *args],
            check=False,
            capture_output=True,
            text=True,
            env=kubectl_env(),
            timeout=KUBECTL_TIMEOUT_SEC + 1,
        )
    except FileNotFoundError:
        logging.info("[INFO] kubectl is not available in this environment.")
        return ""
    except subprocess.TimeoutExpired:
        logging.info("[INFO] kubectl timed out: %s", " ".join(args))
        return ""
    output = (completed.stdout or "") + (completed.stderr or "")
    return output.strip()


def load_json(args):
    raw = run_kubectl(args)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logging.info("[INFO] kubectl returned non-JSON output: %s", raw.splitlines()[0])
        return None


def mem_available_mb():
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        return -1
    return -1


def find_workload_pids(marker):
    pids = []
    try:
        proc_entries = os.listdir("/proc")
    except OSError:
        return pids
    for entry in proc_entries:
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as handle:
                cmdline = handle.read().replace(b"\x00", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if marker in cmdline:
            pids.append(int(entry))
    return sorted(pids)


def workload_pids():
    return {name: find_workload_pids(marker) for name, marker in WORKLOAD_MARKERS.items()}


def container_status(pod):
    statuses = (pod.get("status") or {}).get("containerStatuses") or []
    if not statuses:
        return {}
    return statuses[0]


def terminated_reason(state):
    terminated = (state or {}).get("terminated") or {}
    return terminated.get("reason") or ""


def snapshot_from_pod(pod):
    name = (pod.get("metadata") or {}).get("name") or "unknown"
    status = container_status(pod)
    state = status.get("state") or {}
    last_state = status.get("lastState") or {}
    waiting = (state.get("waiting") or {}).get("reason") or ""
    current_reason = terminated_reason(state) or waiting or ("running" if state.get("running") else "")
    last_reason = terminated_reason(last_state)
    exit_code = ""
    if (state.get("terminated") or {}).get("exitCode") is not None:
        exit_code = str(state["terminated"]["exitCode"])
    elif (last_state.get("terminated") or {}).get("exitCode") is not None:
        exit_code = str(last_state["terminated"]["exitCode"])
    return {
        "name": name,
        "qos": (pod.get("status") or {}).get("qosClass") or "unknown",
        "phase": (pod.get("status") or {}).get("phase") or "unknown",
        "ready": bool(status.get("ready")),
        "restart_count": int(status.get("restartCount") or 0),
        "state_reason": current_reason or "unknown",
        "last_reason": last_reason,
        "exit_code": exit_code,
    }


def unknown_snapshot(name):
    return {
        "name": name,
        "qos": "unknown",
        "phase": "unknown",
        "ready": False,
        "restart_count": -1,
        "state_reason": "unavailable",
        "last_reason": "",
        "exit_code": "",
    }


def collect_api_state():
    payload = load_json(["get", "pods", "-o", "json"])
    snapshots = []
    by_name = {}
    if payload:
        for pod in payload.get("items") or []:
            snap = snapshot_from_pod(pod)
            by_name[snap["name"]] = snap
    for name in WATCHED_PODS:
        snapshots.append(by_name.get(name) or unknown_snapshot(name))

    conditions = {}
    node = load_json(["get", "node", "127.0.0.1.nip.io", "-o", "json"])
    if node:
        for item in (node.get("status") or {}).get("conditions") or []:
            conditions[item.get("type")] = item.get("status")
    return snapshots, conditions


def log_local_state(stage, baseline_pids):
    current_pids = workload_pids()
    logging.info("STATE %s: local process snapshot", stage)
    for name in WATCHED_PODS:
        before = ",".join(str(pid) for pid in (baseline_pids.get(name) or [])) or "-"
        now = ",".join(str(pid) for pid in (current_pids.get(name) or [])) or "-"
        logging.info("STATE %s: %s pids_before=%s pids_now=%s", stage, name, before, now)
    logging.info("STATE %s: MemAvailable=%s MB", stage, mem_available_mb())
    return current_pids


def log_cluster_state(stage, baseline_pids):
    logging.info("STATE %s: pod snapshot", stage)
    logging.info(
        "STATE %s: NAME QOS PHASE READY RESTARTS STATE LAST_REASON EXIT PIDS",
        stage,
    )
    snapshots, conditions = collect_api_state()
    current_pids = workload_pids()
    for snap in snapshots:
        logging.info(
            "STATE %s: %s %s %s ready=%s restarts=%s state=%s last=%s exit=%s pids=%s",
            stage,
            snap["name"],
            snap["qos"],
            snap["phase"],
            snap["ready"],
            snap["restart_count"],
            snap["state_reason"],
            snap["last_reason"] or "-",
            snap["exit_code"] or "-",
            ",".join(str(pid) for pid in current_pids.get(snap["name"], [])) or "-",
        )
    if conditions:
        rendered = " ".join(f"{key}={value}" for key, value in conditions.items())
        logging.info("STATE %s: %s", stage, rendered)
    else:
        logging.info("STATE %s: node conditions unavailable", stage)
    logging.info("STATE %s: MemAvailable=%s MB", stage, mem_available_mb())
    return snapshots, conditions, current_pids


def pod_was_oom_killed(snap, baseline_restarts):
    baseline = baseline_restarts.get(snap["name"], 0)
    if snap["restart_count"] > baseline:
        return True
    reasons = {snap["state_reason"], snap["last_reason"]}
    return "OOMKilled" in reasons


def besteffort_process_changed(current_pids, baseline_pids):
    before = baseline_pids.get("qos-besteffort-pod") or []
    now = current_pids.get("qos-besteffort-pod") or []
    if not before:
        return False
    return now != before


def pressure_reached(snapshots, conditions, current_pids, baseline_restarts, baseline_pids):
    by_name = {snap["name"]: snap for snap in snapshots}
    besteffort = by_name.get("qos-besteffort-pod")
    if besteffort and pod_was_oom_killed(besteffort, baseline_restarts):
        return "besteffort-oomkilled"
    if besteffort_process_changed(current_pids, baseline_pids):
        return "besteffort-process-changed"
    if conditions.get("MemoryPressure") == "True":
        return "memory-pressure"
    available = mem_available_mb()
    if 0 <= available < MIN_AVAILABLE_MB:
        return "memavailable-low"
    return ""


def cpu_worker(stop_event):
    while not stop_event.is_set():
        _ = [x * x for x in range(10000)]
        time.sleep(0.001)


def memory_stress(stop_event, baseline_restarts, baseline_pids):
    logging.info("START: Memory stress test initiated.")
    print("Запуск стресс-теста памяти...", flush=True)
    memory_holder = []
    stop_reason = "max-chunks"
    try:
        for i in range(MAX_CHUNKS):
            if stop_event.is_set():
                stop_reason = "stop-event"
                break
            chunk = bytearray(CHUNK_MB * 1024 * 1024)
            for offset in range(0, len(chunk), 4096):
                chunk[offset] = 1
            memory_holder.append(chunk)
            total = (i + 1) * CHUNK_MB
            logging.info("[INFO] Allocated chunk %d (%d MB). Total: %d MB", i + 1, CHUNK_MB, total)
            print(f"Выделено памяти: {total} МБ", flush=True)
            current_pids = log_local_state("LOAD", baseline_pids)
            snapshots = []
            conditions = {}
            reason = pressure_reached(
                snapshots, conditions, current_pids, baseline_restarts, baseline_pids
            )
            if not reason and (i + 1) % KUBECTL_EVERY_CHUNKS == 0:
                snapshots, conditions, current_pids = log_cluster_state("LOAD", baseline_pids)
                reason = pressure_reached(
                    snapshots, conditions, current_pids, baseline_restarts, baseline_pids
                )
            if reason:
                stop_reason = reason
                logging.info("[OOM_EVENT] Growth stopped: %s after %d MB", reason, total)
                print(f"Рост нагрузки остановлен: {reason}", flush=True)
                break
            time.sleep(1)
    except MemoryError:
        stop_reason = "local-memoryerror"
        logging.info("[OOM_EVENT] Local process triggered MemoryError (OOM simulation).")
        print("Локальный процесс уперся в ограничение памяти (MemoryError).", flush=True)
    return memory_holder, stop_reason


def protect_generator():
    try:
        with open("/proc/self/oom_score_adj", "w", encoding="utf-8") as handle:
            handle.write("-800")
        logging.info("START: generator oom_score_adj set to -800 so the log can finish.")
    except OSError as exc:
        logging.info("START: cannot adjust generator oom_score_adj: %s", exc)


def main():
    logging.info("START: Lab 5 workload execution started.")
    print("Старт эксперимента по нагрузке ресурсов...", flush=True)
    protect_generator()
    baseline_pids = workload_pids()
    before_snapshots, _, _ = log_cluster_state("BEFORE", baseline_pids)
    baseline_restarts = {
        snap["name"]: max(snap["restart_count"], 0) for snap in before_snapshots
    }

    stop_event = threading.Event()
    workers = max(1, (os.cpu_count() or 2) // 2)
    logging.info("START: CPU stress test initiated with %d workers.", workers)
    logging.info("START: Combined CPU and memory stress test initiated.")
    print("Запуск одновременного стресс-теста CPU и памяти...", flush=True)
    threads = [
        threading.Thread(target=cpu_worker, args=(stop_event,), daemon=True)
        for _ in range(workers)
    ]
    for thread in threads:
        thread.start()

    memory_holder, stop_reason = memory_stress(stop_event, baseline_restarts, baseline_pids)
    logging.info("PEAK: stop reason %s, allocated chunks kept in memory.", stop_reason)
    log_local_state("PEAK", baseline_pids)
    hold_sec = OOM_HOLD_SEC if stop_reason != "max-chunks" else HOLD_SEC
    logging.info("PEAK: holding combined load for %d seconds.", hold_sec)
    deadline = time.time() + hold_sec
    while time.time() < deadline:
        current_pids = workload_pids()
        if besteffort_process_changed(current_pids, baseline_pids):
            if stop_reason == "max-chunks" or stop_reason == "memavailable-low":
                stop_reason = "besteffort-process-changed"
            logging.info("[OOM_EVENT] BestEffort process changed during hold.")
            break
        time.sleep(1)
    log_local_state("PEAK_HOLD", baseline_pids)

    stop_event.set()
    memory_holder.clear()
    logging.info("STOP: CPU stress test completed.")
    logging.info("STOP: Memory stress test finished.")
    time.sleep(2)
    log_cluster_state("AFTER", baseline_pids)
    logging.info("STOP: Lab 5 workload execution finished successfully.")
    print(f"Эксперимент завершен. Логи записаны в {LOG_FILENAME}.", flush=True)


if __name__ == "__main__":
    main()
