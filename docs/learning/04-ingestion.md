# 第 04 部分：文档摄取

## 完成摘要

- 完成日期：2026-08-10
- Git 分支：`agent/document-ingestion`
- Git commit：本文档所在的第 04 部分提交
- GitHub 链接：提交并推送后以堆叠 Draft PR 为准
- 测试结果：Ruff、Mypy strict 和 35 项 pytest 全部通过
- 对应进度清单：04. 文档摄取

## 我实现了什么

这一部分把用户提供的 PDF、Markdown 和 TXT 转换为能够被 Chroma 检索的向量片段。

完整能力包括：

- 校验扩展名、声明 MIME、文件大小、PDF 签名和 UTF-8；
- 清理用户文件名；
- PDF 按页解析并保留 1-based 页码；
- Markdown 按标题层级解析并保留标题路径；
- TXT 按段落解析并保留段落编号；
- 使用可配置 RecursiveCharacterTextSplitter 切分；
- 生成稳定的 `{document_id}:{chunk_index}`；
- 分批调用 embedding 并写入 Chroma；
- 管理 `pending → processing → ready/failed` 状态；
- embedding 中途失败时删除已经写入的部分向量；
- 支持重新索引和完整删除。

## 核心摄取流程

```text
不可信上传内容
      ↓
validate_upload
      ↓
规范文件名、MIME、SHA-256
      ↓
FileStorage 保存原文件
      ↓
documents 插入 pending
      ↓
index(document_id)
      ↓
状态改为 processing
      ↓
PDF / Markdown / TXT loader
      ↓
统一 LangChain Document
      ↓
RecursiveCharacterTextSplitter
      ↓
补充 document/chunk/source metadata
      ↓
按批次 embedding + Chroma 写入
      ├─ 全部成功 → ready + chunk_count
      └─ 任意失败 → 删除该文档全部向量 → failed
```

## 为什么要拆成 `register()` 和 `index()`

`register()` 负责：

- 输入校验；
- SHA-256 重复检查；
- 保存原始文件；
- 创建 `pending` 文档记录。

`index()` 负责：

- 将状态改成 `processing`；
- 解析、切分、embedding；
- 写入 Chroma；
- 成功改成 `ready`；
- 失败回滚并改成 `failed`。

后续 FastAPI 上传接口可以快速执行 `register()` 并返回 202，再由后台任务执行 `index()`。测试或命令行也可以调用 `ingest()` 同步完成两步。

## 上传校验

校验代码位于 `app/services/document_validation.py`。

支持的扩展名：

| 扩展名 | 规范 MIME |
| --- | --- |
| `.pdf` | `application/pdf` |
| `.md` / `.markdown` | `text/markdown` |
| `.txt` | `text/plain` |

扩展名只决定候选 loader，不能单独证明文件真实类型。因此还会检查：

- 声明 MIME 是否允许；
- PDF 前 1024 bytes 是否出现 `%PDF-` 签名；
- Markdown/TXT 是否能用 UTF-8 解码；
- 内容是否为空；
- 内容是否超过配置大小。

文件名 `../Notes.MD` 会被规范为展示名称 `Notes.MD`。磁盘文件仍然使用服务端 document ID，而不是用户文件名。

## 为什么校验层不直接保存文件

校验是纯逻辑，输入 bytes，输出 `ValidatedUpload`。它不依赖 SQLite、Chroma 或文件系统，因此：

- 单元测试速度快；
- 可以独立验证不可信输入；
- API、命令行或其他入口可以复用同一规则；
- 校验失败时不会留下任何文件和数据库记录。

## Loader 统一输出

不同格式最终统一转换为：

```python
Document(
    page_content="...",
    metadata={...},
)
```

后面的 splitter 和 ingestion 不需要判断原始格式。

### PDF

使用 pypdf 解析，每个有文本的页面生成一个 source Document：

```python
metadata = {
    "locator_type": "page",
    "page": 1,
    "source_index": 0,
}
```

对用户展示页码使用 1-based；内部 source index 从 0 开始。

当前明确拒绝：

- 加密 PDF；
- 超过页数限制的 PDF；
- 损坏 PDF；
- 没有可提取文本的扫描版 PDF。

扫描版 PDF 需要后续 OCR，不在 MVP 中假装支持。

### Markdown

解析 `#` 到 `######` 标题，并维护标题栈。

```markdown
# Main
## Child
```

对应：

```json
{"section": "Main / Child"}
```

后续引用可以显示标题路径，而不是只返回一段无法定位的文字。

### TXT

