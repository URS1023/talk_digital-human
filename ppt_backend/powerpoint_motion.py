"""Compile editable PowerPoint transitions and shape animations using PPT Master."""

from functools import lru_cache
import os
from pathlib import Path
import sys
from lxml import etree

from ppt_backend.storage import Problem


@lru_cache(maxsize=1)
def motion_compiler():
    scripts = Path(os.environ.get("PPT_MASTER_HOME", Path.home() / ".codex/skills/ppt-master")) / "scripts"
    if not (scripts / "pptx_animations.py").is_file():
        raise Problem(503, "animation_compiler_missing", "请配置 PPT_MASTER_HOME 指向本机 PPT Master 安装目录。")
    sys.path.insert(0, str(scripts))
    from pptx_animations import create_sequence_timing_xml, create_transition_xml
    return create_sequence_timing_xml, create_transition_xml


def add_motion(page, design, targets):
    timing, transition = motion_compiler()
    rows = [(shape_id, 0, design.entrance, .22) for shape_id in targets]
    xml = transition(design.transition, .4) + timing(rows, trigger="after-previous")
    ns = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    for node in etree.fromstring(f"<root {ns}>{xml}</root>".encode()):
        page._element.insert_element_before(node, "p:extLst")
