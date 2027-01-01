# 基于混合检索与 Rerank 的领域知识库系统

> 面向**特定领域长文档**的检索增强问答系统。
>
> 核心思路：**稠密向量检索（BGE）+ BM25 稀疏检索的混合召回 → RRF 融合 → 交叉编码器精排 → LLM 生成带引用溯源的答案**。
> 针对「用户不会用规章制度的措辞提问」这一真实痛点，重点解决**口语化提问下的召回**与**答案可溯源**两个问题。
> 在此基础上，第三版（Agentic 版）进一步把「何时检索、怎么检索」交给 LLM 逐轮决策，探索 Agentic RAG 相对固定管道的差异；校园落地版把固定管道推向真实校园治理场景；Dify 迁移版则将校园落地版完整迁移至 Dify 1.19 编排平台，验证低代码工作流底座下的同口径复现能力。

本仓库包含同一套检索链路的五种形态：

| 形态 | 目录 | 定位 | 技术形态 |
| --- | --- | --- | --- |
| **验证版（Demo）** | [`demo/`](demo/) | 聚焦验证混合检索 + Rerank 的核心链路与效果，附带完整评估体系与实验报告 | Streamlit 前端 + FastAPI 服务 |
| **产品级系统** | [`product/`](product/) | 把验证版链路产品化：多知识库管理、文档上传入库、多轮对话、日志与可观测、深色模式 | Vue 3 + Element Plus 前端 + FastAPI 后端 |
| **Agentic 版** | [`agent/`](agent/) | 把「怎么检索」交给 LLM 逐轮决策：意图路由、改写 query、选策略、判断证据是否足够，最多 3 轮收敛 | React 18 + Vite 前端 + FastAPI 后端 |
| **校园落地版** | [`基于LangChain的校园RAG知识库系统/`](基于LangChain的校园RAG知识库系统/) | 面向校园制度问答的完整落地：管理端 / PC 用户端 / 移动端三端、本地账号登录与四级角色、文档 ACL 与版本治理、反馈转办、缓存与运营闭环 | Vue 3 + Element Plus 前端 + FastAPI + LangChain 后端 |
| **校园落地版 · Dify 迁移** | [`基于dify的校园RAG知识库系统（langchain版本迁移）/`](基于dify的校园RAG知识库系统（langchain版本迁移）/) | 将校园落地版完整迁移至 Dify 1.19：保留三端前端与治理闭环，快速/深度问答对接 Dify Chatflow，文档生命周期自动同步分段与 BM25 | Vue 3 + Element Plus 前端 + FastAPI + Dify 1.19 + AutoDL GPU 网关 |

各形态的索引、数据与配置相互独立，检索链路本身完全一致；差异只在**由谁决定检索与编排底座**——前两版跑固定管道，Agentic 版由 LLM 逐轮调度，校园落地版在固定管道之上补充多部门权限、文档生命周期、缓存与人工闭环，Dify 迁移版则把编排与知识库检索切换到 Dify 1.19 + 独立混合检索网关。决策模型可在「云端 DeepSeek / 任意 OpenAI 兼容接口」、「本地 Ollama 中的 Qwen3」、「云端 vLLM」与「Dify 编排」之间**热切换**（见 `agent/` 与校园落地版管理端「模型配置」页，无需重启）。

---

## 界面预览

> 以下为 **Agentic 版**（`agent/`）的实际界面，由无头浏览器驱动真实交互后截取——其中问答页是实际发问、等待流式回答结束、决策轨迹逐轮展开后再截的，非静态摆拍。

<table>
  <tr>
    <td align="center"><b>智能问答 · 浅色</b><br /><img src="docs/images/chat.png" width="100%" /></td>
    <td align="center"><b>智能问答 · 深色</b><br /><img src="docs/images/chat-dark.png" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>知识库列表</b><br /><img src="docs/images/knowledge.png" width="100%" /></td>
    <td align="center"><b>知识库详情 · 文档管理</b><br /><img src="docs/images/knowledge-detail.png" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>检索策略配置</b><br /><img src="docs/images/strategy.png" width="100%" /></td>
    <td align="center"><b>日志 · 检索日志 / 系统日志</b><br /><img src="docs/images/logs.png" width="100%" /></td>
  </tr>
</table>

Agentic 版共五个页面：**智能问答 / 知识库 / 检索策略 / 模型配置 / 日志**。智能问答页右侧是「决策轨迹」面板，逐轮展示意图判断、改写后的 query、所选检索策略、命中文档块与最终作答；「模型配置」页用于在在线 API 与本地 Ollama 之间热切换决策模型。

