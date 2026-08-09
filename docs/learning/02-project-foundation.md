# 第 02 部分：工程基础

## 完成摘要

- 完成日期：2026-08-09
- Git 分支：`agent/project-foundation`
- Git commit：本文档所在的第 02 部分提交
- GitHub 链接：提交并推送后以 Draft PR 为准
- 测试结果：Ruff、Mypy strict、pytest 和真实 FastAPI 启动检查全部通过
- 对应进度清单：02. 工程基础

## 我实现了什么

这一部分把只有设计文档的空仓库变成了一个可安装、可启动、可测试的 Python 3.12 工程。

主要成果：

- 使用 `pyproject.toml` 统一管理项目元数据、运行依赖和开发依赖；
- 使用 `uv.lock` 固定完整依赖图；
- 建立 `app`、`ui`、`tests`、`evals` 分层目录；
- 使用 Pydantic Settings 从环境变量读取并校验配置；
- 创建 FastAPI 应用工厂与 lifespan；
- 提供 liveness 和 readiness 健康检查；
- 为每个请求生成或传递 `X-Request-ID`；
- 使用标准库输出结构化 JSON 日志；
- 创建 Streamlit 起始页面；
- 配置 Ruff、Mypy strict 和 pytest；
- 编写配置、日志、健康检查和 OpenAPI 契约测试。

这一阶段没有实现数据库、Chroma 初始化和知识库业务。它们属于后续部分，避免工程基础提交混入未完成的业务代码。

## 核心执行流程

### 应用启动

```text
读取 .env 和系统环境变量
          ↓
Pydantic Settings 校验
          ↓
create_app() 创建 FastAPI
          ↓
注册 RequestIdMiddleware
          ↓
注册 health routes
          ↓
lifespan 设置 ready = true
          ↓
开始接收请求
```

应用关闭时，lifespan 会把 readiness 状态恢复为 false，并记录停止事件。后续数据库、Chroma 和 LangGraph 资源也会在同一生命周期中初始化和释放。

### HTTP 请求

```text
客户端请求
    ↓
读取 X-Request-ID
    ↓
格式合法？── 否 → 生成 UUID
    │
    是
    ↓
写入 ContextVar
    ↓
执行 FastAPI 路由
    ↓
记录状态码和耗时
    ↓
响应带回 X-Request-ID
```

`ContextVar` 让同一个异步请求链路中的日志自动携带 request ID，同时不同并发请求不会互相污染。

### 健康检查

- `/health/live` 只判断进程是否能响应；
- `/health/ready` 判断应用级资源是否完成初始化；
- 当前阶段 readiness 在 lifespan 启动完成后为 true；
- 后续会把 SQLite、Chroma 和 LangGraph 初始化结果纳入 readiness；
- 健康检查不会调用付费模型。

## 关键代码导航

| 文件 | 作用 |
| --- | --- |
| `pyproject.toml` | 依赖、Python 版本、Ruff、Mypy、pytest 配置 |
| `uv.lock` | 固定所有直接和间接依赖版本 |
| `app/main.py` | FastAPI 应用工厂、lifespan 和启动入口 |
| `app/core/config.py` | 环境变量配置及启动校验 |
| `app/core/logging.py` | JSON 日志 formatter |
| `app/core/middleware.py` | 请求 ID、耗时和访问日志 |
| `app/api/routes/health.py` | liveness/readiness 接口 |
| `tests/conftest.py` | 测试应用与 TestClient fixture |
| `tests/unit/` | 配置和日志单元测试 |
| `tests/integration/` | FastAPI 生命周期和健康检查测试 |
| `tests/contract/` | OpenAPI 对外契约检查 |

## 设计选择与替代方案

### 为什么使用 `pyproject.toml`

`pyproject.toml` 是现代 Python 项目统一的构建和工具配置入口，可以同时管理包信息、依赖、pytest、Ruff 和 Mypy，减少多个配置文件相互漂移。

替代方案包括 `requirements.txt`、`setup.py` 或 Conda 环境文件。它们仍可使用，但依赖声明、开发依赖和工具配置会更分散。

### 为什么使用 uv 和锁文件

`pyproject.toml` 中的版本范围表达“允许哪些版本”，`uv.lock` 表达“这次实际安装哪些版本”。只有前者无法保证两台机器得到完全相同的间接依赖。

`uv sync --extra dev` 会根据锁文件创建或同步 `.venv`，开发者不需要手工逐个安装包。

### 为什么使用应用工厂

直接在全局创建所有资源会让测试难以注入配置，也不利于正确释放连接。`create_app(settings)` 允许测试使用独立配置，并为后续数据库、Chroma 和 graph 提供统一生命周期。

