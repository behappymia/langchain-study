# 第 03 部分：数据与存储

## 完成摘要

- 完成日期：2026-08-09
- Git 分支：`agent/data-and-storage`
- Git commit：本文档所在的第 03 部分提交
- GitHub 链接：提交并推送后以堆叠 Draft PR 为准
- 测试结果：Ruff、Mypy strict、19 项 pytest 和持久化恢复检查全部通过
- 对应进度清单：03. 数据与存储

## 我实现了什么

这一部分为后续文档摄取和 RAG 工作流建立了三类持久化能力：

1. SQLite 业务数据库：保存文档、会话、消息和反馈；
2. Chroma 向量数据库：保存文档片段向量并执行相似度检索；
3. LangGraph SQLite checkpointer：保存 graph 每一步的状态和线程历史。

此外还实现了：

- 受控的本地文件存储；
- SHA-256 内容指纹；
- SQLite schema 版本记录；
- repository 数据访问层；
- FastAPI lifespan 统一资源初始化与释放；
- 关闭并重启资源后的持久化恢复测试。

## 最重要的概念：三种存储职责不同

```text
原始文件
  └─ data/uploads/

结构化业务数据
  └─ SQLite app.db
      ├─ documents
      ├─ conversations
      ├─ messages
      └─ feedback

语义检索数据
  └─ Chroma
      ├─ chunk text
      ├─ embedding vector
      └─ document/page metadata

工作流执行状态
  └─ SQLite checkpoints.db
      └─ thread_id 对应的 LangGraph checkpoints
```

不能因为三者都能“存数据”，就把它们混成一个数据库：

- SQLite 擅长事务、约束、关系查询和状态更新；
- Chroma 擅长根据向量距离查找语义相近内容；
- checkpointer 遵守 LangGraph 的状态快照协议，用于恢复执行，而不是保存业务表。

## 核心执行流程

### 应用启动

```text
FastAPI lifespan 启动
        ↓
连接 app.db
        ↓
执行 schema 初始化
        ↓
创建 uploads 目录
        ↓
初始化 Chroma PersistentClient
        ↓
打开 checkpoints.db
        ↓
checkpointer.setup()
        ↓
组装 ApplicationResources
        ↓
app.state.ready = True
```

任何关键存储初始化失败，lifespan 都不会进入 ready 状态。

### 应用关闭

```text
停止接收业务请求
        ↓
app.state.ready = False
        ↓
关闭 checkpointer 上下文
        ↓
释放 Chroma 引用
        ↓
关闭 SQLite 连接
```

关闭顺序与初始化顺序相反，避免下游资源仍在使用已经关闭的上游资源。

### 文档元数据写入

```text
FileStorage 保存原文件
        ↓
得到 relative_path、sha256、size_bytes
        ↓
DocumentsRepository.create()
        ↓
SQLite UNIQUE(sha256) 防止重复内容
        ↓
状态设为 pending
```

真正的文档解析、切分和 embedding 属于第 04 部分。

## 关键代码导航

| 文件 | 作用 |
| --- | --- |
| `app/domain/models.py` | 与存储层交互的不可变领域记录和枚举 |
| `app/infrastructure/schema.py` | SQLite schema 与 schema 版本 |
| `app/infrastructure/database.py` | 异步 SQLite 连接、初始化、ping 和关闭 |
| `app/infrastructure/repositories.py` | 文档、会话、消息和反馈 repository |
| `app/infrastructure/file_storage.py` | 受控目录、原子写入、SHA-256 和路径防护 |
| `app/infrastructure/vector_store.py` | Chroma 持久客户端和 LangChain 适配器 |
| `app/infrastructure/resources.py` | 所有进程级存储资源的组装与生命周期 |
| `app/main.py` | 在 FastAPI lifespan 中挂载 resources |

## SQLite 数据模型

### `documents`

保存：

- 文件名、MIME、大小；
- SHA-256；
- 受控相对路径；
- `pending/processing/ready/failed` 状态；
- chunk 数量和失败信息。

`sha256` 有唯一约束。即使两个并发请求同时上传相同内容，最终也只有一个能够插入成功。只在 Python 中“先查询再插入”无法完全避免竞争条件，所以数据库约束仍然必须存在。

### `conversations` 和 `messages`

一个 conversation 包含多条 message。外键使用：

```sql
REFERENCES conversations(id) ON DELETE CASCADE
```

删除会话时，相关消息自动删除。

### `feedback`

每条回答最多一条反馈，通过 `message_id UNIQUE` 保证；分数只能为 `-1` 或 `1`，Python 和 SQLite 都进行校验。

## Repository 模式

路由或业务服务不应该到处写 SQL：

```python
await connection.execute("SELECT ...")
```

