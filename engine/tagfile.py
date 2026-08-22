# -*- coding: utf-8 -*-
"""五维姿势 `.tags` 词库解析。

格式（UTF-8 无 BOM，换行 LF）::

    # 整行注释；行内 " #" 之后也算注释
    @class=posture                  # 文件级大类，写在第一个 [子分类] 之前

    [站姿]                          # 二级下拉的分组名
    standing upright     | 笔直站立
    hands behind back    | 双手背后站 | @note=挺胸时更自然

只有 `class` 与 `note` 两个指令；文件内的书写顺序就是下拉框里的顺序。
"""

import io
import os
import re

# 大类：id → 中文名，顺序即节点上控件的顺序
CLASSES = (
    ("posture", "姿态"),
    ("arms", "手臂"),
    ("legs", "腿部"),
    ("head", "头部"),
    ("view", "视角"),
)
CLASS_IDS = tuple(c for c, _ in CLASSES)
CLASS_ZH = dict(CLASSES)
ZH_TO_CLASS = dict((zh, c) for c, zh in CLASSES)

# 拼 prompt 时的默认顺序：镜头取景 → 整体姿态 → 四肢 → 头与视线
PROMPT_ORDER = ("view", "posture", "arms", "legs", "head")

NONE = "无"          # 下拉框里的空选项

SECTION = re.compile(r"^\[(.+?)\]\s*$")
DIRECTIVE = re.compile(r"^@([A-Za-z_]+)\s*=\s*(.*)$")
COMMENT = re.compile(r"(?:^|\s)#")
CJK = re.compile(r"[一-鿿]")
WS = re.compile(r"\s+")


class Item:
    """一条词条：英文 tag + 中文名 + 所属大类/子分类。"""

    __slots__ = ("en", "zh", "cls", "group", "note", "source")

    def __init__(self, en, zh="", cls="", group="", note="", source=""):
        self.en = en
        self.zh = zh or en
        self.cls = cls
        self.group = group
        self.note = note
        self.source = source

    def __repr__(self):
        return "<Item %s/%s %s>" % (self.cls, self.group, self.en)


def _strip_comment(line):
    m = COMMENT.search(line)
    return line[:m.start()] if m else line

def _guess_class(source):
    """从文件名猜大类：`02-手臂.tags` → arms。"""
    stem = os.path.splitext(os.path.basename(source or ""))[0]
    for zh, cid in ZH_TO_CLASS.items():
        if zh in stem:
            return cid
    low = stem.lower()
    for cid in CLASS_IDS:
        if cid in low:
            return cid
    return ""


def _parse_entry(line, cls, group, source):
    parts = [p.strip() for p in line.split("|")]
    note = ""
    if len(parts) > 1 and parts[-1].startswith("@"):
        m = DIRECTIVE.match(parts.pop())
        if m and m.group(1).lower() == "note":
            note = m.group(2).strip()
    en = parts[0] if parts else ""
    zh = parts[1] if len(parts) > 1 else ""
    if CJK.search(en) and not CJK.search(zh):
        en, zh = zh, en                      # 容错：允许中文写在前面
    en, zh = WS.sub(" ", en).strip(), WS.sub(" ", zh).strip()
    en = en or zh
    if not en or not cls or not group:
        return None
    return Item(en=en, zh=zh, cls=cls, group=group, note=note, source=source)

def parse_lines(lines, source="", cls=""):
    """逐行解析 `.tags` 内容 → Item 列表；无法识别的行安静跳过。"""
    cls = cls or _guess_class(source)
    group = ""
    out = []
    for raw in lines:
        line = _strip_comment(raw).strip()
        if not line:
            continue
        m = SECTION.match(line)
        if m:
            group = m.group(1).strip()
            continue
        m = DIRECTIVE.match(line)
        if m:
            if m.group(1).lower() == "class":
                val = m.group(2).strip()
                cls = ZH_TO_CLASS.get(val, val.lower())
                if cls not in CLASS_IDS:
                    cls = ""
            continue
        item = _parse_entry(line, cls, group, source)
        if item is not None:
            out.append(item)
    return out


def parse_file(path):
    with io.open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    return parse_lines(text.splitlines(), source=path)

def iter_tag_files(root):
    """遍历 `.tags` 文件；跳过 . 与 _ 开头的文件与目录。"""
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d[:1] not in (".", "_"))
        for name in sorted(filenames):
            if name.lower().endswith(".tags") and name[:1] not in (".", "_"):
                yield os.path.join(dirpath, name)


def load_dir(root):
    """加载一个目录（或单个文件）里的全部词条。"""
    items = []
    for path in iter_tag_files(root):
        items.extend(parse_file(path))
    return items

def validate(items):
    """返回问题描述列表：缺中文、大类不明、同一大类内中/英文重名。"""
    problems = []
    seen_en, seen_zh = {}, {}
    for it in items:
        where = "%s [%s] %s" % (os.path.basename(it.source), it.group, it.en)
        if it.zh == it.en:
            problems.append("缺中文：%s" % where)
        if it.cls not in CLASS_IDS:
            problems.append("大类不明：%s" % where)
        ken = (it.cls, it.en.lower())
        if ken in seen_en:
            problems.append("英文重复：%s / %s 与 [%s] 冲突"
                            % (it.cls, it.en, seen_en[ken]))
        else:
            seen_en[ken] = it.group
        kzh = (it.cls, it.zh)
        if kzh in seen_zh:
            problems.append("中文重复：%s / %s 与 [%s] 冲突"
                            % (it.cls, it.zh, seen_zh[kzh]))
        else:
            seen_zh[kzh] = it.group
    return problems


__all__ = [
    "CLASSES", "CLASS_IDS", "CLASS_ZH", "ZH_TO_CLASS", "PROMPT_ORDER", "NONE",
    "Item", "parse_lines", "parse_file", "iter_tag_files", "load_dir",
    "validate",
]

