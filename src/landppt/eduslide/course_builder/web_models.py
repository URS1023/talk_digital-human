"""Validated, per-job configuration; secrets never enter saved project metadata."""
from typing import Literal
from pydantic import BaseModel, Field, SecretStr, field_validator
from urllib.parse import urlsplit


class Provider(BaseModel):
    protocol: Literal['openai', 'anthropic', 'mimo'] = 'openai'
    base_url: str = 'https://cc-vibe.com/v1'
    model: str = Field(default='claude-opus-4-8', min_length=1, max_length=120)
    api_key: SecretStr = SecretStr('')
    voice: str = Field(default='茉莉', min_length=1, max_length=120)
    prompt: str = '请用自然、清晰的普通话，以大学教师的语气讲解。'

    @field_validator('base_url')
    @classmethod
    def valid_url(cls, value):
        parsed = urlsplit(value)
        if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('请输入不含密钥、查询参数的 HTTP(S) 接口地址')
        return value.rstrip('/')


class SplitOptions(BaseModel):
    mode: Literal['chapters', 'pages', 'count'] = 'chapters'
    size: int = Field(default=1, ge=1, le=2000)


class CourseUnit(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    slide_count: int = Field(default=0, ge=0, le=80)
    minutes: int = Field(default=35, ge=0, le=120)
    instructions: str = Field(default='', max_length=4000)


class Generation(BaseModel):
    units: list[CourseUnit] = Field(min_length=1, max_length=300)
    llm: Provider = Field(default_factory=Provider)
    tts: Provider = Field(default_factory=lambda: Provider(protocol='mimo', base_url='https://api.xiaomimimo.com/v1', model='mimo-v2.5-tts'))
    video: bool = True
    draft: bool = False
    template: Literal['academic', 'humanities', 'studio'] = 'academic'
    subtitles: bool = True
    teaching_style: Literal['explain', 'case', 'socratic'] = 'explain'
    use_figures: bool = True