模块级 `app = create_app()` 仍保留，方便 Uvicorn 使用 `app.main:app` 启动。

### 为什么区分 liveness 和 readiness

进程活着不代表能够服务。如果数据库或向量库没有初始化完成，liveness 可以仍为成功，避免平台不断重启进程；readiness 返回失败，让流量暂时不要进入该实例。

### 为什么使用标准库 JSON 日志

首版只需要稳定的结构化字段，标准库已经足够，并减少额外依赖。后期如果需要复杂 processor、日志脱敏或 OpenTelemetry，可以在不改变业务调用方式的前提下替换实现。

### 为什么接受客户端 Request ID 但要校验

调用方传入的 request ID 有利于跨系统追踪，但原样接受任意字符串可能造成日志注入或超长字段。当前只接受 1～128 位字母、数字、点、下划线和连字符；其他输入替换为 UUID。

### 为什么配置 LangSmith 但默认关闭

LangSmith 对 Agent trace 和评测有价值，但工程的本地启动和自动测试不能依赖外部账号或网络。因此 `.env.example` 默认设置 `LANGSMITH_TRACING=false`。

## 依赖结构

运行依赖分为几组：

- Web：FastAPI、Uvicorn、python-multipart；
- Agent：LangChain 1.x、LangGraph 1.x；
- 检索：`langchain-chroma`；
- UI：Streamlit；
- 配置：Pydantic Settings；
- 观测：LangSmith。

开发依赖包括 pytest、pytest-asyncio、Ruff、Mypy 和 Starlette 当前使用的 `httpx2` 测试客户端。

具体解析版本以 `uv.lock` 为准，不在代码中依赖机器上全局安装的包。

## 遇到的问题及解决方式

### 1. Git 拒绝操作仓库

当前工作区的所有者和执行用户不同，Git 启用了 dubious ownership 防护。解决方式是只把当前明确路径加入 `safe.directory`，没有使用 `safe.directory=*` 放宽所有仓库。

### 2. 沙箱中无法访问 PyPI

首次 `uv lock` 因网络权限失败。确认失败来自网络限制后，使用经过授权的外部网络完成依赖解析和安装，没有绕过依赖锁定。

### 3. Starlette 测试客户端依赖发生迁移

当前 Starlette 优先使用 `httpx2`，旧 `httpx` 路径会产生弃用警告。最初假设的版本范围无法解析，通过检查已安装 Starlette 的包元数据，最终选择其声明兼容的 `httpx2>=2.0.0` 范围。

### 4. pytest 通过但完整门禁没有通过

第一轮命令中 pytest 最后返回成功，但前面的格式和类型检查仍然失败。随后改用累积失败状态执行所有检查，确保任意一项失败都会使整条质量门禁失败。

### 5. Pydantic Settings 的特殊初始化参数影响 Mypy

运行时允许 `_env_file`，但严格类型检查生成的构造签名不接受该特殊参数。测试改用 `Settings.model_validate()` 构造明确数据，既避免依赖本地 `.env`，也保持严格类型检查。

## 测试与验收证据

