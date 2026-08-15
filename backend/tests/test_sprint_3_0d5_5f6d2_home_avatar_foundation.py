from pathlib import Path
import sys

import pytest
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import profile_router  # noqa: E402


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


class _FakeWeeklyReports:
    def __init__(self, docs):
        self.docs = [dict(row) for row in docs]

    async def find_one(self, query, projection=None):
        for row in self.docs:
            if all(row.get(k) == v for k, v in query.items()):
                out = dict(row)
                if projection and projection.get("_id") == 0:
                    out.pop("_id", None)
                return out
        return None


class _FakeDb:
    def __init__(self, docs):
        self.weekly_reports = _FakeWeeklyReports(docs)


@pytest.mark.asyncio
async def test_exact_weekly_report_lookup_is_save_scoped_and_supports_old_week_links(monkeypatch):
    db = _FakeDb([
        {"_id": "mongo", "id": "report-8", "artist_id": "a1", "week": 8, "weekly_summary": {"week": 8}},
        {"_id": "mongo2", "id": "report-other", "artist_id": "a2", "week": 8},
    ])
    monkeypatch.setattr(profile_router, "_db", db)

    exact = await profile_router.weekly_report_by_id("a1", "report-8")
    assert exact["id"] == "report-8"
    assert "_id" not in exact

    legacy = await profile_router.weekly_report_by_week("a1", 8)
    assert legacy["artist_id"] == "a1"

    with pytest.raises(HTTPException) as exc:
        await profile_router.weekly_report_by_id("a1", "report-other")
    assert exc.value.status_code == 404


def test_weekly_notification_links_to_immutable_report_id():
    loop = read("backend/game_loop_router.py")
    profile = read("backend/profile_router.py")
    api = read("frontend/src/api.ts")
    notifications = read("frontend/app/notifications.tsx")

    assert '"weekly_report_id": report["id"]' in loop
    assert '"report_week": int(new_week)' in loop
    assert '@router.get("/weekly-reports/{artist_id}/report/{report_id}")' in profile
    assert '@router.get("/weekly-reports/{artist_id}/week/{week}")' in profile
    assert "weeklyReportById" in api
    assert "weeklyReportByWeek" in api
    assert "WeeklySummaryModal" in notifications
    assert "weekly_report_id" in notifications


def test_settings_owns_reset_and_save_switch_from_home_header():
    home = read("frontend/app/(tabs)/home.tsx")
    settings = read("frontend/app/settings.tsx")

    assert 'testID="home-settings-button"' in home
    assert 'router.push("/settings")' in home
    assert 'testID="home-reset-button"' not in home
    assert 'testID="home-switch-save-button"' not in home
    assert 'testID="settings-switch-save"' in settings
    assert 'testID="settings-reset-save"' in settings
    assert "api.resetGame" in settings
    assert "clearArtistId" in settings


def test_weekly_and_advance_modals_are_reusable_components():
    home = read("frontend/app/(tabs)/home.tsx")
    notifications = read("frontend/app/notifications.tsx")
    weekly = read("frontend/components/home/WeeklySummaryModal.tsx")
    advance = read("frontend/components/home/AdvanceLoadingModal.tsx")

    assert 'from "@/components/home/WeeklySummaryModal"' in home
    assert 'from "@/components/home/AdvanceLoadingModal"' in home
    assert 'from "@/components/home/WeeklySummaryModal"' in notifications
    assert "export function WeeklySummaryModal" in weekly
    assert "export function AdvanceLoadingModal" in advance
    assert "function WeeklySummaryModal(" not in home
    assert "function AdvanceLoadingModal(" not in home


def test_avatar_runtime_has_two_rigs_layer_order_and_no_public_profile_image_dependency():
    catalog = read("frontend/src/avatar2d/catalog.ts")
    resolver = read("frontend/src/avatar2d/resolver.ts")
    renderer = read("frontend/components/avatar/Avatar2DRenderer.tsx")
    dev_readme = read("frontend/assets/avatar2d/dev/README.md")

    assert 'female_v1' in catalog
    assert 'male_v1' in catalog
    assert 'z: 15' in catalog and 'z: 95' in catalog
    assert "resolveAvatarLayers" in resolver
    assert "layers.sort((a, b) => a.z - b.z" in resolver
    assert "Avatar2DRenderer" in renderer
    for forbidden in ("profile_image_b64", "space_avatar_b64", "banner_image_b64", "bio_image_b64"):
        assert forbidden not in catalog + resolver + renderer
    assert "development placeholders only" in dev_readme


def test_avatar_runtime_uses_local_id_catalog_not_base64_composition():
    types = read("frontend/src/avatar2d/types.ts")
    catalog = read("frontend/src/avatar2d/catalog.ts")
    assert "AvatarEquippedMap" in types
    assert "equipped: AvatarEquippedMap" in types
    assert "require(" in catalog
    assert "base64" not in types.lower()
