# UI 模块文档索引

- **确认日**：2026-12-02
- **基准代码**：`9fef0eb`。文中引用的 mimamori 接口和字段以该提交为准。

## 按目的查找

| 目的 | 文档 |
|---|---|
| 了解要做什么、给谁用、做到哪一步为止 | [01 需求](01-requirements.md) |
| 了解组件划分、数据从哪里来、需要新增哪些接口 | [02 架构](02-architecture.md) |
| 了解每个画面显示什么、状态怎么可视化 | [03 画面规格](03-screens.md) |
| 了解展会演示的剧本、回放和现场兜底 | [04 展会模式](04-demo-mode.md) |
| 了解开发顺序和每个阶段的完成标准 | [05 路线图](05-roadmap.md) |
| 了解为什么这样设计 | [decisions/](decisions/)（ADR） |
| 了解同类产品的做法 | [同类产品 UI 调研](research/similar-products.md) |

## 设计决策（ADR）

| 编号 | 标题 | 状态 |
|---|---|---|
| [0001](decisions/0001-dual-screen-with-replay.md) | 双屏界面叠加回放驱动的展会模式 | accepted |
| [0002](decisions/0002-bff-aggregation.md) | 新增独立的聚合服务（BFF），不改动 mimamori 的接口 | accepted |
| [0003](decisions/0003-frontend-stack.md) | 前端采用 React + Vite + TypeScript | accepted |
| [0004](decisions/0004-keep-settings-ui-separate.md) | 两个设置界面不并入操作员控制台 | accepted |
| [0005](decisions/0005-recommendation-provenance.md) | 推荐来源用现有的 why 显示，暂不扩展接口（A-2） | accepted |
| [0006](decisions/0006-japanese-only.md) | 第一阶段画面只用日文，不引入国际化框架 | accepted |

新的决策复制 [0000-template.md](decisions/0000-template.md) 编写。

## 阅读约定

- “mimamori”“recommender”分别指仓库中的 `mimamori/`、`recommender/` 目录及其服务（TAN_mimamori、TAN_recommender）。TAN_tension 是仓库外的状态推定服务。
- 端口、默认值、接口路径都以基准代码为准；mimamori 的设置以 `mimamori/backend/app/infra/settings.py` 为准。
- 文中“待确认”表示尚未决定或尚未核实的事项，集中列在 [01 需求 §6](01-requirements.md#6-待确认事项)。
- 界面上的文案以日文为主（面向日本的观众和用户），文档用中文书写。
