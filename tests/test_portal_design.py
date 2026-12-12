"""Portal design selection, task reuse and retries without any live generation calls."""

import json
from copy import deepcopy

import pytest

from portal_ppt import PortalPPT
from ppt_backend import gorden
from ppt_backend.content import project_theme
from ppt_backend.image_styles import STYLES
from ppt_backend.models import ProjectContent


PID, DOC, PHOTO = "a" * 32, "b" * 32, "c" * 32
PROJECT = f"projects/{PID}"
ORIGINAL = f"/local-ppt/{PROJECT}/original"
DESIGN = f"/local-ppt/{PROJECT}/design"
NATIVE = {"id": "gorden-quarterly-illust", "name": "蓝灰酸性插画季度总结"}


class Projects:
    """Return detached API responses, including the model's normal defaults on each write."""

    def __init__(self):
        self.project = None
        self.quotes = []
        self.jobs = {}

    def __call__(self, route, data=None, method=None):
        if route == "projects":
            self.project = dict(ProjectContent(**data).model_dump(), id=PID, revision=1)
        elif route == PROJECT:
            if data is not None:
                assert method == "PATCH" and data["revision"] == self.project["revision"]
                fields = {key: self.project[key] for key in ProjectContent.model_fields}
                fields.update({k: v for k, v in data.items() if k != "revision"})
                self.project.update(ProjectContent(**fields).model_dump(), revision=data["revision"] + 1)
        elif route == PROJECT + "/generation-quotes":
            assert data["revision"] == self.project["revision"]
            self.quotes.append(deepcopy(data))
            return {"id": str(len(self.quotes))}
        elif route == PROJECT + "/generation-jobs":
            assert data == {"quote_id": str(len(self.quotes))}
            job_id = f"{len(self.jobs) + 1:032x}"
            self.jobs[job_id] = {"id": job_id, "status": "queued"}
            return deepcopy(self.jobs[job_id])
        elif route.startswith("jobs/"):
            return deepcopy(self.jobs[route.removeprefix("jobs/")])
        elif route == "templates?include_simple=true":
            return [NATIVE.copy()]
        else:
            pytest.fail(f"Unexpected portal request to {route}")
        return deepcopy(self.project)

    def content(self):
        return ProjectContent(**{k: self.project[k] for k in ProjectContent.model_fields})


