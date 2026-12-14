# FinPilot AI — Complete Technical Architecture & System Documentation

> **Document Purpose:** A complete, code-verified guide explaining how the **FinPilot AI Main Application** and **FinPilot AI Admin Dashboard** are structured, how they communicate through APIs and a shared database, and how Super Admin feature controls (Global & Organization-level AI Assistant and Reminders) work end-to-end.

---

## Table of Contents

1. [Executive Summary & System Overview](#1-executive-summary--system-overview)
2. [How Both Projects Are Connected](#2-how-both-projects-are-connected)
3. [Complete Project Folder Structure](#3-complete-project-folder-structure)
4. [Complete Frontend-to-Backend Request Lifecycle](#4-complete-frontend-to-backend-request-lifecycle)
5. [Admin-to-Main Feature Control Flows (Deep Dive)](#5-admin-to-main-feature-control-flows-deep-dive)
   - [5.1 Global AI Assistant ON/OFF](#51-global-ai-assistant-onoff)
   - [5.2 Organization-Level AI Assistant ON/OFF](#52-organization-level-ai-assistant-onoff)
   - [5.3 Global Reminders ON/OFF](#53-global-reminders-onoff)
   - [5.4 Organization-Level Reminders ON/OFF](#54-organization-level-reminders-onoff)
   - [5.5 Known UI/Backend Discrepancy Found in Code](#55-known-uibackend-discrepancy-found-in-code)
6. [Global & Organization-Level Feature Evaluation Logic](#6-global--organization-level-feature-evaluation-logic)
7. [Main Application Feature Execution Flows](#7-main-application-feature-execution-flows)
   - [7.1 Gemini AI Assistant Execution Flow](#71-gemini-ai-assistant-execution-flow)
   - [7.2 Automated Reminders Execution Flow](#72-automated-reminders-execution-flow)
8. [API Reference Documentation](#8-api-reference-documentation)
9. [Architecture & Sequence Diagrams (Mermaid)](#9-architecture--sequence-diagrams-mermaid)
10. [Database Architecture & ER Diagram](#10-database-architecture--er-diagram)
11. [Authentication, Authorization & Security](#11-authentication-authorization--security)
12. [Error Handling & Debugging Guide](#12-error-handling--debugging-guide)
13. [How to Understand and Explain FinPilot AI to Another Developer](#13-how-to-understand-and-explain-finpilot-ai-to-another-developer)

---

## 1. Executive Summary & System Overview

FinPilot AI is an organization-scoped accounts receivable, invoicing, cash-flow, automated payment reminders, and AI finance assistant platform.

From inspecting the codebase, **FinPilot AI Main Application** and **FinPilot AI Admin Dashboard** are **not** two separate servers or two separate databases. Instead, they are **two distinct frontend portals inside one unified React/Vite application**, talking to **one unified Django REST Framework (DRF) backend**, backed by **one shared PostgreSQL database** (plus **Redis** for Celery background tasks).

| Layer | Technology | Main Application | Admin Dashboard |
|---|---|---|---|
| **Frontend** | React 19 + TypeScript + Vite (`frontend/package.json`) | Served at `/` (all non-`/admin` routes) via `<App />` in `frontend/src/App.tsx` | Served at `/admin/*` via `<AdminPortal />` in `frontend/src/app/AppRouter.tsx` |
| **API Client** | Browser `fetch` with session cookies + CSRF | `frontend/src/lib/api.ts` | `frontend/src/admin/services/adminApi.ts` |
| **Backend** | Django + Django REST Framework (`backend/config/urls.py`) | `/api/v1/*` (`core`, `ai_assistant`, `reminders`, `products`, `notifications`, etc.) | `/api/v1/admin/*` (`platform_admin` app) |
| **Database** | PostgreSQL (`backend/config/settings.py`) | Reads/writes `Organization`, `Invoice`, `Customer`, `AIRun`, `ReminderJob`, etc. | Reads/writes `PlatformSettings`, `Organization`, `AuditLog`, etc. |
| **Background Jobs** | Celery + `django-celery-beat` + Redis | Runs scheduled reminder jobs & email dispatch | Controls global/org flags that Celery checks before running |

---

## 2. How Both Projects Are Connected

Because both portals live in the same repository and talk to the same Django backend and PostgreSQL database:

1. **Same Backend:** Both frontends run on `http://localhost:5173` during development (`frontend/vite.config.ts`) and proxy all `/api` requests to the Django server at `http://127.0.0.1:8000`.
2. **Same Database:** Both `platform_admin` (Admin backend) and `ai_assistant` / `reminders` / `core` (Main App backend) query the exact same PostgreSQL database (`finpilot`).
3. **Shared Helper Module:** A single shared module, `backend/core/features.py`, provides the feature-flag evaluation functions used by both Admin views and Main App views/Celery tasks.
4. **Separate API Endpoints & Permissions:**
   - Main App endpoints (`/api/v1/assistant/`, `/api/v1/reminders/...`) require `IsAuthenticated` + `HasOrganizationAccess` (tenant membership via `X-Organization-ID`).
   - Admin endpoints (`/api/v1/admin/...`) require `IsAuthenticated` + `IsSuperAdminPermission` (`request.user.is_superuser == True`) or `IsStaffPermission`.
5. **How Changes Propagate:** When a Super Admin toggles a setting in `/admin`, Django writes the new boolean value to PostgreSQL (`PlatformSettings` or `Organization`). The very next time a Main App user (or Celery worker) triggers that feature, Django reads the updated boolean from PostgreSQL and immediately allows or blocks the action.

---

## 3. Complete Project Folder Structure

Below is the verified folder structure of `FinPilotAi-latest`:

```text
FinPilotAi-latest/
├── docker-compose.yml                  # Local PostgreSQL (5432) and Redis (6379) services
├── backend/                            # Unified Django + DRF Backend
│   ├── config/
│   │   ├── settings.py                 # DB, Session/CSRF, DRF, Celery, AI provider config
│   │   ├── urls.py                     # Root URL router mounting all /api/v1/ apps
│   │   └── celery.py                   # Celery app & django-celery-beat scheduler setup
│   ├── core/                           # Multi-tenant core: Orgs, Users, Invoices, Customers, Payments
│   │   ├── models.py                   # Organization (ai_disabled, reminders_disabled), Membership, AuditLog, etc.
│   │   ├── features.py                 # Shared feature flag helpers (Global AND Org evaluation)
│   │   ├── permissions.py              # HasOrganizationAccess, IsFinanceRole, IsOwner
│   │   ├── views.py                    # Auth (csrf, login, logout, me) & core CRUD ViewSets
│   │   ├── urls.py                     # /api/v1/auth/*, /api/v1/organizations/*, etc.
│   │   └── migrations/
│   │       ├── 0007_organization_ai_disabled.py
│   │       └── 0009_organization_reminders_disabled.py
│   ├── platform_admin/                 # Super Admin Backend App
│   │   ├── models.py                   # PlatformSettings singleton (pk=1)
│   │   ├── permissions.py              # IsSuperAdminPermission (is_superuser=True)
│   │   ├── urls.py                     # /api/v1/admin/* routes
│   │   ├── views/
│   │   │   ├── __init__.py             # org_ai_toggle, org_features_update, platform_settings_view, ai_monitoring, reminders
│   │   │   └── auth_views.py           # admin_me, admin_logout
│   │   └── migrations/
│   │       └── 0001_initial.py         # Creates PlatformSettings table
│   ├── ai_assistant/                   # Gemini / OpenAI / Grok AI Assistant App
│   │   ├── models.py                   # AIRun metadata log (no prompt/answer text stored)
│   │   ├── views.py                    # ask_assistant (POST /api/v1/assistant/) + LLM function calling loop
│   │   ├── tools.py                    # Read-only DB query tools called by the LLM
│   │   └── urls.py                     # /api/v1/assistant/
│   ├── reminders/                      # Automated Payment Reminders App
│   │   ├── models.py                   # ReminderSchedule, ReminderStep, ReminderJob, ReminderTemplate, ReminderPolicy
│   │   ├── permissions.py              # HasRemindersAccess (checks global + org reminders flags)
│   │   ├── views.py & schedule_views.py# DRF ViewSets for schedules, steps, jobs, templates
│   │   ├── schedule_tasks.py           # Celery Beat hourly task: schedule_step_reminders
│   │   ├── dispatch_tasks.py           # Celery task: dispatch_due_reminders (sends emails)
│   │   ├── tasks.py                    # Legacy policy-based schedule_reminders task
│   │   └── urls.py                     # /api/v1/reminders/*
│   ├── notifications/                  # In-app notifications
│   ├── products/                       # Products & GST rates
│   ├── subscriptions/                  # Plans & Subscriptions
│   ├── imports_app/, exports/, forecast/, reconciliation/, messaging/
│
└── frontend/                           # Unified React 19 + TypeScript + Vite Frontend
    ├── vite.config.ts                  # Dev server on :5173, proxies /api -> http://127.0.0.1:8000
    ├── package.json
    └── src/
        ├── main.tsx                    # React root mounting <AppRouter />
        ├── app/
        │   └── AppRouter.tsx           # Splits "/" (Main <App />) vs "/admin/*" (<AdminPortal />)
        ├── App.tsx                     # Main Application UI (Overview, Invoices, Reminders, AI Assistant, etc.)
        ├── lib/
        │   └── api.ts                  # Main App API client (CSRF, X-Organization-ID, ApiError)
        ├── components/
        │   └── MarkdownAnswer.tsx      # Renders AI Assistant markdown responses
        └── admin/                      # Admin Project UI
            ├── services/
            │   └── adminApi.ts         # Admin API client (/api/v1/admin/*)
            ├── hooks/
            │   └── useAdminAuth.ts     # Calls /api/v1/admin/me/ to verify super_admin session
            ├── layouts/
            │   └── AdminLayout.tsx     # Admin sidebar, header, breadcrumb shell
            └── pages/
                ├── Settings.tsx        # Global AI & Global Reminders switches
                ├── OrganizationDetail.tsx # Per-org AI & Reminders switches + Effective Access badges
                ├── AIMonitoring.tsx    # AI telemetry + per-org AI toggle
                ├── Reminders.tsx       # Reminders telemetry + global & per-org reminder toggles
                └── Dashboard.tsx, Organizations.tsx, Users.tsx, AuditLogs.tsx, etc.
```

---

## 4. Complete Frontend-to-Backend Request Lifecycle

Every API call in FinPilot AI follows this 18-step lifecycle (illustrated here with a **Global AI Assistant Disable** action from the Admin Dashboard):

1. **Frontend Page:** Super Admin opens `/admin/settings` rendered by `Settings` in `frontend/src/admin/pages/Settings.tsx`.
2. **Component Click:** Admin clicks the `"Disable AI Engine"` `<AdminButton>` (`Settings.tsx` lines 156–168), which sets `pendingSwitch` state to open `AdminConfirmDialog`.
3. **Handler Function:** Confirming the dialog executes `handleConfirmSwitch(reason)` (`Settings.tsx` lines 41–64).
4. **API Service Call:** `handleConfirmSwitch` calls `adminApi.updateGlobalSettings({ globalAiEnabled: false, reason })` in `frontend/src/admin/services/adminApi.ts` (lines 388–392).
5. **HTTP Method:** `PATCH`.
6. **Endpoint:** `/api/v1/admin/settings/` (proxied by Vite from `localhost:5173` to `127.0.0.1:8000`).
7. **Request Payload:** JSON body `{"globalAiEnabled": false, "reason": "..."}`.
8. **Auth & Security Headers:** `request()` in `adminApi.ts` (lines 35–42) first calls `ensureCsrf()` (`GET /api/v1/auth/csrf/`), then sends `credentials: 'include'` (attaching the `sessionid` HTTP-only cookie) and `'X-CSRFToken'` read from the `csrftoken` cookie.
9. **Backend Entry:** Django receives the request at `127.0.0.1:8000/api/v1/admin/settings/`.
10. **URL Routing:** `backend/config/urls.py` (`path("api/v1/", include("platform_admin.urls"))`) delegates to `backend/platform_admin/urls.py` (`path("admin/settings/", platform_settings_view)`).
11. **Backend View:** `platform_settings_view(request)` in `backend/platform_admin/views/__init__.py` (lines 406–460) runs after DRF checks `IsAuthenticated` and `IsSuperAdminPermission` (`request.user.is_superuser`).
12. **Validation:** `platform_settings_view` validates types using `field_map` (e.g., verifying `isinstance(val, bool)` for `globalAiEnabled`, returning HTTP `400` if invalid).
13. **Business Logic:** Updates `PlatformSettings` singleton (`pk=1`), records `ps.updated_by = request.user`, and creates an `AuditLog` entry (`action="platform.settings_updated"`).
14. **Database Update:** `ps.save()` executes a SQL `UPDATE` on the `platform_admin_platformsettings` table in PostgreSQL.
15. **Backend Response:** Returns HTTP `200 OK` with `ps.to_dict()` JSON (`{"globalAiEnabled": false, ...}`).
16. **Frontend Response Handling:** `adminApi.updateGlobalSettings` parses the JSON and returns the updated `PlatformSettingsState` object to `Settings.tsx`.
17. **UI Update:** `setSettings(updated)` updates React state, switching the badge from `Operational` to `Halted` and showing a success toast.
18. **Error Handling:** If the backend returns non-2xx (e.g., `401`, `403`, `400`, `500`), `adminApi.ts` throws `AdminApiError(message, status, role)`, which `Settings.tsx` catches and renders in the `errorMsg` alert banner.

---

## 5. Admin-to-Main Feature Control Flows (Deep Dive)

### 5.1 Global AI Assistant ON/OFF

#### Step A – Admin Frontend
- **Location:** `frontend/src/admin/pages/Settings.tsx` (route `/admin/settings`).
- **Component & State:** `Settings()` holds `const [settings, setSettings] = useState<PlatformSettingsState>(MOCK_SETTINGS)` loaded on mount via `adminApi.getGlobalSettings()`.
- **Button & Label:**
  ```tsx
  // frontend/src/admin/pages/Settings.tsx (lines 156-168)
  <AdminButton
    variant={settings.globalAiEnabled ? 'danger' : 'primary'}
    size="sm"
    onClick={() =>
      setPendingSwitch({
        key: 'globalAiEnabled',
        label: 'Global AI Assistant',
        currentValue: settings.globalAiEnabled,
      })
    }
  >
    {settings.globalAiEnabled ? 'Disable AI Engine' : 'Enable AI Engine'}
  </AdminButton>
  ```
- **Execution:** Clicking the button opens `AdminConfirmDialog`. Confirming calls `handleConfirmSwitch(reason)`, which invokes `adminApi.updateGlobalSettings({ globalAiEnabled: !currentValue, reason })`.

#### Step B – API Communication
- **Service:** `frontend/src/admin/services/adminApi.ts` (`updateGlobalSettings`, lines 388–392).
- **Method & Endpoint:** `PATCH /api/v1/admin/settings/`
- **Payload:** `{"globalAiEnabled": false, "reason": "Maintenance"}`
- **Auth:** `credentials: 'include'` (Django `sessionid` cookie) + `X-CSRFToken` header.

#### Step C – Backend Processing
- **URL:** `backend/platform_admin/urls.py` line 41: `path("admin/settings/", platform_settings_view)`.
- **Permission Check:** `@permission_classes([permissions.IsAuthenticated, IsSuperAdminPermission])` (`backend/platform_admin/permissions.py` lines 7–17 checks `request.user.is_superuser`).
- **View:** `platform_settings_view` in `backend/platform_admin/views/__init__.py` lines 408–455:
  ```python
  ps = PlatformSettings.get_solo()
  # Maps "globalAiEnabled" -> ("global_ai_enabled", bool)
  if getattr(ps, model_field) != val:
      setattr(ps, model_field, val)
      changed.append(f"{api_key}={val}")
  if changed:
      ps.updated_by = request.user
      ps.save()
  ```
  It also writes an `AuditLog` record with `action="platform.settings_updated"`.

#### Step D – Database
- **Table & Model:** `PlatformSettings` (`backend/platform_admin/models.py` lines 5–40), table `platform_admin_platformsettings`.
- **Singleton Pattern:** `id` is `PositiveSmallIntegerField(primary_key=True, default=1, editable=False)` and `save()` forces `self.pk = 1`. `PlatformSettings.get_solo()` runs `cls.objects.get_or_create(pk=1)`.
- **Field:** `global_ai_enabled = models.BooleanField(default=True)`.
- **Existing Organizations:** Do not need individual rows updated because global flags are checked dynamically via `get_global_feature_flags()`.

#### Step E – Main Application
- **How Main App Knows:** The Main App frontend (`frontend/src/App.tsx`) **does not** pre-fetch `globalAiEnabled` on page load. The `"AI Assistant"` navigation item remains visible in the sidebar.
- **Backend Enforcement:** When a user submits a question, `ask_assistant` (`backend/ai_assistant/views.py` lines 578–601) calls `get_global_feature_flags()` from `backend/core/features.py`:
  ```python
  from core.features import get_global_feature_flags
  global_ai_enabled, _ = get_global_feature_flags()
  if not global_ai_enabled:
      AIRun.objects.create(..., status=AIRun.Status.PERMISSION_DENIED, error_category="global_ai_disabled")
      return Response(
          {
              "error": "AI Assistant is currently disabled globally by the platform administrator.",
              "error_type": "service_unavailable",
              "request_id": request_id,
          },
          status=status.HTTP_503_SERVICE_UNAVAILABLE,
      )
  ```
- **Frontend Behavior:** `askAI()` in `frontend/src/App.tsx` (lines 3737–3763) catches the `ApiError` and displays `"AI Assistant is currently disabled globally by the platform administrator."` in the `.ai-error-banner`.
- **Can Someone Bypass Frontend?** **No.** Even if someone calls `POST /api/v1/assistant/` directly via `curl` or Postman, `ask_assistant` checks PostgreSQL on every request and returns **HTTP 503**.

#### Step F – Final Result Matrix (AI Assistant)
| Global AI (`PlatformSettings.global_ai_enabled`) | Org AI (`not org.ai_disabled`) | Effective Result in Main App | HTTP Status & Error |
|---|---|---|---|
| `True` (Enabled) | `True` (`ai_disabled=False`) | **AI Available** — Gemini answers questions | `200 OK` |
| `False` (Disabled) | `True` (`ai_disabled=False`) | **AI Blocked** — Global switch overrides org setting | `503 Service Unavailable` |
| `False` (Disabled) | `False` (`ai_disabled=True`) | **AI Blocked** — Global check runs first | `503 Service Unavailable` |
| `True` (Enabled) | `False` (`ai_disabled=True`) | **AI Blocked** — Org restriction applies | `403 Forbidden` |

---

### 5.2 Organization-Level AI Assistant ON/OFF

There are **two** places in the Admin UI to toggle an individual organization's AI Assistant:

1. **Organization Detail Page (`frontend/src/admin/pages/OrganizationDetail.tsx`, lines 459–508):**
   - Reads `org.features?.orgAiEnabled` (populated by `evaluate_org_features(o)` in `GET /api/v1/admin/orgs/<uuid:org_id>/`).
   - Clicking `"Disable AI"` / `"Enable AI"` calls `handleFeatureToggleClick` -> `applyFeatureUpdate` -> `adminApi.updateOrgFeatures(org.id, { aiEnabled: targetEnabled, reason })`.
   - Sends `PATCH /api/v1/admin/orgs/<uuid:org_id>/features/` -> `org_features_update` (`backend/platform_admin/views/__init__.py` lines 345–403).
   - Updates `o.ai_disabled = not ai_enabled`, saves `o.save(update_fields=["ai_disabled", "updated_at"])`, logs `AuditLog`, and returns `evaluate_org_features(o)`.
2. **AI Monitoring Page (`frontend/src/admin/pages/AIMonitoring.tsx`, lines 51–66 & 196–209):**
   - Clicking `"Disable AI"` / `"Enable AI"` in an organization's row menu calls `handleToggleOrgAi` -> `adminApi.toggleOrgAI(id)`.
   - Sends `POST /api/v1/admin/orgs/<uuid:org_id>/ai-toggle/` -> `org_ai_toggle` (`backend/platform_admin/views/__init__.py` lines 319–342), which flips `o.ai_disabled = not o.ai_disabled`.

- **Database Field:** `Organization.ai_disabled = models.BooleanField(default=False)` (`backend/core/models.py` line 32, added in `core/migrations/0007_organization_ai_disabled.py`).
- **Main App Enforcement:** In `ask_assistant` (`backend/ai_assistant/views.py` lines 603–624), after confirming `global_ai_enabled` is `True`, it checks `if getattr(org, "ai_disabled", False):` -> logs `AIRun` (`error_category="organization_ai_disabled"`) and returns **HTTP 403 Forbidden** with `"AI Assistant access has been disabled for this organization. Please contact your platform administrator."`.

---

### 5.3 Global Reminders ON/OFF

There are **two** Admin UI endpoints that control `PlatformSettings.global_reminders_enabled`:

1. **Admin Settings Page (`frontend/src/admin/pages/Settings.tsx`):**
   - Switch `"Automatic Payment Recovery Sequences"` (`settings.automaticRemindersEnabled`) calls `PATCH /api/v1/admin/settings/` with `{"automaticRemindersEnabled": false, "reason": "..."}`.
2. **Admin Reminders Page (`frontend/src/admin/pages/Reminders.tsx`, lines 162–179):**
   - Clicking the global pause/resume button calls `handleToggleAuto(reason)` -> `adminApi.toggleAutoReminders(reason)` -> `POST /api/v1/admin/reminders/toggle-auto/`.
   - Handled by `reminder_toggle_auto` (`backend/platform_admin/views/__init__.py` lines 1039–1064), which flips `ps.global_reminders_enabled = not ps.global_reminders_enabled` and logs `AuditLog(action="reminders.global_toggle")`.

- **Main App API Enforcement (`backend/reminders/permissions.py`):**
  Unlike AI Assistant (which checks flags inside the view function), Reminders uses a **DRF Permission Class** `HasRemindersAccess` on all Reminders ViewSets (`ReminderTemplateViewSet`, `ReminderPolicyViewSet`, `ReminderJobViewSet`, `ReminderScheduleViewSet`, `ReminderStepViewSet`, `EnhancedReminderJobViewSet`, and `seed_default_reminder_setup`):
  ```python
  # backend/reminders/permissions.py (lines 24-38)
  def has_permission(self, request, view):
      membership = getattr(request, "membership", None)
      if not membership:
          return False

      _, global_reminders = get_global_feature_flags()
      if not global_reminders:
          raise RemindersGloballyDisabled()  # HTTP 503

      if getattr(membership.organization, "reminders_disabled", False):
          raise PermissionDenied(
              "Reminders access has been disabled for this organization. Please contact your platform administrator."
          )  # HTTP 403
      return True
  ```
- **Background Celery Enforcement:**
  - `schedule_step_reminders` (`backend/reminders/schedule_tasks.py` lines 225–229): checks `global_reminders_enabled`; if `False`, logs and returns `{"scheduled": 0, "blocked": 0, "skipped_global": True}`.
  - `schedule_reminders` (`backend/reminders/tasks.py` lines 34–38): same check, skips run if `False`.
  - `dispatch_due_reminders` (`backend/reminders/dispatch_tasks.py` lines 63–67): if `False`, marks the `ReminderJob` as `status = ReminderJob.Status.BLOCKED` with `block_reason = "Reminders are globally disabled by the platform administrator."`.

---

### 5.4 Organization-Level Reminders ON/OFF

1. **Organization Detail Page (`frontend/src/admin/pages/OrganizationDetail.tsx`, lines 511–562):**
   - Calls `adminApi.updateOrgFeatures(org.id, { remindersEnabled: targetEnabled, reason })` -> `PATCH /api/v1/admin/orgs/<uuid:org_id>/features/`.
2. **Admin Reminders Page (`frontend/src/admin/pages/Reminders.tsx`, lines 182–201):**
   - Calls `adminApi.toggleOrgReminders(id, nextAction, reason)` -> `POST /api/v1/admin/reminders/orgs/<uuid:org_id>/toggle/`.
   - Handled by `reminder_toggle_org` (`backend/platform_admin/views/__init__.py` lines 1067–1105), which sets `org.reminders_disabled = True` (`pause`) or `False` (`resume`).

- **Database Field:** `Organization.reminders_disabled = models.BooleanField(default=False)` (`backend/core/models.py` line 33, added in `core/migrations/0009_organization_reminders_disabled.py`).
- **Main App Enforcement:**
  - **API:** `HasRemindersAccess` raises `PermissionDenied` (**HTTP 403**) on all `/api/v1/reminders/*` endpoints.
  - **Celery Scheduling:** `schedule_step_reminders` filters `Organization.objects.filter(reminders_disabled=False, ...)` (`schedule_tasks.py` line 233), and `reschedule_invoice_reminders` calls `is_reminders_enabled_for_org(invoice.organization)` (`schedule_tasks.py` lines 103–105).
  - **Celery Dispatch:** `dispatch_due_reminders` checks `if getattr(org, "reminders_disabled", False):` (`dispatch_tasks.py` lines 68–70) and blocks the job with `"Reminders have been disabled for this organization."`.

---

### 5.5 Known UI/Backend Discrepancy Found in Code

During this read-only investigation, the following incomplete wiring was observed in `AIMonitoring`:
- In `frontend/src/admin/pages/AIMonitoring.tsx` (lines 39–49), `handleToggleKillSwitch` only updates local React state (`setData((prev) => ({ ...prev, globalKillSwitchActive: newState }))`) and **does not** call `adminApi.updateGlobalSettings`.
- In `backend/platform_admin/views/__init__.py` (line 829), `ai_monitoring` returns `"globalKillSwitchActive": False` hardcoded rather than reading `PlatformSettings.get_solo().global_ai_enabled`.
- **Actual working Global AI switch:** Use **Admin Settings** (`frontend/src/admin/pages/Settings.tsx`), which calls `PATCH /api/v1/admin/settings/` and persists `PlatformSettings.global_ai_enabled` in PostgreSQL.

---

## 6. Global & Organization-Level Feature Evaluation Logic

The exact formula verified in `backend/core/features.py` (lines 1–41) is:

$$\text{Effective Feature Access} = \text{Global Feature Enabled} \land \text{Organization Feature Enabled}$$

```python
# backend/core/features.py
def get_global_feature_flags() -> tuple[bool, bool]:
    """Return (global_ai_enabled, global_reminders_enabled) from PlatformSettings."""
    from platform_admin.models import PlatformSettings

    ps = PlatformSettings.get_solo()
    return bool(ps.global_ai_enabled), bool(ps.global_reminders_enabled)


def evaluate_org_features(org) -> dict:
    """Return global, org-level, and effective feature access flags for an organization."""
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

- **How Organization IDs Are Identified:** Main App API requests send the active organization UUID in the `X-Organization-ID` HTTP header (or `?organization=` query param). `HasOrganizationAccess` (`backend/core/permissions.py` lines 12–36) queries `Membership.objects.select_related("organization").filter(user=request.user, organization_id=org_id, active=True).first()` and attaches `request.membership`.
- **When an Organization Is Missing or User Is Not a Member:** `HasOrganizationAccess` returns `False`, causing DRF to reject the request with **HTTP 403 Forbidden** before any view or feature logic runs.
- **Default Values:** `PlatformSettings` defaults `global_ai_enabled=True` and `global_reminders_enabled=True`. `Organization` defaults `ai_disabled=False` and `reminders_disabled=False`. Thus, new organizations have both features enabled by default unless globally disabled.

---

## 7. Main Application Feature Execution Flows

### 7.1 Gemini AI Assistant Execution Flow

1. **User Opens AI Assistant:** In `frontend/src/App.tsx`, user clicks `'AI Assistant'` in the sidebar (`page === 'AI Assistant'`, line 4320).
2. **User Submits Question:** Typing into `.ai-input` and submitting the form triggers `askAI(e)` (`App.tsx` lines 3737–3763).
3. **Frontend API Call:** `askAI` calls `api.ask(org.id, question, sessionId)` (`frontend/src/lib/api.ts` lines 472–475), sending `POST /api/v1/assistant/` with `X-Organization-ID: <org.id>`, `X-CSRFToken`, `credentials: 'include'`, and body `{"question": "...", "session_id": "..."}`.
4. **Backend Auth & Org Check:** `ask_assistant` (`backend/ai_assistant/views.py` line 546) runs `[permissions.IsAuthenticated, HasOrganizationAccess]`, verifying the session user and their active `Membership` in `org`.
5. **Input Validation:** Checks `question` is non-empty and `<= 2000` characters (`400 Bad Request` otherwise).
6. **Feature Availability Checks:**
   - Checks `get_global_feature_flags()` -> if `not global_ai_enabled`, logs `AIRun` (`PERMISSION_DENIED`) and returns **HTTP 503**.
   - Checks `getattr(org, "ai_disabled", False)` -> if `True`, logs `AIRun` (`PERMISSION_DENIED`) and returns **HTTP 403**.
7. **Provider Selection:** Reads `settings.AI_PROVIDER` (`backend/config/settings.py` lines 171–178). When `AI_PROVIDER == 'gemini'`, uses `GEMINI_API_KEY`, `GEMINI_BASE_URL` (`https://generativelanguage.googleapis.com/v1beta/openai/`), and `GEMINI_MODEL` (`gemini-2.0-flash`).
8. **LLM Function Calling Loop:** `_execute_with_function_calling(...)` (`backend/ai_assistant/views.py` lines 380–480) sends the question + `TOOL_SCHEMAS` to Gemini. If Gemini requests tool calls (e.g., `get_receivables_summary`, `get_top_overdue_customers`, `get_invoice_details` from `backend/ai_assistant/tools.py`), the backend executes those read-only, org-scoped ORM queries and feeds the results back to Gemini until Gemini produces a final answer.
9. **Audit & Response:** Logs a metadata-only `AIRun` record (`status=SUCCESS`, token counts, tool names — never storing prompt/answer text) and returns `200 OK` with `{"answer": "...", "basis": {...}}`.
10. **Frontend Display:** `askAI` calls `setAnswer(r.answer)`, rendered via `<MarkdownAnswer text={answer} />`.
11. **If Admin Disables AI Mid-Session:** Because the Main App checks PostgreSQL on every `POST /api/v1/assistant/` request, any subsequent question immediately fails with `503` (global) or `403` (org) and displays `.ai-error-banner`.

### 7.2 Automated Reminders Execution Flow

1. **Configuration (Main App):** Users with `HasOrganizationAccess` and `HasRemindersAccess` configure `ReminderSchedule`, `ReminderStep`, and `ReminderTemplate` via `/api/v1/reminders/schedules/`, `/api/v1/reminders/steps/`, and `/api/v1/reminders/templates/`.
2. **Hourly Scheduling (Celery Beat):** `django-celery-beat` triggers `schedule_step_reminders` (`backend/reminders/schedule_tasks.py` line 210).
   - Checks `get_global_feature_flags()` -> skips entire run if `global_reminders_enabled` is `False`.
   - Filters `Organization.objects.filter(reminders_disabled=False, ...)` -> skips orgs with `reminders_disabled=True`.
   - Matches issued, unpaid invoices against step trigger dates (`due_date + offset_from_due` or `invoice_date + offset_from_issue`) and creates `ReminderJob` rows (`proposed` or `scheduled`).
3. **Approval (Optional):** If a step requires approval, a `Notification` (`reminder_approval`) is created; a finance manager approves via `POST /api/v1/reminders/jobs-v2/<id>/approve/` (guarded by `HasRemindersAccess`).
4. **Dispatch (`dispatch_due_reminders`):** `backend/reminders/dispatch_tasks.py` checks invoice balance, `global_reminders_enabled`, `org.reminders_disabled`, schedule/step enabled flags, and customer opt-out. If globally or org-disabled, it marks the job `BLOCKED` and logs an `AuditLog`; otherwise it renders the email and sends it, marking the job `DISPATCHED`.

---

## 8. API Reference Documentation

| API Name | Method | Endpoint | Frontend File | Backend File | Auth | Permission | Request Data | Response | DB Impact |
|---|---|---|---|---|---|---|---|---|---|
| Get CSRF Cookie | `GET` | `/api/v1/auth/csrf/` | `lib/api.ts`, `adminApi.ts` | `core/views.py` (`csrf`) | No | `AllowAny` | None | `{"detail": "CSRF cookie set"}` | None |
| User / Admin Login | `POST` | `/api/v1/auth/login/` | `App.tsx`, `adminApi.ts` | `core/views.py` (`sign_in`) | No | `AllowAny` | `{"username": str, "password": str}` | `{"detail": "Signed in"}` | Creates session + `AuditLog` |
| Current User & Orgs | `GET` | `/api/v1/auth/me/` | `lib/api.ts` (`me`) | `core/views.py` (`me`) | Yes | `IsAuthenticated` | None | `{"id", "email", "full_name", "organizations": [...]}` | Reads `Membership`, `Organization` |
| Admin Profile Check | `GET` | `/api/v1/admin/me/` | `useAdminAuth.ts` | `platform_admin/views/auth_views.py` (`admin_me`) | Yes | `IsAuthenticated` + `is_staff`/`is_superuser` | None | `{"id", "email", "full_name", "role", "is_staff", "is_superuser"}` | Reads `User` |
| Get Global Settings | `GET` | `/api/v1/admin/settings/` | `adminApi.ts` (`getGlobalSettings`) | `platform_admin/views/__init__.py` (`platform_settings_view`) | Yes | `IsSuperAdminPermission` | None | `PlatformSettings.to_dict()` | Reads/creates `PlatformSettings` (`pk=1`) |
| Update Global Settings | `PATCH` | `/api/v1/admin/settings/` | `adminApi.ts` (`updateGlobalSettings`) | `platform_admin/views/__init__.py` (`platform_settings_view`) | Yes | `IsSuperAdminPermission` | `{"globalAiEnabled"?: bool, "automaticRemindersEnabled"?: bool, "reason"?: str, ...}` | Updated `PlatformSettings.to_dict()` | Updates `PlatformSettings` + `AuditLog` |
| Update Org Features | `PATCH` | `/api/v1/admin/orgs/<uuid:org_id>/features/` | `adminApi.ts` (`updateOrgFeatures`) | `platform_admin/views/__init__.py` (`org_features_update`) | Yes | `IsSuperAdminPermission` | `{"aiEnabled"?: bool, "remindersEnabled"?: bool, "reason"?: str}` | `{"organizationId", "features", "detail"}` | Updates `Organization` + `AuditLog` |
| Toggle Org AI | `POST` | `/api/v1/admin/orgs/<uuid:org_id>/ai-toggle/` | `adminApi.ts` (`toggleOrgAI`) | `platform_admin/views/__init__.py` (`org_ai_toggle`) | Yes | `IsSuperAdminPermission` | `{}` | `{"ai_disabled": bool, "features": {...}}` | Flips `Organization.ai_disabled` + `AuditLog` |
| Toggle Global Reminders | `POST` | `/api/v1/admin/reminders/toggle-auto/` | `adminApi.ts` (`toggleAutoReminders`) | `platform_admin/views/__init__.py` (`reminder_toggle_auto`) | Yes | `IsSuperAdminPermission` | `{"reason"?: str}` | `{"automaticRemindersActive": bool, "detail": str}` | Flips `PlatformSettings.global_reminders_enabled` + `AuditLog` |
| Toggle Org Reminders | `POST` | `/api/v1/admin/reminders/orgs/<uuid:org_id>/toggle/` | `adminApi.ts` (`toggleOrgReminders`) | `platform_admin/views/__init__.py` (`reminder_toggle_org`) | Yes | `IsSuperAdminPermission` | `{"action": "pause"\|"resume", "reason"?: str}` | `{"status": "paused"\|"active", "detail": str}` | Updates `Organization.reminders_disabled` + `AuditLog` |
| AI Assistant Query | `POST` | `/api/v1/assistant/` | `lib/api.ts` (`ask`) | `ai_assistant/views.py` (`ask_assistant`) | Yes | `HasOrganizationAccess` | `{"question": str, "session_id"?: str}` | `{"answer": str, "basis": {...}}` (or `503`/`403`) | Reads org data + creates `AIRun` |
| Reminders Schedules/Jobs | `GET`/`POST`/`PATCH` | `/api/v1/reminders/schedules/`, `/api/v1/reminders/jobs-v2/` | `lib/api.ts` | `reminders/schedule_views.py` | Yes | `HasOrganizationAccess` + `HasRemindersAccess` | Schedule/job JSON | Paginated list or object (or `503`/`403`) | Reads/writes `ReminderSchedule`, `ReminderJob` |
| List/Manage Orgs (Admin) | `GET`/`PATCH` | `/api/v1/admin/orgs/`, `/api/v1/admin/orgs/<uuid:org_id>/` | `adminApi.ts` | `platform_admin/views/__init__.py` (`org_list`, `org_detail`) | Yes | `IsStaffPermission` / `IsSuperAdminPermission` | Org fields | Org list or detail with `features` | Reads/updates `Organization` |
| List/Update Users (Admin) | `GET`/`PATCH`/`POST` | `/api/v1/admin/users/`, `/api/v1/admin/users/<int:user_id>/toggle-status/` | `adminApi.ts` | `platform_admin/views/__init__.py` | Yes | `IsStaffPermission` / `IsSuperAdminPermission` | User fields / `action` | User list or status | Reads/updates `User` |

---

## 9. Architecture & Sequence Diagrams (Mermaid)

### 9.1 Overall System Architecture
```mermaid
flowchart LR
    subgraph Browser["Browser (localhost:5173)"]
        MainUI["Main App UI (/)"]
        AdminUI["Admin Portal (/admin/*)"]
    end

    subgraph Backend["Django + DRF Backend (127.0.0.1:8000)"]
        Router["config/urls.py (/api/v1/)"]
        Core["core (Auth, Orgs, features.py)"]
        PAdmin["platform_admin (/api/v1/admin/*)"]
        AI["ai_assistant (/api/v1/assistant/)"]
        Rem["reminders (/api/v1/reminders/*)"]
    end

    subgraph Workers["Async Workers"]
        Celery["Celery Worker & Beat"]
    end

    subgraph Data["Shared Data Layer"]
        PG[("PostgreSQL (finpilot)")]
        Redis[("Redis (:6379)")]
        Gemini["Google Gemini API"]
    end

    MainUI -->|fetch + Session/CSRF + X-Organization-ID| Router
    AdminUI -->|fetch + Session/CSRF| Router
    Router --> Core
    Router --> PAdmin
    Router --> AI
    Router --> Rem
    PAdmin --> PG
    Core --> PG
    AI --> PG
    AI --> Gemini
    Rem --> PG
    Celery --> Redis
    Celery --> PG
```

### 9.2 Global AI ON/OFF & Main App Enforcement Sequence
```mermaid
sequenceDiagram
    actor Admin as Super Admin
    participant AUI as Admin UI (Settings.tsx)
    participant API as Django Backend (platform_admin)
    participant DB as PostgreSQL (PlatformSettings)
    actor User as Main App User
    participant MUI as Main App UI (App.tsx)
    participant AIView as AI View (ai_assistant/views.py)

    Admin->>AUI: Click "Disable AI Engine" & Confirm
    AUI->>API: PATCH /api/v1/admin/settings/ {globalAiEnabled: false}
    API->>API: Verify IsAuthenticated + IsSuperAdminPermission
    API->>DB: UPDATE platform_admin_platformsettings SET global_ai_enabled=false WHERE id=1
    DB-->>API: Saved
    API-->>AUI: 200 OK {globalAiEnabled: false, ...}
    AUI-->>Admin: Show "Halted" badge

    User->>MUI: Submit question in AI Assistant
    MUI->>AIView: POST /api/v1/assistant/ (X-Organization-ID)
    AIView->>AIView: Verify IsAuthenticated + HasOrganizationAccess
    AIView->>DB: get_global_feature_flags() -> read PlatformSettings (pk=1)
    DB-->>AIView: global_ai_enabled = False
    AIView->>DB: INSERT INTO ai_assistant_airun (status='permission_denied')
    AIView-->>MUI: 503 Service Unavailable {"error": "AI Assistant is currently disabled globally..."}
    MUI-->>User: Display error banner
```

### 9.3 Organization-Level AI & Feature Evaluation Sequence
```mermaid
sequenceDiagram
    actor Admin as Super Admin
    participant OrgUI as OrganizationDetail.tsx
    participant API as org_features_update
    participant DB as PostgreSQL (Organization)
    participant AIView as ask_assistant

    Admin->>OrgUI: Click "Disable AI" for Org X
    OrgUI->>API: PATCH /api/v1/admin/orgs/{org_id}/features/ {aiEnabled: false}
    API->>DB: UPDATE core_organization SET ai_disabled=true WHERE id={org_id}
    API->>DB: INSERT INTO core_auditlog (action='org.ai_disabled')
    API-->>OrgUI: 200 OK {features: {globalAiEnabled, orgAiEnabled: false, effectiveAiEnabled: false}}

    Note over AIView,DB: Later, user in Org X calls POST /api/v1/assistant/
    AIView->>DB: Read PlatformSettings.global_ai_enabled (True)
    AIView->>DB: Check org.ai_disabled (True)
    AIView-->>AIView: effective = True AND False -> False
    AIView-->>OrgUI: (Main App receives 403 Forbidden)
```

### 9.4 Reminders Execution & Feature Check Sequence
```mermaid
sequenceDiagram
    participant Beat as Celery Beat (Hourly)
    participant Task as schedule_step_reminders / dispatch_due_reminders
    participant DB as PostgreSQL
    participant User as Main App User
    participant RView as Reminders ViewSet (HasRemindersAccess)

    Beat->>Task: Trigger scheduled run
    Task->>DB: get_global_feature_flags()
    alt global_reminders_enabled == False
        Task-->>Beat: Skip run / Mark job BLOCKED
    else global_reminders_enabled == True
        Task->>DB: Query Orgs where reminders_disabled=False
        Task->>DB: Create/Dispatch ReminderJob
    end

    User->>RView: GET /api/v1/reminders/schedules/
    RView->>RView: HasOrganizationAccess -> HasRemindersAccess
    RView->>DB: Check global_reminders_enabled AND NOT org.reminders_disabled
    alt Disabled globally
        RView-->>User: 503 Service Unavailable
    else Disabled for org
        RView-->>User: 403 Forbidden
    else Enabled
        RView-->>User: 200 OK (Schedules JSON)
    end
```

### 9.5 Authentication & Authorization Flow
```mermaid
sequenceDiagram
    actor U as User / Super Admin
    participant FE as Frontend (api.ts / adminApi.ts)
    participant Auth as core/views.py & admin/auth_views.py

    FE->>Auth: GET /api/v1/auth/csrf/
    Auth-->>FE: Set csrftoken cookie
    U->>FE: Submit email & password
    FE->>Auth: POST /api/v1/auth/login/ (with X-CSRFToken)
    Auth->>Auth: authenticate() + login()
    Auth-->>FE: 200 OK + Set sessionid cookie (HttpOnly)
    alt Main Application
        FE->>Auth: GET /api/v1/auth/me/
        Auth-->>FE: User + Memberships (Organizations & Roles)
    else Admin Portal
        FE->>Auth: GET /api/v1/admin/me/
        Auth->>Auth: Check is_superuser / is_staff (else 403)
        Auth-->>FE: Admin user profile + role
    end
```

---

## 10. Database Architecture & ER Diagram

### Key Models & Responsibilities
- **`PlatformSettings`** (`backend/platform_admin/models.py`, migration `platform_admin/migrations/0001_initial.py`): Singleton (`id=1`) holding `global_ai_enabled`, `global_reminders_enabled`, `global_email_enabled`, `new_signups_enabled`, `maintenance_mode`, `ai_daily_rate_limit_per_org`, `updated_by` (FK to `User`).
- **`Organization`** (`backend/core/models.py`): Tenant root entity. Holds `ai_disabled` (added in `core/migrations/0007_organization_ai_disabled.py`) and `reminders_disabled` (added in `core/migrations/0009_organization_reminders_disabled.py`).
- **`Membership`** (`backend/core/models.py`): Links `User` to `Organization` with `role` (`owner`, `manager`, `accountant`, `collector`, `viewer`) and `active` flag. Enforces unique `(organization, user)`.
- **`Customer`, `Invoice`, `InvoiceItem`, `Payment`, `PaymentAllocation`** (`backend/core/models.py`): All scoped by `organization` ForeignKey for strict tenant isolation.
- **`AIRun`** (`backend/ai_assistant/models.py`): Metadata-only log (`organization`, `user`, `provider`, `model_identifier`, `status`, `tool_calls`, `error_category`). Never stores prompts or answers.
- **`ReminderSchedule`, `ReminderStep`, `ReminderTemplate`, `ReminderPolicy`, `ReminderJob`** (`backend/reminders/models.py`): Org-scoped reminder automation tables.
- **`AuditLog`** (`backend/core/models.py`): Tracks auth events, org changes, reminder blocks, and admin feature toggles.

### Simplified Entity-Relationship Diagram
```mermaid
erDiagram
    AUTH_USER ||--o{ MEMBERSHIP : "has"
    ORGANIZATION ||--o{ MEMBERSHIP : "has"
    AUTH_USER ||--o{ PLATFORM_SETTINGS : "updates"
    ORGANIZATION ||--o{ CUSTOMER : "owns"
    ORGANIZATION ||--o{ INVOICE : "owns"
    CUSTOMER ||--o{ INVOICE : "billed_to"
    INVOICE ||--o{ INVOICE_ITEM : "contains"
    ORGANIZATION ||--o{ PAYMENT : "owns"
    PAYMENT ||--o{ PAYMENT_ALLOCATION : "allocates"
    INVOICE ||--o{ PAYMENT_ALLOCATION : "receives"
    ORGANIZATION ||--o{ AI_RUN : "logs"
    AUTH_USER ||--o{ AI_RUN : "triggers"
    ORGANIZATION ||--o{ REMINDER_SCHEDULE : "configures"
    REMINDER_SCHEDULE ||--o{ REMINDER_STEP : "has"
    INVOICE ||--o{ REMINDER_JOB : "triggers"
    ORGANIZATION ||--o{ AUDIT_LOG : "records"
```

---

## 11. Authentication, Authorization & Security

1. **Session + CSRF (Not JWT):** `backend/config/settings.py` configures `SessionAuthentication`, `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_AGE = 1800` (30 min sliding expiry via `SESSION_SAVE_EVERY_REQUEST = True`), and `CsrfViewMiddleware`. Every mutating request requires `X-CSRFToken` matching the `csrftoken` cookie.
2. **Role-Based Permissions (Main App):** `HasOrganizationAccess` (`backend/core/permissions.py`) checks `X-Organization-ID` against `Membership(user=request.user, organization_id=org_id, active=True)`. Read-only HTTP methods (`GET`, `HEAD`, `OPTIONS`) are allowed for all active roles; mutating methods require `WRITE_ROLES` (`owner`, `manager`, `accountant`).
3. **Super Admin-Only Operations:** `IsSuperAdminPermission` (`backend/platform_admin/permissions.py`) requires `request.user.is_authenticated and request.user.is_superuser`. Any non-superuser calling `/api/v1/admin/settings/` or `/api/v1/admin/orgs/<id>/features/` receives **HTTP 403 Forbidden**.
4. **UI Hiding vs. Backend Enforcement:**
   - Hiding or disabling a button in React is only a UX convenience—a user can always open DevTools or `curl` and call the API directly.
   - Real security in FinPilot AI is enforced on the Django backend (`IsSuperAdminPermission`, `HasOrganizationAccess`, `HasRemindersAccess`, and the checks inside `ask_assistant`), ensuring unauthorized requests are rejected with `401`, `403`, or `503` even if someone bypasses the frontend.

---

## 12. Error Handling & Debugging Guide

| Symptom / Status | Likely Cause | Where to Inspect |
|---|---|---|
| **Frontend button does nothing** | Modal/confirm state not wired, or JS error | Browser DevTools Console; `Settings.tsx` / `OrganizationDetail.tsx` / `AIMonitoring.tsx` (note `handleToggleKillSwitch` in `AIMonitoring.tsx` is local-only) |
| **400 Bad Request** | Invalid payload type (e.g., non-boolean `globalAiEnabled`, empty/long AI question) | Network tab response `detail`/`error`; `platform_settings_view` / `ask_assistant` |
| **401 Unauthorized** | Missing or expired `sessionid` cookie (`SESSION_COOKIE_AGE = 1800`) | Application -> Cookies in DevTools; `core/views.py` (`sign_in`, `me`); triggers `setUnauthenticatedHandler` in `lib/api.ts` |
| **403 Forbidden** | Missing/invalid CSRF token, user not a member of `X-Organization-ID`, non-superuser calling `/api/v1/admin/*`, or **Org-level AI/Reminders disabled** | Network tab response (`detail` or `error`); `core/permissions.py`, `platform_admin/permissions.py`, `reminders/permissions.py`, `ai_assistant/views.py` |
| **404 Not Found** | Wrong URL path or non-existent `org_id` UUID | `backend/config/urls.py`, `platform_admin/urls.py` |
| **500 Internal Server Error** | Unhandled Python exception or DB/migration mismatch | Django server terminal logs; check `python manage.py migrate` |
| **503 Service Unavailable** | **Global AI or Global Reminders disabled**, or LLM API key missing/invalid | `PlatformSettings` (`pk=1`) in DB; `backend/.env` (`AI_PROVIDER`, `GEMINI_API_KEY`); `ai_assistant/views.py` |
| **DB updated but Main App still shows feature** | Expected behavior in current UI: Main App does not hide the sidebar tab; it blocks on API call | Click/submit in Main App to verify `503`/`403` response from backend |

---

## 13. How to Understand and Explain FinPilot AI to Another Developer

### Core Concepts Using FinPilot AI Examples

- **Frontend:** The React/TypeScript UI running in the user's browser (`frontend/src/App.tsx` for users, `frontend/src/admin/` for Super Admins).
- **Backend:** The Django Python server (`backend/`) that enforces security, runs business logic, and talks to PostgreSQL.
- **API:** The contract of HTTP URLs and JSON formats through which the frontend and backend talk.
- **API Endpoint:** A specific URL path on the backend, such as `PATCH /api/v1/admin/settings/`.
- **HTTP Request:** The message sent from the browser (`fetch`) containing method (`POST`), URL, headers (`X-CSRFToken`, `X-Organization-ID`), cookies (`sessionid`), and JSON body.
- **Request Payload:** The JSON data sent inside the request body, e.g., `{"globalAiEnabled": false}`.
- **Response:** The HTTP status code (`200`, `403`, `503`) and JSON returned by Django, e.g., `{"answer": "..."}`.
- **Serializer:** A DRF class (e.g., `OrganizationSerializer` in `backend/core/serializers.py`) that converts Django models to JSON and validates incoming JSON.
- **Django Model:** A Python class representing a database table, such as `PlatformSettings` (`platform_admin/models.py`) or `Organization` (`core/models.py`).
- **Database:** PostgreSQL (`finpilot`), storing all persistent rows like organizations, invoices, and feature flags.
- **Authentication:** Proving *who* you are—handled by `POST /api/v1/auth/login/` setting an HTTP-only `sessionid` cookie.
- **Authorization:** Checking *what you are allowed to do*—e.g., `IsSuperAdminPermission` checking `is_superuser=True`, or `HasOrganizationAccess` checking your `Membership` role.
- **Middleware:** Code that runs on every request before the view, such as `SessionMiddleware` (loads `request.user`) and `CsrfViewMiddleware` (validates `X-CSRFToken`).
- **Tenant Isolation:** Ensuring Organization A never sees Organization B's data—enforced by requiring `X-Organization-ID` and filtering every query by `organization=request.membership.organization`.
- **Two Frontends, One Backend:** `/admin/*` and `/` are two separate React experiences inside `frontend/src/app/AppRouter.tsx` that both send requests to the same Django server (`127.0.0.1:8000`) and share the same PostgreSQL database.

### Interview-Ready Answer

> **"When a Super Admin clicks Disable AI Assistant in the Admin Dashboard, how does the Gemini AI Assistant become unavailable in the Main FinPilot AI Application?"**
>
> "In FinPilot AI, the Admin Dashboard (`/admin`) and the Main Application (`/`) are both React portals served by the same frontend app and connected to the same Django REST Framework backend and PostgreSQL database.
>
> When the Super Admin clicks **Disable AI Engine** on the Admin Settings page (`Settings.tsx`) and confirms, `adminApi.updateGlobalSettings` sends an authenticated `PATCH /api/v1/admin/settings/` request with `{"globalAiEnabled": false}`, backed by the `sessionid` cookie and `X-CSRFToken` header. On the backend, `platform_settings_view` verifies `IsSuperAdminPermission` (`request.user.is_superuser`), updates the `global_ai_enabled` column to `False` on the singleton `PlatformSettings` row (`pk=1`) in PostgreSQL, and writes an `AuditLog` entry.
>
> In the Main Application, the AI Assistant tab stays visible in the UI, but whenever any user submits a question, `askAI` sends `POST /api/v1/assistant/` with their `X-Organization-ID` header. Before calling Google Gemini, the backend view `ask_assistant` calls `get_global_feature_flags()` from `core/features.py`, which reads `PlatformSettings` from PostgreSQL. Seeing `global_ai_enabled == False`, it immediately logs a `permission_denied` `AIRun` record and returns **HTTP 503 Service Unavailable**. The Main App catches that error and displays the administrator-disabled banner to the user—and because the check happens on the server, it cannot be bypassed by calling the API directly."
