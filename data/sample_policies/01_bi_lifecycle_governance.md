# BI Lifecycle & Promotion Governance Policy

- **Policy ID:** POL-BI-001
- **Organization:** Meridian Regulated Bank (Synthetic Corpus)
- **Effective Date:** 2026-01-01
- **Owner:** Enterprise BI Platform Governance Committee

> *Synthetic document for demonstration and RAG evaluation purposes only.*

## 1. Purpose and Scope
This policy defines mandatory controls for developing, testing, promoting, and decommissioning enterprise Business Intelligence (BI) reports, dashboards, and semantic models across Meridian Regulated Bank. It applies to all internal BI teams, analytics engineers, and authorized business power users.

## 2. Environment Separation
The BI platform operates across three strictly isolated environments:
- **DEV (Development):** Sandbox for authoring, prototyping, and unit validation. Uses masked or synthetic datasets whenever customer-identifiable fields are involved.
- **TEST (User Acceptance Testing):** Staging environment mirroring Production schema and row counts for reconciliation and performance validation.
- **PROD (Production):** Controlled environment serving certified reports for operational, executive, and regulatory consumption. Direct authoring or ad-hoc editing in `PROD` is strictly prohibited.

## 3. Promotion Workflow (DEV -> TEST -> PROD)
All BI artifacts must progress sequentially through environments:
1. **DEV to TEST:** Requires documented data source lineage, peer review by a second developer, and successful baseline refresh under 15 minutes (unless waived by a Platform Engineer).
2. **TEST to PROD:** Requires an approved **Change Request (CR)** ticket containing:
   - Written sign-off from both the **Business Owner** and a **BI Platform Engineer**.
   - Data reconciliation evidence showing `<= 0.5%` variance against source systems for operational metrics and `0.00%` variance for regulatory totals.
   - Rollback plan referencing the previous stable version.
3. **Deployment Freeze Window:** Production promotions are prohibited during monthly financial close (the **last 2 business days** of the month and the **first 3 business days** of the following month). Only **Severity 1 hotfixes** jointly approved by the **Head of IT** and the **Risk Officer** are exempt.

## 4. Deprecation and Archival
To prevent technical debt and report sprawl:
- Reports with **0 unique views over 180 consecutive days** are flagged as archival candidates.
- Business Owners receive a **30-calendar-day notice** to justify business retention (for example, annual regulatory audits).
- Unjustified reports are removed from active folders and moved to a read-only `ARCHIVE` repository, where metadata and snapshots are retained for **5 years** prior to permanent deletion.
