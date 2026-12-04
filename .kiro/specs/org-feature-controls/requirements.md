# Requirements Document: Global Settings + Organization-Level Feature Controls

## 1. Introduction

FinPilot AI currently provides partial, disconnected controls for AI Assistant and Reminders across the Admin Dashboard and backend:
- **AI Assistant**: `Organization.ai_disabled` (`BooleanField`, default `False`) exists on `core.models.Organization` and is enforced in `ai_assistant.views.ask_assistant`, toggled via `POST /api/v1/admin/orgs/<uuid:org_id>/ai-toggle/`. However, there is no backend **Global AI** switch.
- **Reminders**: `platform_admin` has `POST /api/v1/admin/reminders/toggle-auto/` which toggles an ephemeral `cache.get("global_reminders_paused", False)` key that is not persisted in PostgreSQL and is not checked in `reminders` views or Celery tasks. Additionally, `POST /api/v1/admin/reminders/orgs/<uuid:org_id>/toggle/` mutates `ReminderSchedule.enabled` directly, which destructively overwrites per-schedule preferences and does not block reminder API endpoints or manual/seeded operations.
- **Global Settings Page**: `frontend/src/admin/pages/Settings.tsx` currently uses in-memory `MOCK_SETTINGS` from `mockDataService.ts` with no backend persistence.
- **Organization Details Page**: `frontend/src/admin/pages/OrganizationDetail.tsx` has no Feature Controls section.

This specification defines the requirements to implement persistent **Global Settings** and **Organization-Level Feature Controls** for **AI Assistant** and **Reminders** while preserving all existing Global Settings behavior, tenant isolation, and existing AI/Reminder functionality.

---

## 2. Glossary

- **Global Settings**: Platform-wide configuration persisted in PostgreSQL (`platform_admin.PlatformSettings`), controllable only by an authorized Super Admin (`is_superuser=True`).
- **Organization Feature Controls**: Per-organization boolean flags (`ai_disabled`, `reminders_disabled`) stored on `core.Organization`, controllable only by an authorized Super Admin.
- **Effective Feature Access**: The runtime access decision evaluated as `Global Setting Enabled AND Organization Setting Enabled`.
- **Super Admin**: An authenticated user with `user.is_superuser == True` (mapped to `super_admin` in `admin_me` and `adminRoles.ts`).
- **Tenant User**: An authenticated user accessing tenant APIs (`/api/v1/assistant/`, `/api/v1/reminders/*`, etc.) scoped by `HasOrganizationAccess` (`X-Organization-ID` header or `organization` query parameter + active `Membership`).

---

## 3. Functional Requirements

### Requirement 1: Persistent Global Settings (Super Admin)
**User Story:** As a Super Admin, I want to enable or disable AI Assistant and Reminders globally from the existing Settings page and have those settings persisted in the database, so that emergency kill-switches and operational parameters survive restarts and apply across all organizations.

#### Acceptance Criteria
1. THE Backend SHALL persist global feature switches (`global_ai_enabled`, `global_reminders_enabled`) and existing Settings page operational parameters in a singleton database model (`PlatformSettings`).
2. WHEN the Settings page (`frontend/src/admin/pages/Settings.tsx`) loads, THE Frontend SHALL fetch the live global settings from the backend instead of `MOCK_SETTINGS`.
3. WHEN a Super Admin toggles Global AI Assistant or Global Reminders (or saves operational config) on the Settings page, THE Backend SHALL persist the change, record an `AuditLog` entry, and return the updated settings.
4. WHEN Global AI Assistant or Global Reminders is disabled, THE Backend SHALL preserve every organization's individual `ai_disabled` and `reminders_disabled` values untouched.
5. WHEN Global AI Assistant or Global Reminders is re-enabled, THE Backend SHALL automatically restore each organization's previously saved preference without requiring manual re-configuration.
6. All existing controls on `Settings.tsx` (Email Dispatch Relay, New Business Signups, Trial Days, AI Rate Limit, Session Timeout, Maintenance Mode) SHALL continue working without regression.

### Requirement 2: Organization-Level Feature Controls (Organization Details Page)
**User Story:** As a Super Admin, I want a Feature Controls section inside the Organization Details page to independently enable or disable AI Assistant and Reminders for each organization, so that I can manage tenant-level feature access without affecting other organizations.