而是调用：

```python
document = await resources.documents.require(document_id)
```

repository 负责：

- SQL 语句；
- Row 到领域对象的转换；
- UUID 和时间戳生成；
- commit；
- 重复记录和不存在记录的统一异常。

这样未来迁移 PostgreSQL 时，上层代码仍然使用同一种业务接口。

## 为什么使用 aiosqlite

FastAPI 路由和 LangGraph 调用链是异步的。直接调用同步 `sqlite3` 会阻塞事件循环。`aiosqlite` 把 SQLite 操作放到专用工作线程中，并提供 async API。

SQLite 仍然是单机数据库，不代表它适合无限并发。MVP 使用它降低运行成本，生产环境可以把 repository 实现换成 PostgreSQL。

初始化时设置：

- `foreign_keys = ON`：启用外键约束；
- `journal_mode = WAL`：改善读写并发；
- `busy_timeout = 5000`：短暂锁竞争时等待，而不是立即失败。

## 文件存储设计

### 为什么不用用户文件名作为磁盘文件名

用户可能上传：

```text
../../important.txt
```

如果直接拼接路径，可能写出数据目录。当前使用服务端 document ID 作为文件名，只保留经过校验的小写扩展名。

### 路径防护

任何相对路径都会先 `resolve()`，然后验证最终路径仍位于配置的数据根目录中。`../outside.txt` 会被拒绝。

### 原子写入

文件先写入随机临时文件，执行 flush 和 fsync 后再通过 `os.replace()` 替换目标文件。

好处是进程在写入中途失败时，不会留下一个看似正常但内容不完整的最终文件。

### SHA-256

SHA-256 是内容指纹，不依赖文件名。两个名称不同但内容完全相同的文件会得到相同 hash，数据库唯一约束据此识别重复文档。

## Chroma 设计

`ChromaResource` 负责：

- 创建本地持久化目录；
- 创建 `PersistentClient`；
- 获取或创建 collection；
- 提供 heartbeat；
- 使用 embedding 实现创建 LangChain `Chroma` 适配器；
- 按 `document_id` 删除全部片段。

这一阶段没有绑定真实 embedding 模型。测试使用 `DeterministicFakeEmbedding`，保证没有网络和费用，并且结果可以重复。

后续第 04 部分把真实 embedding provider 交给：

```python
resources.chroma.as_langchain(embeddings)
```

## LangGraph Checkpointer

业务会话消息和 graph checkpoint 有关联，但不是同一个概念：

- `messages` 表是产品可以展示和查询的业务记录；
- checkpoint 是 LangGraph 内部状态快照，包括节点状态、下一步和中间写入。

调用 graph 时使用：

```python
config = {"configurable": {"thread_id": "thread-1"}}
```

LangGraph 便可以保存和恢复这个 thread 的状态。

测试中先执行 graph 得到 `value=2`，关闭全部资源，再重新打开 `checkpoints.db`，仍能通过同一 `thread_id` 读取 `value=2`。

## ApplicationResources

`ApplicationResources` 把本进程共享的资源集中起来：

```python
resources.database
resources.documents
resources.conversations
resources.messages
resources.feedback
resources.files
resources.chroma
resources.checkpointer
```

路由以后可以从 `request.app.state.resources` 获取它们。资源只在应用启动时创建一次，不会每个请求重新连接数据库或 Chroma。

## 遇到的问题及解决方式

### 1. 不应让 Chroma 决定全部数据模型

Chroma metadata 适合检索过滤，但不适合表达会话、消息级联、反馈唯一约束和文档状态事务。因此业务数据放在 SQLite，向量数据放在 Chroma。

### 2. Checkpoint 不等于消息历史表

checkpoint 是执行引擎内部状态，schema 由 LangGraph 管理。产品消息需要稳定、可查询的业务 schema，所以单独保留 `messages` 表。

### 3. 静态类型与运行时接口不完全相同

`aiosqlite.Row` 在运行时支持按字段名访问，但类型系统不把它声明为通用 `Mapping`；repository 映射函数因此显式接受 `aiosqlite.Row`。

LangGraph 的 graph config 也显式标注为 `RunnableConfig`，使 strict Mypy 能验证 `thread_id` 配置。

### 4. Chroma 没有公开 close 方法

当前 PersistentClient 不提供公共 `close()`。资源关闭阶段清理应用持有的 collection/client 引用，不调用私有 API，避免升级 Chroma 后依赖内部实现。

