import json
import os
import platform
import subprocess
import sys
from pathlib import Path


CPP_SUFFIXES = {".cpp", ".cc", ".cxx", ".c++", ".C"}
HEADER_SUFFIXES = {".h", ".hh", ".hpp", ".hxx", ".inc", ".ipp", ".inl", ".tpp"}


def run(command, cwd, timeout=600, log=None, env=None):
    try:
        result = subprocess.run(
            [str(part) for part in command], cwd=cwd, capture_output=True,
            text=True, encoding="utf-8", errors="strict", timeout=timeout, env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"Command timed out after {timeout}s: {command[0]}") from error
    if log is not None:
        Path(log).write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        detail = (result.stdout + result.stderr)[-6000:]
        raise RuntimeError(f"Command failed ({result.returncode}): {command!r}\n{detail}")
    return result.stdout


def file_key(path, base, repo):
    resolved = (Path(base) / path).resolve()
    try:
        return resolved.relative_to(Path(repo).resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replace atomically so an interrupted write cannot leave a valid-looking partial result.
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def git_revision(repo):
    return run(["git", "rev-parse", "HEAD"], repo).strip()


def machine_info():
    info = {
        "os": platform.platform(), "architecture": platform.machine(),
        "python": sys.version.split()[0], "logical_cpus": os.cpu_count(),
        "cpu_model": platform.processor() or None, "physical_cores": None,
        "host_ram_bytes": None, "cpu_quota": None, "memory_limit_bytes": None,
    }
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        blocks = cpuinfo.read_text().strip().split("\n\n")
        cores = set()
        for block in blocks:
            fields = dict(line.split(":", 1) for line in block.splitlines() if ":" in line)
            fields = {key.strip(): value.strip() for key, value in fields.items()}
            info["cpu_model"] = fields.get("model name", info["cpu_model"])
            if "physical id" in fields and "core id" in fields:
                cores.add((fields["physical id"], fields["core id"]))
        info["physical_cores"] = len(cores) or None
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text().splitlines():
            if line.startswith("MemTotal:"):
                info["host_ram_bytes"] = int(line.split()[1]) * 1024
    for filename, key in [("cpu.max", "cpu_quota"), ("memory.max", "memory_limit_bytes")]:
        path = Path("/sys/fs/cgroup") / filename
        if path.is_file():
            value = path.read_text().strip().split()
            if value[0] != "max":
                info[key] = int(value[0]) / int(value[1]) if key == "cpu_quota" else int(value[0])
    if hasattr(os, "sched_getaffinity"):
        info["allowed_cpus"] = len(os.sched_getaffinity(0))
    return info
