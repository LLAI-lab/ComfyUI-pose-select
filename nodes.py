# -*- coding: utf-8 -*-
"""ComfyUI 节点：姿态 / 手臂 / 腿部 / 头部 / 视角 五维，每维「子分类 + 条目」两级下拉手选。

一级下拉决定二级下拉的内容（前端 `web/pose_cascade.js` 负责联动）；
后端仍按大类的全量条目登记选项，以便旧工作流与直接改 JSON 的情况都能通过校验。
输出的是**提示词文本**，不生成 openpose 骨架图。
"""

import os

from collections import OrderedDict

from .engine import posebook as posebook_mod
from .engine.tagfile import CLASS_IDS, CLASS_ZH, CLASSES, NONE, PROMPT_ORDER

HERE = os.path.dirname(os.path.abspath(__file__))
TAGS_DIR = os.path.join(HERE, "tags")

SEP = ", "

# 输出语言：选项名 → 拼接用的分隔符
LANGS = OrderedDict([
    ("英文", SEP),
    ("中文", "，"),
])
LANG_DEFAULT = "英文"


def get_posebook(force=False):
    """读取词库；文件 mtime 没变时走缓存。"""
    return posebook_mod.load(TAGS_DIR, force=force)


def widget_names(zh):
    """某大类的两个控件名，例如 姿态 → (`姿态分类`, `姿态条目`)。"""
    return "%s分类" % zh, "%s条目" % zh


def library_payload():
    """前端级联所需的全部数据。"""
    book = get_posebook()
    classes = []
    for cid, zh in CLASSES:
        group_name, item_name = widget_names(zh)
        classes.append({"id": cid, "zh": zh,
                        "group": group_name, "item": item_name})
    return {"none": NONE, "classes": classes, "tree": book.to_json(),
            "count": book.count, "problems": book.problems[:50]}


class PoseSelect:
    """五维两级下拉，拼出一段姿势提示词。"""

    CATEGORY = "pose/姿势"
    FUNCTION = "build"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("prompt", "预览")
    DESCRIPTION = ("姿态 / 手臂 / 腿部 / 头部 / 视角，每维先选子分类再选条目；"
                   "输出语言可切中文 / 英文。")

    @classmethod
    def INPUT_TYPES(cls):
        book = get_posebook()
        required = OrderedDict()
        for cid, zh in CLASSES:
            group_name, item_name = widget_names(zh)
            required[group_name] = (book.group_options(cid), {"default": NONE})
            required[item_name] = (book.item_options(cid), {"default": NONE})
        return {
            "required": required,
            "optional": OrderedDict([
                ("输出语言", (list(LANGS), {"default": LANG_DEFAULT,
                                        "tooltip": "prompt 输出英文 tag 还是中文名；预览始终中英对照"})),
                ("前置词", ("STRING", {"default": "", "multiline": False,
                                    "tooltip": "拼在最前面，例如 1girl"})),
                ("追加词", ("STRING", {"default": "", "multiline": False,
                                    "tooltip": "拼在最后面，例如光线、画风"})),
                ("视角前置", ("BOOLEAN", {"default": True,
                                      "tooltip": "把视角词提到姿势词之前，取景更稳"})),
            ]),
        }

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # 控件值的变化 ComfyUI 自己会算；这里只补上「词库文件被改过」这一维
        book = get_posebook()
        return "%s:%s" % (book.count, len(book.problems))

    def build(self, **kwargs):
        book = get_posebook()
        lang = kwargs.get("输出语言") or LANG_DEFAULT
        sep = LANGS.get(lang, LANGS[LANG_DEFAULT])
        chosen = {}
        for cid, zh in CLASSES:
            group_name, item_name = widget_names(zh)
            item = book.find(cid, kwargs.get(item_name, NONE),
                             kwargs.get(group_name, NONE))
            if item is not None:
                chosen[cid] = item

        order = PROMPT_ORDER if kwargs.get("视角前置", True) else CLASS_IDS
        picks, preview = [], []
        for cid in order:
            item = chosen.get(cid)
            if item is None:
                continue
            picks.append(item.zh if lang == "中文" else item.en)
            preview.append("%s：%s | %s" % (CLASS_ZH[cid], item.zh, item.en))

        parts = [p for p in [(kwargs.get("前置词") or "").strip().strip(",")] if p]
        parts.extend(picks)
        tail = (kwargs.get("追加词") or "").strip().strip(",")
        if tail:
            parts.append(tail)
        return (sep.join(parts), "\n".join(preview) or "（五维都没选）")


_ROUTE_DONE = False


def register_routes():
    """给前端提供级联数据的接口：GET /pose_select/library[?reload=1]。"""
    global _ROUTE_DONE
    if _ROUTE_DONE:
        return
    try:
        from aiohttp import web
        from server import PromptServer
    except Exception:
        return
    instance = getattr(PromptServer, "instance", None)
    if instance is None:
        return

    @instance.routes.get("/pose_select/library")
    async def _pose_library(request):
        force = request.rel_url.query.get("reload") in ("1", "true", "yes")
        get_posebook(force=force)
        return web.json_response(library_payload())

    _ROUTE_DONE = True


NODE_CLASS_MAPPINGS = {"PoseSelect": PoseSelect}
NODE_DISPLAY_NAME_MAPPINGS = {
    "PoseSelect": "姿势选择器 · 姿态/手臂/腿部/头部/视角",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS",
           "PoseSelect", "get_posebook", "library_payload",
           "register_routes", "TAGS_DIR", "LANGS", "LANG_DEFAULT"]