按空行分段：

```json
{
  "locator_type": "paragraph",
  "paragraph": 2
}
```

## 文本切分

使用 `RecursiveCharacterTextSplitter`，优先在自然边界切分：

```python
separators = [
    "\n\n",
    "\n",
    "。",
    ". ",
    " ",
    "",
]
```

顺序表示：

1. 优先段落；
2. 然后换行；
3. 然后中英文句子；
4. 然后空格；
5. 最后才按字符硬切。

当前 chunk size 和 overlap 按字符计算。它是 MVP 的稳定基线，后续可以根据模型 tokenizer 和评测结果升级为 token-aware splitter。

配置要求：

```text
chunk_overlap < chunk_size
```

Pydantic Settings 在应用启动前验证这个关系。

## 为什么需要 overlap

一句话可能刚好跨越两个 chunk 边界。没有 overlap 时，两边都得不到完整语义。少量重叠可以保留边界上下文，但重叠太大又会增加向量数量、成本和重复检索，因此必须通过评测调优。

## 稳定 chunk ID

每个 chunk ID：

```text
{document_id}:{chunk_index}
```

例如：

```text
doc-123:0
doc-123:1
doc-123:2
```

重新索引相同原文件和切分配置时得到相同 ID。改变切分配置时，先删除旧文档向量，再写入新的稳定序列，避免重复残留。

## Chunk metadata

每个 chunk 至少包含：

```json
{
  "document_id": "doc-123",
  "file_name": "guide.pdf",
  "chunk_index": 0,
  "content_sha256": "...",
  "locator_type": "page",
  "page": 8
}
```

Markdown 使用 `section`，TXT 使用 `paragraph`。metadata 只保留 Chroma 能接受的标量类型。

## 批量 embedding

如果文档有 1000 个 chunks，不应该一次把全部文本交给 embedding 服务，也不应该逐个产生 1000 次网络调用。

当前按配置分批：

```python
for start in range(0, len(chunks), batch_size):
    vector_store.add_documents(batch, ids=batch_ids)
```

批次大小控制：

- 单次请求大小；
- 内存占用；
- 供应商限流；
- 失败后的重试和回滚范围。

同步 LangChain/Chroma 操作通过 `anyio.to_thread.run_sync()` 执行，避免阻塞 FastAPI 事件循环。

## 状态机

```text
pending
   ↓ index()
processing
   ├─ 解析、切分、全部 embedding 成功
   │        ↓
   │      ready
   │
   └─ 任一阶段异常
            ↓
          failed
```

只有 `ready` 文档才能参与后续检索。

`failed` 记录保留原文件和简化错误信息，因此用户可以在修复模型服务或解析配置后执行 reindex。

## 为什么要回滚部分向量

假设 batch size 为 10：

```text
第 1 批成功：写入 chunk 0～9
第 2 批成功：写入 chunk 10～19
第 3 批失败
```

如果只把文档状态改成 failed，却不删除前 20 个向量，检索可能读到半完成文档。

异常路径执行：

```python
await chroma.delete_by_document_id(document_id)
```

确保最终状态是：

```text
ready  → 完整索引
failed → 零向量
```

测试使用“第二批必定失败”的 embedding 实现，证明第一批已经写入后仍能完整回滚。

## 重新索引

```python
await service.reindex(document_id)
```

内部复用 `index()`：

1. 状态改为 processing；
2. 删除该文档旧向量；
3. 从受控文件存储重新读取原文件；
4. 重新解析、切分和 embedding；
5. 成功后更新 ready 和 chunk count。

## 完整删除

删除顺序：

```text
文档状态改为 processing
        ↓
删除 Chroma 向量
        ↓
删除原始文件
        ↓
删除 documents 记录
```

删除完成后，业务记录、向量和原文件都不存在。

## 为什么测试不用真实 embedding

真实 embedding 存在：

- API Key；
- 网络依赖；
- 调用费用；
- 限流；
- 模型版本变化；
- 测试不确定性。

正常测试使用 `DeterministicFakeEmbedding`，失败测试使用可控的 `FailOnSecondBatchEmbeddings`。IngestionService 依赖 LangChain `Embeddings` 接口，因此接入真实供应商时不需要重写摄取流程。

## 关键代码导航

