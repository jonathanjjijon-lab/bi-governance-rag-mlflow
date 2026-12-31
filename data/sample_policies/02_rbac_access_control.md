# Role-Based Access Control (RBAC) & External Sharing Policy

- **Policy ID:** POL-BI-002
- **Organization:** Meridian Regulated Bank (Synthetic Corpus)
- **Effective Date:** 2026-01-01
- **Owner:** Information Security & BI Platform Engineering

> *Synthetic document for demonstration and RAG evaluation purposes only.*

## 1. Principle of Least Privilege
Access to enterprise BI workspaces, semantic models, and underlying data warehouses must follow the principle of least privilege. Shared generic logins are prohibited; every action must be attributable to an individual named account. In `PROD`, permissions must be assigned exclusively through managed **role groups**, never through ad-hoc individual exceptions.

## 2. Role Definitions
- **BI_Viewer:** Read-only consumption of certified `PROD` dashboards and scheduled exports.
- **BI_Analyst:** Viewer rights plus approved self-service analysis and governed data exports; cannot alter shared semantic models or workspace settings.
- **BI_Developer:** Authoring and publishing rights in `DEV` and read-only access in `TEST`. Holds **no write permissions in PROD**.
- **BI_Platform_Engineer:** Administers platform servers, gateways, refresh pipelines, license pools, and executes `PROD` promotions upon approved CR tickets.
- **Audit_Reader:** Read-only access to audit trails, lineage documentation, and role-group membership records.

## 3. External Sharing and Publish to Web Prohibition
Anonymous or unauthenticated public links (including **"Publish to Web"** capabilities) are **strictly prohibited** for all datasets classified as `Internal`, `Confidential`, or `Restricted`.
- External sharing with anonymous access is permitted **only** for explicitly classified `Public` datasets and requires **written approval from both the Data Owner and Information Security (InfoSec)**.
- BI Platform Engineers must maintain tenant-level controls disabling unrestricted public link generation for standard authoring roles.

## 4. Access Approval, Recertification, and Revocation
- **Recertification Cadence:** Workspace owners must recertify active role memberships **quarterly (every 90 days)** for `Confidential` and `Restricted` workspaces, and **semi-annually (every 180 days)** for `Internal` workspaces.
- **Offboarding & Role Transfers:** BI access must be revoked within **24 hours** of notification for voluntary departures or transfers, and **the same business day** for involuntary terminations.
- **License Hygiene:** Paid authoring or premium BI licenses with **no active usage for 60 consecutive days** are automatically flagged and reclaimed into the central license pool following a **7-day email notice** to the user and manager.
