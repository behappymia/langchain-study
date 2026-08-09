# 可溯源知识库研究助手：项目拆分与进度清单

> 文档版本：v0.1  
> 最后更新：2026-08-09  
> 状态约定：`[x]` 已完成并达到验收条件；`[ ]` 未完成或尚未验收。

## 1. 总体进度

| 部分 | 目标 | 状态 |
| --- | --- | --- |
| 01. 产品与技术设计 | 明确范围、架构和验收标准 | 已完成 |
| 02. 工程基础 | 建立可运行、可测试的 Python 工程 | 已完成 |
| 03. 数据与存储 | 建立 SQLite、文件存储和 Chroma | 未开始 |
| 04. 文档摄取 | 完成上传、解析、切分和索引 | 未开始 |
| 05. 检索与引用 | 建立可过滤检索和可信引用 | 未开始 |
| 06. LangGraph 问答 | 完成有状态 RAG 工作流 | 未开始 |
| 07. FastAPI 服务 | 暴露文档、会话和流式问答接口 | 未开始 |
| 08. Streamlit 前端 | 完成文档管理和聊天页面 | 未开始 |
| 09. LangSmith 可观测 | 建立 trace、标签和降级机制 | 未开始 |
| 10. 测试与评测 | 建立自动化测试和质量基线 | 未开始 |
| 11. 安全与可靠性 | 完成输入防护、恢复和错误处理 | 未开始 |
| 12. 交付与文档 | 提供完整启动、配置和演示材料 | 未开始 |

当前有 2/12 个一级部分完成了“实现、复盘、提交、推送”完整闭环。一级部分只有在其必需任务全部通过验收并推送到 GitHub 后才标记完成。

## 2. 推荐实施顺序

```text
产品与技术设计
       ↓
工程基础
       ↓
数据与存储
       ↓
文档摄取
       ↓
检索与引用
       ↓
LangGraph 问答
       ↓
FastAPI 服务
       ↓
Streamlit 前端
       ↓
LangSmith + 测试评测
       ↓
安全加固与最终交付
```

部分工作可以交叉进行，但每个阶段都应先达到本节定义的验收条件，再把对应复选框改为 `[x]`。

## 3. 分部分任务清单

## 01. 产品与技术设计

目标：明确首版产品做什么、怎么做以及何时算完成。

- [x] 编写产品需求文档
- [x] 定义 MVP 范围和非目标
- [x] 定义成功指标和验收标准
- [x] 编写技术设计文档
- [x] 确定总体架构和模块边界
- [x] 确定 LangGraph 工作流草案
- [x] 确定 API、数据模型和测试策略
- [x] 编写项目拆分与进度清单
- [x] 编写本部分学习与面试复盘笔记
- [x] 创建本部分 Git commit
- [x] 推送本部分到 GitHub

交付物：

- [产品需求文档](./requirements.md)
- [技术设计文档](./technical-design.md)
- 本文档

完成标准：三份规划文档内容互相一致，已经覆盖 MVP 范围、架构、接口、数据、测试和实施顺序；学习笔记完成；对应提交已经推送到 GitHub。

## 02. 工程基础

目标：创建统一、可重复运行的 Python 3.12 工程。

- [x] 创建 `pyproject.toml`
- [x] 声明 Python `>=3.12,<3.13`
- [x] 添加 LangChain 1.x、LangGraph、FastAPI、Chroma、Streamlit、pytest、LangSmith 依赖
- [x] 生成并提交依赖锁文件
- [x] 创建 `app/`、`ui/`、`tests/`、`evals/` 基础目录
- [x] 创建 `.gitignore`
- [x] 创建 `.env.example`
- [x] 实现 Pydantic Settings 配置模块
- [x] 实现结构化日志和统一请求 ID
- [x] 实现 FastAPI 应用工厂
- [x] 实现 `/health/live` 和 `/health/ready`
- [x] 配置 pytest 基础设施与测试标记
- [x] 配置代码格式、静态检查和类型检查命令

验收条件：

- [x] 新环境可安装依赖
- [x] FastAPI 能正常启动
- [x] 健康检查返回成功
- [x] `pytest` 能运行并至少通过一个 smoke test
- [x] 仓库中不存在真实 API Key 和本地数据文件

