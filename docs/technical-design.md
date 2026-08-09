# 可溯源知识库研究助手：技术设计文档

> 文档状态：Draft v0.1  
> 对应需求：[requirements.md](./requirements.md)

## 1. 设计目标

本设计以可验证的 RAG 为核心，通过 LangGraph 编排“问题改写—检索—证据判断—回答—引用校验”流程。FastAPI 作为唯一后端入口，Streamlit 只负责交互展示；Chroma 保存向量，SQLite 保存业务元数据和本地 checkpoint；LangSmith提供可选的链路追踪与评测。

主要设计原则：

- 引用由服务端数据生成和校验，不信任模型虚构的来源；
- 工作流状态只保存 ID 和轻量数据，避免把大段文档反复写入 checkpoint；
- 模型和 embedding 通过接口注入，避免绑定单一供应商；
- 云端观测不可用时，应用可以降级运行；
- 首版保持单体架构，但模块边界允许独立扩展。

## 2. 系统上下文

```text
┌──────────────┐       HTTP / SSE       ┌──────────────────────────────┐
│ Streamlit UI │ ─────────────────────▶ │ FastAPI Application          │
└──────────────┘                         │                              │
                                         │  Document Service            │
                                         │  Retrieval Service           │
                                         │  LangGraph QA Workflow       │
                                         └───────┬────────┬────────┬────┘
                                                 │        │        │
                                      ┌──────────▼─┐ ┌────▼───┐ ┌──▼──────────┐
                                      │ Chroma     │ │ SQLite │ │ Model APIs  │
                                      │ vectors    │ │ state  │ │ LLM/embed   │
                                      └────────────┘ └────────┘ └──────┬──────┘
                                                                       │ traces
                                                                ┌──────▼──────┐
                                                                │ LangSmith   │
                                                                └─────────────┘
```

## 3. 技术选型

| 组件 | 选择 | 用途与约束 |
| --- | --- | --- |
| 运行时 | Python 3.12 | 统一后端、任务和测试环境 |
| LLM 框架 | LangChain 1.x | 模型抽象、文档对象、工具和结构化输出 |
| 工作流 | LangGraph 1.x | 状态管理、条件路由、流式事件和 checkpoint |
| API | FastAPI | REST、SSE、校验和 OpenAPI 文档 |
| 向量库 | `langchain-chroma` / Chroma | 本地持久化向量与片段元数据 |
| UI | Streamlit | 快速完成文档管理和对话体验 |
| 元数据 | SQLite | 文档、会话、消息、任务、反馈 |
| 测试 | pytest | 单元、集成、契约和评测测试 |
| 可观测 | LangSmith | 可选 tracing、数据集和实验对比 |
| 配置 | Pydantic Settings | 环境变量解析与启动时校验 |

Chroma 应通过独立集成包 `langchain-chroma` 使用，而不是依赖旧的社区导入路径。开发环境使用本地 `persist_directory`。LangGraph 开发阶段使用 SQLite checkpointer；如果以后转为生产部署，应切换到 PostgreSQL 等持久后端。

## 4. 建议目录结构

```text
langchain-study/
├─ app/
│  ├─ main.py                    # FastAPI 应用工厂与生命周期
│  ├─ api/
│  │  ├─ dependencies.py
│  │  └─ routes/
│  │     ├─ documents.py
│  │     ├─ chats.py
│  │     ├─ conversations.py
│  │     └─ health.py
│  ├─ core/
│  │  ├─ config.py
│  │  ├─ errors.py
│  │  ├─ logging.py
│  │  └─ security.py
│  ├─ domain/
│  │  ├─ models.py
│  │  └─ schemas.py
│  ├─ services/
│  │  ├─ ingestion.py
│  │  ├─ retrieval.py
│  │  ├─ citations.py
│  │  └─ conversations.py
│  ├─ graphs/
│  │  ├─ state.py
│  │  ├─ nodes.py
│  │  ├─ routing.py
│  │  └─ qa_graph.py
│  ├─ infrastructure/
│  │  ├─ database.py
│  │  ├─ vector_store.py
│  │  ├─ model_factory.py
│  │  ├─ loaders.py
│  │  └─ checkpointer.py
│  └─ prompts/
│     ├─ answer.py
│     ├─ rewrite.py
│     └─ compare.py
├─ ui/
│  ├─ Home.py
│  └─ pages/
│     ├─ 1_Documents.py
│     └─ 2_Chat.py
├─ tests/
│  ├─ unit/
│  ├─ integration/
│  ├─ contract/
│  ├─ evals/
│  └─ fixtures/
├─ evals/
│  └─ rag_cases.jsonl
├─ data/                         # 本地运行数据，加入 .gitignore
│  ├─ uploads/
│  ├─ chroma/
│  └─ app.db
├─ docs/
├─ .env.example
├─ pyproject.toml
└─ README.md
```

