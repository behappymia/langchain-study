# 第 05 部分：检索与可信引用

## 完成摘要

- 完成日期：2026-08-10
- Git 分支：`agent/retrieval-and-citations`
- Git commit：本文档所在的第 05 部分提交
- GitHub 链接：提交并推送后以堆叠 Draft PR 为准
- 测试结果：Ruff、Mypy strict 和 47 项 pytest 全部通过
- 对应进度清单：05. 检索与引用

## 我实现了什么

第四部分解决“怎样把文档写进向量库”，第五部分解决“怎样从向量库取出可信证据”。本部分包含：

- Chroma Top-K 相似度检索；
- 按一个或多个 `document_ids` 限定检索范围；
- fetch K 与 final K 分离；
- 近似重复片段去重；
- 按 chunk ID 回取原文和 metadata；
- 多文档对比时按文档分别检索；
- 最小结果数和可选距离阈值判断证据是否充分；
- 为本次检索结果建立 `S1`、`S2` 短 ID 证据库；
- 校验回答里的引用只能来自本次证据库；
- 将短 ID 转成用户看到的 `[1]`、`[2]` 和服务端来源信息。

这一部分没有接入真实 LLM。检索和引用校验都是独立服务，下一部分的 LangGraph 只需编排它们。

## 核心执行流程

```text
用户问题 + 可选 document_ids
              ↓
       RetrievalService
              ↓
 Chroma similarity_search_with_score
         先取 fetch_k 条
              ↓
      内容近似去重
              ↓
       截取 top_k 条
              ↓
     EvidenceAssessment
              ↓
 CitationService 建立 S1/S2 证据库
              ↓
       LLM 生成 AnswerDraft
              ↓
 检查 [S#] 是否都在本次白名单
              ↓
 映射成回答 [1]/[2] + 真实来源 metadata
```

## 关键代码导航

### `app/services/retrieval.py`

`RetrievalService.retrieve()` 是普通检索入口：

1. 清理并校验问题；
2. 决定 `fetch_k` 与 `top_k`；
3. 构建 Chroma metadata filter；
4. 在线程中执行同步 Chroma 查询，避免阻塞异步事件循环；
5. 把 LangChain `Document` 转为领域对象 `RetrievedChunk`；
6. 去重并截取最终结果；
7. 生成证据充分性判断。

`retrieve_for_comparison()` 对每个文档分别调用一次检索。假设比较 A 和 B，若直接全局取 5 条，A 的高分片段可能占满 5 条，B 就没有证据。分组检索可以保证双方都有独立证据预算。

`get_by_chunk_ids()` 从 Chroma 回取指定片段，忽略不存在的 ID，并保持调用方请求的顺序。它让后续流程可以重新取得服务端保存的原文，而不是相信模型返回的正文。

### `app/services/citations.py`

`create_evidence_bank()` 只给本次检索结果分配临时短 ID：

```text
S1 → doc-a:3
S2 → doc-b:1
```

短 ID 只在本次回答中有效，不是数据库主键。

`validate()` 同时检查：

- 回答正文中的 `[S1]` 标记；
- 结构化输出中的 `citation_ids`；
- 两者是否一致；
- 每个 ID 是否属于本次 evidence bank；
- 需要有依据的回答是否至少包含一个引用。

通过校验后，服务端按正文首次出现顺序映射：

```text
[S2] → [1]
[S1] → [2]
```

引用卡片的文件名、页码、标题、段落和原文摘要全部来自 `RetrievedChunk`，不是模型生成的字段。

### `app/domain/models.py`

核心领域对象：

| 对象 | 含义 |
| --- | --- |
| `RetrievedChunk` | 一条真实检索片段及定位信息 |
| `RetrievalResult` | 问题、最终片段和证据判断 |
| `EvidenceAssessment` | 证据是否达到最低规则 |
| `EvidenceBank` | 本次回答允许使用的来源白名单 |
| `AnswerDraft` | 模型生成但尚未信任的回答 |
| `CitationValidationResult` | 已校验回答与服务端引用 |

## fetch K 为什么大于 final K

如果最终需要 5 条证据，却只从向量库取 5 条，去重后可能只剩 2 条。因此先取较大的 `fetch_k`，完成过滤和去重后再保留 `top_k`。

```text
Chroma fetch 12 条 → 去掉重复内容 → 返回 final 5 条
```

`top_k <= fetch_k` 由 Settings 启动校验和服务运行时校验共同保证。

## 文档过滤是在哪里发生的

过滤条件传给 Chroma，而不是先查全库再用 Python 删除：

```python
{"document_id": "doc-a"}
```

多个文档使用：

```python
{"document_id": {"$in": ["doc-a", "doc-b"]}}
```

这样向量库只在授权/选定范围内返回候选结果，也减少无关结果参与排序。

## 去重规则

候选片段先统一为小写、合并空白，再使用 `SequenceMatcher` 计算文本相似度。完全相同或达到配置阈值的后续片段会被丢弃。