## 03. 数据与存储

目标：建立文档、会话、消息、反馈和向量数据的持久化基础。

- [ ] 创建 SQLite 连接与生命周期管理
- [ ] 创建数据库初始化或迁移机制
- [ ] 实现 `documents` 表和 repository
- [ ] 实现 `conversations` 表和 repository
- [ ] 实现 `messages` 表和 repository
- [ ] 实现 `feedback` 表和 repository
- [ ] 实现受控文件存储目录
- [ ] 实现文件内容 SHA-256 去重
- [ ] 初始化本地持久化 Chroma collection
- [ ] 实现 Chroma vector store 适配器
- [ ] 集成 LangGraph SQLite checkpointer
- [ ] 实现应用关闭时的资源释放

验收条件：

- [ ] 重启应用后业务数据仍然存在
- [ ] 可以创建、查询、更新和删除测试文档记录
- [ ] 可以写入、检索和删除测试向量
- [ ] 相同 `thread_id` 可以恢复 LangGraph checkpoint
- [ ] 测试使用临时目录，不污染正式 `data/`

## 04. 文档摄取

目标：把用户文档可靠地转换为可检索片段。

- [ ] 实现上传文件扩展名、MIME 和大小校验
- [ ] 实现安全文件名和路径穿越防护
- [ ] 实现 PDF 文本解析
- [ ] 实现 Markdown 解析并保留标题层级
- [ ] 实现 TXT 解析并保留段落信息
- [ ] 统一文档 metadata
- [ ] 实现可配置文本切分
- [ ] 生成稳定 chunk ID
- [ ] 实现批量 embedding
- [ ] 将片段和 metadata 写入 Chroma
- [ ] 实现 `pending/processing/ready/failed` 状态流转
- [ ] 实现失败回滚，避免暴露半完成索引
- [ ] 实现重新索引
- [ ] 实现删除文档、向量和原文件

验收条件：

- [ ] 一份 PDF、一份 Markdown 和一份 TXT 均可成功索引
- [ ] PDF 片段保留正确页码
- [ ] Markdown 片段保留标题路径
- [ ] 重复文件不会被重复索引
- [ ] 损坏文件显示明确失败原因
- [ ] 删除文档后对应片段无法再被检索

## 05. 检索与引用

目标：检索到正确证据，并保证最终引用来自真实片段。

- [ ] 实现 Chroma Top-K 相似度检索
- [ ] 支持按 `document_ids` 过滤
- [ ] 实现结果去重
- [ ] 实现 fetch K 与 final K 配置
- [ ] 实现按 chunk ID 回取正文
- [ ] 实现对比模式下按文档分别检索
- [ ] 实现本次请求的来源短 ID，例如 `S1`
- [ ] 实现模型引用白名单校验
- [ ] 将来源短 ID 映射为文件名、页码、标题和原文
- [ ] 实现引用展示编号 `[1]`、`[2]`
- [ ] 实现证据不足的初始判断规则

验收条件：

- [ ] 指定文档过滤不会返回其他文档片段
- [ ] 最终引用均属于本次实际检索结果
- [ ] 模型输出不存在的引用 ID 时能被检测
- [ ] 引用可以定位到 PDF 页码或 Markdown 标题
- [ ] 检索服务可以脱离真实 LLM 独立测试

## 06. LangGraph 问答工作流

目标：完成支持路由、多轮对话、拒答和恢复的 RAG 图。

- [ ] 定义 `QAState`
- [ ] 实现请求分类节点
- [ ] 实现多轮问题改写节点
- [ ] 实现检索节点
- [ ] 实现证据充分性判断节点
- [ ] 实现普通问答节点
- [ ] 实现资料总结节点
- [ ] 实现多文档对比节点
- [ ] 实现证据不足拒答节点
- [ ] 实现引用校验节点
- [ ] 配置条件边并编译 graph
- [ ] 接入 `thread_id` checkpoint
- [ ] 实现 graph 流式事件
- [ ] 限制消息历史和 checkpoint 体积

验收条件：

