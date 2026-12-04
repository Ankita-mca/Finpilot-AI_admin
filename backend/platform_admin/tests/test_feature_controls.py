import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from core.models import Organization, Membership
from core.features import evaluate_org_features
from platform_admin.models import PlatformSettings
from reminders.models import ReminderSchedule

User = get_user_model()


@pytest.mark.django_db
class TestFeatureControls:
    def setup_method(self):
        self.super_admin = User.objects.create_superuser(
            username="superadmin@example.com",
            email="superadmin@example.com",
            password="Password123!",
        )
        self.staff_user = User.objects.create_user(
            username="staff@example.com",
            email="staff@example.com",
            password="Password123!",
            is_staff=True,
            is_superuser=False,
        )
        self.user_a = User.objects.create_user(
            username="ownera@example.com",
            email="ownera@example.com",
            password="Password123!",
        )
        self.user_b = User.objects.create_user(
            username="ownerb@example.com",
            email="ownerb@example.com",
            password="Password123!",
        )
        self.org_a = Organization.objects.create(name="Org Alpha")
        self.org_b = Organization.objects.create(name="Org Beta")
        Membership.objects.create(organization=self.org_a, user=self.user_a, role=Membership.Role.OWNER)
        Membership.objects.create(organization=self.org_b, user=self.user_b, role=Membership.Role.OWNER)

    def test_safe_defaults(self):
        ps = PlatformSettings.get_solo()
        assert ps.global_ai_enabled is True
        assert ps.global_reminders_enabled is True
        assert self.org_a.ai_disabled is False
        assert self.org_a.reminders_disabled is False
        features = evaluate_org_features(self.org_a)
        assert features["effectiveAiEnabled"] is True
        assert features["effectiveRemindersEnabled"] is True

    def test_super_admin_only_permissions(self):
        client = APIClient()

        # Regular user -> 403
        client.force_authenticate(user=self.user_a)
        assert client.get("/api/v1/admin/settings/").status_code == 403
        assert client.patch(
            f"/api/v1/admin/orgs/{self.org_a.id}/features/",
            {"aiEnabled": False},
            format="json",
        ).status_code == 403

        # Non-superuser staff -> 403
        client.force_authenticate(user=self.staff_user)
        assert client.get("/api/v1/admin/settings/").status_code == 403
        assert client.patch(
            f"/api/v1/admin/orgs/{self.org_a.id}/features/",
            {"remindersEnabled": False},
            format="json",
        ).status_code == 403

        # Super Admin -> 200
        client.force_authenticate(user=self.super_admin)
        res = client.get("/api/v1/admin/settings/")
        assert res.status_code == 200
        assert res.data["globalAiEnabled"] is True

        res = client.patch(
            f"/api/v1/admin/orgs/{self.org_a.id}/features/",
            {"aiEnabled": False, "remindersEnabled": False},
            format="json",
        )
        assert res.status_code == 200
        assert res.data["features"]["orgAiEnabled"] is False
        assert res.data["features"]["orgRemindersEnabled"] is False

    def test_ai_access_truth_table_and_global_restore(self):
        client = APIClient()
        client.force_authenticate(user=self.user_a)

        # 1. Global ON + Org ON -> allowed past feature gate (fails validation on empty question, not 403/503)
        res = client.post(
            "/api/v1/assistant/",
            {"question": ""},
            format="json",
            HTTP_X_ORGANIZATION_ID=str(self.org_a.id),
        )
        assert res.status_code == 400

        # 2. Global ON + Org OFF -> 403
        self.org_a.ai_disabled = True
        self.org_a.save()
        res = client.post(
            "/api/v1/assistant/",
            {"question": "What is overdue?"},
            format="json",
            HTTP_X_ORGANIZATION_ID=str(self.org_a.id),
        )
        assert res.status_code == 403

        # Org B is still ON -> tenant isolation preserved
        client.force_authenticate(user=self.user_b)
        res_b = client.post(
            "/api/v1/assistant/",
            {"question": ""},
            format="json",
            HTTP_X_ORGANIZATION_ID=str(self.org_b.id),
        )
        assert res_b.status_code == 400

        # 3. Global OFF + Org ON (Org B) -> 503
        ps = PlatformSettings.get_solo()
        ps.global_ai_enabled = False
        ps.save()
        res_b = client.post(
            "/api/v1/assistant/",
            {"question": "What is overdue?"},
            format="json",
            HTTP_X_ORGANIZATION_ID=str(self.org_b.id),
        )
        assert res_b.status_code == 503

        # 4. Global OFF + Org OFF (Org A) -> 503
        client.force_authenticate(user=self.user_a)
        res_a = client.post(
            "/api/v1/assistant/",
            {"question": "What is overdue?"},
            format="json",
            HTTP_X_ORGANIZATION_ID=str(self.org_a.id),
        )
        assert res_a.status_code == 503

        # 5. Re-enable Global -> Org A stays OFF (403), Org B restored to ON (400 on empty question)
        ps.global_ai_enabled = True
        ps.save()
        res_a = client.post(
            "/api/v1/assistant/",
            {"question": "What is overdue?"},
            format="json",
            HTTP_X_ORGANIZATION_ID=str(self.org_a.id),
        )
        assert res_a.status_code == 403

        client.force_authenticate(user=self.user_b)
        res_b = client.post(
            "/api/v1/assistant/",
            {"question": ""},
            format="json",
            HTTP_X_ORGANIZATION_ID=str(self.org_b.id),
        )
        assert res_b.status_code == 400

    def test_reminders_access_truth_table_and_schedule_preservation(self):
        sched_a = ReminderSchedule.objects.create(
            organization=self.org_a, name="Default A", enabled=True, is_default=True, created_by=self.user_a
        )
        client = APIClient()

        # 1. Global ON + Org ON -> 200
        client.force_authenticate(user=self.user_a)
        res = client.get("/api/v1/reminders/schedules/", HTTP_X_ORGANIZATION_ID=str(self.org_a.id))
        assert res.status_code == 200

        # 2. Disable via Super Admin -> Org A reminders OFF, schedule.enabled preserved!
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.super_admin)
        toggle_res = admin_client.post(
            f"/api/v1/admin/reminders/orgs/{self.org_a.id}/toggle/",
            {"action": "pause"},
            format="json",
        )
        assert toggle_res.status_code == 200
        sched_a.refresh_from_db()
        assert sched_a.enabled is True  # Not overwritten!

        # Org A gets 403, Org B still gets 200
        res_a = client.get("/api/v1/reminders/schedules/", HTTP_X_ORGANIZATION_ID=str(self.org_a.id))
        assert res_a.status_code == 403

        client.force_authenticate(user=self.user_b)
        res_b = client.get("/api/v1/reminders/schedules/", HTTP_X_ORGANIZATION_ID=str(self.org_b.id))
        assert res_b.status_code == 200

        # 3. Global OFF -> Org B gets 503
        ps = PlatformSettings.get_solo()
        ps.global_reminders_enabled = False
        ps.save()
        res_b = client.get("/api/v1/reminders/schedules/", HTTP_X_ORGANIZATION_ID=str(self.org_b.id))
        assert res_b.status_code == 503
        try:
            from reminders.schedule_tasks import schedule_step_reminders
            task_res = schedule_step_reminders()
            assert task_res.get("skipped_global") is True
        except ModuleNotFoundError:
            pass

        # 4. Global ON -> Org B restored to 200, Org A remains 403
        ps.global_reminders_enabled = True
        ps.save()
        res_b = client.get("/api/v1/reminders/schedules/", HTTP_X_ORGANIZATION_ID=str(self.org_b.id))
        assert res_b.status_code == 200

        client.force_authenticate(user=self.user_a)
        res_a = client.get("/api/v1/reminders/schedules/", HTTP_X_ORGANIZATION_ID=str(self.org_a.id))
        assert res_a.status_code == 403
