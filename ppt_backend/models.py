"""Validated input and persisted presentation models."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from urllib.parse import urlsplit

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
AvatarAssetID = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,100}$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
Bullet = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Cell = Annotated[str, StringConstraints(max_length=120)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Layout = Literal["cover", "agenda", "section", "content", "summary"]
Visual = Literal["list", "cards", "steps", "split", "timeline", "focus"]
Ratio = Literal["16:9", "4:3"]
AuthorSkill = Literal["auto", "gorden-ppt-skill", "ppt-master", "pengyuyan-ppt-skill", "cyber-ppt", "landppt", "presentations"]
ImageStyle = Literal["auto", "industrial", "consulting", "editorial", "cinematic", "technology", "education",
                     "executive", "heritage", "fresh"]
Composition = Literal["hero", "panorama", "sequence", "comparison", "matrix", "ledger", "feature", "exhibit"]


def new_id() -> str:
    """Allocate a stable identifier for an API resource."""
    return uuid4().hex


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class SourceReference(Model):
    asset_id: Identifier
    locator: Annotated[str, StringConstraints(min_length=1, max_length=100)]


class WebReference(Model):
    title: Title
    url: Annotated[str, StringConstraints(min_length=8, max_length=1800)]

    @model_validator(mode="after")
    def validate_url(self) -> WebReference:
        parsed = urlsplit(self.url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Web sources require a public HTTP or HTTPS URL")
        return self


class WebResult(WebReference):
    snippet: Annotated[str, StringConstraints(min_length=1, max_length=1200)]
    date: str = Field("", max_length=32)


class OutlinePage(Model):
    id: Identifier = Field(default_factory=new_id)
    title: Title
    layout: Layout = "content"
    bullets: list[Bullet] = Field(default_factory=list, max_length=8)
    notes: str = Field("", max_length=4000)
    references: list[SourceReference] = Field(default_factory=list, max_length=16)
    web_references: list[WebReference] = Field(default_factory=list, max_length=5)
    visual_plan: str = Field("", max_length=240)
    decision: str = Field("", max_length=240)
    transition: str = Field("", max_length=160)
    composition: Composition | None = None


class ImagePlacement(Model):
    asset_id: Identifier
    alt_text: str = Field("", max_length=240)


class Table(Model):
    headers: list[Label] = Field(min_length=1, max_length=5)
    rows: list[list[Cell]] = Field(min_length=1, max_length=6)

    @model_validator(mode="after")
    def validate_columns(self) -> Table:
        if any(len(row) != len(self.headers) for row in self.rows):
            raise ValueError("Each table row must match the header count")
        return self


class Chart(Model):
    title: Label
    categories: list[Label] = Field(min_length=1, max_length=6)
    values: list[Annotated[float, Field(ge=-1e12, le=1e12)]] = Field(min_length=1, max_length=6)
    unit: str = Field("", max_length=12)
    source: str = Field("", max_length=180)

    @model_validator(mode="after")
    def validate_values(self) -> Chart:
        if len(self.categories) != len(self.values):
            raise ValueError("Chart requires one value per category")
        return self


class PageDesign(Model):
    layout: Literal["brief", "ledger", "timeline", "matrix", "comparison", "scorecard", "exhibit", "decision"]
    kicker: str = Field("", max_length=42)
    takeaway: str = Field("", max_length=170)
    emphasis: Literal["left", "right", "top"] = "top"
    media_share: float = Field(.54, ge=.35, le=.68)
    transition: Literal["fade", "push", "wipe"] = "fade"
    entrance: Literal["fade", "wipe", "appear"] = "fade"
    image_choice: str = Field("", max_length=40)
    cover_style: Literal["split", "masthead", "dossier"] = "split"
    formula: str = Field("", max_length=160)
    image_role: Literal["none","illustration","background"] = "none"
    image_prompt: str = Field("",max_length=560)
    image_action: Literal["keep","replace","remove"] = "keep"


class NativeCopy(Model):
    template_id: str = Field(max_length=40)
    page: int = Field(ge=1,le=200)
    title_slot: str = Field("",max_length=100)
    original_title: str = Field(max_length=140)
    texts: dict[str,str] = Field(default_factory=dict,max_length=100)


class CanvasBox(Model):
    """Bounds in a normalized 1000 by 1000 coordinate system."""
    x: int = Field(ge=0, le=999)
    y: int = Field(ge=0, le=999)
    w: int = Field(ge=8, le=1000)
    h: int = Field(ge=4, le=1000)

    @model_validator(mode="after")
    def inside_canvas(self):
        if self.x + self.w > 1000 or self.y + self.h > 1000:
            raise ValueError("Element exceeds the slide bounds")
        return self


class CanvasText(CanvasBox):
    field: Literal["title", "subtitle", "text"] = "text"
    text: str = Field("", max_length=240)
    size: int = Field(ge=11, le=62)
    color: Color
    bold: bool = False
    line_breaks: list[Annotated[int, Field(ge=1, le=420)]] | None = Field(None, max_length=100)


class CanvasRule(CanvasBox):
    w: int = Field(ge=1, le=1000)
    h: int = Field(ge=1, le=1000)
    color: Color
    shape: Literal["rect", "round", "ellipse", "arrow", "chevron", "triangle"] = "rect"


class CanvasPhoto(CanvasBox):
    subject: str = Field(min_length=3, max_length=180)
    asset_id: Identifier | None = None


class ImageCanvas(Model):
    browser_layout: bool = False
    background: Color
    direction: str = Field(min_length=6, max_length=300)
    texts: list[CanvasText] = Field(min_length=1, max_length=24)
    photos: list[CanvasPhoto] = Field(max_length=4)
    rules: list[CanvasRule] = Field(default_factory=list, max_length=48)
    exhibit: CanvasBox | None = None

    @model_validator(mode="after")
    def title_slot(self):
        if not self.photos and not self.browser_layout:
            raise ValueError("A legacy design proof requires a photograph")
        if sum(t.field == "title" for t in self.texts) != 1 or sum(t.field == "subtitle" for t in self.texts) > 1:
            raise ValueError("Use one title and at most one subtitle")
        return self


class Slide(OutlinePage):
    native_copy: NativeCopy | None = None
    image_canvas: ImageCanvas | None = None
    full_page: ImagePlacement | None = None
    design: PageDesign | None = None
    subtitle: str = Field("", max_length=420)
    visual: Visual = "list"
    hidden: bool = False
    image: ImagePlacement | None = None
    background_image: ImagePlacement | None = None
    table: Table | None = None
    chart: Chart | None = None

    @model_validator(mode="after")
    def validate_media(self) -> Slide:
        if self.full_page and any((self.image, self.background_image, self.table, self.chart, self.image_canvas,
                                   self.native_copy, self.design and self.design.formula)):
            raise ValueError("A full-page image cannot be combined with other slide media")
        if sum(value is not None for value in (self.image, self.table, self.chart)) > 1:
            raise ValueError("A slide supports one image, table, or chart")
        return self


class TemplateInput(Model):
    name: Label
    background: Color
    foreground: Color
    accent: Color
    font: Label = "Microsoft YaHei"
    composition: Literal["editorial", "cards", "sidebar"] = "editorial"


class Template(TemplateInput):
    id: str
    reference_designs: list[PageDesign] = Field(default_factory=list, max_length=12)


class ProjectInput(Model):
    title: Title
    topic: str = Field("", max_length=500)
    requirements: str = Field("", max_length=1800)
    web_research: bool = False
    author_skill: AuthorSkill = "gorden-ppt-skill"
    source_text: str = Field("", max_length=20000)
    source_ids: list[Identifier] = Field(default_factory=list, max_length=8)
    illustration_ids: list[Identifier] = Field(default_factory=list, max_length=20)
    language: Literal["zh-CN", "en"] = "zh-CN"
    audience: str = Field("", max_length=100)
    page_count: int = Field(6, ge=1, le=50)
    depth: Literal["concise", "standard", "detailed"] = "standard"
    illustration: Literal["none", "few", "many"] = "none"
    ratio: Ratio = "16:9"
    template_id: str = Field("auto", pattern=r"^[a-z0-9-]{1,40}$")
    generation_mode: Literal["classic", "image"] = "classic"
    full_page_image: bool = False
    visual_style: ImageStyle = "auto"

    def uses_storyboard(self) -> bool:
        """An explicit native template always keeps its own PowerPoint masters."""
        return self.template_id == "auto" and (self.full_page_image or self.generation_mode == "image"
                                               or self.author_skill == "auto")


class ArtDirection(Model):
    background: Color
    foreground: Color
    accent: Color
    rationale: str = Field("",max_length=220)


class ProjectContent(ProjectInput):
    art_direction: ArtDirection | None = None
    research_sources: list[WebResult] = Field(default_factory=list, max_length=10)
    outline: list[OutlinePage] = Field(default_factory=list, max_length=50)
    slides: list[Slide] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_page_ids(self) -> ProjectContent:
        for pages in (self.outline, self.slides):
            if len({page.id for page in pages}) != len(pages):
                raise ValueError("Page identifiers must be unique within a list")
        return self


class Project(ProjectContent):
    id: Identifier
    revision: int
    created_at: str
    updated_at: str


class ProjectUpdate(Model):
    revision: int = Field(ge=1)
    full_page_image: bool | None = None
    title: Title | None = None
    topic: Annotated[str, Field(max_length=500)] | None = None
    requirements: Annotated[str, Field(max_length=1800)] | None = None
    web_research: bool | None = None
    author_skill: AuthorSkill | None = None
    visual_style: ImageStyle | None = None
    source_text: Annotated[str, Field(max_length=20000)] | None = None
    source_ids: Annotated[list[Identifier], Field(max_length=8)] | None = None
    illustration_ids: Annotated[list[Identifier], Field(max_length=20)] | None = None
    language: Literal["zh-CN", "en"] | None = None
    audience: Annotated[str, Field(max_length=100)] | None = None
    page_count: Annotated[int, Field(ge=1, le=50)] | None = None
    depth: Literal["concise", "standard", "detailed"] | None = None
    illustration: Literal["none", "few", "many"] | None = None
    ratio: Ratio | None = None
    template_id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,40}$")] | None = None
    outline: Annotated[list[OutlinePage], Field(max_length=50)] | None = None
    slides: Annotated[list[Slide], Field(max_length=50)] | None = None


class RevisionInput(Model):
    revision: int = Field(ge=1)


class OutlineRequest(RevisionInput):
    replace: bool = False
    detailed: bool = False


def unique_ids(values: list[str]) -> list[str]:
    """Reject duplicate identifiers in an ordered selection."""
    if len(values) != len(set(values)):
        raise ValueError("A selection cannot contain duplicate page IDs")
    return values


class GenerationRequest(RevisionInput):
    page_ids: list[Identifier] = Field(default_factory=list, max_length=50)
    replace: bool = False
    instructions: str = Field("", max_length=1200)

    @model_validator(mode="after")
    def validate_selection(self) -> GenerationRequest:
        unique_ids(self.page_ids)
        if self.instructions and (not self.replace or len(self.page_ids) != 1):
            raise ValueError("Specify one existing page for a revision prompt")
        return self


class GenerationConfirmation(Model):
    quote_id: Identifier


class ExportRequest(RevisionInput):
    format: Literal["pptx", "pdf", "png", "notes"] = "pptx"
    page_ids: list[Identifier] = Field(default_factory=list, max_length=50)
    include_hidden: bool = False
    include_notes: bool = True

    @model_validator(mode="after")
    def validate_selection(self) -> ExportRequest:
        unique_ids(self.page_ids)
        return self


class VideoRequest(RevisionInput):
    page_ids: list[Identifier] = Field(default_factory=list, max_length=50)
    avatar_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    voice_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    speech_rate: float = Field(1.0, ge=0.7, le=1.3)
    subtitles: bool = True
    background: Literal["original", "green"] = "original"

    @model_validator(mode="after")
    def validate_selection(self) -> VideoRequest:
        unique_ids(self.page_ids)
        return self


class VoicePreview(Model):
    voice_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    text: str = Field(min_length=1, max_length=180)
    speech_rate: float = Field(1.0, ge=0.7, le=1.3)


class AvatarConfiguration(Model):
    name: Label
    description: str = Field("", max_length=240)
    gender: Literal["", "男", "女"] = ""
    default_voice_id: AvatarAssetID | Literal[""] = ""
    green_screen: bool = False


class AvatarRemoval(Model):
    ids: list[AvatarAssetID] = Field(min_length=1, max_length=100)


class MiMoConfiguration(Model):
    enabled: bool