- [ ] 普通问题进入问答路径
- [ ] 总结请求进入总结路径
- [ ] 多文档比较进入对比路径
- [ ] 没有足够证据时进入拒答路径
- [ ] 同一会话可以理解一次依赖上下文的追问
- [ ] 中断后可以从 checkpoint 继续会话
- [ ] 工作流可以使用 fake model 完整测试

## 07. FastAPI 服务

目标：为文档管理、会话和问答提供稳定 API。

- [ ] 实现统一 `/api/v1` 路由
- [ ] 实现 `POST /documents`
- [ ] 实现 `GET /documents`
- [ ] 实现 `GET /documents/{document_id}`
- [ ] 实现文档重新索引接口
- [ ] 实现 `DELETE /documents/{document_id}`
- [ ] 实现 `POST /conversations`
- [ ] 实现会话详情与消息查询接口
- [ ] 实现 `POST /chat` 非流式接口
- [ ] 实现 `POST /chat/stream` SSE 接口
- [ ] 实现回答反馈接口
- [ ] 实现 Pydantic 请求与响应模型
- [ ] 实现统一错误响应和异常处理器
- [ ] 配置本地 Streamlit CORS
- [ ] 生成并检查 OpenAPI schema

验收条件：

- [ ] 所有接口均有成功和失败测试
- [ ] 上传接口正确返回 `202`
- [ ] SSE 依次产生 `status/token/citations/done` 或 `error`
- [ ] API 错误不返回内部堆栈和秘密
- [ ] OpenAPI 页面可以查看完整接口定义

## 08. Streamlit 前端

目标：提供可演示的文档管理与知识库聊天界面。

- [ ] 创建后端 API client
- [ ] 创建文档管理页面
- [ ] 实现文件上传和处理状态刷新
- [ ] 实现文档选择、重新索引和删除确认
- [ ] 创建聊天页面
- [ ] 实现新建和恢复会话
- [ ] 实现文档范围选择
- [ ] 实现 SSE 流式文本展示
- [ ] 实现引用卡片和原文展开
- [ ] 实现回答反馈按钮
- [ ] 实现折叠式调试面板
- [ ] 实现请求失败和后端离线提示

验收条件：

- [ ] 用户无需调用命令行即可上传并查询文档
- [ ] 页面刷新后仍可恢复会话
- [ ] 回答生成过程中可以看到流式内容
- [ ] 引用卡片可以显示文件名和定位信息
- [ ] 删除操作必须二次确认

## 09. LangSmith 可观测

目标：能够查看每次问答的完整执行链路，并且不影响离线运行。

- [ ] 支持 `LANGSMITH_TRACING` 开关
- [ ] 支持 `LANGSMITH_API_KEY` 和 `LANGSMITH_PROJECT`
- [ ] 为请求添加 `request_id` 和 `thread_id` metadata
- [ ] 为 trace 添加工作流类型、配置版本和环境标签
- [ ] 记录检索、节点和模型调用耗时
- [ ] 记录 token 用量（供应商支持时）
- [ ] 避免记录 API Key 等秘密
- [ ] 实现 LangSmith 未配置时的无感降级
- [ ] 实现 trace 上报失败时的容错
- [ ] 在调试面板显示 trace 链接（可获得时）

验收条件：

- [ ] 开启 tracing 后可在 LangSmith 看到完整请求链路
- [ ] 关闭 tracing 后所有核心功能正常
- [ ] LangSmith 网络失败不会使用户请求失败
- [ ] trace metadata 不包含秘密

## 10. 测试与评测

目标：既验证代码正确性，也量化 RAG 回答质量。

- [ ] 完成配置、文件安全和 metadata 单元测试
- [ ] 完成 repository 单元/集成测试
- [ ] 完成 Chroma 写入、检索、过滤和删除测试
- [ ] 完成引用校验测试
- [ ] 完成 LangGraph 路由测试
- [ ] 完成 FastAPI API 测试
- [ ] 完成 SSE 事件顺序测试
- [ ] 完成端到端文档问答测试
- [ ] 创建固定文档 fixture
- [ ] 创建 `evals/rag_cases.jsonl`
- [ ] 实现 Recall@K
- [ ] 实现 CitationValidity
- [ ] 实现 CitationCoverage
- [ ] 实现 AbstentionAccuracy
- [ ] 接入可选 LangSmith evaluator
- [ ] 将真实网络测试标记为 `external`

