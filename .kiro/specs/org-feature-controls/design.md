# Design & Architecture Document: Global Settings + Organization-Level Feature Controls

## 1. Existing Architecture Summary

### 1.1 Backend (`backend/`)
- **Core (`core/`)**:
  - `Organization` (`core/models.py`): Already has `ai_disabled = models.BooleanField(default=False)` (migration `0007_organization_ai_disabled.py`).
  - `HasOrganizationAccess` (`core/permissions.py`): Resolves `request.membership` from `X-Organization-ID` header (or `organization` query param) and verifies `active=True` membership for `request.user`.
  - `OrganizationViewSet` (`core/views.py`) & `me` (`/api/v1/auth/me/`): Return tenant organization metadata.
- **Platform Admin (`platform_admin/`)**:
  - `urls.py` mounts `/api/v1/admin/*`.
  - `views/__init__.py` implements `IsStaffPermission` (`is_staff or is_superuser`), `org_detail`, `org_ai_toggle`, `reminders_overview`, `reminder_toggle_auto`, `reminder_toggle_org`, `ai_monitoring`.
  - `platform_admin/models.py` is empty; `platform_admin/permissions.py` is a placeholder.
  - `reminder_toggle_auto` currently uses `django.core.cache` (`"global_reminders_paused"`).
  - `reminder_toggle_org` currently mutates `org.reminder_schedules.update(enabled=new_enabled)`.
- **AI Assistant (`ai_assistant/`)**:
  - Single endpoint `POST /api/v1/assistant/` (`ask_assistant`) checks `org.ai_disabled` and returns `403` with `AIRun(status=PERMISSION_DENIED)`.
- **Reminders (`reminders/`)**:
  - REST endpoints in `reminders/views.py`, `reminders/schedule_views.py`, `reminders/seed_api.py` use `[IsAuthenticated, HasOrganizationAccess]`.
  - Celery tasks in `reminders/dispatch_tasks.py`, `reminders/schedule_tasks.py`, `reminders/tasks.py` generate and dispatch reminder emails.

### 1.2 Frontend (`frontend/src/admin/`)
- `Settings.tsx`: Uses local `MOCK_SETTINGS` (`PlatformSettingsState` in `mockDataService.ts`).
- `OrganizationDetail.tsx`: Displays org header, privacy banner, stat cards, profile, subscription/usage, members, audit logs, and Edit modal.
- `AIMonitoring.tsx`: Uses `adminApi.toggleOrgAI(id)`.
- `Reminders.tsx`: Uses `adminApi.toggleAutoReminders` and `adminApi.toggleOrgReminders`.
- `adminApi.ts`: Central API client with CSRF handling (`ensureCsrf()` + `X-CSRFToken`).

---

## 2. Proposed Database Design & Migration Safety

### 2.1 `core.Organization` (`backend/core/models.py`)
Add one field alongside existing `ai_disabled`:
```python
reminders_disabled = models.BooleanField(default=False)
```
- **Migration Safety**: Additive `BooleanField(default=False)` with no table drops or data loss. Existing organizations safely default to `reminders_disabled=False` (enabled), matching `ai_disabled=False`.

### 2.2 `platform_admin.PlatformSettings` (`backend/platform_admin/models.py`)
Create a singleton configuration model:
```python
class PlatformSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    global_ai_enabled = models.BooleanField(default=True)
    global_email_enabled = models.BooleanField(default=True)
    global_reminders_enabled = models.BooleanField(default=True)
    new_signups_enabled = models.BooleanField(default=True)
    maintenance_mode = models.BooleanField(default=False)
    maintenance_banner_text = models.TextField(blank=True, default="")
    default_trial_days = models.PositiveSmallIntegerField(default=14)
    ai_daily_rate_limit_per_org = models.PositiveIntegerField(default=2500)
    session_timeout_minutes = models.PositiveSmallIntegerField(default=120)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
```
- **Migration Safety**: New table `platform_admin_platformsettings` with safe defaults (`True` for `global_ai_enabled` and `global_reminders_enabled`). `get_solo()` lazily creates row `pk=1` if absent, so no manual data seed is required.

