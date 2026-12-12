from ppt_backend.main import edit_project, get_project
from ppt_backend.models import ProjectContent, ProjectUpdate, Slide
from ppt_backend.storage import Store


def test_patch_retains_only_matching_server_line_breaks(tmp_path):
    store = Store(tmp_path)
    box = dict(x=40, w=800, h=120, size=18, color="#12304A", line_breaks=[3])
    slide = Slide(title="订单驱动采购", subtitle="库存同步复核", image_canvas={
        "browser_layout": True, "background": "#FFFFFF", "direction": "生产流程检验示例",
        "photos": [], "texts": [
            dict(box, y=20, field="title"), dict(box, y=180, field="subtitle"),
            dict(box, y=340, text="检验合格后出库"), dict(box, y=500, text="审核库存再下单"),
        ],
    })
    with store.connection(write=True) as db:
        project = store.create_project(db, "team", ProjectContent(title="订单流转", slides=[slide]))

    def save(**changes):
        update = ProjectUpdate(revision=project.revision, **changes)
        saved = edit_project(project.id, update, store, "team")
        assert saved == get_project(project.id, store, "team")
        return saved

    slide.image_canvas.texts[0].line_breaks = [1, 2, 3, 4, 5]
    assert save(slides=[slide.model_dump()]).revision == project.revision
    slide.title = "核对数量"
    slide.subtitle = "核对物料编码"
    slide.image_canvas.texts[2].text = "抽检后放行"
    slide.image_canvas.texts[3].color = "#4523AB"
    added = slide.model_copy(update={"id": "a" * 32})
    project = save(slides=[added.model_dump(), slide.model_dump()])
    assert all(item.line_breaks is None for item in project.slides[0].image_canvas.texts)
    assert [item.line_breaks for item in project.slides[1].image_canvas.texts] == [None, None, None, [3]]

    project = save(ratio="4:3")
    assert all(item.line_breaks is None for item in project.slides[1].image_canvas.texts)
