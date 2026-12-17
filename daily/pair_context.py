"""Optional user-provided brief. Never infer a task from folders or UI bookmarks."""
import json
from pathlib import Path


def file_for(store):
    return Path(store).with_name("pair-context.json")


def read(store, key):
    try:
        values = json.loads(file_for(store).read_text("utf-8-sig"))
    except FileNotFoundError:
        return None
    if not isinstance(values, dict):
        raise ValueError("本组分工配置无效")
    text = values.get(key)
    if text is not None and (not isinstance(text, str) or len(text) > 360):
        raise ValueError("本组分工内容无效")
    return text


def describe(value):
    if value is None:
        return ""
    return "【本组约定，服从当前用户委托与授权】" + (value or "本组补充已清除，勿沿用旧补充。")


def opus_fields(db, binding):
    """Keep transport text intact for hook and follow. Old stores have no context."""
    path = db.execute("PRAGMA database_list").fetchone()[2]
    if not path or not file_for(path).is_file():
        return {}
    cc, desktop = db.execute("SELECT cc,desktop FROM bindings WHERE id=?", (binding,)).fetchone()
    text = describe(read(path, f"opus:{cc}:{desktop}"))
    return {"pair_context": text} if text else {}