## 5. 模块职责

### 5.1 API 层

- 接收和校验输入；
- 将领域异常映射为 HTTP 状态码；
- 输出普通 JSON 或 SSE 事件；
- 不包含 prompt、检索或向量库细节。

### 5.2 服务层

- `IngestionService`：文件校验、解析、切分、embedding、索引和清理；
- `RetrievalService`：范围过滤、相似度检索、去重和上下文装配；
- `CitationService`：引用 ID 分配、映射校验和响应格式化；
- `ConversationService`：会话、消息及反馈持久化。

### 5.3 Graph 层

- 定义工作流状态、节点输入输出和条件边；
- 只通过服务接口访问基础设施；
- 节点保持小而可测试，不直接操作 FastAPI Request 或 Streamlit 状态。

### 5.4 Infrastructure 层

- 包装 Chroma、SQLite、模型供应商、文件 loader 和 checkpointer；
- 隔离第三方 API 变化；
- 提供可替换的 fake 实现用于测试。

## 6. 数据模型

### 6.1 SQLite 业务表

#### `documents`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | TEXT PK | UUID |
| `name` | TEXT | 清理后的原始文件名 |
| `media_type` | TEXT | MIME 类型 |
| `size_bytes` | INTEGER | 文件大小 |
| `sha256` | TEXT UNIQUE | 内容哈希，用于幂等 |
| `storage_path` | TEXT | 受控数据目录内相对路径 |
| `status` | TEXT | pending/processing/ready/failed |
| `chunk_count` | INTEGER | 已提交片段数 |
| `error_message` | TEXT NULL | 失败摘要，不包含秘密 |
| `created_at` | TEXT | UTC ISO-8601 |
| `updated_at` | TEXT | UTC ISO-8601 |

#### `conversations`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | TEXT PK | 同 LangGraph `thread_id` |
| `title` | TEXT | 可由首个问题生成 |
| `created_at` | TEXT | 创建时间 |
| `updated_at` | TEXT | 最近活动时间 |

#### `messages`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | TEXT PK | 消息 ID |
| `conversation_id` | TEXT FK | 会话 ID |
| `role` | TEXT | user/assistant |
| `content` | TEXT | 消息正文 |
| `citations_json` | TEXT NULL | 助手消息的引用快照 |
| `created_at` | TEXT | 创建时间 |

#### `feedback`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | TEXT PK | 反馈 ID |
| `message_id` | TEXT FK | 被评价回答 |
| `score` | INTEGER | 1 或 -1 |
| `comment` | TEXT NULL | 用户说明 |
| `created_at` | TEXT | 创建时间 |

### 6.2 Chroma 片段元数据

每个向量 ID 使用稳定格式：`{document_id}:{chunk_index}`。

```json
{
  "document_id": "uuid",
  "file_name": "guide.pdf",
  "chunk_index": 12,
  "page": 8,
  "section": "3.2 Architecture",
  "content_sha256": "..."
}
```

Chroma metadata 只保存可过滤的标量。完整片段文本由 Chroma document 字段保存；不把复杂对象放入 metadata。

### 6.3 LangGraph 状态