## 测试与验收证据

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests
uv run pytest -m "not external"
```

验证范围：

- SQLite schema 版本和 ping；
- 文档创建、查询、状态更新和删除；
- SHA-256 重复文档约束；
- conversation/message/feedback 级联删除；
- feedback 分数校验；
- 文件保存、读取、删除和路径穿越防护；
- LangChain Chroma 写入、查询和按文档删除；
- Chroma 关闭后重新打开仍能读取向量；
- LangGraph checkpoint 关闭后重新打开仍能恢复；
- FastAPI lifespan 中所有资源处于 ready 状态。

最终结果：19 项测试通过，Mypy strict 和 Ruff 通过，测试未调用真实外部服务。

## 面试问题与参考回答

### 1. 为什么 SQLite、Chroma 和 checkpoint 要分开？

它们面向不同访问模式：SQLite 处理业务事务和关系约束，Chroma 处理语义向量检索，checkpoint 按 LangGraph 协议保存执行状态。强行合并会让数据模型和查询方式互相牵制。

### 2. 为什么去重必须有数据库唯一约束？

“先查询再插入”存在并发竞争，两个请求可能同时查询不到然后都插入。`UNIQUE(sha256)` 由数据库在最终写入点保证一致性。

### 3. 为什么 repository 不直接返回字典？

领域 dataclass 提供稳定字段、类型检查和枚举约束。上层代码不会依赖 SQLite Row，也不会到处使用容易拼错的字符串 key。

### 4. WAL 模式有什么作用？

SQLite 默认日志模式下读写互相阻塞更明显。WAL 允许读取者在写入期间继续读取已有快照，改善本地应用的并发体验，但仍不能替代生产级数据库扩展能力。

### 5. 如何防止路径穿越？

不直接采用用户文件名；使用服务端 ID 生成目标名；对最终路径执行 resolve，并确认它仍是数据根目录的子路径。

### 6. 为什么使用原子文件替换？

直接写最终文件时，进程崩溃可能留下半个文件。先写临时文件并 fsync，成功后原子 replace，外部只会看到旧的完整版本或新的完整版本。

### 7. checkpoint 和 conversation 有什么区别？

conversation 是产品层会话实体，messages 是用户可见历史；checkpoint 是 LangGraph 的执行快照，用于恢复节点状态、故障恢复和后续 human-in-the-loop。

### 8. SQLite 什么时候需要迁移 PostgreSQL？

当服务需要多实例共享数据库、较高写并发、复杂运维保障或更强事务能力时，应迁移 PostgreSQL。repository 边界降低了迁移对上层的影响。

## 30 秒项目讲解

第三阶段建立了三类存储：SQLite 保存文档、会话、消息和反馈，Chroma 保存用于语义检索的向量，LangGraph SQLite checkpointer 保存线程状态。同时实现安全文件存储、SHA-256 去重和 repository 层。所有资源由 FastAPI lifespan 初始化和释放，并通过重启测试验证业务记录、向量和 checkpoint 都能持久恢复。

## 2 分钟项目讲解

这个阶段重点解决数据职责和生命周期问题。业务数据使用异步 SQLite，schema 包含 documents、conversations、messages 和 feedback，通过外键、级联删除、状态检查和 SHA-256 唯一约束保证一致性。上层不直接写 SQL，而是通过 repository 获得强类型 dataclass，便于测试和未来迁移 PostgreSQL。

原始文件由 FileStorage 保存到受控目录，不使用用户文件名作为最终路径，并通过 resolve 防止路径穿越。写入采用临时文件加 fsync 和原子 replace，SHA-256 用于内容去重。

Chroma 只负责向量数据和相似度检索，通过 `langchain-chroma` 暴露 LangChain 适配器。LangGraph checkpoint 单独保存执行快照，与产品的消息表分离。FastAPI lifespan 统一创建 app.db、Chroma 和 checkpoints.db，只有全部成功后 readiness 才为 true。集成测试还会关闭并重新打开资源，确认三类数据都能恢复。

## 5 分钟项目讲解提纲

1. 三类存储的职责划分；
2. SQLite schema、外键和约束；
3. repository 与领域 dataclass；
4. SHA-256 去重及并发唯一约束；
5. 路径穿越防护与原子文件写入；
6. Chroma PersistentClient 与 LangChain adapter；
7. conversation/message 与 checkpoint 的区别；
8. FastAPI lifespan 的资源初始化顺序；
9. 关闭后重新打开的持久化测试；
10. SQLite 到 PostgreSQL 的生产演进路径。

## 下一部分衔接

下一部分是文档摄取，将在已有存储基础上实现：

- 文件格式、MIME 和大小校验；
- PDF、Markdown 和 TXT loader；
- metadata 规范化；
- 文本切分和稳定 chunk ID；
- 批量 embedding；
- Chroma 写入；
- `pending/processing/ready/failed` 状态机；
- 索引失败回滚、重新索引和完整删除。