---

## 3. Access Control Logic & Helper Layer

Create `backend/core/features.py` (or a small helper module imported by `ai_assistant`, `reminders`, and `platform_admin`):
```python
def get_global_feature_flags() -> tuple[bool, bool]:
    from platform_admin.models import PlatformSettings
    ps = PlatformSettings.get_solo()
    return ps.global_ai_enabled, ps.global_reminders_enabled

def evaluate_org_features(org) -> dict:
    global_ai, global_reminders = get_global_feature_flags()
    org_ai = not getattr(org, "ai_disabled", False)
    org_reminders = not getattr(org, "reminders_disabled", False)
    return {
        "globalAiEnabled": global_ai,
        "globalRemindersEnabled": global_reminders,
        "orgAiEnabled": org_ai,
        "orgRemindersEnabled": org_reminders,
        "effectiveAiEnabled": global_ai and org_ai,
        "effectiveRemindersEnabled": global_reminders and org_reminders,
    }
```

### Truth Table
| Global Setting | Org Setting | Effective Access | Blocking Reason |
|---|---|---|---|
| ON (`True`) | ON (`disabled=False`) | **Allowed** | None |
| ON (`True`) | OFF (`disabled=True`) | **Denied** | Organization-level disabled |
| OFF (`False`) | ON (`disabled=False`) | **Denied** | Global-level disabled |
| OFF (`False`) | OFF (`disabled=True`) | **Denied** | Global-level disabled (and Org disabled) |

When Global is toggled `ON -> OFF -> ON`, `org.ai_disabled` and `org.reminders_disabled` are never modified, so each organization's saved preference is automatically restored.

---

## 4. Proposed Backend API & Enforcement Changes

### 4.1 Super Admin Permission (`platform_admin/permissions.py`)
Implement `IsSuperAdminPermission`:
```python
class IsSuperAdminPermission(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_superuser)
```
Use `[permissions.IsAuthenticated, IsSuperAdminPermission]` on:
- `GET/PATCH /api/v1/admin/settings/`
- `PATCH /api/v1/admin/orgs/<uuid:org_id>/features/`
- `POST /api/v1/admin/orgs/<uuid:org_id>/ai-toggle/`
- `POST /api/v1/admin/reminders/toggle-auto/`
- `POST /api/v1/admin/reminders/orgs/<uuid:org_id>/toggle/`

### 4.2 Platform Admin Endpoints (`platform_admin/views/__init__.py` & `urls.py`)
1. **`GET, PATCH /api/v1/admin/settings/`** (`platform_settings_view`):
   - `GET`: Returns `PlatformSettings.get_solo()` serialized as camelCase matching `PlatformSettingsState` (`globalAiEnabled`, `globalEmailEnabled`, `automaticRemindersEnabled`, `newSignupsEnabled`, `maintenanceMode`, `maintenanceBannerText`, `defaultTrialDays`, `aiDailyRateLimitPerOrg`, `sessionTimeoutMinutes`).
   - `PATCH`: Validates and updates allowed fields, sets `updated_by=request.user`, writes `AuditLog` (`action="platform.settings_updated"`), returns updated settings.
2. **`GET /api/v1/admin/orgs/<uuid:org_id>/`** (`org_detail`):
   - Extend response with `features`: `evaluate_org_features(o)` (backward compatible; all existing keys preserved).
3. **`PATCH /api/v1/admin/orgs/<uuid:org_id>/features/`** (`org_features_update`):
   - Accepts `{ "aiEnabled"?: bool, "remindersEnabled"?: bool }`.
   - Updates `o.ai_disabled = not ai_enabled` and/or `o.reminders_disabled = not reminders_enabled`.
   - Logs `AuditLog` (`org.ai_enabled` / `org.ai_disabled`, `org.reminders_enabled` / `org.reminders_disabled`).
   - Returns updated `features` dict (`evaluate_org_features(o)`).
