---
citekey: {{citekey}}
title: "{{title}}"
authors: "{{authors}}"
year: {{year}}
publication: "{{publication}}"
doi: "{{doi}}"
# tags 封顶 2–3 个，严禁填 paper/literature-note 等废话词或单篇专有模型名，仅从以下 18 个正交词表选取：
# 硬件/传感: visuo-tactile / magnetic-tactile / piezoresistive / intrinsic-sensing / parallel-gripper / dexterous-hand / bimanual
# 方法范式: model-based-control / reinforcement-learning / imitation-learning / self-supervised / differentiable-sim / sim-to-real
# 任务/体裁: slip-control / friction-stiffness / in-hand-manipulation / precision-assembly / survey
tags:
  - tag1
  - tag2
usefulness: 中 # 可选 高 / 中 / 低
zotero_key: {{zoteroKey}}
zotero_link: "" # 确认父条目 key 后填写 zotero://select/library/items/<父key>，未核实留空
pdf_link: "" # 确认附件 key 后填写 zotero://open-pdf/library/items/<附件key>，勿填父 key
source: zotero # zotero / local-file / web
parse_route: mineru # mineru / ztp-review / original-pdf / hybrid
status: in-progress # 必填: in-progress (存在未决关键缺口) / done (证据核查完成)
# project 6 选 1（用于自动总索引分组）：触觉抓取与力控 / 触觉感知与表征 / 接触丰富操作学习 / 仿真、基准与Sim2Real / 机器人控制与机构 / 综述与领域地图
project: "{{project}}"
created: {{date}}
---

# {{中文标题}}

*{{title}}*

{{作者简称}} · {{year}} · [原文]({{pdf_link}}){{其他可用链接}}

> [!abstract] 核心思想
> {{从一个具体问题讲到作者的关键改动，首段可独立用作导读}}

<!-- 触发一图流时在此嵌入。正文标题、顺序和数量由论文决定，下列位置仅作示例。成稿移除提示与占位符。 -->

## 1. {{从读者能试答的一个问题开始}}

{{把读者带入一个具体场景，先按熟悉的方法算一算或做个预测。}}

![{{图中值得观察的细节}}](assets/{{paper-slug}}/{{figure}})
*{{简短中文图注}}*

{{指出图里最值得比较的两个位置。实际发生了什么？这就引出下一问。}}

## 2. {{作者为什么要引入这个量或步骤？}}

{{沿用前面的例子。从已知关系推到新机制，把最容易跳过的一步写出来，再带回例子试一次。}}

## 3. {{哪个实验能看出差别？}}

{{讲清实验为何这样设计、数据支持什么、哪些情况还不能下结论。}}

<!-- 按实际论文增删或重排。可以从应用反推，也可用关键关系收尾。只有旁支推导和实现细节按需用 > [!example]- 折叠。 -->
