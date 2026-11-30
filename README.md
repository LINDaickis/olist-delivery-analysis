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
