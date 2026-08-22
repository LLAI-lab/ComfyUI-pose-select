# -*- coding: utf-8 -*-
"""姿势索引：大类 → 子分类 → 词条，供节点下拉与前端级联联动使用。"""

import os

from collections import OrderedDict

from .tagfile import CLASS_IDS, NONE, iter_tag_files, load_dir, validate


class PoseBook:
    """把扁平的词条列表整理成 `大类 → 子分类 → 词条` 三层结构。"""

    def __init__(self, items=()):
        self.items = list(items)
        self.problems = validate(self.items)
        self.tree = OrderedDict((c, OrderedDict()) for c in CLASS_IDS)
        for it in self.items:
            bucket = self.tree.get(it.cls)
            if bucket is None:
                continue
            bucket.setdefault(it.group, []).append(it)

    @property
    def count(self):
        return len(self.items)

    def groups(self, cls):
        """某大类下的子分类名，顺序同词库文件。"""
        return list(self.tree.get(cls) or ())

    def entries(self, cls, group=None):
        """某大类（可再限定子分类）下的词条对象。"""
        buckets = self.tree.get(cls) or {}
        if group and group != NONE:
            return list(buckets.get(group) or ())
        out = []
        for name in buckets:
            out.extend(buckets[name])
        return out

    def labels(self, cls, group=None):
        """下拉框里显示的中文名，去重且保持原顺序。"""
        seen, out = set(), []
        for it in self.entries(cls, group):
            if it.zh not in seen:
                seen.add(it.zh)
                out.append(it.zh)
        return out

    def group_options(self, cls):
        """一级下拉的选项：`无` + 全部子分类。"""
        return [NONE] + self.groups(cls)

    def item_options(self, cls):
        """二级下拉的**全量**选项；前端按一级选择过滤，后端仍需全量以通过校验。"""
        return [NONE] + self.labels(cls)

    def find(self, cls, label, group=None):
        """按中文名（退而按英文）在大类内定位词条，找不到返回 None。"""
        if not label or label == NONE:
            return None
        pool = self.entries(cls, group)
        if group and group != NONE and not pool:
            pool = self.entries(cls)          # 子分类被改名过，退回全类查找
        for it in pool:
            if it.zh == label:
                return it
        for it in pool:
            if it.en == label:
                return it
        if group and group != NONE:
            return self.find(cls, label)      # 条目与子分类不匹配时兜底
        return None

    def to_json(self):
        """给前端的级联数据：{大类: {子分类: [中文名, ...]}}。"""
        out = OrderedDict()
        for cls in CLASS_IDS:
            groups = OrderedDict()
            for name in self.groups(cls):
                groups[name] = self.labels(cls, name)
            out[cls] = groups
        return out


_CACHE = {"root": None, "stamp": None, "book": None}


def _stamp(root):
    """词库文件的路径 + mtime 指纹，改动后自动重载。"""
    try:
        return tuple(sorted((p, os.path.getmtime(p)) for p in iter_tag_files(root)))
    except OSError:
        return None


def load(root, force=False):
    """加载词库；同一指纹下复用缓存。"""
    stamp = _stamp(root)
    if (not force and _CACHE["book"] is not None
            and _CACHE["root"] == root and _CACHE["stamp"] == stamp):
        return _CACHE["book"]
    book = PoseBook(load_dir(root) if os.path.exists(root) else [])
    _CACHE.update(root=root, stamp=stamp, book=book)
    return book


__all__ = ["PoseBook", "load"]