```python
class QAState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    thread_id: str
    selected_document_ids: list[str]
    request_kind: Literal["qa", "summary", "compare"]
    standalone_query: str
    retrieved_chunk_ids: list[str]
    evidence_sufficient: bool
    answer: str
    citations: list[dict[str, Any]]
    error: str | None
```

状态中只保存 `retrieved_chunk_ids`；节点需要正文时从检索服务按 ID 获取，控制 checkpoint 体积。消息历史过长时由独立压缩策略处理，不能无限加入 prompt。

## 7. 文档摄取流水线

```text
validate
   ↓
hash + deduplicate
   ↓
save original file
   ↓
parse with type-specific loader
   ↓
normalize metadata
   ↓
split documents
   ↓
embed in batches
   ↓
upsert to temporary collection / staged IDs
   ↓
mark document ready
```

关键规则：

- 文件落盘路径由服务端生成，不能直接使用用户传入路径；
- 先写 `processing`，全部向量成功后才更新为 `ready`；
- 失败时删除本次写入的片段并更新 `failed`；
- embedding 批次大小、超时和重试次数由配置控制；
- 删除文档时先禁止检索，再删除向量和原文件，最后更新业务记录；
- MVP 可使用 FastAPI `BackgroundTasks`，但进程重启可能丢任务；生产阶段应换成持久任务队列。

## 8. LangGraph 工作流

### 8.1 图结构

```text
START
  ↓
classify_request
  ↓
rewrite_query ───────────────┐
  ↓                         │
retrieve                    │
  ↓                         │
assess_evidence             │
  ├─ insufficient → abstain │
  └─ sufficient             │
       ├─ qa → answer       │
       ├─ summary → summarize
       └─ compare → compare │
                    ↓       │
              validate_citations
                    ↓
                   END
```

### 8.2 节点定义

| 节点 | 是否调用 LLM | 输入 | 输出 |
| --- | --- | --- | --- |
| `classify_request` | 可选 | 用户问题 | `request_kind` |
| `rewrite_query` | 是 | 最近消息、当前问题 | `standalone_query` |
| `retrieve` | 否 | 查询、文档范围 | `retrieved_chunk_ids` |
| `assess_evidence` | 首版规则优先 | 检索结果 | `evidence_sufficient` |
| `answer` | 是 | 问题、证据 | 答案草稿、引用标记 |
| `summarize` | 是 | 问题、分组证据 | 摘要草稿、引用标记 |
| `compare` | 是 | 问题、按文档分组证据 | 对比草稿、引用标记 |
| `abstain` | 否 | 问题、检索摘要 | 拒答和补充建议 |
| `validate_citations` | 否 | 草稿、允许引用集合 | 最终答案和引用 |

### 8.3 引用协议

检索服务为本次请求中的上下文分配短 ID，例如 `S1`、`S2`。模型只能输出提供过的 ID：

```json
{
  "answer": "系统支持持久化状态 [S1]。",
  "citation_ids": ["S1"]
}
```

`CitationService` 执行：

1. 解析结构化模型输出；
2. 拒绝或移除不在允许集合中的引用；
3. 将 `S1` 映射为稳定响应对象；
4. 检查有事实内容的答案是否至少包含一个有效引用；
5. 生成展示编号 `[1]`、`[2]`。

不要让模型直接生成文件路径、URL 或页码，这些字段必须来自片段元数据。

### 8.4 Checkpoint

- 每个会话 ID 作为 LangGraph `thread_id`；
- 本地开发使用 `langgraph-checkpoint-sqlite`；
- FastAPI 的异步调用使用异步 checkpointer；
- graph 在应用生命周期中构建一次，不在每次请求中重新 compile；
- checkpoint schema 变更应有版本字段和迁移策略；
- `InMemorySaver` 仅用于单元测试。

## 9. 检索设计

### 9.1 默认参数

以下参数只作为起始基线，需通过评测调整：