> 产品级系统（`product/`）沿用同一套视觉主题，页面对应固定为 **问答 / 知识库 / 检索策略 / 日志**，问答页右侧为检索详情面板，其界面截图见 [`docs/images/product/`](docs/images/product/)。

> 校园落地版（`基于LangChain的校园RAG知识库系统/`）在此基础上扩展为三端与治理闭环，完整 12 张页面截图见[项目 README](基于LangChain的校园RAG知识库系统/README.md#二界面预览)：

<table>
  <tr>
    <td align="center"><b>运营看板 · 管理端</b><br /><img src="基于LangChain的校园RAG知识库系统/docs/images/screenshots/admin-dashboard.png" width="100%" /></td>
    <td align="center"><b>问答与引用 · 管理端</b><br /><img src="基于LangChain的校园RAG知识库系统/docs/images/screenshots/admin-chat.png" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>知识库与文档版本</b><br /><img src="基于LangChain的校园RAG知识库系统/docs/images/screenshots/admin-knowledge.png" width="100%" /></td>
    <td align="center"><b>系统日志 · 管理端</b><br /><img src="基于LangChain的校园RAG知识库系统/docs/images/screenshots/admin-logs.png" width="100%" /></td>
  </tr>
</table>

---

## 一、要解决的问题

特定领域文档通常有几百页、几十份文件，条款分散、交叉引用多，而用户的提问多为口语化表述。

- 只做关键词匹配不够：用户不会照着条款措辞提问；
- 只做向量检索又会漏掉文号、条款号这类精确信息。

因此采用**混合检索**。同时，垂直领域问答有一条红线：**答案必须能追溯到原文**——编造的后果远比「答不出来」严重，所以链路强制 `[n]` 引用标注并回映射到「文件名 + 页码」。

---

## 二、核心检索链路（五版一致）

一次问答默认走完整链路，参数固定为已验证的确定性配置：

```
双路召回（向量 Top-50  ‖  BM25 Top-50）
        ↓
RRF 融合（k = 60）→ 候选池保留 20 条
        ↓
交叉编码器精排 bge-reranker-v2-m3 → 取 Top-5
        ↓
拼入上下文（预算 6000 字）→ DeepSeek 生成带引用的答案
```

产品级系统中，该链路的**向量召回 / BM25 召回 / RRF 融合 / 精排**四个环节被拆成可自由开关的「构建块」，用户可组合出验证版已验证的四种策略（`vector` / `bm25` / `hybrid` / `hybrid_rerank`）。

Agentic 版复用同一链路，但把「调用时机与参数」交给 LLM：每轮最多调一次工具（`retrieve` 或 `ask_clarification`），也可以不调工具直接给出最终答案；检索结果按 `chunk_id` 去重、编号连续地回填给下一轮。单问题**最多 3 轮决策**，第 3 轮强制作答，因此不存在无限循环。

```
第 1 轮：意图识别 → 闲聊直接答 / 歧义反问 / 改写 query + 选策略 → 检索
第 2 轮：评估证据 → 足够则作答 / 不足则换角度重查（禁止相同 query）
第 3 轮：无论证据是否充分，直接输出最终答案
```

校园落地版用 LangChain 的 `EnsembleRetriever`（Chroma 向量 + BM25）与 `CrossEncoderReranker` 复现同一链路，并在召回前增加「角色 + 部门 + 文档版本 + 生效日期」的范围过滤，保证不同角色只能检索到有权查看且当前有效的文档。

Dify 迁移版在 Dify 1.19 中以两条 Chatflow（19 节点「固定编排」+ 36 节点「三轮深度问答」）复现同一链路：由 Dify 内置 Weaviate 完成向量召回 Top-50，再调用 AutoDL GPU 网关 `/v1/hybrid` 完成 jieba-BM25 Top-50、RRF（k=60）、ACL / 生效期过滤、Canonicalize / Pinpoint 与 MetadataBoostReranker 精排至 Top-5，最终交由 vLLM（Qwen3-30B-A3B，开思考）生成带引用答案。

---

## 三、技术栈

### 检索与模型（验证版 / 产品级 / Agentic 共用）

- 稠密召回：`BAAI/bge-large-zh-v1.5`（transformers 直连推理，本地离线，维度 1024）
- 稀疏召回：`BM25Okapi` + `jieba` 中文分词
- 融合：RRF（默认）或加权融合
- 精排：`BAAI/bge-reranker-v2-m3` 交叉编码器（transformers 直连，保留原始 logits）
- 向量库：Chroma（LangChain 集成）
- 生成：DeepSeek / 任意 OpenAI 兼容接口（`deepseek-chat`；图像问答用 `deepseek-flash`），或本机 Ollama 中的 Qwen3（`/api/chat` 原生接口）——两者由 Agentic 版的「模型配置」页热切换

### 验证版（`demo/`）

- 前端：Streamlit（对话界面 + 检索调试面板）
- 服务：FastAPI + 业务编排
- 评估：100 条人工标注测试集 + Recall/MRR/nDCG + 消融实验 + LLM-as-Judge

### 产品级系统（`product/`）

- 后端：FastAPI + Uvicorn、SQLAlchemy 2.0（async）+ aiomysql + Alembic（MySQL 8）、Pydantic v2
- 异步任务：Celery（broker 与结果后端为 Redis，缺失时可降级为线程池同步入库）
- 对象存储：本地 `storage/`（默认）或 MinIO
- 前端：Vue 3 + Element Plus + Pinia + Vite，axios 请求，marked 渲染 Markdown
- 可观测：loguru 日志 + prometheus-client 指标

### Agentic 版（`agent/`）

- 后端：与产品级系统同一套基础设施（FastAPI / SQLAlchemy async / MySQL / Celery / MinIO），新增 `src/agent` 调度层
- 决策：LLM 原生 Function Calling，单次单工具，`temperature=0`，最多 3 轮；模型经统一路由分发到在线 API 或本地 Ollama（可在前端热切换）
- 前端：React 18 + React Router 6 + Zustand 4 + Vite，沿用 `theme.css` 主题，手写组件（不引入 UI 组件库）
- 轨迹：SSE 推送 `meta → agent_step×N → delta → done`，轨迹随消息落库（`latency.agent_trace`）

### 校园落地版（`基于LangChain的校园RAG知识库系统/`）

- 后端：FastAPI + Uvicorn、SQLAlchemy 2.0（async）+ aiomysql + Alembic（MySQL 8），Redis 可选
- 检索：LangChain `EnsembleRetriever`（Chroma 向量 + BM25）+ `CrossEncoderReranker`，条款级结构化分块与父块回溯
- 生成：LCEL 链 + `ChatOpenAI`，在线 API 与本地 Ollama 可在管理端热切换
- 前端：Vue 3 + Element Plus + Pinia + Vue Router，同一工程按 `VITE_APP_MODE` 构建管理端 / PC 用户端 / 移动端
- 治理：账号体系与四级角色、文档 ACL 与版本生命周期、反馈转办、精确/语义缓存、三轮智能问答、站内通知、运营看板、知识缺口与到期复核
- 质量：后端 73 项单元测试，覆盖权限矩阵、版本状态、条款切分、缓存隔离、智能问答轮数与看板口径

### 校园落地版 · Dify 迁移（`基于dify的校园RAG知识库系统（langchain版本迁移）/`）

- 编排底座：Dify 1.19（本机 WSL Docker，Weaviate 向量库），由脚本源码级生成「校园RAG-固定编排（19 节点）」与「校园RAG-深度问答（36 节点）」两条 Chatflow DSL
- GPU 模型与检索网关：AutoDL 6006 端口 `gateway.py`（HTTPS + Bearer 鉴权），统一提供 `/v1/chat/completions`（vLLM `Qwen3-30B-A3B-GPTQ-Int4`，开思考）、`/v1/embeddings`（`bge-small-zh-v1.5`）、`/v1/rerank`（`bge-reranker-v2-m3`）与 `/v1/hybrid`（BM25 + RRF + ACL / 生效期过滤 + 精排）
- 后端与前端：沿用校园落地版 FastAPI 后端与 Vue 3 三端前端，新增 `dify_client.py`、`dify_sync_service.py` 与管理端「Dify 编排」热切换；文档发布 / 废止 / 归档 / 回滚自动同步 Dify 分段并刷新网关 BM25 索引

---

## 四、目录结构

```
.
├── demo/                 验证版（Streamlit + FastAPI + 评估体系）
│   ├── app.py            Streamlit 前端入口（对话 + 检索调试）
│   ├── src/              api / ingest / retrieval / generation / evaluation
│   ├── data/             语料、分块与评测数据（不入仓库）
│   └── README.md         验证版详细文档
├── product/              产品级系统（Vue 3 + FastAPI）
│   ├── backend/          FastAPI 服务、检索链路、异步入库、迁移脚本
│   ├── frontend/         Vue 3 四页应用（问答 / 知识库 / 检索策略 / 日志）
│   ├── resource/         预置语料（法律领域，只读引用）
│   └── README.md         产品级系统详细文档
├── agent/                Agentic 版（React + FastAPI）
│   ├── backend/          FastAPI 服务 + src/agent 调度层（loop / state / tools / prompts）
│   ├── frontend/         React 18 五页应用（智能问答 / 知识库 / 检索策略 / 模型配置 / 日志）
│   └── README.md         Agentic 版详细文档
├── 基于LangChain的校园RAG知识库系统/   校园落地版（Vue 3 + FastAPI + LangChain）
│   ├── backend/          FastAPI 服务、LangChain 检索、迁移、脚本与测试
│   ├── frontend/         Vue 3 三端应用（管理端 / PC 用户端 / 移动端）
│   ├── docs/             需求、阶段文档、评估、部署与界面截图
│   ├── 测试语料/         100 题问答评测集、四轮结果、评分明细与评测报告
│   ├── 云端服务器部署测试/  云端 GPU 部署、手机端联调、100 题结果与换主机一键恢复脚本
│   └── README.md         校园落地版详细文档
├── 基于dify的校园RAG知识库系统（langchain版本迁移）/   校园落地版 · Dify 迁移（Vue 3 + FastAPI + Dify 1.19）
│   ├── backend/          校园 RAG 后端（含 dify_client / dify_sync_service 与集成测试）
│   ├── frontend/         Vue 3 三端应用（管理端新增「Dify 编排」热切换）
│   ├── 校园RAG-固定编排.yml / 校园RAG-深度问答.yml   Dify 19 节点 / 36 节点 Chatflow DSL
│   ├── build_dsl.py / build_agent_dsl.py            DSL 源码级生成脚本
│   ├── gateway.py        AutoDL GPU 模型与混合检索网关（BM25 / RRF / ACL / Rerank）
│   ├── segments.py / load_segments.py / test_*.py / eval_*.py / score_*.py   导入、验证与评测脚本
│   ├── 遇到问题与解决方案.md   迁移过程 16 个技术问题与排查方案汇总
│   └── README.md         Dify 迁移版详细文档
├── docs/                 项目规格、任务清单与界面截图（docs/images/ 为 Agentic 版，docs/images/product/ 为产品级）
│   ├── spec.md           第三版执行规格
│   └── tasks.md          第三版任务清单
├── LICENSE               MIT License
└── README.md             本文件
```

---

## 五、快速开始

> 各种形态的索引、数据、配置相互独立，可按需单独运行。详细步骤见各自的 README。
> 四种形态端口全部错开，可同时启动：`demo/` 8001 / 5171、`product/` 8002 / 5172、`agent/` 8003 / 5173、校园落地版 8004 / 5174、5175、5176。

### 验证版（`demo/`）

```powershell
cd demo

# 安装依赖（Python 3.11）
pip install -r requirements.txt

# 配置 .env（DeepSeek 密钥等）

# 后端服务
python -m src.api.main

# 前端界面（另开一个终端）
streamlit run app.py
```

详见 [demo/README.md](demo/README.md)。

### 产品级系统（`product/`）

```powershell
# 后端
cd product\backend
uv venv --python 3.11 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
Copy-Item .env.example .env        # 编辑 .env，填写 RAG_LLM__API_KEY
.\.venv\Scripts\Activate.ps1
python scripts\init_db.py          # 建库 + 迁移建表
python scripts\seed_data.py        # 灌入预置语料「法律领域」
python -m src.api.main             # 启动后端（http://127.0.0.1:8002）

# 前端（另开一个终端）
cd product\frontend
npm install
npm run dev                        # http://localhost:5172
```

详见 [product/README.md](product/README.md)。

### Agentic 版（`agent/`）

```powershell
# 后端
cd agent\backend
uv venv --python 3.11 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
Copy-Item .env.example .env        # 编辑 .env，填写 RAG_LLM__API_KEY
.\.venv\Scripts\Activate.ps1
python scripts\init_db.py          # 建库 + 迁移建表
python scripts\seed_data.py        # 灌入预置语料「法律领域」
python -m src.api.main             # 启动后端（http://127.0.0.1:8003）

# 前端（另开一个终端）
cd agent\frontend
npm install
npm run dev                        # http://localhost:5173/agent
```

详见 [agent/README.md](agent/README.md)。

### 校园落地版（`基于LangChain的校园RAG知识库系统/`）

```powershell
cd 基于LangChain的校园RAG知识库系统
Copy-Item .env.example .env        # 编辑 .env，填写 LLM_API_KEY、MYSQL_PASSWORD、SECRET_KEY

# 后端
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\init_db.py

# 启动后端（http://127.0.0.1:8004）
cd ..
.\backend\.venv\Scripts\python.exe -m uvicorn src.main:app --app-dir backend --host 127.0.0.1 --port 8004

# 三端前端（另开一个终端）
cd frontend
npm install
npm run dev:admin    # http://127.0.0.1:5174
npm run dev:user     # http://127.0.0.1:5175
npm run dev:mobile   # http://127.0.0.1:5176
```

也可在项目根执行 `python start_all.py` 一键启动 Redis、后端与三端前端（MySQL 需提前启动）。详见 [校园落地版 README](基于LangChain的校园RAG知识库系统/README.md)。

### 校园落地版 · Dify 迁移（`基于dify的校园RAG知识库系统（langchain版本迁移）/`）

与原 LangChain 校园版目录并列、沿用同一套前后端启动方式，额外对接本机 Dify 1.19（默认 `http://127.0.0.1:8080`）与 AutoDL GPU 网关：

```powershell
cd 基于dify的校园RAG知识库系统（langchain版本迁移）
Copy-Item .env.example .env        # 填写 DIFY_BASE_URL、DIFY_FAST_API_KEY、DIFY_DEEP_API_KEY、DIFY_DATASET_API_KEY、DIFY_KB_MAP、DIFY_GATEWAY_URL 等
```

在 Dify 导入 `校园RAG-固定编排.yml` 与 `校园RAG-深度问答.yml` 并启动前后端后，在管理端「模型配置」选择 **Dify 编排** 并点击「测试连接」验证通过即可。详见 [Dify 迁移版 README](基于dify的校园RAG知识库系统（langchain版本迁移）/README.md) 与 [遇到问题与解决方案](基于dify的校园RAG知识库系统（langchain版本迁移）/遇到问题与解决方案.md)。

### 启动本地模型（Ollama，可选）

Agentic 版与校园落地版均已内置本地模型能力，只需本机常驻 `ollama serve` 并确保已 `ollama pull qwen3:8b`，然后在前端「模型配置」页切换到「本地模型」即可，无需单独部署另一套项目。

### 模型来源与 vLLM（已在云端验证）

校园落地版的模型来源支持三种，在管理端「模型配置」页切换，保存后下一次提问立即生效：

| 来源 | 用途 | 当前状态 |
| --- | --- | --- |
| 在线 API | 原有调用方式，`LLM_API_KEY` 配置后可用 | 已可用 |
| 本地 Ollama | 开发调试与本地演示 | 已可用 |
| vLLM 服务 | 正式上线后对接 GPU 服务器，低延迟、高并发 | **已在 AutoDL RTX 4090 上实测跑通** |

2026-12-01 已在 AutoDL 单卡 RTX 4090 24G 上以 vLLM 0.34.0 部署 `Qwen3-30B-A3B-GPTQ-Int4`，完成手机端公网联调与 100 题评测（综合 87.0%，平均 1.78 秒/题），部署过程、测试结果与换主机一键恢复脚本见 [云端服务器部署测试](基于LangChain的校园RAG知识库系统/云端服务器部署测试/README.md)。vLLM 相关代码、前端入口、连接测试与显存选型见 [GPU 加速部署方案](基于LangChain的校园RAG知识库系统/docs/deployment/GPU加速部署方案.md)。

---

## 六、实验与评估

### 验证版（`demo/`）检索指标

验证版用 100 条人工标注测试集（三层类别）做全量评测，检索类指标**不消耗 LLM token**，四种策略结果如下：

| 策略 | Recall@1 | Recall@3 | Recall@5 | MRR | nDCG | 平均首命中名次 | 秒/题 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| vector（纯向量） | 0.1757 | 0.3498 | 0.4782 | 0.6242 | 0.5334 | 2.89 | 2.05 |
| bm25（纯关键词） | 0.1718 | 0.3287 | 0.4715 | 0.5837 | 0.5167 | 3.18 | 0.007 |
| hybrid（RRF 融合） | 0.2033 | 0.3957 | 0.4720 | 0.6462 | 0.5550 | 3.15 | 2.06 |
| **hybrid_rerank（+精排）** | **0.2602** | **0.4570** | **0.5460** | **0.6825** | 0.5444 | **1.62** | 19.12 |

> **混合 + Rerank 相比最优单路召回基线（vector）**：Recall@1 `+48.1%`、Recall@3 `+30.6%`、Recall@5 `+14.2%`、MRR `+9.3%`，平均首命中名次前移 44%。相对不精排的混合检索（RRF）再提升 Recall@1 `+28.0%`；代价是单题耗时 `×9.3`（CPU 精排是瓶颈，GPU 可提速 20~50 倍），且 nDCG@5 由 `0.5550` 微降至 `0.5444`。

### 检索节省的 token

上表是 100 题全量的检索指标（评测流程本身不消耗 LLM token）；下面的 token 数是生成质量评估的**实测**值（因耗 token 只跑 10 题/策略，每题含「生成 + 裁判」两次调用）：

| 策略 | 10 题生成 token 合计 | 单题平均 | 相对基准 |
| --- | --- | --- | --- |
| vector（纯向量） | 41,227 | 4,123 | — |
| bm25（纯关键词） | 40,576 | 4,058 | — |
| hybrid（RRF 融合） | 41,381 | 4,138 | 基准 |
| **hybrid_rerank（+精排）** | **18,306** | **1,831** | **−55.8%** |

> **省在哪**：`hybrid_rerank` 比 `hybrid` 少 **23,075 token**（10 题合计），单题从 4,138 降到 1,831 —— **省 2,308 token/题，降幅 55.8%**。代价几乎为零：faithfulness 4.8 vs 4.9、answer_relevancy 4.8 vs 4.9，只差 0.1 分。原因是精排把送入 LLM 的上下文收敛到最相关的 Top-5，而不是把候选池整批塞进去。

> **上下文预算 vs 全量语料**：recursive 分块共 290 块、均值 352 字，语料约 **10.2 万字**。若不检索而整库直塞，单次上下文就是 10 万字量级；本项目按 `context_max_chars=6000`（字符，非 token）硬预算裁剪，单次只送约 6000 字 —— **约为全量的 6%，上下文体积被压到 1/17**。检索真正节省的 token 正来自这一层压缩。

> **检索本身不计费**：双路召回（BGE 稠密 + BM25）、RRF 融合、CrossEncoder 精排全部跑在本地模型上，**不消耗任何 LLM token**；只有最后的生成阶段才产生 token 成本。

> **关于评测产物**：完整报告、逐题 CSV 与对比图由验证版评测流水线在本地生成（`demo/data/eval/results/`），出于体积与标注公开性的考虑**不入仓库**（见 [demo/.gitignore](demo/.gitignore#L22-L27)）；测试集（`data/testset.json`）及其构建脚本同样未公开。因此本页只呈现结论指标，不提供产物链接——如需复跑，需自备领域语料并自行构建测试集。

> 说明：**产品级系统与 Agentic 版均不包含评估代码**；验证版的完整评估体系保留在 `demo/`，校园落地版在管理端内置「评估回归」并可调用 `src.evaluation.cli`，Agentic 版的评估口径（80 条分层测试集、路由/轮数等程序化指标、`task_completion` 裁判提示词）见 [docs/spec.md](docs/spec.md) 的「范围与三大硬约束」。

### 校园落地版问答质量评测（2026-11）

用 100 题人工标注集（KB3、KB4 各 50 题，口语泛化 50 / 多跳推理 25 / 规范表述 25）走统一链路评测：管理员账号、精准检索（向量 + BM25 混合召回后交叉编码精排，Top-5）、快速问答模式、关闭缓存。三档判分：正确 1.0、部分正确 0.5、错误或拒答 0.0。

| 轮次 | 模型与索引状态 | 总体 | KB3 | KB4 | 口语 | 多跳 | 规范 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 基线 | qwen3:8b，修复前索引 | 73.0% | 85.0% | 61.0% | 76.0% | 68.0% | 72.0% |
| 解析与切分修复 | qwen3:8b | 79.0% | 86.0% | 72.0% | 82.0% | 62.0% | 90.0% |
| 附件去重 | qwen3:8b，去重后 361 块 | 82.5% | 88.0% | 77.0% | 87.0% | 66.0% | 90.0% |
| 强模型对照 | deepseek-chat API | **96.5%** | 99.0% | 94.0% | 97.0% | 92.0% | 100.0% |

> **结论**：系统侧修复（PDF 解析、表格切分、条号上下文、章节级去重、定向补召回）共 +9.5 分，换用强模型再 +14.0 分，两者叠加达到 96.5%。剩余失分集中在多跳题的最终数值聚合与一处合并单元格解析缺陷；本地 8GB 显存可跑的上限约为 88–91%，接近 API 需 24GB 显存跑 30B/32B 级模型。表内「361 块」为去重当轮规模，当前索引经合并单元格修复后重建为 362 块（doc5 251 / doc6 111）。

评测集、四轮原始回答、评分明细与三份报告均在 `基于LangChain的校园RAG知识库系统/测试语料/问答测试_20261123/`，并附 `scripts/run_qa.py`（批量跑题）与 `scripts/score_answers.py`（汇总评分）可复跑；原始 PDF 含内部资料，未入库。

### 校园落地版云端 GPU 实测（2026-12）

把同一套链路搬到云端 GPU 上验证上线形态：AutoDL 单卡 RTX 4090 24G，vLLM 0.34.0 部署 `Qwen3-30B-A3B-GPTQ-Int4`，bge 向量与精排模型上 GPU，其余口径与 2026-11 评测一致（100 题、快速问答、关闭缓存、Top-5 引用）。

| 轮次 | 模型与部署 | 总体 | 口语 | 多跳 | 规范 | 平均耗时 |
| --- | --- | --- | --- | --- | --- | --- |
| 本地 8B 机内推理 | qwen3:8b，Ollama / CPU | 82.5% | 87.0% | 66.0% | 90.0% | — |
| 在线强模型 | deepseek-chat API | 96.5% | 97.0% | 92.0% | 100.0% | — |
| **云端自建 vLLM** | **Qwen3-30B-A3B GPTQ-Int4，RTX 4090** | **87.0%** | **91.0%** | **74.0%** | **92.0%** | **1.78 s/题** |

> **结论**：30B-A3B 在单卡 24G 上跑出 87.0%，0 错误、0 拒答，平均 5 条引用，比本地 8B 提升 4.5 分，接近本地显存可达的上限（约 88–91%），与在线强模型仍有约 9.5 分差距。5 道 0 分题中 2 道为判分器误判（`kb4-hop-006` 解析失败、`kb4-formal-007` 名称误抓），人工复核真实水平约 88%。同时验证了手机 App 经临时公网隧道在 4G/5G 下的登录与问答。

部署步骤、问题修复（OOM、工具调用 400、意图误判）、逐题结果、完整 HTML 报告与换主机一键恢复脚本见 [云端服务器部署测试](基于LangChain的校园RAG知识库系统/云端服务器部署测试/README.md)。

### 校园落地版 Dify 迁移对比评测

在同一 100 题评测集与同一公平判分器（`score_fair.py`）下，对比原 LangChain 链路与 Dify 1.19 固定编排（均接入 AutoDL `Qwen3-30B-A3B-GPTQ-Int4`，并对照 DeepSeek API 基线）：

| 版本 | 总体 | KB3 | KB4 | 口语泛化 | 多跳推理 | 规范表述 | 平均耗时 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 原 LangChain 链路（Qwen3 关思考） | 89.0% | 89.0% | 89.0% | 87.0% | 82.0% | 100.0% | 2.00 s |
| Dify 固定编排（Qwen3 关思考） | 87.0% | 87.0% | 87.0% | 91.0% | 76.0% | 90.0% | 4.10 s |
| 原 LangChain 链路（Qwen3 开思考） | 93.5% | 96.0% | 91.0% | 93.0% | 88.0% | 100.0% | 4.28 s |
| **Dify 固定编排（Qwen3 开思考）** | **96.0%** | **96.0%** | **96.0%** | **96.0%** | **92.0%** | **100.0%** | **7.82 s** |
| DeepSeek API（原链路基线） | 96.0% | 98.0% | 94.0% | 97.0% | 92.0% | 98.0% | 13.06 s |

> **结论**：Dify 固定编排配合 Qwen3 开思考达到 **96.0%**（KB3 / KB4 均为 96.0%、多跳 92.0%、规范 100.0%），与 DeepSeek API 原链路基线持平，较原 LangChain 链路 Qwen3 开思考（93.5%）提升 2.5 分，验证了在 Dify 编排底座上可以无损复现混合检索 + 权限过滤 + 精排链路。详细架构、DSL 生成脚本与 16 个迁移问题排查见 [Dify 迁移版 README](基于dify的校园RAG知识库系统（langchain版本迁移）/README.md)。

---

## 七、说明与限制

- **许可证**：本项目采用 [MIT License](https://opensource.org/licenses/MIT)，允许个人与商业用途——可自由使用、复制、修改、合并、发布、分发、再许可与销售，仅需在分发时保留版权声明与许可声明。完整条款见 [LICENSE](LICENSE)。
- **产品级系统与 Agentic 版均为单用户无认证系统**：无登录页、无用户体系、无鉴权中间件。
- **校园落地版提供完整账号体系**：本地账号密码认证、四级角色、部门隔离、文档级 ACL 与服务端可撤销会话。
- **Agentic 版的检索决策由 LLM 完成**：每轮只调一个工具，单问题最多 3 轮且第 3 轮强制作答；检索次数用尽或工具名非法时立即强制收敛，不依赖 LLM 自觉。
- **Agentic 版的多模态未接入**：接口保留 `image` 字段，但决策仅使用文本问题。
- **模型缓存**：各版首次运行均需联网或已具备本地模型缓存（bge-large-zh-v1.5 与 bge-reranker-v2-m3）。
- **密钥安全**：真实密钥与数据库口令请自行填写到各自的 `.env`，不要提交到仓库（仓库 `.gitignore` 已忽略相关文件）。
- **测试语料来源**：校园版的原始制度 PDF 含文档提供方内部资料，未纳入版本库；仓库内只保留脱敏后的题库、回答与评分数据。
- **评测口径**：校园版 100 题基线为单次采样，95% 置信区间约 ±5 分，判分与答题同源；正式发布前应扩样本至 300 题以上或人工抽检校准。
- **云端部署进度**：已在 AutoDL 单卡 RTX 4090 上完成 vLLM 部署、手机端联调和 100 题评测；仍缺**固定域名与 HTTPS、备案、多并发压测、数据脱敏与合规评审**，临时隧道仅用于联调。换主机需重新下载模型并导入数据包，数据盘不能跨实例挂载，具体步骤见 [云端服务器部署测试](基于LangChain的校园RAG知识库系统/云端服务器部署测试/README.md)。
- **云端数据包**：`云端服务器部署测试/数据包/` 含校内文档与用户表，已在 `.gitignore` 中忽略，不入版本库，测试后应删除云端实例上的数据。

---

## 八、致谢

本项目的检索、生成与工程实现建立在大量优秀的开源工作上，在此向作者与维护者致谢：

- **模型**：北京智源人工智能研究院（BAAI）开源的 [`bge-large-zh-v1.5`](https://huggingface.co/BAAI/bge-large-zh-v1.5) 与 [`bge-reranker-v2-m3`](https://huggingface.co/BAAI/bge-reranker-v2-m3)，分别承担稠密召回与交叉编码器精排；阿里云通义千问团队开源的 Qwen 系列模型（本地经 Ollama 运行 `qwen3:8b`）。
- **模型推理与检索框架**：Hugging Face 的 [transformers](https://github.com/huggingface/transformers) 与 [sentence-transformers](https://github.com/UKPLab/sentence-transformers)，[LangChain](https://github.com/langchain-ai/langchain) 及其 `langchain-community`、`langchain-chroma`、`langchain-huggingface`、`langchain-openai` 集成，[Chroma](https://github.com/chroma-core/chroma) 向量库，[rank_bm25](https://github.com/dorianbrown/rank_bm25) 与 [jieba](https://github.com/fxsjy/jieba) 中文分词。
- **文档解析**：PDF 解析依赖 [pdfplumber](https://github.com/jsvine/pdfplumber) 与 [pypdf](https://github.com/py-pdf/pypdf)，DOCX 解析依赖 [python-docx](https://github.com/python-openxml/python-docx)。
- **服务端基础设施**：FastAPI / Uvicorn / Pydantic、SQLAlchemy / Alembic / aiomysql、Celery、Redis、MinIO、loguru 与 prometheus-client。
- **前端与界面**：Vue 3 + Vite + Element Plus + Pinia，React 18 + Vite + React Router + Zustand（Agentic 版组件手写，未引入 UI 组件库），以及 Streamlit。
- **生成服务与平台能力**：DeepSeek 提供的对话模型 API，[Dify](https://github.com/langgenius/dify) 工作流编排平台，[vLLM](https://github.com/vllm-project/vllm) 推理引擎，Nginx 与 systemd 提供的部署运行时。

同时感谢开源社区所有提交 issue、修复缺陷与撰写文档的贡献者——没有这些基础设施，本项目无法以如此小的成本把「混合检索 + Rerank」完整跑通。

