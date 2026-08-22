# -*- coding: utf-8 -*-
"""词库与节点自检：`python selftest.py`（用 ComfyUI 自带的 python 跑即可）。

检查词库格式、重名、英文写法，并真正调用一次节点的 build() 做回环与顺序验证。
退出码 0 = 全部通过，1 = 有问题。
"""

import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

if hasattr(sys.stdout, "reconfigure"):          # Windows 控制台默认 GBK
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 英文 tag 只允许小写字母数字与少量标点，逗号会破坏拼接，下划线不利于 T5
EN_OK = re.compile(r"^[a-z0-9][a-z0-9 '\-\./&]*$")

# 各维之间不该互相抢活：手臂/头部的条目不要再描写整体姿态（按整词匹配）。
# 腿部允许出现 standing / lying 之类，因为腿型本来就要靠站卧来限定语境。
CROSS_WORDS = {
    "arms": ("standing", "sitting", "lying", "kneeling", "squatting", "walking"),
    "legs": ("looking",),
    "head": ("standing", "sitting", "lying"),
}


def load_pkg():
    """把插件目录当成包加载，这样 nodes.py 里的相对导入能正常工作。"""
    name = "comfyui_pose_select_selftest"
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(HERE, "__init__.py"),
        submodule_search_locations=[HERE])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return sys.modules[name + ".nodes"]

