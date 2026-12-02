# 云端服务器部署测试

本目录记录 2026-12-01 在 AutoDL 云端 GPU 服务器上完成的部署、手机端联调和 100 题测试，以及换主机后的一键恢复脚本。

## 一句话结论

在单张 RTX 4090 24G 上部署 Qwen3-30B-A3B GPTQ-Int4 + bge 检索/精排，完成 100 题测试：**综合得分 87.0%，0 错误、0 拒答，平均 1.78 秒/题，平均 5 条引用**。手机 App 可通过公网隧道正常问答。

## 本轮实际环境

| 项目 | 配置 |
|---|---|
| 平台 | AutoDL 西北B区 |
| GPU | RTX 4090 24G × 1 |
| CPU / 内存 | 16 核 / 120 GB |
| 磁盘 | 系统盘 30G + 数据盘 50G |
| 系统 | Ubuntu 22.04 |
| Python | 3.12 |
| 驱动 / CUDA | 595 / CUDA 13.2 |
| LLM | Qwen3-30B-A3B-GPTQ-Int4 |
| 向量模型 | bge-small-zh-v1.5 |
| 精排模型 | bge-reranker-v2-m3 |
| 推理框架 | vLLM 0.34.0 |
| 后端 | FastAPI，127.0.0.1:8004 |
| 数据库 | MySQL `rag_campus` + Redis |
| 知识库 | kb_3：609 块，kb_4：362 块 |

## 测试结果

| 指标 | 数值 |
|---|---|
| 综合得分 | **87.0%** |
| 正确（1.0） | 79 题 |
| 部分正确（0.5） | 16 题 |
| 错误（0.0） | 5 题 |
| 异常 / 拒答 | 0 |
| 平均耗时 | 1.78 秒/题 |
| 最慢 | 10.42 秒 |
| 平均引用 | 5 条/题 |

| 类别 | 题数 | 得分 |
|---|---|---|
| 口语泛化 | 50 | 91.0% |
| 多跳推理 | 25 | 74.0% |
| 规范表述 | 25 | 92.0% |

5 道 0 分题：`kb3-oral-007`、`kb3-hop-009`、`kb4-hop-006`、`kb4-hop-009`、`kb4-formal-007`。其中 `kb4-hop-006` 判分解析失败、`kb4-formal-007` 判分器误抓“XX学院/宿迁学院”名称，人工复核后真实水平约 **88%**。详细分析见测试报告。

## 今日完成的工作

1. 在 AutoDL 开通 RTX 4090 24G 实例，安装 MySQL、Redis、Python 依赖和 vLLM
2. 恢复数据库、Chroma 向量库、BM25 索引和原始文档，验证两个知识库块数一致
3. 下载并启动 Qwen3-30B-A3B GPTQ-Int4，配置 bge 向量与精排模型上 GPU
4. 启动 FastAPI 后端，通过临时 Cloudflare 隧道让手机 App 在 4G/5G 下访问
5. 重新打包 Android APK，把后端地址指向公网隧道，完成手机端登录和问答验证
6. 修复四类问题（见下节），完成 100 题测试和自动判分
7. 生成测试报告和本目录的恢复脚本

## 问题与修复记录

| 问题 | 原因 | 处理 |
|---|---|---|
| 批量测试出现 4 次 CUDA OOM | 后端和批量测试同时加载 bge 精排 | 跑批量前暂停后端，测完自动重启；vLLM 显存占用降到 0.74 |
| 智能问答请求返回 400 | vLLM 未开启工具调用 | 启动加 `--enable-auto-tool-choice --tool-call-parser hermes` |
| 问“你好”却检索交通规则并胡言乱语 | 意图识别把 `think` 标签当成正常回答 | 后端增加 `agent_intent`，先判断意图再决定是否检索 |
| 手机端智能问答失败、快速问答正常 | 精排模型显存不足 | 降低 vLLM `--gpu-memory-utilization`，给 bge 留显存 |
| 隧道重启后 App 连不上 | quick tunnel 地址每次变化 | 重新生成隧道并重新打包 APK；正式环境改用固定域名 |

