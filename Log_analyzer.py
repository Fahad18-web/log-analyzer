#!/usr/bin/env python3
"""
Log Analyzer — Dev Weekends Fellowship 2026 Technical Assessment
Author: Fahad (BC210423907) — Virtual University of Pakistan
"""

import sys
import re
import json
import argparse
from datetime import datetime
from collections import defaultdict, Counter
from typing import Optional, Tuple, NamedTuple
from pathlib import Path

# ─────────────────────────────────────────────────────────────────────────────
# OPTIONAL RICH IMPORT — degrades gracefully if not installed
# ─────────────────────────────────────────────────────────────────────────────
try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich import box
    from rich.text import Text
    from rich.rule import Rule
    HAS_RICH = True
    console = Console()
except ImportError:
    HAS_RICH = False

# ─────────────────────────────────────────────────────────────────────────────
# DATA MODEL
# ─────────────────────────────────────────────────────────────────────────────

class LogEntry(NamedTuple):
    timestamp:   Optional[datetime]
    ip:          Optional[str]
    method:      Optional[str]
    path:        Optional[str]
    status:      Optional[int]
    response_ms: Optional[float]
    raw:         str
    source_fmt:  str   # 'standard' | 'json' | 'alt_slash' | 'alt_month' | 'alt_epoch'

# ─────────────────────────────────────────────────────────────────────────────
# REGEX PATTERNS
# ─────────────────────────────────────────────────────────────────────────────

# Core line pattern — deliberately loose to handle leading whitespace and extra fields
STANDARD_RE = re.compile(
    r'^\s*'
    r'(?P<ts>\S+)\s+'
    r'(?P<ip>\d{1,3}(?:\.\d{1,3}){3}|\S+)\s+'
    r'(?P<method>GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS|CONNECT|TRACE)\s+'
    r'(?P<path>\S+)\s+'
    r'(?P<status>\d{3}|-)\s+'
    r'(?P<rt>\S+)'
    r'(?P<extra>.*)?$',
    re.IGNORECASE
)

