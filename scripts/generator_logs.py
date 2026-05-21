#!/usr/bin/env python3
"""
scripts/generate_logs.py
Generates a representative server log file for testing log_analyzer.py.

Covers ALL deviations described in the assessment spec:
  ✅ ISO 8601 timestamps
  ✅ Slash-format timestamps  (2024/03/15 14:23:01)
  ✅ Day-Month-Year format    (15-Mar-2024 14:23:01)
  ✅ Unix epoch               (1710512581)
  ✅ Response time in ms      (142ms)
  ✅ Response time in s       (0.142s)
  ✅ Response time bare int   (142)
  ✅ Missing / dash status    (-)
  ✅ Extra fields (user-agent, referrer with spaces)
  ✅ Entirely malformed lines (partial writes)
  ✅ Multi-line stack trace interruptions
  ✅ Blank lines
  ✅ JSON-formatted lines mixed in
  ✅ Leading whitespace on lines

Usage:
  python scripts/generate_logs.py                 # outputs server.log (10,000 lines)
  python scripts/generate_logs.py -n 50000        # 50,000 lines
  python scripts/generate_logs.py -o custom.log   # custom filename
"""

import random
import json
import argparse
from datetime import datetime, timedelta

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

METHODS = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH']
METHOD_WEIGHTS = [60, 20, 8, 8, 4]

PATHS = [
    '/api/users', '/api/users/12', '/api/users/99', '/api/users/404',
    '/api/login', '/api/logout', '/api/products', '/api/products/1',
    '/api/products/999', '/api/orders', '/api/orders/42',
    '/api/search', '/api/health', '/api/metrics',
    '/dashboard', '/static/app.js', '/static/style.css',
    '/admin/panel', '/admin/users',
]

STATUS_CODES = [200, 200, 200, 200, 200, 201, 204, 301, 304, 400, 401, 403, 404, 404, 500, 502, 503]

IPS = [
    '192.168.1.42', '192.168.1.43', '10.0.0.7', '10.0.0.8',
    '172.16.0.5', '203.0.113.10', '198.51.100.22', '198.51.100.99',
    '45.33.32.156', '8.8.8.8',
]

USER_AGENTS = [
    '"Mozilla/5.0 (Windows NT 10.0; Win64; x64)"',
    '"python-requests/2.28.0"',
    '"curl/7.88.1"',
    '"Googlebot/2.1 (+http://www.google.com/bot.html)"',
    '"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"',
]

REFERRERS = [
    '"https://www.google.com/"',
    '"https://devweekends.com/"',
    '"https://internal.dashboard/home"',
    '"-"',
]

STACK_TRACES = [
    'java.lang.NullPointerException: Cannot invoke method get() on null object',
    '  at com.example.Service.process(Service.java:142)',
    '  at com.example.Controller.handle(Controller.java:89)',
    'Traceback (most recent call last):',
    '  File "app.py", line 23, in handler',
    '  KeyError: "user_id"',
    'ERROR: connection reset by peer',
    'WARN: retry attempt 3/3 failed — upstream timeout',
]

MALFORMED_LINES = [
    '',                              # blank
    '   ',                          # whitespace only
    '%%partial write%%',
    '\x00\x01\x02 binary garbage',
    'GET /api/users 200',           # missing fields
    '2024-03-15 MISSING_METHOD /api/x 200 10ms',
    '---',
    'EOF',
]

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def random_ts(base: datetime, offset_secs: int) -> datetime:
    return base + timedelta(seconds=offset_secs)


def format_ts_iso(dt: datetime) -> str:
    return dt.strftime('%Y-%m-%dT%H:%M:%SZ')


def format_ts_slash(dt: datetime) -> str:
    return dt.strftime('%Y/%m/%d %H:%M:%S')


def format_ts_month(dt: datetime) -> str:
    return dt.strftime('%d-%b-%Y %H:%M:%S')


def format_ts_epoch(dt: datetime) -> str:
    return str(int(dt.timestamp()))