当前默认阈值为 `0.92`。这是适合 MVP 的可解释基线，但数据量大时是潜在瓶颈，因为逐条与已保留片段比较会接近 O(n²)。生产环境可改用内容哈希、MinHash 或 embedding 聚类，并通过评测选择阈值。

## 距离值为什么不是相关概率

`similarity_search_with_score()` 返回的 score 在当前 Chroma 配置中按距离理解，通常越小越接近。但它的数值范围取决于 embedding 和距离度量，不能直接说“0.2 就是 80% 相关”。

因此：

- 排名直接使用向量库顺序；
- 距离阈值默认关闭；
- 若配置 `retrieval_max_distance`，必须先用固定评测集校准；
- `EvidenceAssessment` 保存的是 `best_distance`，不叫 confidence/probability。

## 为什么引用必须做白名单校验

LLM 可能输出看起来合理但不存在的 `[S9]`，也可能编造页码。Prompt 只能降低概率，不能形成安全边界。

本项目的边界是：

1. 服务端决定本次可用证据；
2. 模型只能选择 `S1`、`S2` 等短 ID；
3. 服务端检查短 ID；
4. 服务端从已存 metadata 生成最终引用。

所以“回答有引用格式”和“引用真实有效”是两件事。只有后端验证过，才叫可信引用。

## 证据不足规则

当前采用确定性基线：

- 最终结果数少于 `retrieval_min_results`，证据不足；
- 配置了最大距离且最佳结果仍超过阈值，证据不足；
- 否则达到最低规则。

这不是最终的语义判断。第六部分会把它放进 LangGraph 条件分支；后续评测阶段可以加入 reranker、关键词覆盖、来源多样性或 LLM judge。

## 测试与验收证据

`tests/integration/test_retrieval.py` 使用确定性 fake embedding 和临时 Chroma，验证：

- 查询结果来自正确文档；
- `document_ids` 不泄漏其他文档；
- 重复片段被消除；
- 按 chunk ID 回取保持请求顺序；
- PDF 页码被完整保留；
- 对比模式为每个文档独立返回证据；
- 空问题和单文档对比被拒绝。

`tests/unit/test_citations.py` 验证：

- `S#` 可按出现顺序映射成数字引用；
- 不存在的来源 ID 被拒绝；
- 正文标记与结构化 ID 不一致时被拒绝；
- 明确的证据不足回答可以在调用方授权后不带引用。

所有测试不访问真实模型和公网。

## 面试问题与参考回答

### 为什么不让模型直接输出文件名和页码？

因为模型输出不可信。模型只选择本次证据库中的短 ID，文件名和定位信息由服务端从 Chroma metadata 映射，才能保证来源真实存在。

### 为什么检索函数放到线程里？

当前 LangChain Chroma adapter 使用同步查询。FastAPI/LangGraph 主流程是异步的，直接调用会阻塞事件循环，所以使用 AnyIO worker thread 包装同步操作。

### Top-K 越大越好吗？

不是。K 太小可能漏召回，太大会带来噪声、更长 prompt 和更高成本。本项目拆分 fetch K 与 final K，通过后续评测调优，而不是凭感觉固定。

### 怎样防止多文档对比只检索到一份文档？

为每个 `document_id` 单独执行过滤检索并设置相同的 per-document K，之后再交给对比节点合并。

### 当前方案有哪些不足？

只有向量召回，没有 BM25、reranker 和查询改写；文本去重是 O(n²) 的近似算法；距离阈值需要按实际 embedding 校准；引用校验保证来源存在，但还没有逐句判断来源是否真正支持结论。

## 30 秒 / 2 分钟项目讲解

### 30 秒

我实现了一个可限定文档范围的 Chroma 检索层，支持 fetch K、最终 K、近似去重、chunk 回取和多文档分组检索。检索结果会生成本次请求专属的 S1/S2 白名单，模型引用经过服务端校验后才映射成带文件名、页码或标题的数字引用，从结构上拦截不存在的来源。

### 2 分钟

第四部分将文档切片写入 Chroma，第五部分负责把它们安全地取出来。普通查询先按可选 document IDs 在 Chroma 侧过滤，取 fetch K 个候选，去重后截成 final K，并根据结果数与可选距离阈值判断证据是否充足。对比查询不会全局混查，而是每份文档独立分配检索额度。

对于引用，我没有相信模型输出的文件名和页码，而是把检索结果建立成临时 evidence bank，分配 S1、S2。模型草稿只能使用这些 ID；服务端验证正文标记和结构化 ID 一致且都在白名单后，再从真实 metadata 生成 `[1]`、`[2]` 和引用卡片。该模块使用 fake embedding 与临时 Chroma 独立测试，不依赖真实 LLM，所以第六部分可以直接把检索、证据判断和引用校验编排进 LangGraph。

## 下一部分衔接

第 06 部分会定义 `QAState`，把问题分类、查询改写、普通检索、分组对比、证据不足拒答、回答生成和引用校验连接成带条件边的 LangGraph，并使用现有 SQLite checkpointer 保存会话状态。