#### Acceptance Criteria
1. THE Organization Details page (`frontend/src/admin/pages/OrganizationDetail.tsx`) SHALL include a **Feature Controls** section displaying two independent controls: **AI Assistant** and **Reminders**.
2. Each control SHALL clearly display:
   - The organization's saved preference (`ON` / `OFF`).
   - The effective access status (`Allowed` / `Denied`).
   - A clear indicator when a feature is unavailable due to a **Global restriction** (e.g., Global OFF overriding Organization ON).
3. WHEN a Super Admin disables a feature for an organization, THE Frontend SHALL prompt for confirmation before applying the change.
4. WHEN a Super Admin updates an organization's feature control, THE Backend SHALL persist `ai_disabled` / `reminders_disabled` on that specific `Organization`, record an `AuditLog` entry, and display a success or error message in the UI.
5. Disabling Reminders for an organization SHALL NOT overwrite or mutate `ReminderSchedule.enabled` records for that organization.
6. Existing `Organizations` list and `OrganizationDetail` sections (profile, counts, subscription/usage, members, audit logs, edit modal, suspend/reactivate) SHALL remain intact.

### Requirement 3: Combined Access Logic (`Global AND Organization`)
**User Story:** As a platform operator, I want feature access to be enforced on the backend using `Global Setting AND Organization Setting`, so that no tenant can bypass disabled controls via direct API calls or background jobs.

#### Acceptance Criteria
1. Effective access SHALL follow:
   - `AI Access = global_ai_enabled AND (NOT org.ai_disabled)`
   - `Reminders Access = global_reminders_enabled AND (NOT org.reminders_disabled)`
2. Truth table for both features:
   - Global ON + Org ON → **Access Allowed**
   - Global ON + Org OFF → **Access Denied**
   - Global OFF + Org ON → **Access Denied**
   - Global OFF + Org OFF → **Access Denied**
3. **AI Assistant Enforcement**:
   - `POST /api/v1/assistant/` (`ask_assistant`) SHALL check both `global_ai_enabled` and `org.ai_disabled`.
   - When denied, it SHALL log an `AIRun` with `status=PERMISSION_DENIED` and appropriate `error_category` (`global_ai_disabled` or `organization_ai_disabled`) and return HTTP `503` (when globally disabled) or `403` (when org-disabled) with a clear error message.
4. **Reminders Enforcement**:
   - All tenant Reminder API endpoints (`ReminderTemplateViewSet`, `ReminderPolicyViewSet`, `ReminderJobViewSet`, `ReminderScheduleViewSet`, `ReminderStepViewSet`, `EnhancedReminderJobViewSet`, `seed_default_reminder_setup`) SHALL enforce `is_reminders_enabled_for_org(org)` and return `503` (if globally disabled) or `403` (if org-disabled) when denied.
   - All background Celery tasks (`dispatch_reminder_email`, `generate_scheduled_reminders`, `generate_reminder_jobs`, `process_due_reminders`) SHALL check `is_reminders_enabled_for_org(org)` before generating or dispatching reminders, skipping/blocking execution without mutating `ReminderSchedule.enabled`.
5. **Existing Organizations Safe Default**:
   - All existing organizations SHALL default to `ai_disabled=False` and `reminders_disabled=False` (enabled by default), and `PlatformSettings` SHALL default to `global_ai_enabled=True` and `global_reminders_enabled=True`.

---

## 4. Security, Authorization & Tenant Isolation Requirements

1. **Super Admin Authorization**:
   - Only authenticated Super Admins (`request.user.is_superuser == True`) SHALL be permitted to modify Global Settings or Organization Feature Controls.
   - Non-superadmin staff (`is_staff=True, is_superuser=False`) and regular tenant users SHALL receive HTTP `403 Forbidden` if they attempt to modify these controls.
2. **Backend Enforcement**:
   - All feature access checks MUST be enforced server-side in Django views and Celery tasks, never solely in the React frontend.
3. **Strict Tenant Isolation**:
   - Tenant endpoints MUST continue resolving `request.membership.organization` via `HasOrganizationAccess` (`X-Organization-ID` + active `Membership`).
   - One organization's user MUST NOT be able to read or modify another organization's feature settings.
4. **Non-Goals / Restrictions**:
   - Do NOT redesign the Admin Dashboard or alter the light theme + green palette.
   - Do NOT modify the main AI Assistant UI (`App.tsx`) unnecessarily.
   - Do NOT implement subscription/plan-based feature gating in this task.
   - Do NOT delete existing database tables or data.
