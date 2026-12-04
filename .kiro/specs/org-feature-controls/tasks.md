# Implementation Tasks: Global Settings + Organization-Level Feature Controls

## Phase 1: Database Models & Migrations
- [ ] 1.1 Add `reminders_disabled = models.BooleanField(default=False)` to `Organization` in `backend/core/models.py` and generate migration (`python manage.py makemigrations core`).
- [ ] 1.2 Create `PlatformSettings` singleton model in `backend/platform_admin/models.py` with `global_ai_enabled = True`, `global_reminders_enabled = True`, and existing Settings page fields, plus `get_solo()` classmethod, and generate migration (`python manage.py makemigrations platform_admin`).
- [ ] 1.3 Create shared feature-evaluation helper module `backend/core/features.py` (`get_global_feature_flags`, `evaluate_org_features`, `is_ai_enabled_for_org`, `is_reminders_enabled_for_org`).

## Phase 2: Backend Permissions & Platform Admin APIs
- [ ] 2.1 Implement `IsSuperAdminPermission` (`request.user.is_superuser`) in `backend/platform_admin/permissions.py`.
- [ ] 2.2 Add `platform_settings_view` (`GET`, `PATCH /api/v1/admin/settings/`) in `backend/platform_admin/views/__init__.py` with `IsSuperAdminPermission` and `AuditLog` tracking.
- [ ] 2.3 Update `org_detail` (`GET /api/v1/admin/orgs/<uuid:org_id>/`) to include `features` from `evaluate_org_features(o)`.
- [ ] 2.4 Add `org_features_update` (`PATCH /api/v1/admin/orgs/<uuid:org_id>/features/`) in `backend/platform_admin/views/__init__.py` with `IsSuperAdminPermission` and `AuditLog` tracking.
- [ ] 2.5 Update `org_ai_toggle`, `reminder_toggle_auto`, `reminders_overview`, and `reminder_toggle_org` to use `IsSuperAdminPermission`, `PlatformSettings`, and `org.reminders_disabled` (without mutating `ReminderSchedule.enabled`).
- [ ] 2.6 Register new routes in `backend/platform_admin/urls.py`.

## Phase 3: Backend Feature Enforcement (AI Assistant & Reminders)
- [ ] 3.1 Update `ask_assistant` in `backend/ai_assistant/views.py` to enforce `global_ai_enabled` (`503` + `AIRun` log) before checking `org.ai_disabled` (`403` + `AIRun` log).
- [ ] 3.2 Add `HasRemindersAccess` permission in `backend/reminders/permissions.py` (or `core/permissions.py`) enforcing `global_reminders_enabled AND NOT org.reminders_disabled`.
- [ ] 3.3 Apply `HasRemindersAccess` to all reminder ViewSets/views (`reminders/views.py`, `reminders/schedule_views.py`, `reminders/seed_api.py`).
- [ ] 3.4 Enforce `global_reminders_enabled` and `org.reminders_disabled` in Celery tasks (`reminders/dispatch_tasks.py`, `reminders/schedule_tasks.py`, `reminders/tasks.py`) without modifying `ReminderSchedule.enabled`.

## Phase 4: Admin Frontend Integration
- [ ] 4.1 Update `frontend/src/admin/types/admin.types.ts` (`OrgFeatureControls`, `OrganizationRecord.features`).
- [ ] 4.2 Add `getGlobalSettings`, `updateGlobalSettings`, and `updateOrgFeatures` to `frontend/src/admin/services/adminApi.ts`, and map `features` in `getOrganizationDetail`.
- [ ] 4.3 Wire `frontend/src/admin/pages/Settings.tsx` to live `getGlobalSettings` / `updateGlobalSettings` endpoints with loading, error, and success states.
- [ ] 4.4 Add **Feature Controls** card to `frontend/src/admin/pages/OrganizationDetail.tsx` with AI Assistant and Reminders toggles, ON/OFF badges, Effective Access status, global-restriction notice, `AdminConfirmDialog` on disable, and success/error alerts.

## Phase 5: Verification & Testing
- [ ] 5.1 Write and run backend tests covering `PlatformSettings`, `IsSuperAdminPermission`, AI & Reminders `Global AND Org` truth table, global restore behavior, schedule preservation, and tenant isolation.
- [ ] 5.2 Run existing test suites (`core`, `ai_assistant`, `reminders`, `platform_admin`) to confirm zero regressions.
- [ ] 5.3 Run frontend build/tests (`npm run build`, `npm test`) and verify Settings + Organization Details UI flows.
