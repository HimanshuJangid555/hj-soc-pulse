<div align="center">
  <img src="assets/logo.svg" alt="HJ SOC Pulse Logo by Himanshu Sharma" width="760" />

  <p>
    <strong>Single-File, Cross-Platform, Local-First Ephemeral SOC Endpoint Visibility, Process-to-Socket Chain Analyzer &amp; Containment TUI</strong>
  </p>

  <p>
    <a href="#quick-start-single-file--zero-dependencies"><img src="https://img.shields.io/badge/OS-Linux%20%7C%20macOS%20%7C%20Windows-0ea5e9?style=for-the-badge" alt="Cross Platform" /></a>
    <img src="https://img.shields.io/badge/Single%20File-Zero%20Mandatory%20Deps-22c55e?style=for-the-badge" alt="Single File" />
    <img src="https://img.shields.io/badge/Telemetry-Zero%20Cloud%20Uploads-10b981?style=for-the-badge" alt="Zero Telemetry" />
    <img src="https://img.shields.io/badge/Lifecycle-Ephemeral%20Self--Cleaning-6366f1?style=for-the-badge" alt="Ephemeral" />
    <a href="#terms-of-use"><img src="https://img.shields.io/badge/Distribution-Free%20to%20Use%20(Proprietary)-f59e0b?style=for-the-badge" alt="Proprietary Free to Use" /></a>
  </p>
</div>

---

**HJ SOC Pulse** is delivered as **one standalone runnable file** (`hj_soc_pulse.py`) that works out-of-the-box on **Linux, macOS, and Windows** without needing any external libraries or companion files.

It maps live OS network sockets back through their full **`PPID → PID → Binary → Socket`** ancestry chain, scores threats locally with explainable MITRE ATT&CK context, inspects SHA-256 & OS code signatures on demand, and previews or applies reversible outbound firewall containment rules.

When you quit (`q`, `Ctrl+C`, or close the terminal window), HJ SOC Pulse immediately stops, wipes its run-scoped temporary workspace, clears in-memory caches, and rolls back session firewall blocks (unless `--keep-blocks` is passed) — leaving **only** `hj_soc_pulse.py` (and `practice_soc.db` if `--mode practice` was run).

---

## Screenshots

### Startup Splash Animation (`[HJ]` + Himanshu Sharma)
![Startup Splash Animation](screenshots/01_splash_animation.png)

### Live / Practice SOC Triage — System Dark Theme (`DARK (SYS)`)
![HJ SOC Pulse Dark Theme](screenshots/02_practice_dark_inspector.png)

### Full Chain Forensics & Containment Detail (`Enter`)
![HJ SOC Pulse Chain Detail](screenshots/03_chain_detail_forensics.png)

### Automatic OS System Light Theme (`LIGHT (SYS)`)
![HJ SOC Pulse Light Theme](screenshots/04_system_light_theme.png)

---

## Key Capabilities

- **One Standalone File — Works Everywhere**: Just `hj_soc_pulse.py` with Python 3.9+ (uses `psutil` if installed, or automatic zero-dependency native OS collectors: `lsof`+`ps` on macOS, `/proc` on Linux, `netstat`+CIM on Windows).
- **Process-to-Socket Chain Builder**: Constructs `PPID → ... → PID → Binary → Remote Socket` chains with cycle detection (`visited` set + `max_depth = 12`).
- **Click & Inspect Interactive TUI**: Click any row to inspect it, **double-click** (or `Enter`) for full-screen forensics & containment detail, wheel-scroll inside Table or Inspector, and click top status badges (`MODE`, `THEME`, `LIVE-SCAN/PAUSED`, `VIEW`) or bottom rail shortcuts.
- **Built-in Global Command & Clickable App Installer (`--install`)**: Run `python3 -B hj_soc_pulse.py --install` once to register `hj-soc-pulse` & `hjpulse` in your terminal and generate a double-clickable desktop/app launcher for your OS.
- **Strict System Theme Sync**: Automatically detects and follows your OS **System Theme** (`Dark` or `Light`) across macOS, Windows, and Linux (`t` toggles Dark/Light, `T` re-syncs to live OS appearance).
- **Ephemeral Lifecycle & Terminal-Close Cleanup**: Run-scoped `0700` temp workspace (`/dev/shm` on Linux when writable), `sys.dont_write_bytecode = True` (zero `__pycache__`), and automatic teardown on `SIGINT`, `SIGTERM`, `SIGHUP`, `SIGBREAK`, Windows console close, PTY `EOF`, `atexit`, and `finally`.
- **Transparent Privilege Coverage**: Clearly shows `COV: FULL` (root / Administrator) vs `COV: PARTIAL` (standard user) in the status bar.
- **Bug-Free `+NEW` / `-CLOSED` Diff Engine**: Computes connection deltas against `prev_keys` before overwriting state.
- **Explainable Risk Scorer & Secret Redaction**: Local CIDR classification (`LOOPBACK`, `RFC1918`, `LINK-LOCAL`, `MULTICAST`, `CGNAT`, `UNSPECIFIED`, `PUBLIC`), temp-path/deleted-binary/exposed-listener/C2-port/parent-child checks, lazy 256-entry LRU SHA-256 + OS signature inspection (`codesign` / `Authenticode` / Linux ELF note), and automatic command-line redaction (`--token`, `--api-key`, `Bearer`, `ghp_`, `AKIA`, JWTs, URL passwords).
- **Live vs Practice DB Isolation**: `--mode live` is read-only and never writes `practice_soc.db`; `--mode practice` runs safe offline SOC drills.
- **Safe Outbound Containment & Rollback**: `DRY-RUN` preview by default; `--enforce-firewall` + confirmation applies scoped rules (`pfctl -a hj_soc_pulse`, `nft`/`iptables`, `netsh advfirewall`) with instant `u` undo.