def random_rt_ms() -> str:
    ms = random.expovariate(1 / 150)   # mean 150 ms
    ms = max(1, min(ms, 5000))         # clamp 1ms – 5s
    choice = random.random()
    if choice < 0.70:
        return f"{ms:.0f}ms"
    elif choice < 0.85:
        return f"{ms/1000:.4f}s"
    else:
        return f"{ms:.0f}"             # bare number


def random_status() -> str:
    s = random.choice(STATUS_CODES)
    if random.random() < 0.03:        # 3% chance of missing status
        return '-'
    return str(s)


def make_standard_line(dt: datetime) -> str:
    """Generate a standard-format log line."""
    ts_fn = random.choices(
        [format_ts_iso, format_ts_slash, format_ts_month, format_ts_epoch],
        weights=[80, 8, 7, 5]
    )[0]
    ts     = ts_fn(dt)
    ip     = random.choice(IPS)
    method = random.choices(METHODS, METHOD_WEIGHTS)[0]
    path   = random.choice(PATHS)
    status = random_status()
    rt     = random_rt_ms()

    line = f"{ts} {ip} {method} {path} {status} {rt}"

    # Extra fields (user-agent, referrer) — ~15% of lines
    if random.random() < 0.15:
        line += f" {random.choice(USER_AGENTS)} {random.choice(REFERRERS)}"

    # Leading whitespace — ~3% of lines (as seen in spec example)
    if random.random() < 0.03:
        line = "  " + line

    return line


def make_json_line(dt: datetime) -> str:
    """Generate a JSON-format log line (bolted-on format)."""
    status = random.choice([int(s) for s in STATUS_CODES])
    ms = random.expovariate(1 / 150)
    ms = max(1, min(ms, 5000))

    ts_style = random.choice(['iso', 'epoch'])
    ts_val = format_ts_iso(dt) if ts_style == 'iso' else int(dt.timestamp())

    d = {
        random.choice(['timestamp', 'time', '@timestamp']): ts_val,
        'ip': random.choice(IPS),
        random.choice(['method', 'http_method']): random.choices(METHODS, METHOD_WEIGHTS)[0],
        random.choice(['path', 'url', 'uri']): random.choice(PATHS),
        random.choice(['status', 'status_code']): status,
        random.choice(['response_time', 'duration', 'latency']): f"{ms:.0f}ms",
    }
    return json.dumps(d)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN GENERATOR
# ─────────────────────────────────────────────────────────────────────────────

def generate(n: int, output: str):
    base = datetime(2024, 3, 15, 0, 0, 0)
    lines = []
    elapsed = 0

    for i in range(n):
        elapsed += random.randint(0, 3)
        dt = random_ts(base, elapsed)

        roll = random.random()

        if roll < 0.07:
            # JSON line (7%)
            lines.append(make_json_line(dt))
        elif roll < 0.10:
            # Blank line (3%)
            lines.append('')
        elif roll < 0.13:
            # Stack trace excerpt (3%)
            lines.append(random.choice(STACK_TRACES))
        elif roll < 0.155:
            # Malformed / partial write (2.5%)
            lines.append(random.choice(MALFORMED_LINES))
        else:
            # Normal standard line (84.5%)
            lines.append(make_standard_line(dt))

    with open(output, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    print(f"[✓] Generated {n:,} lines → {output}")
    total_deviations = sum(1 for l in lines if not l.startswith('20') or not l.strip())
    print(f"[i] Approximate deviation lines: ~{total_deviations:,}")


def main():
    ap = argparse.ArgumentParser(description="Generate test log files for log_analyzer.py")
    ap.add_argument('-n', '--lines',  type=int, default=10_000, help='Number of log lines (default: 10000)')
    ap.add_argument('-o', '--output', default='server.log',     help='Output file name (default: server.log)')
    args = ap.parse_args()
    generate(args.lines, args.output)


if __name__ == '__main__':
    main()