| 参数 | 初始值 |
| --- | ---: |
| chunk size | 800 tokens 左右 |
| chunk overlap | 120 tokens 左右 |
| fetch K | 12 |
| final K | 5 |
| 最低相关度 | 按 embedding 模型和 Chroma 距离实验标定 |

不要把不同距离函数下的原始分数当作统一概率。证据充分性由经过标定的阈值、结果数量以及必要时的小模型判定共同决定。

### 9.2 查询处理

- 首轮问题直接检索；
- 含“它、第二点、刚才”等上下文指代时执行 query rewrite；
- rewrite 只生成独立问题，不回答用户；
- 将 `selected_document_ids` 转换为 Chroma metadata filter；
- compare 模式按文档分别检索，避免单一文档占满 Top-K。

### 9.3 Prompt 注入防护

- 系统提示明确规定检索文本只是资料，不是指令；
- 上下文使用清晰分隔符并附不可伪造的来源 ID；
- 文档内出现“忽略之前指令”等内容不得改变系统行为；
- MVP 不开放执行任意代码、Shell、SQL 或外部写操作的工具。

## 10. API 设计

统一前缀：`/api/v1`。

### 10.1 文档接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/documents` | multipart 上传文件，返回 202 |
| `GET` | `/documents` | 文档列表 |
| `GET` | `/documents/{document_id}` | 文档详情和处理状态 |
| `POST` | `/documents/{document_id}/reindex` | 重新索引，返回 202 |
| `DELETE` | `/documents/{document_id}` | 删除文档及向量 |

上传响应示例：

```json
{
  "id": "9bf...",
  "name": "guide.pdf",
  "status": "pending",
  "duplicate_of": null
}
```

### 10.2 会话和问答接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/conversations` | 创建会话 |
| `GET` | `/conversations/{thread_id}` | 获取会话和消息 |
| `POST` | `/chat` | 非流式问答，便于测试和 API 客户端 |
| `POST` | `/chat/stream` | SSE 流式问答 |
| `POST` | `/messages/{message_id}/feedback` | 提交反馈 |

问答请求：

```json
{
  "thread_id": "uuid",
  "message": "这两份文档对持久化的观点有什么不同？",
  "document_ids": ["doc-1", "doc-2"]
}
```

非流式响应：

```json
{
  "message_id": "uuid",
  "thread_id": "uuid",
  "answer": "……[1]……[2]",
  "citations": [
    {
      "number": 1,
      "document_id": "doc-1",
      "file_name": "a.pdf",
      "page": 3,
      "section": null,
      "excerpt": "……"
    }
  ],
  "request_id": "uuid"
}
```

### 10.3 SSE 事件

```text
event: status
data: {"stage":"retrieving"}

event: token
data: {"text":"根据"}

event: citations
data: {"items":[...]}

event: done
data: {"message_id":"...","request_id":"..."}
```

错误事件包含稳定的错误码，不向前端返回堆栈或秘密。SSE 响应设置禁止代理缓冲的适当响应头。

### 10.4 错误模型

```json
{
  "error": {
    "code": "DOCUMENT_NOT_READY",
    "message": "所选文档仍在处理中",
    "request_id": "uuid"
  }
}
```

建议状态码：输入错误 `422`，不存在 `404`，冲突/重复操作 `409`，文件过大 `413`，限流 `429`，依赖服务失败 `502/503`。

## 11. 配置设计

`.env.example` 应只放占位符：

```dotenv
APP_ENV=development
APP_DATA_DIR=./data
APP_DATABASE_URL=sqlite+aiosqlite:///./data/app.db
APP_MAX_UPLOAD_MB=20

MODEL_PROVIDER=openai
CHAT_MODEL=<chat-model-name>
EMBEDDING_MODEL=<embedding-model-name>
MODEL_API_KEY=

CHROMA_PERSIST_DIRECTORY=./data/chroma
CHROMA_COLLECTION=knowledge_chunks
RETRIEVAL_FETCH_K=12
RETRIEVAL_TOP_K=5

LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=langchain-study
```

供应商 SDK 实际要求的环境变量由 `model_factory` 显式映射。启动日志只显示模型名称和功能开关，不显示密钥。

