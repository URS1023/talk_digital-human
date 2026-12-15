"""Wizard drafts and the full editor resolve through the same style catalogue."""

from landppt.banana_slides.presets import BUILTIN_STYLE_PRESETS, get_style_preset, resolve_effective_style_prompt


def test_legacy_wizard_styles_resolve_to_distinct_registered_prompts():
    ids = ["business-simple", "tech-dark", "academic-clean", "editorial-magazine"]
    assert all(get_style_preset(key) for key in ids)
    assert len({resolve_effective_style_prompt(key, "") for key in ids}) == 4
    assert len({item["id"] for item in BUILTIN_STYLE_PRESETS}) == len(BUILTIN_STYLE_PRESETS)
    for item in BUILTIN_STYLE_PRESETS:
        assert resolve_effective_style_prompt(item["id"], "") == item["prompt"]