# Timestamp format registry — (compiled_matcher, strptime_format, tag)
TS_REGISTRY = [
    (re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z?$'),   '%Y-%m-%dT%H:%M:%S', 'standard'),
    (re.compile(r'^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}$'),      '%Y/%m/%d %H:%M:%S', 'alt_slash'),
    (re.compile(r'^\d{2}-[A-Za-z]{3}-\d{4} \d{2}:\d{2}:\d{2}$'),'%d-%b-%Y %H:%M:%S', 'alt_month'),
]

# ─────────────────────────────────────────────────────────────────────────────
# FIELD PARSERS
# ─────────────────────────────────────────────────────────────────────────────

def parse_timestamp(ts: str) -> Tuple[Optional[datetime], str]:
    """Return (datetime | None, format_tag)."""
    ts = ts.strip()

    # Unix epoch  (10 digits — seconds since 1970)
    if re.match(r'^\d{10}$', ts):
        try:
            return datetime.fromtimestamp(int(ts)), 'alt_epoch'
        except (ValueError, OSError):
            return None, 'unknown'

    for pattern, fmt, tag in TS_REGISTRY:
        if pattern.match(ts):
            try:
                return datetime.strptime(ts.rstrip('Z'), fmt.rstrip('Z')), tag
            except ValueError:
                pass

    return None, 'unknown'


def parse_response_time(rt: str) -> Optional[float]:
    """Normalise response time to milliseconds.

    Handles:
      142ms  →  142.0
      0.142s →  142.0
      142    →  142.0  (bare number assumed ms)
    """
    # EDGE CASE HANDLED HERE (referenced in ANSWERS.md Q3 → line ~63)
    if not rt or rt.strip() == '-':
        return None
    rt = rt.strip()
    try:
        if rt.endswith('ms'):
            return float(rt[:-2])
        elif rt.endswith('s'):
            return float(rt[:-1]) * 1000.0
        else:
            return float(rt)          # bare number, assume ms
    except ValueError:
        return None


def parse_status(s: str) -> Optional[int]:
    """Return integer status code or None for dash/missing/invalid."""
    if not s or s.strip() == '-':
        return None
    try:
        return int(s.strip())
    except ValueError:
        return None

# ─────────────────────────────────────────────────────────────────────────────
# LINE PARSERS
# ─────────────────────────────────────────────────────────────────────────────

def try_parse_json(line: str) -> Optional[LogEntry]:
    """Parse a JSON-formatted log line (mixed-in format)."""
    try:
        d = json.loads(line.strip())
        if not isinstance(d, dict):
            return None

        # Timestamp
        ts_raw = next((str(d[k]) for k in ('timestamp','time','ts','@timestamp') if k in d), None)
        ts, fmt_tag = parse_timestamp(ts_raw) if ts_raw else (None, 'json')
        fmt_tag = 'json'

        ip     = str(next((d[k] for k in ('ip','remote_addr','client_ip') if k in d), '') or '')
        method = str(next((d[k] for k in ('method','http_method') if k in d), '') or '').upper()
        path   = str(next((d[k] for k in ('path','url','uri','endpoint') if k in d), '') or '')

        status_raw = next((d[k] for k in ('status','status_code','response_code') if k in d), None)
        status = parse_status(str(status_raw)) if status_raw is not None else None

        rt_raw = next((d[k] for k in ('response_time','duration','latency','elapsed') if k in d), None)
        response_ms = parse_response_time(str(rt_raw)) if rt_raw is not None else None

        return LogEntry(
            timestamp=ts, ip=ip or None, method=method or None,
            path=path or None, status=status, response_ms=response_ms,
            raw=line, source_fmt=fmt_tag
        )
    except (json.JSONDecodeError, Exception):
        return None


def parse_line(line: str) -> Tuple[Optional[LogEntry], str]:
    """
    Parse one raw log line.

    Returns:
        (LogEntry, 'ok')        — successfully parsed
        (None,     'blank')     — empty / whitespace-only line
        (None,     'malformed') — line present but unrecognisable
    """
    if not line.strip():
        return None, 'blank'

    stripped = line.strip()

    # ── JSON line ─────────────────────────────────────────────────────────────
    if stripped.startswith('{'):
        entry = try_parse_json(stripped)
        return (entry, 'ok') if entry else (None, 'malformed')

    # ── Stack traces / prose lines (no leading digit or whitespace+digit) ────
    # These are the "multi-line stack traces interrupting the flow" described in spec
    if not re.match(r'^\s*[\d]', stripped):
        return None, 'malformed'

    # ── Standard (and alt-timestamp) structured lines ─────────────────────────
    m = STANDARD_RE.match(stripped)
    if m:
        ts, fmt_tag = parse_timestamp(m.group('ts'))
        status      = parse_status(m.group('status'))
        response_ms = parse_response_time(m.group('rt'))

        return LogEntry(
            timestamp=ts,
            ip=m.group('ip'),
            method=m.group('method').upper(),
            path=m.group('path'),
            status=status,
            response_ms=response_ms,
            raw=line,
            source_fmt=fmt_tag
        ), 'ok'

    return None, 'malformed'

# ─────────────────────────────────────────────────────────────────────────────
# FILE INGESTION
# ─────────────────────────────────────────────────────────────────────────────

def ingest(filepath: str):
    """Read file, parse every line, return entries + parse stats."""
    path = Path(filepath)
    if not path.exists():
        sys.exit(f"[ERROR] File not found: {filepath}")

    entries   = []
    stats     = Counter()          # ok / blank / malformed
    fmt_count = Counter()          # source_fmt distribution

    with path.open('r', encoding='utf-8', errors='replace') as fh:
        for raw_line in fh:
            entry, result = parse_line(raw_line)
            stats[result] += 1
            if entry:
                entries.append(entry)
                fmt_count[entry.source_fmt] += 1

    return entries, stats, fmt_count

# ─────────────────────────────────────────────────────────────────────────────
# ANALYSIS
# ─────────────────────────────────────────────────────────────────────────────

def analyse(entries):
    """Compute all metrics from parsed entries."""
    total       = len(entries)
    status_dist = Counter()
    method_dist = Counter()
    ip_dist     = Counter()
    path_times  = defaultdict(list)   # path → [response_ms, ...]
    path_errors = defaultdict(int)    # path → error_count
    error_ips   = Counter()
    missing_status = 0
    missing_rt     = 0

    for e in entries:
        # Status distribution
        if e.status is None:
            missing_status += 1
        else:
            bucket = f"{e.status // 100}xx"
            status_dist[bucket] += 1
            status_dist[str(e.status)] += 1
            if e.status >= 400 and e.ip:
                error_ips[e.ip] += 1
            if e.status >= 400 and e.path:
                path_errors[e.path] += 1

        # Method distribution
        if e.method:
            method_dist[e.method] += 1

        # IP distribution
        if e.ip:
            ip_dist[e.ip] += 1

        # Response times per path
        if e.response_ms is None:
            missing_rt += 1
        if e.path and e.response_ms is not None:
            path_times[e.path].append(e.response_ms)

    # Slowest endpoints — by average response time
    endpoint_avg = {
        path: sum(times) / len(times)
        for path, times in path_times.items()
    }

    # Slowest endpoints — by max response time
    endpoint_max = {
        path: max(times)
        for path, times in path_times.items()
    }

    return {
        'total':          total,
        'status_dist':    status_dist,
        'method_dist':    method_dist,
        'ip_dist':        ip_dist,
        'path_times':     path_times,
        'endpoint_avg':   endpoint_avg,
        'endpoint_max':   endpoint_max,
        'path_errors':    path_errors,
        'error_ips':      error_ips,
        'missing_status': missing_status,
        'missing_rt':     missing_rt,
    }

# ─────────────────────────────────────────────────────────────────────────────
# REPORT RENDERING
# ─────────────────────────────────────────────────────────────────────────────

def render_plain(entries, parse_stats, fmt_count, metrics, top_n: int):
    """Plain-text fallback report (no Rich)."""
    total_lines = sum(parse_stats.values())
    ok          = parse_stats.get('ok', 0)
    malformed   = parse_stats.get('malformed', 0)
    blank       = parse_stats.get('blank', 0)

    print("\n========== LOG ANALYSIS REPORT ==========")
    print(f"  Total lines      : {total_lines}")
    print(f"  Parsed OK        : {ok}")
    print(f"  Malformed (skip) : {malformed}")
    print(f"  Blank lines      : {blank}")
    print(f"  Missing status   : {metrics['missing_status']}")
    print(f"  Missing resp.time: {metrics['missing_rt']}")

    print("\n--- Status Code Distribution ---")
    for bucket in ['2xx','3xx','4xx','5xx']:
        print(f"  {bucket}: {metrics['status_dist'].get(bucket, 0)}")

    print(f"\n--- Top {top_n} Slowest Endpoints (by average ms) ---")
    for path, avg in sorted(metrics['endpoint_avg'].items(), key=lambda x: -x[1])[:top_n]:
        mx = metrics['endpoint_max'][path]
        cnt = len(metrics['path_times'][path])
        print(f"  {path:<40}  avg={avg:>8.1f}ms  max={mx:>8.1f}ms  n={cnt}")

    print(f"\n--- Top {top_n} Endpoints by Error Count ---")
    for path, cnt in sorted(metrics['path_errors'].items(), key=lambda x: -x[1])[:top_n]:
        print(f"  {path:<40}  errors={cnt}")

    print(f"\n--- Top {top_n} Most Active IPs ---")
    for ip, cnt in metrics['ip_dist'].most_common(top_n):
        errors = metrics['error_ips'].get(ip, 0)
        print(f"  {ip:<20}  requests={cnt}  errors={errors}")

    print("\n--- Log Format Distribution ---")
    for fmt, cnt in fmt_count.most_common():
        print(f"  {fmt:<25}: {cnt}")

    print("=========================================\n")


def render_rich(entries, parse_stats, fmt_count, metrics, top_n: int):
    """Rich-formatted terminal report."""
    total_lines = sum(parse_stats.values())
    ok          = parse_stats.get('ok', 0)
    malformed   = parse_stats.get('malformed', 0)
    blank       = parse_stats.get('blank', 0)

    console.print()
    console.rule("[bold cyan]📊  LOG ANALYSIS REPORT[/]")
    console.print()

    # ── Parse Summary ─────────────────────────────────────────────────────────
    summary = Table(box=box.SIMPLE_HEAD, show_header=True, header_style="bold magenta")
    summary.add_column("Metric", style="bold")
    summary.add_column("Value", justify="right")
    summary.add_row("Total lines processed", str(total_lines))
    summary.add_row("[green]Parsed OK[/]",          f"[green]{ok}[/]")
    summary.add_row("[red]Malformed (skipped)[/]",  f"[red]{malformed}[/]")
    summary.add_row("Blank lines",                  str(blank))
    summary.add_row("Missing status codes",         str(metrics['missing_status']))
    summary.add_row("Missing response times",       str(metrics['missing_rt']))
    console.print(Panel(summary, title="[bold]Parse Summary", border_style="cyan"))

    # ── Status Distribution ────────────────────────────────────────────────────
    st = Table(box=box.SIMPLE, header_style="bold yellow")
    st.add_column("Bucket")
    st.add_column("Count", justify="right")
    st.add_column("Bar")
    bucket_max = max((metrics['status_dist'].get(b, 0) for b in ['2xx','3xx','4xx','5xx']), default=1)
    colors = {'2xx':'green','3xx':'cyan','4xx':'yellow','5xx':'red'}
    for bucket in ['2xx','3xx','4xx','5xx']:
        cnt = metrics['status_dist'].get(bucket, 0)
        bar_len = int(cnt / bucket_max * 30) if bucket_max else 0
        bar = "█" * bar_len
        color = colors[bucket]
        st.add_row(f"[{color}]{bucket}[/]", str(cnt), f"[{color}]{bar}[/]")
    console.print(Panel(st, title="[bold]Status Code Distribution", border_style="yellow"))

    # ── Slowest Endpoints ─────────────────────────────────────────────────────
    slow = Table(box=box.SIMPLE, header_style="bold red")
    slow.add_column("Endpoint", no_wrap=True)
    slow.add_column("Avg (ms)", justify="right")
    slow.add_column("Max (ms)", justify="right")
    slow.add_column("Requests", justify="right")
    for path, avg in sorted(metrics['endpoint_avg'].items(), key=lambda x: -x[1])[:top_n]:
        mx  = metrics['endpoint_max'][path]
        cnt = len(metrics['path_times'][path])
        color = "red" if avg > 500 else ("yellow" if avg > 200 else "green")
        slow.add_row(path, f"[{color}]{avg:.1f}[/]", f"{mx:.1f}", str(cnt))
    console.print(Panel(slow, title=f"[bold]Top {top_n} Slowest Endpoints (avg ms)", border_style="red"))

    # ── Error-Prone Endpoints ─────────────────────────────────────────────────
    ep = Table(box=box.SIMPLE, header_style="bold magenta")
    ep.add_column("Endpoint", no_wrap=True)
    ep.add_column("Error Count", justify="right")
    for path, cnt in sorted(metrics['path_errors'].items(), key=lambda x: -x[1])[:top_n]:
        ep.add_row(path, f"[red]{cnt}[/]")
    console.print(Panel(ep, title=f"[bold]Top {top_n} Endpoints by Error Count", border_style="magenta"))

    # ── Top IPs ───────────────────────────────────────────────────────────────
    ip_t = Table(box=box.SIMPLE, header_style="bold blue")
    ip_t.add_column("IP Address")
    ip_t.add_column("Requests", justify="right")
    ip_t.add_column("Errors",   justify="right")
    for ip, cnt in metrics['ip_dist'].most_common(top_n):
        errors = metrics['error_ips'].get(ip, 0)
        err_str = f"[red]{errors}[/]" if errors > 0 else str(errors)
        ip_t.add_row(ip, str(cnt), err_str)
    console.print(Panel(ip_t, title=f"[bold]Top {top_n} Most Active IPs", border_style="blue"))

    # ── Format Distribution ───────────────────────────────────────────────────
    fmt_t = Table(box=box.SIMPLE, header_style="bold")
    fmt_t.add_column("Log Format")
    fmt_t.add_column("Lines", justify="right")
    for fmt, cnt in fmt_count.most_common():
        fmt_t.add_row(fmt, str(cnt))
    console.print(Panel(fmt_t, title="[bold]Log Format Breakdown", border_style="white"))

    console.print()

# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Log Analyzer — Dev Weekends Fellowship 2026",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python log_analyzer.py server.log
  python log_analyzer.py server.log --top 20
  python log_analyzer.py server.log --no-color
        """
    )
    parser.add_argument("logfile",    help="Path to the log file to analyse")
    parser.add_argument("--top",      type=int, default=10, help="How many top items to show (default: 10)")
    parser.add_argument("--no-color", action="store_true",  help="Disable Rich formatting, use plain text")
    args = parser.parse_args()

    print(f"[*] Ingesting: {args.logfile} ...")
    entries, parse_stats, fmt_count = ingest(args.logfile)

    print(f"[*] Analysing {len(entries)} parsed entries ...")
    metrics = analyse(entries)

    use_rich = HAS_RICH and not args.no_color
    if use_rich:
        render_rich(entries, parse_stats, fmt_count, metrics, args.top)
    else:
        render_plain(entries, parse_stats, fmt_count, metrics, args.top)


if __name__ == "__main__":
    main()