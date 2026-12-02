# 音乐推荐系统 Fallback 机制 PoC 实施文档

## 1. 文档目的

本文档用于指导一个 **音乐推荐系统 Fallback（降级推荐）机制** 的 PoC（Proof of Concept）验证。目标是在用户数据不足、冷启动、上下文信号不稳定或高级召回策略失效时，仍能够稳定返回“可用且相对合理”的推荐结果，并验证该机制对推荐鲁棒性与业务指标的改善效果。

---

## 2. 背景与问题定义

在音乐推荐系统中，后端通常会组合多种推荐算法生成候选曲目，例如：

- 基于用户历史的协同过滤（CF）
- 基于内容或 embedding 的语义召回
- 基于用户上下文的 RAG 检索
- 基于搜索词的关键词检索
- 热门榜 / 趋势榜推荐

但在以下场景中，高级推荐策略常常失效：

- **新用户冷启动**：缺少历史播放数据
- **弱活跃用户**：行为过少，画像不稳定
- **上下文质量低**：query 模糊、session 信号不足
- **召回失败**：RAG / embedding 检索为空或置信度过低
- **候选覆盖不足**：召回结果数量不够，无法支撑排序层

如果系统只依赖单一高级策略，就容易出现：

- 返回空结果
- 返回低相关、随机感强的结果
- 过度依赖热门榜，推荐同质化严重

因此，本 PoC 的核心不是简单实现“某个算法失败后切换另一个算法”，而是验证一种 **基于信号质量的多层 fallback 机制** 是否能在不同场景下提供更稳定的推荐体验。

---

## 3. PoC 目标

### 3.1 总体目标

设计并验证一套分层推荐 fallback 方案，使系统能够根据用户信号质量动态选择推荐策略，并在高级策略失效时优雅降级，而非直接返回质量较差的结果。

### 3.2 PoC 验证点

本次 PoC 重点验证以下问题：

1. 是否可以通过 **Context Quality（上下文质量）评分** 判断当前应使用哪一层推荐策略。
2. 是否可以通过 **多路召回 + 混合排序** 替代简单的 if/else fallback。
3. 当 RAG / embedding 召回失效时，是否可以平滑回落到：
   - 弱个性化推荐
   - 热门 / 趋势推荐
   - 关键词搜索
   - 探索性推荐
4. 上述机制是否能改善以下体验：
   - 空结果率下降
   - 推荐结果稳定性提升
   - 用户点击/播放指标改善

---

## 4. PoC 范围

### 4.1 本次 PoC 包含内容

- 定义推荐 fallback 的层级结构
- 设计 Context Quality 评分机制
- 搭建多路召回候选池
- 设计基于置信度的策略路由与重排序规则
- 验证 RAG → keyword / popularity / explore 的回落效果
- 定义评估指标与实验方法

### 4.2 本次 PoC 暂不包含内容

- 全量线上推荐模型替换
- 复杂深度学习排序模型训练
- 大规模 A/B 测试平台改造
- 精细化商业规则优化（版权、合规、商务投放等）

---

## 5. 方案结论（先给结论）

### 5.1 结论

推荐系统的 fallback 不应被设计为：

```text
A 失败 -> 使用 B
```

而应设计为：

```text
根据上下文信号质量，动态调整多种推荐策略的权重与优先级
```

### 5.2 设计原则

1. **先评估信号质量，再选择策略层级**
2. **候选生成采用多路召回，不采用单路替换**
3. **排序阶段根据置信度动态调整权重**
4. **在不确定场景下，引入 explore 机制，而非只靠热门兜底**
5. **把 fallback 设计成“系统鲁棒性机制”，而不是“算法失败补丁”**

---

## 6. 总体架构设计

### 6.1 概念流程

```text
用户请求
   ↓
Context Quality 评估
   ↓
策略路由（Router）
   ↓
多路候选召回
   ├─ 语义召回（RAG / Embedding）
   ├─ 弱个性化召回（tag / genre / coarse profile）
   ├─ 统计类召回（热门 / 趋势 / 地域）
   ├─ 查询类召回（keyword / fuzzy search）
   └─ 探索类召回（diversity / new release）
   ↓
候选合并与去重
   ↓
基于置信度的重排序
   ↓
返回推荐结果
```

### 6.2 核心模块

- **Context Quality Scorer**：评估当前用户与请求上下文信号质量
- **Strategy Router**：根据评分选择主策略与补充策略
- **Candidate Generator**：多路召回候选曲目
- **Ranker / Re-ranker**：动态融合不同来源的候选分数
- **Fallback Monitor**：记录触发 fallback 的原因与效果

