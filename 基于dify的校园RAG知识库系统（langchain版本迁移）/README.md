# 基于 Dify 的校园 RAG 知识库系统（LangChain 版本迁移）

本目录是「基于 LangChain 的校园 RAG 知识库系统」向 **Dify 1.19** 完整迁移后的独立系统，与原 LangChain 目录并列、互不干扰。保留原有三端前端（管理端 5174 / PC 用户端 5175 / 移动端 5176）、四级角色权限、文档生命周期治理、缓存与反馈转人工闭环，并将快速问答、三轮深度问答与知识库检索/精排/文档同步无缝对接至 Dify。

---

## 一、核心架构

```text
三端前端（Vue 3，原样保留）
  ↓ SSE / REST
FastAPI 后端（backend/，管理端「模型配置」支持在 在线 API / vLLM / Ollama / Dify 间热切换）
  ├── 快速问答 -> Dify Service API（校园RAG-固定编排，19 节点）
  ├── 深度问答 -> Dify Service API（校园RAG-深度问答，36 节点，三轮 Agentic 决策）
  └── 文档发布/废止/归档/回滚 -> dify_sync_service（自动同步 Dify 分段 + 刷新网关 BM25）
        ↓
Dify 1.19（本机 WSL Docker，Weaviate 向量召回 Top-50）
        ↓ HTTPS (8443，Bearer 鉴权)
AutoDL GPU 网关（gateway.py，端口 6006）
  ├── /v1/chat/completions -> vLLM (Qwen3-30B-A3B-GPTQ-Int4，开思考)
  ├── /v1/embeddings       -> bge-small-zh-v1.5
  ├── /v1/rerank           -> bge-reranker-v2-m3
  └── /v1/hybrid           -> jieba-BM25 Top-50 + RRF(k=60) + RetrievalScope ACL/生效期过滤
                              + Canonicalize + Pinpoint + MetadataBoostReranker -> Top-5
```

---

## 二、100 题评测对比（同一公平判分器 `score_fair.py`）

| 版本 | 总体 | KB3 | KB4 | 口语泛化 | 多跳推理 | 规范表述 | 平均耗时 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 原 LangChain 链路（Qwen3 关思考） | 89.0% | 89.0% | 89.0% | 87.0% | 82.0% | 100.0% | 2.00 s |
| Dify 固定编排（Qwen3 关思考） | 87.0% | 87.0% | 87.0% | 91.0% | 76.0% | 90.0% | 4.10 s |
| 原 LangChain 链路（Qwen3 开思考） | 93.5% | 96.0% | 91.0% | 93.0% | 88.0% | 100.0% | 4.28 s |
| **Dify 固定编排（Qwen3 开思考）** | **96.0%** | 96.0% | 96.0% | 96.0% | 92.0% | 100.0% | 7.82 s |
| DeepSeek API（原链路基线） | 96.0% | 98.0% | 94.0% | 97.0% | 92.0% | 98.0% | 13.06 s |

---

## 三、项目文件树与目录说明

```text
基于dify的校园RAG知识库系统（langchain版本迁移）/
├── backend/                        完整校园 RAG FastAPI 后端（含 Dify 适配层）
│   ├── alembic/versions/           数据库迁移脚本
│   ├── scripts/                    初始化、健康检查、冒烟测试等脚本
│   ├── src/                        业务源码（新增 dify_client.py、dify_sync_service.py 与 provider="dify"）
│   ├── tests/                      单元测试与 test_dify_integration.py 集成测试
│   ├── Dockerfile                  后端容器构建文件
│   ├── pytest.ini                  测试配置
│   └── requirements.txt            Python 依赖清单
├── frontend/                       完整三端前端（Vue 3，管理端新增「Dify 编排」热切换卡片）
├── scripts/                        本地开发与运维辅助脚本
├── docker-compose.yml              本地 MySQL 8（3308）与 Redis 7（6380）编排
├── 校园RAG-固定编排.yml             Dify 快速问答 Chatflow DSL（19 节点，含 ACL 透传与 Qwen3 开思考）
├── 校园RAG-深度问答.yml             Dify 三轮深度问答 Chatflow DSL（36 节点，意图识别 + 多轮补检索 + 决策轨迹）
├── build_dsl.py                    「校园RAG-固定编排.yml」源码级生成脚本
├── build_agent_dsl.py              「校园RAG-深度问答.yml」源码级生成脚本
├── gateway.py                      AutoDL 6006 端口模型与混合检索网关（BM25 / RRF / ACL / Rerank）
├── segments.py                     原始条款块正文导出脚本
├── load_segments.py                条款块按 1 块 = 1 分段导入 Dify 知识库脚本
├── test_acl.py                     角色权限与文档生效期隔离验证脚本
├── test_agent.py                   三轮深度问答与决策轨迹验证脚本
├── eval_dify_100.py                Dify 100 题批量评测脚本
├── run_qa_think.py                 原 LangChain 链路开思考模式同口径复跑脚本
├── score_fair.py                   统一公平判分器（对齐脱敏口径与思考模式）
├── score_results.py                评测结果汇总与分项统计脚本
├── 遇到问题与解决方案.md            迁移全过程 16 个技术问题的排查与解决方案汇总
└── README.md                       本文件
```

> 仓库总览见 [主 README](../README.md)，原 LangChain 版本见 [基于 LangChain 的校园 RAG 知识库系统](../基于LangChain的校园RAG知识库系统/README.md)。

---

## 四、快速启用 Dify 模式

1. 启动数据库与缓存（本机 MySQL 8 / Redis，或直接执行 `docker compose up -d` 使用 3308 / 6380 端口）。
2. 复制 `.env.example` 为 `.env`，填入数据库连接、Dify 应用密钥与知识库映射（勿提交 `.env`）：
   ```env
   LLM_PROVIDER=dify
   DIFY_BASE_URL=http://127.0.0.1:8080
   DIFY_FAST_API_KEY=app-xxxx
   DIFY_DEEP_API_KEY=app-xxxx
   DIFY_DATASET_API_KEY=dataset-xxxx
   DIFY_KB_MAP={"3":{"dataset_id":"...","kb_name":"学生管理规定"},"4":{"dataset_id":"...","kb_name":"综合类文件汇编"}}
   DIFY_GATEWAY_URL=https://<AutoDL自定义服务地址>
   DIFY_GATEWAY_KEY=<your-gateway-key>
   ```
3. 启动后端与前端（与原系统一致），在管理端「模型配置」选择 **Dify 编排** 并点击「测试连接」验证通过即可。