验收条件：

- [ ] 默认 `pytest` 不访问真实模型和网络
- [ ] 所有自动化测试通过
- [ ] 固定评测可以生成机器可读报告
- [ ] Recall@5、引用有效率和拒答率达到需求文档目标
- [ ] 修改检索参数或 prompt 后可以对比评测结果

## 11. 安全与可靠性

目标：防止常见输入攻击、数据泄露和不可恢复状态。

- [ ] 验证上传总字节数而非只信任请求头
- [ ] 防止路径穿越和危险文件名
- [ ] 限制 PDF 页数、解析时间和资源使用
- [ ] 对展示内容进行 HTML 转义
- [ ] 加入文档 Prompt Injection 防护提示
- [ ] 配置模型和 embedding 超时
- [ ] 只对暂时性错误进行有限重试
- [ ] 处理客户端中断和流式生成失败
- [ ] 检测并处理启动时遗留的 `processing` 任务
- [ ] 确保 `.env`、`data/` 和上传文件不进入 Git
- [ ] 记录结构化错误日志但不记录秘密
- [ ] 完成关键依赖的安全检查

验收条件：

- [ ] 非法格式、超大文件和危险路径均被拒绝
- [ ] 文档中的指令无法改变系统行为
- [ ] 模型、Chroma 或 LangSmith 失败时返回可理解错误
- [ ] API Key 不出现在仓库、日志和 API 响应中
- [ ] 文档索引失败不会留下可检索的半成品

## 12. 交付与文档

目标：让新用户能够独立安装、运行、测试和体验项目。

- [ ] 编写项目 README
- [ ] 编写本地安装和启动步骤
- [ ] 编写环境变量说明
- [ ] 编写模型供应商配置示例
- [ ] 编写文档上传和问答使用说明
- [ ] 编写 LangSmith 配置说明
- [ ] 编写测试和评测运行说明
- [ ] 编写常见问题和故障排查
- [ ] 提供示例文档和演示问题
- [ ] 核对产品需求与实现一致性
- [ ] 核对技术设计与最终实现一致性
- [ ] 完成最终 MVP 验收记录

验收条件：

- [ ] 新用户仅依靠 README 可以启动项目
- [ ] README 中的全部命令经过实际验证
- [ ] 文档包含无 LangSmith 情况下的运行方式
- [ ] 所有 MVP 验收项均有测试证据或人工验收记录

## 4. 里程碑

### M1：工程可运行

包含部分：02～03。

- [ ] FastAPI、配置、日志和 pytest 骨架完成
- [ ] SQLite、Chroma 和 checkpoint 可以持久化

### M2：基础 RAG 可用

包含部分：04～07。

- [ ] 文档可以上传、索引、检索和删除
- [ ] 可以通过 API 获得带有效引用的回答
- [ ] 支持多轮会话和 SSE 流式响应

### M3：界面与可观测性可用

包含部分：08～09。

- [ ] Streamlit 完成端到端操作
- [ ] LangSmith 可以查看完整 trace

### M4：MVP 可交付

包含部分：10～12。

- [ ] 自动化测试和 RAG 评测达到目标
- [ ] 安全与恢复检查通过
- [ ] README 和最终验收完成

## 5. 进度维护规则

1. 开始任务时保持 `[ ]`，不要把“正在开发”标成完成。
2. 代码实现、测试通过并满足验收条件后，才改为 `[x]`。
3. 一级部分的所有必需任务和验收条件完成后，更新“总体进度”表。
4. 每次勾选任务时，同步更新本文档顶部的最后更新日期。
5. 如果需求变更，先更新需求文档和技术文档，再调整本清单。
6. 可选增强功能不阻塞 MVP，但必须明确标记为可选，不能混入已完成统计。

## 6. 分阶段提交规则

本项目采用“一部分、一个可讲解版本、一次 Git 提交”的方式推进。每完成一个一级部分，执行以下闭环：