---

## 7. Fallback 分层策略设计

按照推荐信号强度，从强到弱可分为以下层级：

### Level 1：语义级推荐（最优层）

适用条件：

- 用户历史行为较丰富
- 用户 query 清晰
- embedding / RAG 召回置信度较高

典型方法：

- 用户历史 + 曲目 embedding 相似召回
- 基于上下文的 RAG 检索
- playlist continuation

特点：

- 个性化强
- 适合老用户和明确场景
- 但对冷启动和稀疏数据不鲁棒

---

### Level 2：弱个性化推荐

适用条件：

- 用户有少量行为，但不足以构建稳定画像
- 高级召回结果不稳定，但仍有部分可用信号

典型方法：

- 基于 genre / tag / mood 的召回
- 基于粗粒度画像（地区、语言、设备、时间段）
- session-based 轻量推荐

特点：

- 推荐精度低于 Level 1
- 但比纯热门推荐更具相关性

---

### Level 3：统计类 fallback

适用条件：

- 用户个性化信号几乎不可用
- 需要快速补足候选池

典型方法：

- 地区热门榜
- 全站趋势榜
- 类目热门榜（如华语流行、日语动漫音乐等）
- 同入口用户常听歌曲

特点：

- 鲁棒性强
- 但个性化弱，容易同质化

---

### Level 4：查询类 fallback

适用条件：

- 用户主动输入 query
- 高级语义检索失败或结果为空

典型方法：

- 基于关键词的检索（keyword search）
- 模糊搜索（fuzzy search）
- 实体识别（歌手 / 歌曲名 / 专辑名）

特点：

- 对用户显式意图响应较强
- 是 RAG / embedding 失败后的关键保底层

---

### Level 5：探索型 fallback

适用条件：

- 系统不确定性高
- 希望利用推荐位获取更多反馈数据

典型方法：

- diversity sampling
- 新歌注入（new release injection）
- bandit / ε-greedy 探索

特点：

- 服务短期结果的同时，为长期建模补充数据
- 是提高系统长期鲁棒性的关键机制

---

## 8. Context Quality 评分设计

### 8.1 目标

用于判断当前请求适合采用哪一层推荐策略，并决定各召回通道的权重。

### 8.2 可参考的评分维度

#### （1）用户历史行为强度

- 历史播放次数
- 历史喜欢/收藏数量
- 最近活跃时间
- 可用 session 长度

#### （2）query 明确性

- 是否存在明确歌手/曲风/语言关键词
- query 长度
- query 是否过于模糊（如“来点歌”）

#### （3）embedding / RAG 置信度

- top-k 相似度均值
- top1 与 top2 gap
- 召回结果数量是否足够

#### （4）上下文完整性

- 是否有当前场景信息（跑步/学习/通勤）
- 是否有设备/时间/地域等上下文

#### （5）冷启动惩罚

- 新用户 / 新设备首次使用
- 历史数据缺失

### 8.3 示例评分公式

```text
ContextScore =
    w1 * 用户行为数据量
  + w2 * query明确性
  + w3 * embedding置信度
  + w4 * session完整性
  - w5 * 冷启动惩罚
```

### 8.4 示例分层阈值

- **80~100 分**：优先使用 Level 1（语义级）
- **50~79 分**：采用 Level 2 + Level 3 混合
- **20~49 分**：以 Level 3 + Level 4 为主
- **0~19 分**：Level 3 + Level 5 保底

> 注：阈值可在 PoC 中通过离线实验逐步调优。

---

## 9. PoC 实施步骤（分步实现）

以下为建议的分阶段实施方案，适合 PoC 快速落地。

### Step 1：梳理现有推荐链路与失败场景

#### 目标

明确当前系统中有哪些召回方式、哪些场景下会失败，以及 fallback 触发点在哪里。

#### 需要完成的内容

- 盘点当前已有的推荐算法：
  - RAG / embedding
  - 协同过滤
  - keyword search
  - 热门榜 / 趋势榜
- 梳理失败场景：
  - 返回空结果
  - 候选不足
  - 低分结果过多
  - 某些请求明显不适合 RAG
- 为每种失败类型定义事件日志

#### 输出物

- 当前推荐链路图
- 推荐失败类型清单
- fallback 触发条件草案

---

### Step 2：设计 Context Quality Scorer

#### 目标

构建一个简单可解释的上下文质量评分器，用于判断当前请求的信号强弱。

#### 需要完成的内容

