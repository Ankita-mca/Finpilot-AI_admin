"""
Shared feature-control evaluation helpers.

Effective feature access follows:
    Feature Access = Global Setting AND Organization Setting
"""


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


def is_ai_enabled_for_org(org) -> bool:
    """Return True iff global AI is enabled AND org AI is not disabled."""
    global_ai, _ = get_global_feature_flags()
    return global_ai and not getattr(org, "ai_disabled", False)


def is_reminders_enabled_for_org(org) -> bool:
    """Return True iff global reminders are enabled AND org reminders are not disabled."""
    _, global_reminders = get_global_feature_flags()
    return global_reminders and not getattr(org, "reminders_disabled", False)