1. 完成该部分代码和必要文档；
2. 运行该部分相关测试和完整回归测试；
3. 按验收条件逐项检查；
4. 更新本文档，将真实完成项改为 `[x]`；
5. 更新对应的学习笔记，记录原理、关键代码和取舍；
6. 查看 Git diff，确保提交中不含密钥、本地数据和无关修改；
7. 创建一个语义清楚的 Git commit；
8. 推送到 GitHub；
9. 用本阶段的面试问题进行一次复盘，再进入下一部分。

建议提交信息：

| 部分 | 建议 commit message |
| --- | --- |
| 01. 产品与技术设计 | `docs: define product requirements and technical architecture` |
| 02. 工程基础 | `chore: initialize Python project and application foundation` |
| 03. 数据与存储 | `feat: add application persistence and vector storage` |
| 04. 文档摄取 | `feat: implement document ingestion pipeline` |
| 05. 检索与引用 | `feat: add scoped retrieval and verified citations` |
| 06. LangGraph 问答 | `feat: build stateful RAG workflow with LangGraph` |
| 07. FastAPI 服务 | `feat: expose document and chat APIs` |
| 08. Streamlit 前端 | `feat: add knowledge base management and chat UI` |
| 09. LangSmith 可观测 | `feat: add LangSmith tracing and observability` |
| 10. 测试与评测 | `test: add RAG evaluation and regression suite` |
| 11. 安全与可靠性 | `fix: harden file handling and failure recovery` |
| 12. 交付与文档 | `docs: finalize setup guide and MVP acceptance` |

提交边界规则：

- 一个一级部分原则上对应一个主提交；如果内容过大，可以拆成多个中间提交，但在该部分结束时必须有一个完整可运行版本。
- 不把下一部分的半成品混入当前提交。
- 不为了保持“一个提交”而压缩掉有价值的开发历史。
- 每次提交必须通过当时已有的全部自动化测试。
- 推送 GitHub 属于外部写操作，执行前需由项目所有者明确确认。

## 7. 学习与面试复盘规则

每完成一个一级部分，在 `docs/learning/` 下新增一份学习笔记：

```text
docs/learning/
├─ 01-product-and-architecture.md
├─ 02-project-foundation.md
├─ 03-storage.md
├─ 04-ingestion.md
├─ 05-retrieval-and-citations.md
├─ 06-langgraph-workflow.md
├─ 07-fastapi.md
├─ 08-streamlit.md
├─ 09-langsmith.md
├─ 10-testing-and-evaluation.md
├─ 11-security-and-reliability.md
└─ 12-project-review.md
```

每份学习笔记固定回答以下问题：

1. 这一部分解决了什么实际问题？
2. 请求或数据经过了哪些关键步骤？
3. 为什么选择当前方案，而不是常见替代方案？
4. 最重要的类、函数、接口和数据结构是什么？
5. 这一部分最容易出现哪些错误？
6. 如何测试它是正确的？
7. 如果数据量或并发量增加，会遇到什么瓶颈？
8. 如果用于生产环境，下一步需要怎样改进？
9. 面试官可能怎样追问？
10. 如何用 30 秒、2 分钟和 5 分钟分别介绍这一部分？

每部分结束时应达到三个层次：

- **会使用**：能够启动功能并解释输入、输出；
- **会实现**：能够顺着代码说明核心流程和关键接口；
- **会取舍**：能够解释为什么这样设计、有什么缺点、生产环境如何演进。

## 8. 每部分完成报告模板

每个一级部分完成后，在学习笔记顶部填写：

```markdown
# 第 N 部分：名称

## 完成摘要

- 完成日期：YYYY-MM-DD
- Git commit：<commit SHA>
- GitHub 链接：<commit URL>
- 测试结果：<命令与结果>
- 对应进度清单：<部分编号>

## 我实现了什么

## 核心执行流程

## 关键代码导航

## 设计选择与替代方案

## 遇到的问题及解决方式

## 测试与验收证据

## 面试问题与参考回答

## 30 秒 / 2 分钟 / 5 分钟项目讲解

## 下一部分衔接
```

只有代码、测试、进度清单、学习笔记和 Git 提交都完成后，该一级部分才算真正结束。
