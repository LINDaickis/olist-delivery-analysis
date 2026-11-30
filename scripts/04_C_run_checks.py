# Run 04_A_checks.sql and report PASS/FAIL results.
# Input: database views. Output: check results printed and saved to output_local/.
# Reads credentials from config.py.

"""
Step 4C: run the assertion SQL and the change-impact SQL, save both results.

Run with:
    D:/Python312/python.exe src/04_C_run_checks.py
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pandas as pd
import config

BASE = config.BASE
OUT = config.OUT
SRC = BASE / "src"
MYSQL = config.MYSQL
PASSWORD = config.DB_PASSWORD


def run_sql_file_text(sql: str) -> str:
    result = subprocess.run(
        [MYSQL, f"--user={config.DB_USER}", f"--password={config.DB_PASSWORD}", f"--host={config.DB_HOST}",
         f"--port={config.DB_PORT}", "--default-character-set=utf8mb4", "--batch", "-e", sql],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(f"SQL failed: {result.stderr.strip()}")
    return result.stdout


def run_sql_file(path: Path) -> str:
    sql = path.read_text(encoding="utf-8")
    result = subprocess.run(
        [MYSQL, f"--user={config.DB_USER}", f"--password={config.DB_PASSWORD}", f"--host={config.DB_HOST}",
         f"--port={config.DB_PORT}", "--default-character-set=utf8mb4", "--batch", "-e", sql],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(f"{path.name} failed: {result.stderr.strip()}")
    return result.stdout


def parse_blocks(raw: str) -> tuple[list[str], list[str], list[list[str]]]:
    """MySQL --batch output: blocks separated by blank lines, each with a header row."""
    blocks, header, rows = [], None, []
    for line in raw.splitlines():
        if not line.strip():
            if header is not None and rows:
                blocks.append((header, rows))
            header, rows = None, []
            continue
        cells = line.split("\t")
        if header is None:
            header = cells
        else:
            rows.append(cells)
    if header is not None and rows:
        blocks.append((header, rows))
    return blocks[0] if blocks else ([], []), blocks[1] if len(blocks) > 1 else ([], []), blocks


print("=== 4A: assertions ===")
raw_a = run_sql_file(SRC / "04_A_checks.sql")
(header_a, rows_a), _, _ = parse_blocks(raw_a)
checks = pd.DataFrame(rows_a, columns=header_a)
checks.to_csv(OUT / "04_D_check_results.csv", index=False, encoding="utf-8-sig")
print(checks.to_string(index=False))
print("\nFAIL count:", int((checks["result"] == "FAIL").sum()))

print("\n=== 4B: change impact ===")
# Run the DDL once, then each SELECT separately so result blocks cannot be confused.
ddl = (SRC / "04_B_change_impact.sql").read_text(encoding="utf-8").split("-- Same downstream query")[0]
run_sql_file_text(ddl)
raw_b = run_sql_file_text("""USE olist_independent;
SELECT 'baseline_date_based' AS variant, COUNT(*) AS n_orders, SUM(is_late) AS late_orders,
       ROUND(AVG(is_late), 4) AS late_rate,
       ROUND(AVG(CASE WHEN is_late = 1 THEN is_low END), 4) AS late_low_rate
FROM v_order_analysis
UNION ALL
SELECT 'alt_timestamp_based', COUNT(*), SUM(is_late), ROUND(AVG(is_late), 4),
       ROUND(AVG(CASE WHEN is_late = 1 THEN is_low END), 4)
FROM v_order_analysis_alt;""")
raw_state = run_sql_file_text("""USE olist_independent;
SELECT s.customer_state, s.n_orders, s.late_rate AS late_rate_baseline,
       a.late_rate AS late_rate_alt, ROUND(a.late_rate - s.late_rate, 4) AS delta,
       CASE WHEN s.meets_min_sample = 1 THEN 'ranked' ELSE 'small_sample' END AS sample_status
FROM v_state_summary s
JOIN (SELECT customer_state, AVG(is_late) AS late_rate
      FROM v_order_analysis_alt GROUP BY customer_state) a
  ON a.customer_state = s.customer_state
ORDER BY ABS(a.late_rate - s.late_rate) DESC;""")


def to_frame(raw: str) -> pd.DataFrame:
    lines = [line for line in raw.splitlines() if line.strip()]
    header = lines[0].split("\t")
    rows = [line.split("\t") for line in lines[1:]]
    return pd.DataFrame(rows, columns=header)


impact = to_frame(raw_b)
by_state = to_frame(raw_state)
impact.to_csv(OUT / "04_E_change_impact.csv", index=False, encoding="utf-8-sig")
by_state.to_csv(OUT / "04_F_change_impact_by_state.csv", index=False, encoding="utf-8-sig")
print(impact.to_string(index=False))
print("\n=== top 5 states by late-rate change (ranked only) ===")
ranked = by_state[by_state["sample_status"] == "ranked"].head(5)
print(ranked.to_string(index=False))
print("\nNote: priority-list ranking impact will be filled after Step 5.")