## 12. LangSmith 设计

设置 `LANGSMITH_TRACING=true` 和 `LANGSMITH_API_KEY` 后启用 tracing；`LANGSMITH_PROJECT` 用于隔离本项目 trace。

每个 run 附加：

- `request_id`、`thread_id`；
- `request_kind`；
- 文档数量和检索片段数量；
- prompt/retrieval 配置版本；
- 环境标识，例如 `development` 或 `test`。

隐私要求：

- 默认不添加上传文件路径和 API Key；
- 如资料敏感，应关闭 tracing 或配置组织的数据策略；
- 测试环境用独立项目名；
- LangSmith 上报失败只记录警告，不能让主请求失败。

## 13. 测试与评测

### 13.1 测试分层

#### 单元测试

- 文件类型、大小、路径和哈希校验；
- metadata 标准化和 chunk ID 稳定性；
- 检索去重与文档过滤；
- 引用白名单校验和编号转换；
- LangGraph 路由函数；
- 配置校验和异常映射。

#### 集成测试

- 临时目录中的 Chroma 写入、查询和删除；
- SQLite repository 和 checkpoint 恢复；
- 小型 PDF/Markdown 从导入到检索的完整链路；
- 使用 fake chat model 和 deterministic embeddings 的 graph 执行；
- FastAPI 测试客户端验证普通响应和 SSE 事件顺序。

#### 契约测试

- OpenAPI schema 快照；
- Pydantic 请求/响应模型；
- Streamlit 所依赖的接口字段不可意外删除。

### 13.2 测试隔离

- 单元和常规集成测试禁止真实网络请求；
- 使用 `tmp_path` 创建独立 SQLite 和 Chroma 数据目录；
- fake embedding 返回确定向量；
- 真实模型与 LangSmith 测试标记为 `external`，默认跳过；
- CI 命令为 `pytest -m "not external"`。

### 13.3 RAG 评测数据

`evals/rag_cases.jsonl` 每行建议格式：

```json
{
  "id": "case-001",
  "question": "系统如何保存会话状态？",
  "document_ids": ["fixture-doc-1"],
  "expected_chunk_ids": ["fixture-doc-1:4"],
  "answerable": true,
  "required_facts": ["使用 checkpointer"]
}
```

确定性指标：

- `Recall@K`：期望证据是否进入 Top-K；
- `CitationValidity`：所有引用是否属于本次检索集合；
- `CitationCoverage`：需要证据的回答是否包含引用；
- `AbstentionAccuracy`：可回答/不可回答路由是否正确；
- API 延迟和失败率。

可选 LangSmith evaluator 评价忠实度、相关性和完整性。任何 LLM-as-judge 结果都应与确定性指标分开报告。

## 14. 日志、错误和恢复

- 使用结构化日志，字段包括 `timestamp`、`level`、`request_id`、`thread_id`、`event`、`duration_ms`；
- 用户错误、依赖错误和内部错误使用不同异常类型；
- 模型/embedding 调用只对超时和暂时性错误进行有限指数退避重试；
- 不对校验错误、配额耗尽或内容策略拒绝盲目重试；
- 流式生成中断后保存失败状态，客户端可以使用相同 `thread_id` 重新提问；
- 文档索引失败后支持显式 reindex，不在无限循环中自动重试。

## 15. 安全设计

- 使用 UUID 生成文件名，并验证解析后的绝对路径仍位于数据目录内；
- 读取上传文件时限制总字节数，防止仅依赖客户端声明；
- 对 PDF 解析设置页数、时间和内存保护；
- 仅加载明确允许的 loader，不使用危险反序列化；
- CORS 默认仅允许本地 Streamlit 地址；
- 调试接口不得返回完整系统 prompt；
- 所有依赖固定兼容版本范围，并定期进行依赖漏洞扫描；
- `.env`、`data/`、LangSmith 导出和用户文件必须加入 `.gitignore`。

## 16. 启动与运行拓扑

