# 📊 Log Analyzer

**Dev Weekends Fellowship 2026 — Technical Assessment**
**Author:** Fahad | BC210423907 | Virtual University of Pakistan

A production-grade server log analysis tool that ingests raw log files, handles malformed/mixed-format entries **gracefully**, and produces a clear, actionable terminal report.

---

## ⚡ Quick Start (Fresh Machine)

### 1. Prerequisites

- **Python 3.8+** — check with `python --version`
- **pip** — comes bundled with Python

### 2. Clone & Install

```bash
git clone https://github.com/<your-username>/log-analyzer.git
cd log-analyzer
pip install -r requirements.txt
```

> `rich` is the only dependency. If you'd rather not install it, the tool falls back to plain-text output automatically — no crash.

### 3. Generate a Test Log File

```bash
python scripts/generate_logs.py              # creates server.log (10,000 lines)
python scripts/generate_logs.py -n 100000    # 100,000 lines
python scripts/generate_logs.py -o my.log    # custom filename
```

### 4. Run the Analyzer

```bash
# Full command
python log_analyzer.py server.log

# Show top 20 endpoints instead of top 10
python log_analyzer.py server.log --top 20

# Plain text output (no Rich / no colour)
python log_analyzer.py server.log --no-color

# Point at any log file on the machine
python log_analyzer.py /var/log/nginx/access.log
```

---

## 📁 Project Structure

```
log-analyzer/
├── log_analyzer.py          # Main tool — run this
├── requirements.txt         # Only dependency: rich
├── README.md                # This file
├── ANSWERS.md               # Assessment Q&A
└── scripts/
    └── generate_logs.py     # Test data generator
```

---

## 🧩 What the Report Shows

| Section                    | What It Tells You                             |
|----------------------------|-----------------------------------------------|
| **Parse Summary**          | How many lines parsed OK vs skipped           |
| **Status Code Distribution** | 2xx / 3xx / 4xx / 5xx breakdown with bar chart |
| **Top N Slowest Endpoints** | Average + max response time per path         |
| **Top N Error-Prone Endpoints** | Which paths throw the most 4xx/5xx      |
| **Top N Active IPs**       | Busiest clients, with their error counts      |
| **Log Format Breakdown**   | How many lines were standard vs JSON vs alt   |

---

## 🛡️ Resilience Features

- **Never crashes on malformed input** — bad lines are counted and skipped
- **Handles 8 timestamp formats** — ISO 8601, slash, day-month-year, Unix epoch
- **Normalises response times** — `142ms`, `0.142s`, and `142` all become milliseconds
- **Parses JSON-format lines** — mixed bolted-on formats handled transparently
- **Works on files of any size** — streaming line-by-line, no full file load into memory
- **UTF-8 with error replacement** — binary garbage / partial writes don't halt execution

---

## 📜 License

MIT