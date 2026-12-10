# Security Log Analysis Lab

This repository contains a tiny, self‑contained Python application that parses synthetic server logs and produces a security‑focused report.

## Directory layout
```
security-lab/
├─ README.md                # Project documentation (this file)
├─ config.json              # Configuration – paths to log files
├─ main.py                  # Analyzer implementation
├─ data/
│   ├─ access.log           # 30 fictional HTTP access records
│   └─ auth.log             # 20 fictional authentication records
├─ reports/
│   ├─ report.json          # Structured JSON analysis output
│   └─ report.md            # Human‑readable Markdown report
└─ tests/
    └─ test_analyzer.py     # Unit tests for the analyzer
```

## How to run
```bash
python3 security-lab/main.py
```
The script reads the logs defined in `config.json`, creates `reports/report.json` and `reports/report.md` and exits gracefully if a log file is missing.

## Testing
```bash
python3 -m unittest discover -s security-lab/tests
```

---
*All data is fictional; no external network calls are performed.*
