# Reporting SLAs, Data Quality & Incident Escalation Policy

- **Policy ID:** POL-BI-003
- **Organization:** Meridian Regulated Bank (Synthetic Corpus)
- **Effective Date:** 2026-01-01
- **Owner:** Enterprise Data Operations & BI Platform Engineering

> *Synthetic document for demonstration and RAG evaluation purposes only.*

## 1. Report Tier Classification
Every certified `PROD` report is assigned a criticality tier at promotion time:
- **Tier 1 (Regulatory & Executive):** External regulatory filings, liquidity and capital adequacy reports, and executive board dashboards.
- **Tier 2 (Operational):** Daily channel/branch monitoring, credit portfolio tracking, and operational SLA scorecards.
- **Tier 3 (Analytical / Ad-hoc):** Historical trend dashboards, exploratory models, and internal departmental analytics.

## 2. Refresh Schedules and Availability SLAs
| Tier | Refresh Deadline (Business Days) | Monthly Availability Target | Recovery Time Objective (RTO) |
| :--- | :---: | :---: | :---: |
| **Tier 1** | `07:30 UTC-5` | `99.5%` | `2 hours` |
| **Tier 2** | `09:00 UTC-5` | `99.0%` | `4 hours` |
| **Tier 3** | Best-effort (daily/weekly) | `98.0%` | `2 business days` |

## 3. Data Quality Controls and Incident Escalation
Automated pre-publish checks run before exposing refreshed `Tier 1` and `Tier 2` datasets to end users:
- **Row-Count Anomaly Gate:** Triggers an alert if total record count deviates by **`> 15%`** day-over-day.
- **Primary Key Integrity:** **`0` null values** permitted on designated primary or regulatory keys.
- **Freshness Check:** Verifies source extraction timestamp matches the scheduled business date.

When a **Tier 1** refresh or availability breach occurs, BI Platform Engineering must:
1. Acknowledge the monitoring alert within **15 minutes**.
2. Notify affected Business Owners within **30 minutes**.
3. Open a **Severity 1 incident ticket** and initiate recovery procedures.
4. Deliver a written **Root Cause Analysis (RCA)** within **3 business days** of resolution.

## 4. Audit Logging and Retention
All query execution logs, dataset refresh histories, failed login attempts, and permission modifications across `PROD` must be stored in tamper-evident, append-only audit storage for a minimum retention period of **7 years** to support internal and external regulatory inspections.
