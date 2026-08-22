import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

// 「分类」下拉决定「条目」下拉的内容：分类选中时只列该分类的条目，
// 选「无」时列出整个大类的全部条目（当成搜索模式用）。
const NODE_NAME = "PoseSelect";

let DATA = null;
let PENDING = null;

async function ensureData() {
  if (DATA) return DATA;
  if (!PENDING) {
    PENDING = api.fetchApi("/pose_select/library")
      .then((res) => res.json())
      .then((json) => (DATA = json))
      .catch((err) => {
        console.error("[pose-select] 词库拉取失败", err);
        return null;
      });
  }
  return PENDING;
}

function flatten(tree) {
  const out = [];
  for (const name of Object.keys(tree)) {
    for (const label of tree[name]) if (!out.includes(label)) out.push(label);
  }
  return out;
}

function widgetOf(node, name) {
  return node.widgets?.find((w) => w.name === name);
}

function bindClass(node, info, none) {
  const groupW = widgetOf(node, info.group);
  const itemW = widgetOf(node, info.item);
  if (!groupW || !itemW) return null;

  const tree = (DATA.tree && DATA.tree[info.id]) || {};
  const groups = Object.keys(tree);
  const owner = {};                       // 条目 → 所属分类，用于反向选中
  for (const g of groups) for (const label of tree[g]) if (!(label in owner)) owner[label] = g;

  const sync = () => {
    groupW.options = groupW.options || {};
    groupW.options.values = [none, ...groups];
    if (!groupW.options.values.includes(groupW.value)) groupW.value = none;

    const g = groupW.value;
    const list = g && g !== none && tree[g] ? tree[g] : flatten(tree);
    itemW.options = itemW.options || {};
    itemW.options.values = [none, ...list];
    if (!itemW.options.values.includes(itemW.value)) itemW.value = none;
  };

  if (!groupW.__poseHooked) {
    groupW.__poseHooked = true;
    const orig = groupW.callback;
    groupW.callback = function (...args) {
      const ret = orig ? orig.apply(this, args) : undefined;
      sync();
      node.setDirtyCanvas?.(true, true);
      return ret;
    };
  }
  if (!itemW.__poseHooked) {
    itemW.__poseHooked = true;
    const orig = itemW.callback;
    itemW.callback = function (...args) {
      const ret = orig ? orig.apply(this, args) : undefined;
      const g = owner[itemW.value];       // 选了条目就把分类跟着对上
      if (g && groupW.value !== g) {
        groupW.value = g;
        sync();
        node.setDirtyCanvas?.(true, true);
      }
      return ret;
    };
  }
  return sync;
}

function applyCascade(node) {
  if (!DATA || !DATA.classes) return;
  const none = DATA.none || "无";
  for (const info of DATA.classes) {
    const sync = bindClass(node, info, none);
    if (sync) sync();
  }
}

app.registerExtension({
  name: "pose_select.cascade",

  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== NODE_NAME) return;
    await ensureData();
    if (!DATA) return;
    if (DATA.problems?.length) {
      console.warn("[pose-select] 词库有 %d 处问题：", DATA.problems.length, DATA.problems);
    }

    const onCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const ret = onCreated ? onCreated.apply(this, arguments) : undefined;
      applyCascade(this);
      return ret;
    };

    // 载入已有工作流时控件值刚被恢复，再同步一次才能把条目列表收敛到对应分类
    const onConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const ret = onConfigure ? onConfigure.apply(this, arguments) : undefined;
      applyCascade(this);
      return ret;
    };
  },
});
