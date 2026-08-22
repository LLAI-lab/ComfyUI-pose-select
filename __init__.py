# -*- coding: utf-8 -*-
"""ComfyUI-pose-select：姿态 / 手臂 / 腿部 / 头部 / 视角 五维两级下拉姿势选择器。"""

from .nodes import (NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS,
                    get_posebook, register_routes)

WEB_DIRECTORY = "./web"

register_routes()

_book = get_posebook()
print("[ComfyUI-pose-select] 词库 %d 条" % _book.count, end="")
if _book.problems:
    print("，%d 处问题（前 3 条）：" % len(_book.problems))
    for _p in _book.problems[:3]:
        print("  - %s" % _p)
else:
    print("，词库校验通过")

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