## 目录说明

```text
云端服务器部署测试/
├── README.md                       # 本文件
├── 校园RAG系统测试报告.html        # 完整测试报告，可浏览器打开/打印
├── 测试结果/
│   ├── results_qwen3_30b_100.jsonl # 100 题原始回答
│   ├── scores_qwen3_30b_100.jsonl  # 逐题判分
│   └── scores_qwen3_30b_100_summary.json
├── 数据包/
│   └── rag-autodl-data.zip         # 数据库、索引、文档、测试集（已 gitignore）
└── scripts/
    ├── config.env.example          # 配置模板
    ├── config.env                  # 本地配置（复制后修改，已 gitignore）
    ├── common.sh                   # 公共变量与函数
    ├── 00_restore_all.sh           # 一键恢复
    ├── 01_setup_env.sh             # 系统依赖 + Python 环境 + vLLM
    ├── 02_download_models.sh       # 下载 LLM 和 bge 模型
    ├── 03_restore_data.sh          # 恢复数据库、索引、文档、测试集
    ├── 04_start_services.sh        # 启动 vLLM 和后端
    ├── 05_run_100.sh               # 复跑 100 题 + 自动判分
    ├── score_100.py                # 判分脚本
    └── make_data_bundle.sh         # 在旧实例重新打包数据
```

数据包包含校内文档和用户表，**不要提交到 git**，`.gitignore` 已忽略 `数据包/`。测试结束后删除云端实例上的数据。

## 关机后再开机（实例保留）

AutoDL **关机**不会清空系统盘和数据盘，虚拟环境、模型、数据库、索引都保留，**不需要重跑 01–03**。开机后只需启动基础服务，再拉起 vLLM 和后端：

```bash
cd <项目路径>/云端服务器部署测试/scripts

service mysql start
service redis-server start
bash 04_start_services.sh
```

验证服务：

```bash
curl http://127.0.0.1:8000/v1/models    # vLLM
curl http://127.0.0.1:8004/health       # 后端
```

说明：

- 关机后 GPU 释放，下次开机需要原主机有空闲卡；只要不点「释放实例」，数据不会丢。
- 手机端临时公网隧道地址每次都会变。需要继续用手机访问时，用 `START_TUNNEL=1 bash 04_start_services.sh` 启动，并把新地址同步到 App。
- 日志在 `$RAG_HOME/logs/`：`vllm.log`、`backend.log`、`cloudflared.log`。
- 只有「释放实例」或换新主机时，才需要走下一节的完整恢复流程；数据包在本地，不在 git 仓库里。

## 换主机一键恢复

适用：原实例抢不到卡，或换了新的 AutoDL 实例。预计 1.5–2.5 小时，主要时间花在下载模型。

### 1. 上传文件

把整个 `云端服务器部署测试` 目录和 `数据包/rag-autodl-data.zip` 上传到新实例，例如：

```bash
scp -P <端口> -r 云端服务器部署测试 root@<主机>:/root/autodl-tmp/
```

也可以只上传代码目录，把数据包单独放到 `/root/autodl-tmp/rag-autodl-data.zip`。

### 2. 修改配置

```bash
cd /root/autodl-tmp/云端服务器部署测试/scripts
cp config.env.example config.env
vim config.env
```

重点确认：

- `PROJECT_DIR`：仓库在新实例上的路径
- `RAG_HOME`：数据盘目录，默认 `/root/autodl-tmp`
- `DATA_BUNDLE`：数据包实际路径
- `MYSQL_ROOT_PASSWORD`
- 如果显卡不是 4090，`--gpu-memory-utilization` 可能需要调整

### 3. 一键执行

```bash
bash 00_restore_all.sh
```

脚本会依次完成：安装依赖、创建虚拟环境、安装 vLLM、下载模型、导入数据库、恢复索引和测试集、启动 vLLM 和后端。其中恢复数据时会把数据库里的旧 `storage` 绝对路径改写为新实例的 `PROJECT_DIR/storage`，避免原文预览/下载失效。

