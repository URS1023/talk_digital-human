"""User-facing presentation themes and documented built-in voices."""
TEMPLATES = [
    {'id': 'academic', 'name': '学术蓝', 'description': '清晰分区 · 流程与对比 · 理工和通识课程'},
    {'id': 'humanities', 'name': '人文书页', 'description': '纸感底色 · 宋体标题 · 人文与历史课程'},
    {'id': 'studio', 'name': '深色讲堂', 'description': '深色画面 · 高亮重点 · 案例与演示课程'},
]
VOICES = {
    'mimo': [{'id': name, 'name': f'{name} · {language}{gender}'} for name, language, gender in [
        ('茉莉', '中文', '女声'), ('冰糖', '中文', '女声'), ('苏打', '中文', '男声'), ('白桦', '中文', '男声'),
        ('Mia', '英文', '女声'), ('Chloe', '英文', '女声'), ('Milo', '英文', '男声'), ('Dean', '英文', '男声'),
    ]],
    'openai': [{'id': name, 'name': name} for name in ['coral', 'alloy', 'ash', 'ballad', 'echo', 'fable', 'onyx', 'nova', 'sage', 'shimmer', 'verse', 'marin', 'cedar']],
}