def main():
    nodes = load_pkg()
    tagfile = sys.modules["comfyui_pose_select_selftest.engine.tagfile"]
    book = nodes.get_posebook(force=True)
    problems = list(book.problems)
    notes = []

    print("词库目录：%s" % nodes.TAGS_DIR)
    print("总条目：%d\n" % book.count)

    # 1. 结构：五个大类都要有货，且子分类不能太小
    for cid, zh in tagfile.CLASSES:
        groups = book.groups(cid)
        total = len(book.entries(cid))
        print("%s（%s）：%d 个子分类 / %d 条" % (zh, cid, len(groups), total))
        for name in groups:
            print("    %-14s %3d 条" % (name, len(book.entries(cid, name))))
        if not groups:
            problems.append("大类 %s 没有任何子分类" % zh)
        if total < 20:
            problems.append("大类 %s 条目太少（%d 条）" % (zh, total))
        for name in groups:
            if len(book.entries(cid, name)) < 5:
                problems.append("%s / [%s] 只有 %d 条，太少"
                                % (zh, name, len(book.entries(cid, name))))
    print()

    # 2. 英文写法与中文可用性
    for it in book.items:
        if not EN_OK.match(it.en):
            problems.append("英文写法不合规：%r（%s）"
                            % (it.en, os.path.basename(it.source)))
        if "|" in it.zh or not it.zh.strip():
            problems.append("中文名不合规：%r（%s）"
                            % (it.zh, os.path.basename(it.source)))
        if it.zh == tagfile.NONE or it.group == tagfile.NONE:
            problems.append("不能用「无」当条目名或子分类名：%s" % it.en)
        for word in CROSS_WORDS.get(it.cls, ()):
            if re.search(r"\b%s\b" % word, it.en):
                notes.append("%s 维出现了别维的词 %r：%s"
                             % (it.cls, word.strip(), it.en))

    # 3. 回环：每一条都能被 (大类, 子分类, 中文名) 精确定位回来
    for it in book.items:
        got = book.find(it.cls, it.zh, it.group)
        if got is None or got.en != it.en:
            problems.append("定位失败：%s / [%s] / %s" % (it.cls, it.group, it.zh))

    # 4. 节点：控件齐全、选项被后端登记、拼接结果正确
    node_cls = nodes.NODE_CLASS_MAPPINGS["PoseSelect"]
    spec = node_cls.INPUT_TYPES()
    kwargs, expect, expect_zh = {}, {}, {}
    for cid, zh in tagfile.CLASSES:
        gname, iname = nodes.widget_names(zh)
        if gname not in spec["required"] or iname not in spec["required"]:
            problems.append("控件缺失：%s / %s" % (gname, iname))
            continue
        groups = book.groups(cid)
        entries = book.entries(cid, groups[-1]) if groups else []
        if not entries:
            continue
        kwargs[gname], kwargs[iname] = groups[-1], entries[0].zh
        expect[cid] = entries[0].en
        expect_zh[cid] = entries[0].zh
        if entries[0].zh not in spec["required"][iname][0]:
            problems.append("条目没进后端选项：%s" % entries[0].zh)
        if groups[-1] not in spec["required"][gname][0]:
            problems.append("子分类没进后端选项：%s" % groups[-1])

    if list(spec["optional"]["输出语言"][0]) != list(nodes.LANGS):
        problems.append("输出语言的选项不对：%s" % (spec["optional"]["输出语言"][0],))

    kwargs.update({"前置词": "1girl", "追加词": "soft lighting", "视角前置": True})
    prompt, preview = node_cls().build(**kwargs)
    print("示例 prompt：\n  %s\n" % prompt)
    print("示例预览：")
    for line in preview.splitlines():
        print("  " + line)
    print()
    for cid, en in expect.items():
        if en not in prompt:
            problems.append("拼接时丢了：%s（%s）" % (en, cid))
    if expect and not prompt.startswith("1girl, "):
        problems.append("前置词的拼接不对：%s" % prompt[:40])
    if not prompt.endswith("soft lighting"):
        problems.append("追加词的拼接不对")
    if "view" in expect and "posture" in expect:
        if prompt.index(expect["view"]) > prompt.index(expect["posture"]):
            problems.append("视角前置时视角词应排在姿态词之前")
        flat = node_cls().build(**dict(kwargs, **{"视角前置": False}))[0]
        if flat.index(expect["view"]) < flat.index(expect["posture"]):
            problems.append("关掉视角前置后顺序没变回控件顺序")

    # 4b. 中文输出：条目换成中文名，分隔符也跟着换成中文逗号
    zh_prompt = node_cls().build(**dict(kwargs, 输出语言="中文"))[0]
    print("示例 prompt（中文）：\n  %s\n" % zh_prompt)
    for cid, label in expect_zh.items():
        if label not in zh_prompt:
            problems.append("中文输出丢了：%s（%s）" % (label, cid))
    for cid, en in expect.items():
        if en in zh_prompt:
            problems.append("中文输出里混进英文：%s（%s）" % (en, cid))
    if expect_zh and not zh_prompt.startswith("1girl，"):
        problems.append("中文输出的分隔符不对：%s" % zh_prompt[:40])
    if not zh_prompt.endswith("soft lighting"):
        problems.append("中文输出的追加词拼接不对")
    if "view" in expect_zh and "posture" in expect_zh:
        if zh_prompt.index(expect_zh["view"]) > zh_prompt.index(expect_zh["posture"]):
            problems.append("中文输出时视角词也应排在姿态词之前")

    blank = dict((k, tagfile.NONE) for k in spec["required"])
    for lang in nodes.LANGS:
        if node_cls().build(**dict(blank, 输出语言=lang))[0] != "":
            problems.append("五维都选「无」时应该输出空字符串（%s）" % lang)

    # 5. 前端级联数据必须能 JSON 化，且与后端索引一致
    payload = nodes.library_payload()
    json.dumps(payload, ensure_ascii=False)
    for info in payload["classes"]:
        tree = payload["tree"][info["id"]]
        if list(tree) != book.groups(info["id"]):
            problems.append("级联数据的子分类顺序与索引不一致：%s" % info["zh"])
        for name, labels in tree.items():
            if labels != book.labels(info["id"], name):
                problems.append("级联数据条目不一致：%s / %s" % (info["zh"], name))

    # 6. 汇总
    if notes:
        print("%d 处需要留意（不算错）：" % len(notes))
        for n in notes[:10]:
            print("  · %s" % n)
        print()
    if problems:
        print("发现 %d 个问题：" % len(problems))
        for p in problems:
            print("  ✗ %s" % p)
        return 1
    print("全部检查通过 ✓")
    return 0


if __name__ == "__main__":
    sys.exit(main())