4. **Preserve Existing Toggle Endpoints**:
   - `reminder_toggle_auto`: Read/write `PlatformSettings.global_reminders_enabled` instead of `cache`.
   - `reminders_overview`: Read `PlatformSettings.get_solo().global_reminders_enabled` instead of `cache`.
   - `reminder_toggle_org`: Toggle `org.reminders_disabled` instead of mutating `org.reminder_schedules.update(enabled=...)`, preserving individual schedule settings.

### 4.3 AI Assistant Enforcement (`ai_assistant/views.py`)
In `ask_assistant`:
1. Check `global_ai_enabled` from `PlatformSettings.get_solo()`. If `False`, record `AIRun` with `status=PERMISSION_DENIED`, `error_category="global_ai_disabled"`, and return HTTP `503 Service Unavailable` (`{"error": "AI Assistant is currently disabled globally by the platform administrator.", "error_type": "service_unavailable", "request_id": request_id}`).
2. Keep existing `if getattr(org, "ai_disabled", False):` check returning `403 Forbidden` with `error_category="organization_ai_disabled"`.

### 4.4 Reminders Enforcement (`reminders/`)
1. **DRF Permission (`reminders/permissions.py` or `core/permissions.py`)**:
   - Add `HasRemindersAccess(BasePermission)`:
     - Evaluates `evaluate_org_features(request.membership.organization)`.
     - If `not globalRemindersEnabled`: raise/return `503` (or `403` with `detail` explaining global pause). Note: DRF `BasePermission.has_permission` returns `403` by default; using a custom `APIException` with `status_code = 503` when globally disabled (matching AI Assistant) and `403` when org-disabled provides clean distinction.
   - Attach `HasRemindersAccess` to:
     - `ReminderTemplateViewSet`, `ReminderPolicyViewSet`, `ReminderJobViewSet` (`reminders/views.py`)
     - `ReminderScheduleViewSet`, `ReminderStepViewSet`, `EnhancedReminderJobViewSet` (`reminders/schedule_views.py`)
     - `seed_default_reminder_setup` (`reminders/seed_api.py`)
2. **Celery Tasks**:
   - `dispatch_reminder_email` (`reminders/dispatch_tasks.py`): Check `global_reminders_enabled` and `org.reminders_disabled`; if disabled, call `block("...")` (or skip without mutating `schedule.enabled`) and return.
   - `generate_scheduled_reminders` (`reminders/schedule_tasks.py`): Return early if `not global_reminders_enabled`; exclude organizations with `reminders_disabled=True`.
   - `generate_reminder_jobs` & `process_due_reminders` (`reminders/tasks.py`): Return early if `not global_reminders_enabled`; skip organizations with `reminders_disabled=True`.

---

## 5. Frontend Implementation Plan (`frontend/src/admin/`)

1. **Types (`admin/types/admin.types.ts`)**:
   - Add `OrgFeatureControls` interface (`globalAiEnabled`, `globalRemindersEnabled`, `orgAiEnabled`, `orgRemindersEnabled`, `effectiveAiEnabled`, `effectiveRemindersEnabled`).
   - Add optional `features?: OrgFeatureControls` to `OrganizationRecord`.
2. **API Client (`admin/services/adminApi.ts`)**:
   - Add `getGlobalSettings()`, `updateGlobalSettings(payload, reason?)`, `updateOrgFeatures(orgId, payload)`.
   - Map `features` in `getOrganizationDetail(id)`.
3. **Global Settings (`admin/pages/Settings.tsx`)**:
   - Replace `MOCK_SETTINGS` with live `adminApi.getGlobalSettings()` on mount.
   - Wire switch confirmations (`handleConfirmSwitch`) and config form (`handleSaveConfig`) to `adminApi.updateGlobalSettings(...)` with loading, success, and error banners.