| 文件 | 作用 |
| --- | --- |
| `app/services/document_validation.py` | 不可信上传校验和规范化 |
| `app/infrastructure/loaders.py` | PDF、Markdown、TXT 解析 |
| `app/services/ingestion.py` | 注册、索引、状态、回滚、重建、删除 |
| `app/core/config.py` | chunk、batch、PDF 页数配置 |
| `tests/unit/test_document_validation.py` | 输入边界测试 |
| `tests/unit/test_loaders.py` | 三种格式和定位 metadata 测试 |
| `tests/integration/test_ingestion.py` | 完整摄取和部分失败回滚测试 |

## 测试与验收证据

测试覆盖：

- 文件名规范化；
- 不支持格式；
- MIME 不匹配；
- 空文件、超大文件、非 UTF-8；
- PDF 签名和页数限制；
- Markdown 标题路径；
- TXT 段落编号；
- PDF 1-based 页码；
- pending、processing、ready、failed；
- 稳定 chunk ID；
- Chroma metadata；
- embedding 分批；
- 第二批失败后的完整向量回滚；
- SHA-256 重复上传；
- reindex 不产生重复向量；
- 删除业务记录、向量和原文件。

最终结果：35 项 pytest、strict Mypy 和 Ruff 全部通过，不调用真实模型或网络。

## 面试问题与参考回答

### 1. 文档摄取为什么需要状态机？

解析和 embedding 可能是长任务并且会失败。状态机让 API 和用户知道文档是在等待、处理中、可用还是失败，也防止未完成文档进入检索。

### 2. 为什么不能只验证扩展名？

扩展名由用户控制。还需要检查 MIME、PDF magic bytes 或文本编码，降低把任意内容交给错误解析器的风险。

### 3. 为什么 loader 输出统一的 LangChain Document？

统一后，切分、metadata、embedding 和 Chroma 写入不需要了解原始格式。增加新 loader 时只需实现格式到 Document 的转换。

### 4. chunk size 和 overlap 如何选择？

过小会丢失上下文并增加向量数量，过大会引入无关内容并占用模型上下文。overlap 缓解边界语义丢失，但会增加重复。最终应在固定评测集上比较 Recall@K、忠实度、延迟和成本。

### 5. 为什么 chunk ID 要稳定？

稳定 ID 支持幂等重建、精确删除、引用映射和问题排查。否则同一文档每次重建都会产生无法关联的新随机 ID。

### 6. embedding 中途失败怎么办？

捕获异常后按 document ID 删除已经写入的所有 chunks，将文档置为 failed 并保留原文件，以便后续重建。这样检索不会看到半成品。

### 7. 为什么同步 Chroma 操作要放到线程？

FastAPI 使用 asyncio。同步的解析或 Chroma 调用会阻塞事件循环，使其他请求无法及时处理。`anyio.to_thread.run_sync` 把阻塞操作移到工作线程。

### 8. 扫描 PDF 怎么处理？

pypdf 只能提取文本层。扫描 PDF 应明确报“无可提取文本”，后续增加 OCR 管线；不能让空文本进入 embedding 并假装索引成功。

## 30 秒项目讲解

第四阶段实现文档摄取管线。上传内容先经过扩展名、MIME、大小、PDF 签名和 UTF-8 校验，再由 PDF、Markdown、TXT loader 统一转换为 LangChain Document。文本经过可配置切分，生成稳定 chunk ID，并分批 embedding 写入 Chroma。文档使用 pending、processing、ready、failed 状态机；任何批次失败都会删除该文档已写入的所有向量，避免半完成索引。

## 2 分钟项目讲解

摄取分成 register 和 index。register 处理不可信输入、SHA-256 去重、原文件保存和 pending 记录，因此未来 API 可以快速返回 202。index 把文档改成 processing，根据格式解析：PDF 保留页码，Markdown 保留标题路径，TXT 保留段落编号。所有格式统一成 LangChain Document，再用 RecursiveCharacterTextSplitter 按自然边界切分。

每个 chunk 使用 `{document_id}:{chunk_index}` 稳定 ID，metadata 包含文档 ID、文件名、内容 hash 和来源定位。embedding 按配置分批执行，同步操作放到工作线程。如果任何批次失败，系统按 document ID 删除所有已写向量并将文档设为 failed，原文件仍然保留用于 reindex。测试专门让第二批 embedding 失败，验证部分写入确实会回滚。整个测试不依赖真实模型。

## 下一部分衔接

下一部分是检索与引用，将基于当前 Chroma chunks 实现：

- Top-K 相似度检索；
- 按 document IDs 过滤；
- 结果去重；
- 按 chunk ID 回取正文；
- compare 模式按文档分别检索；
- 本次请求来源短 ID；
- 服务端引用白名单和展示编号；
- 证据充分性的初始判断。
