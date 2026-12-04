# Olist Delivery Low Ratings: Priority List

[中文版见下方](#中文版)

[![View dashboard](https://img.shields.io/badge/dashboard-view%20online-2563eb)](https://olist-delivery-dashboard.app.workbuddy.host/?sharecode=Z3E5TXT7CZ&lang=en)

Which delivery problems are worth fixing first, in a public e-commerce dataset? This project turns the answer into assignable units of **customer state × fulfillment stage**.

This is an independent rebuild: all nine source CSVs were loaded into SQL, detail tables were aggregated to order level before joining, and every number can be recomputed from the views. The interactive dashboard is [online here](https://olist-delivery-dashboard.app.workbuddy.host/?sharecode=Z3E5TXT7CZ&lang=en).

## Key findings

- Delayed orders are under one tenth of all orders but account for about one third of low ratings — the strongest separator among the candidate dimensions.
- Splitting delayed orders into state × stage units and ranking by low-rating count, the top three units cover 16.14% of all low ratings after de-duplication.
- The result lands on three assignable units: RJ shipping, SP shipping, and SP seller preparation.

## Repository layout

```
sql/        views, data checks, impact checks, unit breakdown, monthly report
scripts/    database build, export, checks, prototype diagnostics
outputs/    key documents: metric definitions, findings, monitoring, limitations
data/       raw data directory (no data files committed; download separately)
```

Key documents in `outputs/`:

- `02_A_metric_definitions.txt` — definitions of delay, low rating and unit
- `05_K_findings.txt` — analysis findings
- `06_A_one_page_summary.txt` — one-page summary
- `06_C_monitoring.txt` — monitoring metrics and thresholds
- `06_E_limitations.txt` — boundaries of the conclusions

## Reproduce

### 1. Get the data

Download nine CSVs from [Kaggle Olist Brazilian E-Commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), unzip and place them in `data/`.

### 2. Configure the environment

Python 3, MySQL 8, `pandas` and `pymysql` are required.

The scripts read database settings from environment variables (**no password is stored in this repository**):

```bash
export OLIST_DB_PASSWORD=your_password     # on Windows use set or PowerShell $env:
export OLIST_DB_USER=root                  # optional, default root
export OLIST_DB_HOST=127.0.0.1             # optional
export OLIST_DB_PORT=3306                  # optional
export OLIST_DB_NAME=olist_independent     # optional
export OLIST_MYSQL=mysql                   # optional, path to mysql.exe
```

Alternatively, place a `.env.json` in the repository root with the same keys (already in .gitignore).

### 3. Run in order

| Step | File | Purpose |
|---|---|---|
| Build database | `scripts/03_A_build_db.py` | Read CSVs from `data/`, create tables |
| Create views | `sql/03_B_views.sql` | Build order-level analysis views |
| Export & check | `scripts/03_C_export_and_check.py` | Export intermediate tables |
| Data checks | `sql/04_A_checks.sql` / `scripts/04_C_run_checks.py` | Row counts, keys, core metrics |
| Definition impact | `sql/04_B_change_impact.sql` | Whether conclusions hold under another definition |
| Unit breakdown | `sql/05_A_units.sql` | Split into state × stage units |
| Export top three | `scripts/05_B_export_and_top3.py` | Export unit list and top three |
| Monthly report | `sql/06_weekly_report.sql` | Monthly summary and monitoring thresholds |

`999_*.py` are early prototypes and diagnostics, not part of the main flow, kept for traceability. Generated intermediate tables go to `output_local/` (in .gitignore), so the repository stays clean.

## Notes

- Public dataset, not a real business setting: no real stakeholder and no budget constraint.
- Observational data: the findings are strong associations, not causal effects.
- Only orders with reviews enter the sample; unreviewed orders are excluded.

---

<a id="中文版"></a>

# Olist 配送差评：优先改进清单

从 Olist 巴西电商公开数据中，找出值得优先处理的配送问题，并落到可指派的「客户州 × 环节」单元上。

本项目是独立重建的分析作品：9 张原始 CSV 全部导入 SQL 建库，明细表先聚合到订单级再关联，所有数字可通过视图复算。**交互式看板**见 [在线链接](https://olist-delivery-dashboard.app.workbuddy.host/?sharecode=Z3E5TXT7CZ)。

## 核心结论

- 延误订单不足一成，却覆盖约三分之一差评；在候选维度中区分度最强
- 把延误订单按客户州 × 环节拆成单元，按低评分订单数排序；前三单元去重后覆盖全部差评的 16.14%
- 结论落到三个可指派责任方的单元：RJ 物流、SP 物流、SP 卖家备货

## 目录说明

```
sql/       建视图、数据检查、影响核对、单元拆分、月度报表的 SQL
scripts/   建库、导出、检查、原型诊断的 Python 脚本
outputs/   关键说明文档：口径定义、结论、监控设计、局限与交接
data/      原始数据目录（不放数据文件，需自行下载）
```

`outputs/` 里几份关键文档：

- `02_A_metric_definitions.txt` — 指标口径（延误、低评分、单元的定义）
- `05_K_findings.txt` — 分析发现
- `06_A_one_page_summary.txt` — 一页结论
- `06_C_monitoring.txt` — 监控指标与阈值设计
- `06_E_limitations.txt` — 结论边界

## 如何复现

### 1. 准备数据

从 [Kaggle Olist Brazilian E-Commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) 下载 9 张 CSV，解压后放入 `data/`。

### 2. 配置环境

需要 Python 3、MySQL 8，以及 `pandas`、`pymysql`。

脚本从环境变量读取数据库配置（**仓库里不含任何密码**）：

```bash
export OLIST_DB_PASSWORD=你的密码      # Windows 用 set 或 PowerShell $env:
export OLIST_DB_USER=root             # 可选，默认 root
export OLIST_DB_HOST=127.0.0.1        # 可选
export OLIST_DB_PORT=3306             # 可选
export OLIST_DB_NAME=olist_independent # 可选
export OLIST_MYSQL=mysql              # 可选，mysql.exe 的路径
```

也可以在仓库根目录放一个 `.env.json`（已加入 .gitignore）写同样的键。

### 3. 按顺序运行

| 步骤 | 文件 | 作用 |
|---|---|---|
| 建库 | `scripts/03_A_build_db.py` | 读 `data/` 里的 CSV，建库建表 |
| 建视图 | `sql/03_B_views.sql` | 建立订单级分析视图 |
| 导出与检查 | `scripts/03_C_export_and_check.py` | 导出中间表 |
| 数据检查 | `sql/04_A_checks.sql` / `scripts/04_C_run_checks.py` | 行数、主键、核心指标校验 |
| 口径影响核对 | `sql/04_B_change_impact.sql` | 换个口径后结论是否变化 |
| 单元拆分 | `sql/05_A_units.sql` | 按客户州 × 环节拆单元 |
| 导出前三 | `scripts/05_B_export_and_top3.py` | 导出单元清单与前三名 |
| 月度报表 | `sql/06_weekly_report.sql` | 月度汇总与监控阈值 |

`999_*.py` 是早期原型与诊断脚本，不是主流程，保留供追溯。

生成的中间表会写入 `output_local/`（已加入 .gitignore），不会污染仓库。

## 说明

- 数据为公开数据集，非真实业务场景，无真实业务方与预算约束
- 观察性数据，结论是强关联而非因果
- 只有留评订单进入样本，未评价订单不在其中