4. **Organization Details (`admin/pages/OrganizationDetail.tsx`)**:
   - Add a **Feature Controls** card using existing `.admin-card`, `.admin-switch-row`, `.admin-badge`, `AdminButton`, and `AdminConfirmDialog` styles (preserving the light theme and green palette).
   - For both **AI Assistant** and **Reminders**:
     - Show Organization Setting badge (`ON` / `OFF`).
     - Show Effective Access badge (`Access Allowed` / `Access Denied`).
     - If Global is `OFF`, display a clear notice: *"Unavailable due to Global restriction. Saving organization preference will take effect when global access is restored."*
     - Require `AdminConfirmDialog` confirmation before disabling a feature.
     - Show inline success/error feedback and refresh `org` detail on update.

---

## 6. Security & Tenant Isolation Considerations

- **No Client-Side Trust**: Tenant users cannot bypass feature controls because enforcement occurs in `ask_assistant`, all `reminders` ViewSets/endpoints, and all Celery reminder tasks.
- **Super Admin Only**: Global Settings and Org Feature Control endpoints require `IsSuperAdminPermission` (`request.user.is_superuser`).
- **Tenant Isolation**: Tenant endpoints continue to derive `org` exclusively from `request.membership.organization` (`HasOrganizationAccess`), preventing cross-tenant access or inspection of another organization's settings.

---

## 7. Testing Plan

1. **Backend Unit & Integration Tests** (using Django/pytest):
   - `PlatformSettings` singleton creation and safe defaults.
   - `IsSuperAdminPermission`: verify `is_superuser=True` succeeds (`200`), `is_staff=True, is_superuser=False` gets `403`, regular user gets `403`, unauthenticated gets `401/403`.
   - Truth-table tests for AI Assistant (`POST /api/v1/assistant/`):
     - Global ON + Org ON → allowed (proceeds past gate).
     - Global ON + Org OFF → `403` (`organization_ai_disabled`).
     - Global OFF + Org ON → `503` (`global_ai_disabled`).
     - Global OFF + Org OFF → `503` / denied.
     - Global OFF → Global ON restores Org's previous ON/OFF state.
   - Truth-table tests for Reminders APIs (`/api/v1/reminders/schedules/`, `/api/v1/reminders/jobs-v2/`, `/api/v1/reminders/seed-defaults/`) and Celery tasks (`dispatch_reminder_email`, `generate_scheduled_reminders`):
     - Verify `ReminderSchedule.enabled` is NOT overwritten when org or global reminders are disabled.
     - Verify tenant isolation: Org A's `reminders_disabled=True` does not affect Org B.
2. **Frontend Verification**:
   - TypeScript/Vite build (`npm run build` / `npm test`).
   - Manual verification of `Settings.tsx` persistence across page reload and `OrganizationDetail.tsx` Feature Controls UI (ON/OFF states, global restriction banner, confirmation dialog, success/error alerts).

---

## 8. Potential Risks & Mitigations

- **Risk 1: Existing `ReminderSchedule` tests or `Reminders.tsx` admin page expecting `toggleOrgReminders` behavior.**
  - *Mitigation*: Keep `/api/v1/admin/reminders/orgs/<org_id>/toggle/` and `/api/v1/admin/reminders/toggle-auto/` URLs and response shapes backward-compatible while backing them with `org.reminders_disabled` and `PlatformSettings.global_reminders_enabled`.
- **Risk 2: Existing `Organization` records without `reminders_disabled` before migration.**
  - *Mitigation*: Use `BooleanField(default=False)` in migration and `getattr(org, "reminders_disabled", False)` defensively in helpers.
- **Risk 3: Multiple `platform_admin/views.py` vs `platform_admin/views/__init__.py`.**
  - *Mitigation*: Python resolves `from .views import ...` in `platform_admin/urls.py` to `platform_admin/views/__init__.py`. All new views should be added to `platform_admin/views/__init__.py` (or a submodule imported there).