- 选定评分指标
- 利用规则或轻量模型生成分数
- 确定分数区间对应的策略层级

#### PoC 建议

PoC 初期优先采用 **规则打分**，避免一开始就引入复杂模型。例如：

- 用户历史播放 > 100：+30 分
- 最近 7 天活跃：+20 分
- query 包含明确 genre/artist：+20 分
- embedding top1 相似度 > 阈值：+20 分
- 新用户：-30 分

#### 输出物

- ContextScore 评分规则说明
- 分层阈值配置表

---

### Step 3：建立多路召回通道

#### 目标

搭建最少可用的多路候选池，为 fallback 提供结构化基础。

#### 建议至少接入以下通道

1. **语义召回通道**
   - 用户历史 embedding 相似曲目
   - query embedding 语义召回

2. **弱个性化通道**
   - tag / genre 相似曲目
   - 语言/地区偏好相关曲目

3. **统计类通道**
   - 热门榜 / 趋势榜
   - 分类热门榜

4. **查询类通道**
   - keyword search
   - fuzzy search

5. **探索通道**
   - 多样性候选
   - 新歌池

#### 输出物

- 各召回通道的输入/输出定义
- 候选池字段规范（track_id、source、score、reason 等）

---

### Step 4：实现策略路由（Router）

#### 目标

根据 ContextScore 决定当前请求采用哪些通道，以及各通道配额。

#### 示例策略

- 高分请求：
  - semantic 40%
  - weak personalization 30%
  - popularity 20%
  - explore 10%

- 中分请求：
  - weak personalization 35%
  - popularity 35%
  - keyword 20%
  - explore 10%

- 低分请求：
  - popularity 40%
  - keyword 30%
  - explore 20%
  - weak personalization 10%

#### 输出物

- Router 规则表
- 不同分数区间下的召回配额策略

---

### Step 5：实现候选合并、去重与基础排序

#### 目标

将多通道召回结果合并，并通过统一分数进行排序。

#### 关键点

- 对同一曲目进行去重
- 保留来源信息（source list）
- 构建统一的基础排序分数

#### 示例统一分数

```text
final_score =
    a * semantic_score
  + b * personalization_score
  + c * popularity_score
  + d * freshness_score
  + e * diversity_score
```

#### 输出物

- 候选去重逻辑
- 基础排序逻辑
- 排序字段说明书

---

### Step 6：实现置信度驱动的动态重排序

#### 目标

避免简单 if/else 切换，通过“置信度降权”的方法实现平滑 fallback。

#### 设计方法

当某一路召回结果置信度不足时：

- 不直接丢弃该通道
- 降低其在最终分数中的权重
- 提升其他稳健通道（如 popularity / keyword）的权重

#### 示例

- embedding top-k 相似度较低：降低 semantic weight
- query 明确但语义召回失败：提升 keyword weight
- 用户无数据：提升 popularity + explore weight

#### 输出物

- 动态重排序权重规则
- 不同异常场景下的权重映射表

---

### Step 7：定义 RAG → Keyword 的 fallback 机制

#### 目标

验证你提到的关键场景：**从高级的用户 context RAG 搜索，回落到简单关键词搜索**。

#### 正确做法

不建议：

```text
RAG失败 -> 直接切换 keyword
```

更推荐：

```text
RAG召回结果 + keyword召回结果 + popularity补足
→ 合并后统一排序
```

#### 建议实现逻辑

1. 先执行 RAG / embedding recall
2. 判断：
   - 是否为空
   - 结果数量是否不足
   - 相似度是否低于阈值
3. 若不满足质量要求：
   - 触发 keyword recall
   - 必要时注入 popularity recall
4. 将多个通道统一重排

#### 输出物

- RAG 失败判定标准
- keyword fallback 触发逻辑
- 混合召回示例结果

---

### Step 8：引入探索机制（Explore）

#### 目标

当系统无法确信最优推荐时，通过少量探索获得反馈数据，避免全靠热门榜。

#### 建议做法

- 在 Top N 推荐中注入 5%~15% explore 曲目
- explore 来源可包括：
  - 新歌
  - 多样性增强曲目
  - 未覆盖的相邻 genre 曲目

#### PoC 阶段建议

先用规则实现，不必一开始就上 bandit。

#### 输出物

- explore 注入比例配置
- explore 候选来源说明

---

### Step 9：监控与评估

#### 目标

验证 fallback 是否真的改善推荐质量。

#### 建议监控指标

##### 系统层指标

- 空结果率
- 候选不足率
- fallback 触发率
- 各通道召回占比