### 4. 复跑 100 题

```bash
bash 05_run_100.sh
```

脚本会先暂停后端释放显存，跑完 100 题后自动重启后端并判分。结果写入 `测试语料/问答测试_20261123/`（`results_qwen3_30b_100.jsonl`、`scores_qwen3_30b_100.jsonl`、`scores_qwen3_30b_100_summary.json`）；本目录 `测试结果/` 下是 2026-12-01 的归档副本。

## 手动部署步骤

如果不想用一键脚本，按下面顺序执行：

```bash
# 1. 环境
bash 01_setup_env.sh

# 2. 模型
bash 02_download_models.sh

# 3. 数据
bash 03_restore_data.sh

# 4. 服务
bash 04_start_services.sh

# 5. 测试
bash 05_run_100.sh
```

关键启动参数：

```bash
vllm serve /root/autodl-tmp/models/Qwen3-30B-A3B-GPTQ-Int4 \
  --served-model-name qwen3-30b-a3b \
  --quantization gptq_marlin \
  --dtype float16 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.74 \
  --max-num-seqs 2 \
  --enable-auto-tool-choice \
  --tool-call-parser hermes
```

后端关键环境变量：

```bash
EMBEDDING_DEVICE=cuda
EMBEDDING_MODEL=/root/autodl-tmp/models/bge-small-zh-v1.5
RERANKER_MODEL=/root/autodl-tmp/models/bge-reranker-v2-m3
LLM_PROVIDER=vllm
VLLM_BASE_URL=http://127.0.0.1:8000/v1
VLLM_MODEL=qwen3-30b-a3b
HF_HOME=/root/autodl-tmp/hf
```

## 复现口径

要得到可对比的结果，需保持一致：

- 同一模型：Qwen3-30B-A3B-GPTQ-Int4
- 同一推理框架：vLLM 0.34.0
- 同一参数：8192 上下文、temperature 0、`max-num-seqs 2`
- 同一数据库和索引快照
- 同一测试集：`qa_kb3.jsonl` + `qa_kb4.jsonl`，共 100 题
- 同一判分提示词

换 GPU 型号（4090、A10、vGPU）可能带来轻微数值差异，得分通常波动 ±1–2 分，不影响结论。

## 成本与关机

- 本轮 4090 按量约 2.18 元/时，100 题测试总花费约 10–20 元
- 关机后 GPU 停止计费，数据盘继续计费（50G 约 10 元/月）
- 关机保留系统盘和数据盘，下次开机不用重装；释放实例会清空全部数据
- 关机后 GPU 会释放，下次开机需要原主机有空闲卡
- 开机后拉起服务的步骤见 [关机后再开机](#关机后再开机实例保留)

## 安全与合规

- 数据包内含校内文档和用户表，只放在临时实例，测试后删除
- 临时隧道地址公开可访问，仅用于联调；正式使用需固定域名 + HTTPS + 访问控制
- 不要把 `.env`、数据库密码、SSH 密钥提交到仓库

## 相关文档

- [项目主 README](../README.md)
- [Linux 部署手册](../docs/deployment/Linux部署手册.md)
- [GPU 加速部署方案](../docs/deployment/GPU加速部署方案.md)
- [测试总结摘要](../测试语料/问答测试_20261123/测试总结摘要.md)
- [评分与模型选型报告](../测试语料/问答测试_20261123/评分与模型选型报告.md)
- [完整测试报告](./校园RAG系统测试报告.html)

## 验收清单

- [x] 云端 GPU 部署完成
- [x] 数据库、索引、文档恢复
- [x] 手机 App 公网访问验证
- [x] 100 题测试完成
- [x] 自动判分与错题分析
- [x] 测试报告生成
- [x] 换主机恢复脚本
- [ ] 固定域名与 HTTPS
- [ ] 多并发压测
- [ ] 数据脱敏与合规评审