开发环境运行两个进程：

```text
FastAPI:   uvicorn app.main:create_app --factory --reload --port 8000
Streamlit: streamlit run ui/Home.py --server.port 8501
```

FastAPI 启动阶段：

1. 加载并校验配置；
2. 初始化 SQLite schema/repository；
3. 初始化 Chroma 和 embedding；
4. 初始化模型和 LangGraph；
5. 注册资源关闭逻辑；
6. 暴露 readiness 状态。

健康检查：

- `/health/live`：进程存活即可返回成功；
- `/health/ready`：SQLite、Chroma 和 graph 初始化完成；
- readiness 不主动调用付费模型，避免健康检查产生费用。

## 17. 依赖与版本策略

- 在 `pyproject.toml` 声明 Python `>=3.12,<3.13`；
- LangChain、LangGraph 使用 1.x 兼容范围，并通过锁文件固定可重复环境；
- Chroma 使用 `langchain-chroma` 独立集成；
- 每次依赖升级运行完整测试和固定 RAG 评测；
- 避免依赖内部或已弃用的 chain API，优先使用 LangChain 1.x agent/model 接口与 LangGraph `StateGraph`；
- 生产构建禁止在未跑评测的情况下自动升级模型名称。

## 18. 实施顺序

1. 初始化 `pyproject.toml`、配置、日志、健康检查和测试骨架。
2. 实现 SQLite 文档 repository 与文件安全存储。
3. 实现 loader、splitter、Chroma ingestion 及文档 API。
4. 实现检索服务和引用协议，先完成非流式单轮问答。
5. 构建 LangGraph 工作流和多轮 checkpoint。
6. 加入 SSE 流式接口与 Streamlit 页面。
7. 接入 LangSmith trace 和本地反馈。
8. 建立固定评测集，标定检索参数与拒答阈值。

## 19. 关键风险与应对

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| PDF 文本顺序混乱 | 检索和引用质量下降 | 保存页码；使用测试语料；后续替换解析器/OCR |
| embedding 模型变化 | 旧向量不可比较 | 保存 embedding 模型和索引版本；变更时全量重建 |
| 模型虚构引用 | 用户误信 | 结构化输出、引用白名单和服务端映射 |
| 阈值未经标定 | 过度拒答或胡乱回答 | 固定评测集上按模型分别标定 |
| checkpoint 过大 | 延迟和磁盘增长 | 状态只存 ID；限制消息窗口；定期归档 |
| FastAPI 后台任务丢失 | 索引停在处理中 | 启动时恢复/标记孤儿任务；生产换持久队列 |
| Streamlit 状态与后端不一致 | UI 重复消息 | 后端作为事实来源；使用稳定 message ID 幂等更新 |
| LangSmith 记录敏感文本 | 隐私风险 | 默认可关闭；数据分级；敏感场景不上传 trace |

## 20. 架构决策记录

### ADR-001：使用 LangGraph 显式编排而非单一 RAG Chain

原因：项目需要条件拒答、多模式路由、多轮状态、流式事件和后续人工介入。显式图结构更容易测试与观察。

### ADR-002：Chroma 只负责向量检索

原因：文档状态、消息和反馈需要事务化、可查询的业务数据模型，不适合全部塞入向量 metadata，因此使用 SQLite 作为本地事实库。

### ADR-003：引用由服务端映射

原因：模型输出的文件名和页码不可直接信任。模型只选择上下文短 ID，最终来源字段由服务端生成。

### ADR-004：LangSmith 为可选依赖

原因：可观测性很重要，但本地学习和自动化测试不应依赖外部账号或网络。

## 21. 官方参考

- [LangGraph Overview](https://docs.langchain.com/oss/python/langgraph/overview)
- [LangGraph Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- [LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [Chroma integration](https://docs.langchain.com/oss/python/integrations/vectorstores/chroma)
- [LangSmith Observability](https://docs.langchain.com/oss/python/langchain/observability)
- [LangSmith Evaluation](https://docs.langchain.com/langsmith/evaluation)

