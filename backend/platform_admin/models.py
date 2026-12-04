from django.conf import settings
from django.db import models


class PlatformSettings(models.Model):
    """
    Singleton table (pk=1) storing platform-wide feature switches and
    operational configuration managed by Super Admins.
    """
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
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="platform_settings_updates",
    )

    class Meta:
        verbose_name = "Platform Settings"
        verbose_name_plural = "Platform Settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls) -> "PlatformSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def to_dict(self) -> dict:
        return {
            "globalAiEnabled": self.global_ai_enabled,
            "globalEmailEnabled": self.global_email_enabled,
            "automaticRemindersEnabled": self.global_reminders_enabled,
            "newSignupsEnabled": self.new_signups_enabled,
            "maintenanceMode": self.maintenance_mode,
            "maintenanceBannerText": self.maintenance_banner_text,
            "defaultTrialDays": self.default_trial_days,
            "aiDailyRateLimitPerOrg": self.ai_daily_rate_limit_per_org,
            "sessionTimeoutMinutes": self.session_timeout_minutes,
            "updatedAt": self.updated_at.isoformat() if self.updated_at else None,
        }