##### 用户行为指标

- CTR（点击率）
- Play Start Rate（开播率）
- Completion Rate（完整播放率）
- Skip Rate（跳过率）
- Save / Like Rate

##### 长期指标

- 次日回访率
- 推荐多样性
- 新歌曝光覆盖率

#### 输出物

- PoC 指标面板定义
- 实验记录模板

---

## 10. PoC 交付建议（最小可用版本）

建议把 PoC 分成三个迭代阶段：

### Phase 1：规则版最小闭环

范围：

- ContextScore 规则打分
- 三路召回：semantic / popularity / keyword
- 简单 Router
- 基础去重与排序

目标：

- 验证 fallback 主链路可运行
- 避免空结果

---

### Phase 2：增强弱个性化与探索机制

范围：

- 增加 tag / genre / coarse profile 通道
- 引入 explore 候选
- 加入置信度降权重排

目标：

- 提高低信号场景推荐质量
- 提高系统鲁棒性

---

### Phase 3：优化与实验

范围：

- 调整阈值
- 调整召回配额
- 做离线评估/小流量实验

目标：

- 找到最佳 fallback 配置
- 为正式上线做依据

---

## 11. 推荐的数据结构设计（PoC 示例）

### 11.1 请求输入

建议请求中至少包含以下信息：

- user_id
- query（可选）
- session_id
- device_type
- locale / region
- request_time
- current_context（可选：运动/学习/通勤）

### 11.2 候选曲目字段

建议每个候选结果包含：

- track_id
- source_channel
- source_score
- semantic_score
- popularity_score
- keyword_score
- diversity_score
- freshness_score
- final_score
- fallback_reason（可选）

### 11.3 fallback 事件日志

建议记录：

- request_id
- context_score
- primary_strategy
- activated_fallbacks
- empty_recall_channels
- final_result_count
- user_action（点击/播放/跳过）

---

## 12. 风险与注意事项

### 12.1 常见风险

1. **过度依赖热门榜**
   - 虽然能解决空结果，但会导致结果同质化

2. **fallback 规则过于复杂**
   - PoC 阶段应优先保证可解释与可调试

3. **没有记录 fallback 触发原因**
   - 后续无法分析策略效果

4. **关键词搜索质量差**
   - query 清洗、别名、模糊匹配非常重要

5. **没有探索机制**
   - 长期会导致系统越来越保守

### 12.2 PoC 阶段建议

- 先规则化，后模型化
- 先离线回放，后在线实验
- 先验证“有无 fallback 的效果差异”，再优化细节

---

## 13. 最终建议

本 PoC 的重点不是实现“某个备用算法”，而是验证以下设计理念：

> **推荐系统应根据上下文质量动态调整推荐策略，使用多路召回 + 混合排序 + 置信度降权，实现平滑而鲁棒的 fallback。**

对于你提到的场景，建议将：

- **用户 context RAG** 作为高质量场景的优先策略
- 将 **keyword search** 作为显式意图场景下的重要兜底通道
- 将 **popularity / trend / explore** 作为低信号场景下的稳健补充

这样设计的好处是：

- 不会因为高级召回失效而直接崩掉
- 不会简单退化成“全站热门榜”
- 可以随着数据增加自然恢复到更强的个性化推荐

---

## 14. 附：PoC 实施清单（Checklist）

### 设计阶段

- [ ] 梳理现有推荐召回链路
- [ ] 定义失败场景与 fallback 触发条件
- [ ] 定义 ContextScore 指标与阈值
- [ ] 明确各层 fallback 策略

### 开发阶段

- [ ] 接入 semantic recall
- [ ] 接入 keyword recall
- [ ] 接入 popularity recall
- [ ] 接入 weak personalization recall
- [ ] 实现 Router
- [ ] 实现 merge / dedup / rank
- [ ] 实现 fallback 事件日志

### 验证阶段

- [ ] 验证空结果率是否下降
- [ ] 验证 recall 覆盖率是否提升
- [ ] 验证 CTR / 开播率是否改善
- [ ] 验证不同分层阈值的效果差异
- [ ] 验证 explore 注入比例对结果的影响

---

## 15. 下一步建议

如果后续继续推进，建议下一步补充以下配套文档：

1. **Mermaid 架构图**：将 fallback 路由与多路召回流程图示化
2. **API 设计文档**：定义请求/响应字段与 fallback 日志结构
3. **实验方案文档**：定义离线评估与线上实验方法
4. **任务拆分清单**：转成研发 Backlog / Sprint Ticket