---

## Quick Start (Single File — Zero Dependencies)

### Linux & macOS
```bash
# Download the single standalone file
curl -fsSLO https://raw.githubusercontent.com/HimanshuJangid555/hj-soc-pulse/main/hj_soc_pulse.py

# Run immediately (no other files needed)
python3 -B hj_soc_pulse.py
python3 -B hj_soc_pulse.py --mode practice
sudo python3 -B hj_soc_pulse.py            # FULL root coverage

# Optional: Install global terminal commands ('hj-soc-pulse', 'hjpulse') & clickable app launcher
python3 -B hj_soc_pulse.py --install
hj-soc-pulse
```

### Windows (PowerShell / Windows Terminal)
```powershell
# Download the single standalone file
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/HimanshuJangid555/hj-soc-pulse/main/hj_soc_pulse.py" -OutFile "hj_soc_pulse.py"

# Run immediately
py -B hj_soc_pulse.py
py -B hj_soc_pulse.py --mode practice

# Optional: Install global terminal commands ('hj-soc-pulse', 'hjpulse') & clickable HJ SOC Pulse.bat
py -B hj_soc_pulse.py --install
hjpulse
```
*(Run PowerShell / Windows Terminal as **Administrator** for `COV: FULL` and `--enforce-firewall` `netsh` rules.)*

---

## CLI Options & Controls

### CLI Flags
| Flag | Description |
| :--- | :--- |
| `--mode live \| practice` | `live` = read-only OS scan (default); `practice` = isolated `practice_soc.db` drills |
| `--db PATH` | Custom SQLite path used **only** in `--mode practice` |
| `--rules PATH` | Optional local-only JSON file for offline IOC IPs/CIDRs, allowlists & detection rules |
| `--enforce-firewall` | Enable confirmed OS containment rules (default is safe `DRY-RUN` preview) |
| `--keep-blocks` | Retain active firewall blocks on exit instead of auto-rolling back |
| `--theme system \| dark \| light` | Follow OS System Theme by default (`system`), or pick `dark` / `light` |
| `--no-mouse` | Disable SGR mouse tracking (for older consoles / SSH multiplexers) |
| `--ascii` | Use pure ASCII borders (`+-\|`) instead of Unicode box drawing |
| `--no-splash` | Skip startup `[HJ]` / `HIMANSHU SHARMA` splash animation |
| `--install` | Install global `hj-soc-pulse` / `hjpulse` commands & OS clickable launcher |
| `--self-test` | Run built-in verification suite and exit |
| `--snapshot-json` | Print one ephemeral JSON snapshot to stdout and exit |

### Keyboard & Mouse Controls
| Key / Action | Effect |
| :--- | :--- |
| `↑` / `↓`, `j` / `k`, `PgUp`/`PgDn`, `g`/`G`, **Click / Wheel** | Navigate & select rows (**Double-click** = Full Chain Detail) |
| `Enter` | Open full-screen Chain Ancestry, SHA-256, Signature & Containment Detail |
| `[` / `]` (or **Wheel over Inspector**) | Scroll Inspector pane |
| `/` | Live filter by PID, process name, IP, port, status, risk level, or tag (`Esc` clears) |
| `f` | Cycle view preset (`ALL` → `ALERTS` → `LISTENERS` → `EXTERNAL` → `DELTA`) |
| `b` | Block selected remote endpoint (Dry-Run preview or `--enforce-firewall` confirmation) |
| `u` / `U` | Undo selected/last block (`U` rolls back all session blocks) |
| `m` | Toggle `LIVE` ↔ `PRACTICE` mode |
| `t` / `T` | Toggle Dark/Light (`T` re-syncs to live OS System Theme) |
| `s` | Cycle sort (`Risk ↓` → `PID ↑` → `Name` → `Status` → `Remote IP`) |
| `e` | Force refresh lazy SHA-256 & OS signature check on selected binary |
| `p` / `r` / `R` | Pause/Resume auto-refresh / Force rescan / Clear cache & rescan |
| `h` / `q` | Toggle Help / Quit cleanly (closing terminal window also exits & cleans up) |

---

## Honest Limitations

- **Short-lived sockets**: Polling snapshots (default `2.0s`) can miss sub-second connections that open and close between ticks (kernel tracing like eBPF/ETW/EndpointSecurity is required for zero-miss capture).
- **Kernel rootkits**: Userland OS inspection (`psutil`, `/proc`, `lsof`, `netstat`) cannot observe processes or sockets hidden by kernel-mode rootkits.
- **Encrypted TLS payloads**: Operates strictly on process/socket metadata and binary provenance; does not decrypt or MITM TLS traffic.
- **Permission gaps (`COV: PARTIAL`)**: Standard unprivileged users cannot inspect elevated/other-user executable paths or socket FDs.
- **Linux binary signatures**: Standard Linux ELFs have no universal kernel-enforced signature equivalent to macOS `codesign` or Windows `Authenticode`; Linux inspection reports ELF owner and file mode honestly.

---

## Terms of Use

`Copyright © 2026 Himanshu Sharma (HJ) — HJ Nexus SOC & Pentest Studio. All Rights Reserved.`

This tool is **not open-source**. You are permitted to download and run `hj_soc_pulse.py` as-is for personal security monitoring, incident triage, and educational practice. Redistribution, relicensing, commercial packaging, or publishing modified forks is not granted without explicit permission from the author.