### 自动化检查

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests
uv run pytest -m "not external"
```

结果：

- Ruff lint：通过；
- Ruff format：28 个文件格式正确；
- Mypy strict：23 个源文件无问题；
- pytest：10 项全部通过；
- 外部网络/付费 API：默认测试没有调用。

### 真实启动检查

使用 Uvicorn 启动 `app.main:app` 后请求：

```text
GET http://127.0.0.1:8765/health/ready
```

得到 HTTP 200、`{"status":"ready"}`，并返回合法的 `X-Request-ID`。测试结束后关闭临时服务进程。

### 验收清单

- [x] Python 版本限定为 `>=3.12,<3.13`
- [x] 用户指定的核心技术栈已声明并锁定
- [x] 新环境可以通过 uv 同步依赖
- [x] FastAPI 可以真实启动
- [x] liveness 和 readiness 正常
- [x] pytest smoke tests 通过
- [x] Ruff 和 Mypy strict 通过
- [x] `.env`、`.venv` 和 `data/` 不会进入 Git
- [x] 环境变量示例不包含真实密钥

## 面试问题与参考回答

### 1. 为什么 Python 项目需要锁文件？

`pyproject.toml` 通常只限制直接依赖的版本范围，间接依赖仍可能变化。锁文件记录完整解析结果，使本地、CI 和部署环境安装一致，也让依赖升级变成可审查的 diff。

### 2. FastAPI 应用工厂解决了什么问题？

它把应用创建和资源初始化封装成函数，测试可以传入独立 Settings，生产也可以在 lifespan 中统一建立和释放数据库、向量库与 graph。相比全局副作用，隔离性和可测试性更好。

### 3. FastAPI lifespan 有什么作用？

lifespan 管理进程级资源的启动和关闭。例如启动时建立连接池、初始化 Chroma 和编译 LangGraph，关闭时释放资源。它比散落的启动事件更容易保证资源成对管理。

### 4. liveness 和 readiness 有什么区别？

liveness 表示进程是否存活，失败时编排平台可能重启它；readiness 表示实例是否准备好接收流量，依赖尚未就绪时可以临时摘除流量但不重启进程。

### 5. 为什么要使用 Request ID？

一次请求会跨越 middleware、路由、服务、检索和模型调用。Request ID 将这些日志关联起来，便于定位单次请求的执行路径、耗时和异常，也可与 LangSmith trace metadata 关联。

### 6. ContextVar 为什么适合异步请求？

全局变量会让并发请求互相覆盖，线程本地变量对 asyncio task 也不完全合适。`ContextVar` 会随异步上下文传播，并在不同任务之间隔离。

### 7. 为什么测试不用真实 LLM？

真实模型调用速度慢、有费用、依赖网络且输出不确定，不适合作为默认回归测试。核心逻辑应使用 fake model 和 deterministic embedding；少量真实服务测试单独标记为 `external`。

### 8. Ruff、Mypy 和 pytest 分别解决什么问题？

Ruff 检查代码风格和常见静态错误，Mypy 检查类型契约，pytest 验证运行时行为。三者关注的问题不同，不能互相替代。

### 9. 为什么 API Key 不能写进 `.env.example`？

示例文件会提交到 Git，只能展示变量名和空占位符。真实 `.env` 必须被 `.gitignore` 排除，日志和 Settings repr 也不能泄漏密钥。

### 10. 这一阶段为什么不初始化 Chroma？

工程基础只负责应用骨架和横切能力。Chroma 初始化涉及 collection 设计、embedding、生命周期和持久化测试，属于第 03 部分的数据与存储。保持提交边界能让每个阶段容易理解和回退。

## 30 秒项目讲解

第二阶段建立了项目的工程基础。我使用 Python 3.12、`pyproject.toml` 和 `uv.lock` 固定环境，通过 Pydantic Settings 管理配置，使用应用工厂和 lifespan 创建 FastAPI。每个请求都有经过校验的 Request ID 和 JSON 日志，同时提供 liveness/readiness。质量门禁由 Ruff、Mypy strict 和 pytest 组成，目前 10 个测试全部通过。

## 2 分钟项目讲解

在进入 RAG 业务前，我先把工程基础建成可重复运行的版本。依赖在 `pyproject.toml` 中按兼容范围声明，再由 `uv.lock` 固定实际版本。配置通过 Pydantic Settings 从环境变量加载，对端口、运行环境和 API 前缀等字段进行启动时校验，密钥字段不会出现在 repr 中。

FastAPI 使用应用工厂，测试可以注入独立配置；lifespan 管理 readiness，之后数据库、Chroma 和 LangGraph 都会接入这个生命周期。Middleware 会校验或生成 Request ID，通过 ContextVar 让整个异步调用链的 JSON 日志带上同一个 ID，并把它返回给客户端。

测试分成单元、集成和契约三个层次：单元测试检查配置与日志，集成测试检查应用生命周期和请求 ID，契约测试检查 OpenAPI 路径。Ruff、Mypy strict 和 10 个 pytest 测试全部通过，我还真实启动 Uvicorn 请求 readiness，验证工程不只在 TestClient 中可用。

## 5 分钟项目讲解提纲

1. 为什么先做工程基础，而不是直接写 RAG；
2. `pyproject.toml` 与 `uv.lock` 的职责差异；
3. 目录分层以及未来业务模块如何落位；
4. Pydantic Settings 的校验与密钥处理；
5. FastAPI 应用工厂和 lifespan；
6. liveness/readiness 的生产意义；
7. Request ID、ContextVar 和 JSON 日志链路；
8. 单元、集成、契约测试的边界；
9. Ruff、Mypy、pytest 质量门禁；
10. Starlette/httpx2 依赖变更以及如何通过元数据定位；
11. 下一阶段如何接入 SQLite、Chroma 和 checkpoint。

## 下一部分衔接

下一部分是数据与存储。将在当前 lifespan 和 infrastructure 边界中加入：

- SQLite 业务数据库和 schema 初始化；
- 文档、会话、消息、反馈 repository；
- 受控文件存储与 SHA-256 去重；
- Chroma 本地持久化适配器；
- LangGraph SQLite checkpointer；
- 资源关闭和临时目录集成测试。