@pytest.fixture
def portal(tmp_path, monkeypatch):
    monkeypatch.setenv("PPT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(gorden, "catalog", lambda: {NATIVE["id"]: NATIVE})
    client = PortalPPT("http://localhost", tmp_path, [])
    monkeypatch.setattr(client, "api", Projects())
    try:
        yield client
    finally:
        client.http.close()


def save(portal, mode="1", *, image=False, source=None, style="auto", density="少图"):
    config = {"theme": "食品工厂的设备选型", "settingPages": "2页", "settingAudience": "采购团队",
              "themeInfo": "<p>说明交付条件</p>", "contentDepth": "详细", "netSwitch": False,
              "illustration": density, "visualStyle": style}
    content = {
        "themeForMarkdownConfig": config,
        "outline": {"pages": [{"title": "工厂设备选型", "page_type": "封面"},
                              {"title": "验收", "page_type": "内容", "content": "验证产能\n确认交期"}]},
        **(source or {}),
    }
    data = {"creationType": mode, "creationContent": json.dumps(content)}
    if image:
        data["generationMode"] = "image"
    response = portal.dispatch("POST", "/api/train/ppt/save", data, b"", "")
    assert response["success"] and response["data"] == PID


def start(portal, **options):
    response = portal.dispatch("POST", ORIGINAL, options, b"", "")
    assert response["success"] and response["data"]["page_count"] == 2
    return response["data"]["task_id"]


@pytest.mark.parametrize(("mode", "source"), [
    ("1", {}),
    ("2", {"listData": [{"accessUrl": f"http://localhost/local-ppt/asset/{DOC}"}]}),
    ("3", {"resolveContent": "入厂前先核对设备清单。"}),
    ("4", {"parseJobId": "parsed-document"}),
])
def test_regular_entry_preserves_materials_and_uses_the_shared_designer(portal, mode, source):
    portal.put("parsed-document", "docs", [DOC])
    save(portal, mode, source=source)
    project = portal.api.content()
    assert project.uses_storyboard() and project.generation_mode == "classic"
    assert project.requirements == "说明交付条件" and project.audience == "采购团队"
    assert project.depth == "detailed" and project.illustration == "few"
    assert project.page_count == 2 and not project.web_research
    assert project.source_ids == ([DOC] if mode in {"2", "4"} else [])
    assert project.source_text == source.get("resolveContent", "")
    start(portal, template_id="auto", visual_style="fresh", illustration="many")
    after = portal.api.content()
    assert after.source_ids == project.source_ids and after.source_text == project.source_text
    assert after.outline[1].bullets == ["验证产能", "确认交期"]
    assert after.uses_storyboard() and after.visual_style == "fresh" and after.illustration == "many"


@pytest.mark.parametrize("image", [False, True])
def test_reselecting_style_and_illustration_changes_job_and_matches_export_palette(portal, image):
    save(portal, image=image, style="executive" if image else "auto")
    before = portal.dispatch("GET", DESIGN, {}, b"", "")
    assert before["generation_mode"] == ("image" if image else "classic")
    assert before["visual_style"] == ("executive" if image else "auto")
    first = start(portal)
    portal.api.jobs[first]["status"] = "completed"
    initial = portal.get(PID, "project")["template"]
    assert initial["accent"] == STYLES["executive" if image else "industrial"][4]
    assert start(portal) == first
    second = start(portal, visual_style="heritage")
    assert second != first
    changed = portal.get(PID, "project")["template"]
    theme = project_theme(None, None, portal.api.content())
    assert changed["accent"] == theme.accent == STYLES["heritage"][4]
    assert changed["background"] == theme.background != initial["background"]
    assert changed["font"] == theme.font != initial["font"]
    assert start(portal, template_id="auto", visual_style="heritage", illustration="few") == second
    third = start(portal, illustration="none")
    assert third != second and start(portal) == third
    state = portal.dispatch("GET", DESIGN, {}, b"", "")
    assert state["visual_style"] == "heritage" and state["illustration"] == "none"
    assert state["generation_mode"] == before["generation_mode"]
    assert len(portal.api.quotes) == 3


def test_native_design_round_trip_restores_dynamic_authoring(portal):
    save(portal)
    first = start(portal, visual_style="technology")
    native = start(portal, template_id=NATIVE["id"])
    assert native != first and start(portal) == native
    assert not portal.api.content().uses_storyboard()
    assert portal.api.project["author_skill"] == gorden.SKILL
    assert portal.dispatch("GET", DESIGN, {}, b"", "")["template_name"] == NATIVE["name"]
    assert start(portal, template_id="auto", visual_style="technology") not in (first, native)
    assert portal.api.content().uses_storyboard()
    assert portal.api.project["author_skill"] == "auto"


def test_partial_generation_retries_only_failed_pages_until_the_design_changes(portal):
    save(portal)
    first = start(portal)
    page_id = portal.api.project["outline"][1]["id"]
    portal.api.project["slides"] = [portal.api.project["outline"][0]]
    failed = {"status": "partial", "result": {"failed": [{"id": page_id}]}}
    portal.api.jobs[first].update(failed)
    second = start(portal)
    assert second != first
    assert portal.api.quotes[-1]["page_ids"] == [page_id] and portal.api.quotes[-1]["replace"]
    portal.api.jobs[second].update(failed)
    assert start(portal, visual_style="executive") != second
    assert portal.api.quotes[-1]["page_ids"] == []


@pytest.mark.parametrize(("key", "value"), [
    ("source_ids", [DOC]), ("illustration_ids", [PHOTO]), ("ratio", "4:3"),
    ("source_text", "新版资料中只保留清洗工序。"), ("requirements", "改作年度汇报"),
    ("audience", "生产负责人"), ("depth", "concise"), ("language", "en"),
])
def test_changed_source_or_brief_invalidates_task_reuse(portal, key, value):
    save(portal)
    original = start(portal)
    portal.api.project[key] = value
    assert start(portal) != original


@pytest.mark.parametrize("options", [
    {"template_id": "missing"}, {"visual_style": "missing"}, {"illustration": "unlimited"},
    {"template_id": ["missing"]}, {"visual_style": {"id": "fresh"}}, {"illustration": ["few"]},
])
def test_invalid_design_is_rejected_before_quoting(portal, options):
    save(portal)
    with pytest.raises(ValueError):
        start(portal, **options)
    assert not portal.api.quotes and portal.api.project["revision"] == 1


@pytest.mark.parametrize("style", ["missing", ["fresh"], {"id": "technology"}])
def test_image_entry_rejects_unknown_style_before_creating_a_project(portal, style):
    with pytest.raises(ValueError, match="视觉风格"):
        save(portal, image=True, style=style)
    assert portal.api.project is None


def test_invalid_illustration_type_is_rejected_before_creating_a_project(portal):
    with pytest.raises(ValueError, match="配图数量"):
        save(portal, image=True, density=["少图"])
    assert portal.api.project is None


@pytest.mark.parametrize(("label", "density"), [("无图", "none"), ("少图", "few"), ("多图", "many")])
def test_image_form_preserves_its_own_design_without_an_outline_override(portal, label, density):
    save(portal, image=True, density=label, style="fresh")
    start(portal)
    state = portal.dispatch("GET", DESIGN, {}, b"", "")
    assert state["visual_style"] == "fresh" and state["illustration"] == density
    assert state["template_id"] == "auto" and state["generation_mode"] == "image"


def test_wrong_page_count_stops_before_confirming_the_job(portal):
    save(portal)
    meta = portal.get(PID, "project")
    meta["content"]["themeForMarkdownConfig"]["settingPages"] = "精简（约10页）"
    portal.put(PID, "project", meta)
    with pytest.raises(ValueError, match="已选 10 页，当前大纲有 2 页"):
        start(portal, visual_style="technology")
    assert not portal.api.quotes and not portal.api.jobs
