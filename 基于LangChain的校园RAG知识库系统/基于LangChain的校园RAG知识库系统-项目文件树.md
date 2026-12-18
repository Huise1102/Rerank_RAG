# 基于LangChain的校园RAG知识库系统 · 项目文件树

> 统计口径：已排除 `.git`、`node_modules`、`.venv`、`__pycache__`、`.tooling`、`android/`、`releases/`、`dist/`、`www/` 等版本控制、依赖、构建与工具链目录。
> 共 **322 个文件**、约 **69,337 行**文本（含文档、配置与评测数据）。
> 标注「运行时产物」的文件由程序运行自动生成，可安全清理；标注「二进制」的文件不参与行数统计。

## 目录总览

| 目录 | 文件数 | 作用 |
|---|---:|---|
| `backend/` | 138 | FastAPI 后端：入库、检索、生成、治理与接口 |
| `frontend/` | 77 | Vue 3 三端前端：管理端、用户端、移动端 |
| `docs/` | 30 | 方案、阶段记录、部署文档与界面截图 |
| `测试语料/` | 32 | 评测题库、结果、评分与复跑脚本 |
| `云端服务器部署测试/` | 18 | 云端部署脚本、测试报告与结果 |
| `mobile-app/` | 5 | Capacitor 壳工程，把前端打包为安卓 App |
| `indexes/` | 6 | BM25 与 Chroma 索引（运行时产物） |
| `storage/` | 3 | 已入库文档原件副本（运行时产物） |
| `data/` | 2 | App 发布包与版本清单 |
| `scripts/` | 1 | 本地开发启动脚本 |
| `logs/` | 1 | 后端运行日志（运行时产物） |
| 根目录 | 9 | 环境变量、编排、总说明与一键启动 |

## 文件树

```text
基于LangChain的校园RAG知识库系统/
├── backend/    # 后端服务：FastAPI + LangChain + MySQL + Redis + Chroma
│   ├── alembic/    # 数据库迁移配置与版本脚本
│   │   ├── versions/    # 按阶段演进的迁移版本
│   │   │   ├── 0001_initial.py    # 初始表结构：用户、知识库、文档、会话、消息等
│   │   │   ├── 0002_stage2_governance.py    # 阶段二治理结构：审核、版本、权限与反馈相关表
│   │   │   ├── 0003_stage3_governance.py    # 阶段三治理结构：部门、通知、评估与缺口相关表
│   │   │   ├── 0004_wecom_auth.py    # 企业微信身份绑定表（历史迁移，后已移除）
│   │   │   ├── 0005_kb_department_ids.py    # 知识库增加指定部门可见字段
│   │   │   ├── 0006_document_department_ids.py    # 文档增加指定部门可见字段
│   │   │   ├── 0007_user_agreements.py    # 用户协议与隐私政策签署记录表
│   │   │   └── 0008_drop_auth_identities.py    # 删除企业微信身份绑定表
│   │   ├── env.py    # Alembic 迁移环境，使用异步引擎执行迁移
│   │   └── script.py.mako    # 迁移脚本模板
│   ├── data/    # 后端运行数据
│   │   └── app_release/    # 移动端发布产物
│   │       ├── version.json    # App 版本清单：版本号、下载地址与更新说明
│   │       └── xiaowen.apk    # 安卓安装包（二进制，不提交）
│   ├── scripts/    # 初始化、维护与冒烟测试脚本
│   │   ├── backup.ps1    # 数据库与对象存储备份脚本
│   │   ├── dedupe_sections.py    # 按章节检测并归并同知识库内的重复附件，支持预演与 --apply
│   │   ├── health_check.py    # 部署后的健康检查脚本
│   │   ├── init_admin.py    # 创建首个系统管理员账号
│   │   ├── init_db.py    # 初始化表结构并执行旧版部门名称迁移
│   │   ├── patch_table_caption.py    # 给已有索引中的表格块补表名并重算向量、重建 BM25
│   │   ├── seed_demo_accounts.py    # 批量创建演示账号：部门管理员、学生、教职工、干部
│   │   └── smoke_test.py    # 接口冒烟测试，覆盖登录、问答与知识库主链路
│   ├── src/    # 后端源码根目录
│   │   ├── agent/    # 智能问答决策层：循环、提示词、状态与工具
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── loop.py    # 决策循环：由模型逐轮选择工具，最多三轮强制收敛
│   │   │   ├── prompts.py    # 意图识别、决策剧本、工具约束与兜底指令
│   │   │   ├── state.py    # 跨轮状态：历史、累积证据与决策轨迹
│   │   │   └── tools.py    # 工具层：封装检索、澄清与收尾动作，不含业务实现
│   │   ├── api/    # HTTP 接口层
│   │   │   ├── routes/    # 按业务域拆分的路由
│   │   │   │   ├── __init__.py    # 包初始化
│   │   │   │   ├── admin_agent.py    # 智能问答开关与参数配置接口
│   │   │   │   ├── admin_cache.py    # 语义缓存配置、样本管理与统计接口
│   │   │   │   ├── admin_dashboard.py    # 运营看板数据接口
│   │   │   │   ├── admin_evaluation.py    # 评估集维护与评估运行接口
│   │   │   │   ├── admin_feedback.py    # 反馈工单处理、转办与回复接口
│   │   │   │   ├── admin_gaps.py    # 知识缺口统计与聚合接口
│   │   │   │   ├── admin_review.py    # 文档审核、版本发布与回滚接口
│   │   │   │   ├── admin_settings.py    # 系统设置读写接口
│   │   │   │   ├── admin_users.py    # 用户管理、重置密码、注销与禁用接口
│   │   │   │   ├── agreements.py    # 用户协议与隐私政策的读取与签署接口
│   │   │   │   ├── app_release.py    # 客户端版本检查与 APK 下载接口
│   │   │   │   ├── auth.py    # 账号密码登录、登出与修改密码接口
│   │   │   │   ├── chat.py    # 问答、流式问答、内容安全拦截与会话管理接口
│   │   │   │   ├── departments.py    # 部门树、成员与排序接口
│   │   │   │   ├── documents.py    # 文档上传、解析状态与生命周期接口
│   │   │   │   ├── feedback.py    # 用户反馈提交与我的反馈接口
│   │   │   │   ├── frontend_components.py    # 前端展示组件的开关与配置接口
│   │   │   │   ├── health.py    # 健康检查与索引一致性校验接口
│   │   │   │   ├── knowledge.py    # 知识库列表、文档与检索策略接口
│   │   │   │   ├── logs.py    # 系统日志、检索日志与审计日志查询接口
│   │   │   │   ├── notifications.py    # 站内通知读取与标记接口
│   │   │   │   └── strategies.py    # 检索策略预设的读写接口
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── deps.py    # 依赖注入：当前用户、角色权限、数据库会话与首次登录改密限制
│   │   │   └── router.py    # 路由聚合与版本前缀挂载
│   │   ├── core/    # 配置、日志、安全与内容过滤
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── config.py    # 全局配置：环境变量、模型、存储路径与配额
│   │   │   ├── content_filter.py    # 问答内容安全过滤：敏感词表、命中策略与提示语
│   │   │   ├── logging.py    # 日志配置：控制台与轮转文件输出
│   │   │   └── security.py    # JWT 签发校验与密码哈希
│   │   ├── db/    # 数据库访问层
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── base.py    # SQLAlchemy 2.0 声明基类
│   │   │   ├── models.py    # 全部 ORM 模型：用户、知识库、文档、会话、日志、反馈等
│   │   │   └── session.py    # 异步数据库会话工厂
│   │   ├── evaluation/    # 检索与生成评估模块
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── cli.py    # 评估命令行入口，支持检索与生成两类评估
│   │   │   ├── generation_eval.py    # 生成质量评估流程
│   │   │   ├── judge.py    # 使用大模型作为裁判打分
│   │   │   ├── metrics.py    # 召回率、命中率等检索指标计算
│   │   │   ├── retrieval_eval.py    # 多检索策略对比评估
│   │   │   └── testset.py    # 测试集加载、校验与字段规范
│   │   ├── generation/    # 答案生成与模型客户端
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── chain.py    # LangChain 检索问答链：提示模板、上下文注入与输出解析
│   │   │   └── llm.py    # 统一模型客户端：API、Ollama、vLLM 均走 OpenAI 兼容接口
│   │   ├── ingest/    # 文档解析、结构化、分块与入库流水线
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── loaders.py    # 多格式加载器：PDF、DOCX、TXT 统一为文档对象
│   │   │   ├── pdf_structure.py    # PDF 结构化解析：清洗页眉页脚、剔除表格区、合并跨页表格、识别分节
│   │   │   ├── pipeline.py    # 入库流水线入口，串联解析、切分与索引
│   │   │   └── splitter.py    # 面向规章制度的分块策略：章节层级、表格行与父块关系
│   │   ├── retrieval/    # 混合检索、精排与范围过滤
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── bm25.py    # BM25 索引构建与稀疏检索
│   │   │   ├── canonical.py    # 父块归并、重复片段去重与结果规范化
│   │   │   ├── pinpoint.py    # 精排前定向补召回，剔除同名但口径不符的表格
│   │   │   ├── rerank.py    # 交叉编码器精排，叠加表号、条号与文件族对齐加权
│   │   │   ├── retrievers.py    # 向量与 BM25 混合检索器、压缩与精排链组装
│   │   │   ├── scope.py    # 按角色、部门、版本与生效日期过滤检索范围
│   │   │   └── vector_store.py    # Chroma 向量库与嵌入模型的封装
│   │   ├── schemas/    # 接口请求与响应模型
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── chat.py    # 问答、流式事件与会话模型
│   │   │   ├── department.py    # 部门树与成员模型
│   │   │   ├── document.py    # 文档、版本与审核模型
│   │   │   ├── evaluation.py    # 评估集与评估结果模型
│   │   │   ├── feedback.py    # 反馈、工单与回复模型
│   │   │   ├── knowledge.py    # 知识库、文档列表与检索策略模型
│   │   │   └── user.py    # 用户、登录与权限模型
│   │   ├── services/    # 业务服务层
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── agent_service.py    # 智能问答编排与决策轨迹生成
│   │   │   ├── agent_settings.py    # 智能问答配置的持久化与默认值
│   │   │   ├── agreement_service.py    # 用户协议与隐私政策：默认文本、发布与签署记录
│   │   │   ├── asr_service.py    # 本地语音转文字服务
│   │   │   ├── auth_service.py    # 登录校验、失败锁定与令牌签发
│   │   │   ├── cache_service.py    # 语义缓存：嵌入编码、相似度匹配与失效
│   │   │   ├── chat_service.py    # 问答主链路：检索、生成、引用、缓存与配额
│   │   │   ├── dashboard_service.py    # 运营看板统计聚合
│   │   │   ├── document_service.py    # 文档治理、版本、审核与访问控制
│   │   │   ├── feedback_service.py    # 反馈工单流转、转办与统计
│   │   │   ├── frontend_components.py    # 前端展示组件注册表与开关配置
│   │   │   ├── gap_service.py    # 知识缺口识别、聚类与统计
│   │   │   ├── ingest_service.py    # 入库编排：解析、分块、索引与版本切换
│   │   │   ├── kb_service.py    # 知识库基础业务
│   │   │   ├── notification_service.py    # 站内通知与到期提醒
│   │   │   ├── scheduler.py    # 定时任务：缓存清理与文档到期扫描
│   │   │   └── setting_service.py    # 系统设置读写与默认值
│   │   ├── utils/    # 通用工具
│   │   │   ├── __init__.py    # 包初始化
│   │   │   ├── cache.py    # Redis 缓存封装
│   │   │   ├── ratelimit.py    # 登录与接口限流
│   │   │   └── sanitize.py    # 输入清洗与日志脱敏
│   │   ├── __init__.py    # 包初始化
│   │   └── main.py    # FastAPI 应用入口：中间件、路由注册与启动任务
│   ├── tests/    # 后端自动化测试
│   │   ├── fixtures/    # 测试固定数据
│   │   │   └── evaluation_sample.jsonl    # 评估样例数据（JSONL）
│   │   ├── __init__.py    # 包初始化
│   │   ├── test_acl_scope.py    # 角色与部门检索范围测试
│   │   ├── test_agent_loop.py    # 智能问答决策循环测试
│   │   ├── test_cache_keys.py    # 语义缓存键隔离测试
│   │   ├── test_content_filter.py    # 内容安全过滤测试
│   │   ├── test_evaluation_metrics.py    # 评估指标计算测试
│   │   ├── test_frontend_components.py    # 前端组件开关测试
│   │   ├── test_generation.py    # 生成与引用解析测试
│   │   ├── test_kb_visibility.py    # 知识库可见性测试
│   │   ├── test_lifecycle.py    # 文档生命周期与到期测试
│   │   ├── test_pdf_structure.py    # PDF 结构化解析测试
│   │   ├── test_permissions.py    # 角色权限测试
│   │   ├── test_sanitize.py    # 输入清洗测试
│   │   ├── test_security.py    # 密码与令牌安全测试
│   │   ├── test_sources_block.py    # 来源块与引用格式测试
│   │   ├── test_splitter.py    # 分块策略测试
│   │   └── test_stage3_helpers.py    # 阶段三辅助函数测试
│   ├── .dockerignore    # Docker 构建忽略规则
│   ├── Dockerfile    # 后端镜像构建文件
│   ├── alembic.ini    # Alembic 迁移配置
│   ├── pytest.ini    # pytest 运行配置
│   └── requirements.txt    # 后端依赖清单（FastAPI、LangChain、Chroma 等）
├── data/    # 根级运行数据目录
│   └── app_release/    # App 发布产物
│       ├── version.json    # App 版本清单
│       └── xiaowen.apk    # 安卓安装包（二进制）
├── docs/    # 方案、阶段记录、部署文档与截图
│   ├── deployment/    # 部署、备份与容量方案
│   │   ├── nginx/    # Nginx 站点配置
│   │   │   └── campus-rag.conf    # 反向代理、三端静态站点与上传大小配置
│   │   ├── systemd/    # systemd 服务单元
│   │   │   └── campus-rag-backend.service    # 后端服务单元
│   │   ├── backup.md    # 备份与恢复说明
│   │   ├── GPU加速部署方案.md    # GPU 加速与容量规划方案
│   │   └── Linux部署手册.md    # Linux 生产部署手册
│   ├── evaluation/    # 评估与回归说明
│   │   └── regression_v2.md    # 阶段二评估与回归说明
│   ├── images/    # 界面截图
│   │   └── screenshots/    # 管理端各页面截图
│   │       ├── admin-agent.png    # 智能问答配置页截图
│   │       ├── admin-cache.png    # 语义缓存管理页截图
│   │       ├── admin-chat.png    # 用户问答页截图
│   │       ├── admin-dashboard.png    # 运营看板页截图
│   │       ├── admin-departments.png    # 部门管理页截图
│   │       ├── admin-evaluation.png    # 评估结果页截图
│   │       ├── admin-gaps.png    # 知识缺口页截图
│   │       ├── admin-knowledge.png    # 知识库管理页截图
│   │       ├── admin-logs.png    # 日志页截图
│   │       ├── admin-model.png    # 模型配置页截图
│   │       ├── admin-strategy.png    # 检索策略页截图
│   │       └── admin-users.png    # 用户管理页截图
│   ├── agent.md    # 项目落地智能体约束：角色、边界与执行规则
│   ├── 上线准入标准.md    # 上线准入标准与检查项
│   ├── 多知识库检索与路由方案.md    # 多知识库检索与路由设计（待实施）
│   ├── 校问App安装操作与使用指南.docx    # 移动端安装与使用指南（Word）
│   ├── 阶段一.md    # 阶段一：统一身份认证、双前端与反馈闭环
│   ├── 阶段一验收报告.md    # 阶段一验收报告
│   ├── 阶段二.md    # 阶段二：文档治理、权限过滤与可信回答
│   ├── 阶段二实施记录.md    # 阶段二实施记录
│   ├── 阶段三.md    # 阶段三：多部门治理、移动端与智能问答
│   ├── 阶段三实施记录.md    # 阶段三实施记录
│   ├── 项目落地方案.md    # 校园内部 RAG 知识库落地方案
│   └── 项目进度与发展报告.md    # 项目全过程进度、问题与演进记录
├── frontend/    # Vue 3 三端前端
│   ├── public/    # PWA 清单、Service Worker 与图标
│   │   ├── icons/    # PWA 图标
│   │   │   ├── icon-192.png    # 192×192 图标（二进制）
│   │   │   ├── icon-512.png    # 512×512 图标（二进制）
│   │   │   └── icon.svg    # 矢量图标
│   │   ├── manifest.webmanifest    # PWA 应用清单
│   │   └── sw.js    # Service Worker：静态资源缓存与离线回退，问答接口不缓存
│   ├── src/    # 前端源码根目录
│   │   ├── api/    # 后端接口封装
│   │   │   ├── admin.js    # 管理端聚合接口
│   │   │   ├── agent.js    # 智能问答与决策轨迹流式接口
│   │   │   ├── agreements.js    # 用户协议读取与签署接口
│   │   │   ├── auth.js    # 登录、登出与修改密码接口
│   │   │   ├── cache.js    # 语义缓存管理与统计接口
│   │   │   ├── chat.js    # 问答、流式回答与会话接口
│   │   │   ├── dashboard.js    # 运营看板统计接口
│   │   │   ├── document.js    # 文档上传、删除与状态轮询接口
│   │   │   ├── evaluation.js    # 评估运行与结果查询接口
│   │   │   ├── feedback.js    # 反馈提交与工单接口
│   │   │   ├── frontendComponents.js    # 前端组件开关读取接口
│   │   │   ├── gaps.js    # 知识缺口统计接口
│   │   │   ├── knowledge.js    # 知识库、文档与检索策略接口
│   │   │   ├── notifications.js    # 站内通知接口
│   │   │   └── request.js    # Axios 实例、鉴权头与统一错误处理
│   │   ├── assets/    # 全局样式与字体
│   │   │   ├── fonts/    # 字体资源
│   │   │   │   └── lxgw-wenkai-title.woff2    # 标题字体（二进制）
│   │   │   ├── dark.css    # 深色主题样式覆盖
│   │   │   └── styles.css    # 全局基础样式、布局变量与组件样式
│   │   ├── components/    # 通用组件
│   │   │   ├── AnswerContent.vue    # 答案 Markdown 渲染与引用跳转
│   │   │   ├── AppUpdateDialog.vue    # App 更新提示弹窗
│   │   │   ├── CitationSourceDialog.vue    # 引用来源详情弹窗
│   │   │   ├── DecisionTrace.vue    # 智能问答决策轨迹展示
│   │   │   ├── DocumentPreviewDialog.vue    # 文档在线预览弹窗
│   │   │   ├── FeedbackDialog.vue    # 答案反馈提交弹窗
│   │   │   ├── MaintenanceBanner.vue    # 系统维护公告横幅
│   │   │   └── PasswordDialog.vue    # 修改密码弹窗
│   │   ├── composables/    # 组合式函数
│   │   │   ├── useAppUpdate.js    # 应用内更新：读取版本清单并引导安装 APK
│   │   │   ├── useKnowledgeBase.js    # 知识库页面共用的数据加载逻辑
│   │   │   ├── useNotifications.js    # 站内通知轮询与未读数管理
│   │   │   └── useTheme.js    # 明暗主题切换与本地持久化
│   │   ├── layouts/    # 三端布局
│   │   │   ├── AdminLayout.vue    # 管理端侧边栏与内容区布局
│   │   │   ├── MobileLayout.vue    # 移动端标题栏与底部标签栏布局
│   │   │   └── UserLayout.vue    # PC 用户端布局
│   │   ├── router/    # 路由与守卫
│   │   │   ├── index.js    # 路由实例、全局守卫与标题设置
│   │   │   ├── routes.admin.js    # 管理端路由表
│   │   │   ├── routes.mobile.js    # 移动端路由表
│   │   │   └── routes.user.js    # 用户端路由表
│   │   ├── stores/    # Pinia 状态仓库
│   │   │   ├── auth.js    # 登录态、用户信息与令牌管理
│   │   │   └── frontendComponents.js    # 前端组件开关状态
│   │   ├── utils/    # 前端工具函数
│   │   │   ├── answerHtml.js    # 答案 HTML 清洗与引用标记处理
│   │   │   ├── appCache.js    # 本地缓存封装与容量兜底
│   │   │   ├── authStorage.js    # 登录态存储：移动端持久化，其余端会话级
│   │   │   ├── prefetch.js    # 路由与数据预取
│   │   │   └── server.js    # 后端地址解析与可达性探测
│   │   ├── views/    # 页面
│   │   │   ├── admin/    # 管理端页面
│   │   │   │   ├── AgentSettings.vue    # 智能问答开关与参数配置页
│   │   │   │   ├── Agreement.vue    # 用户协议与隐私政策编辑页
│   │   │   │   ├── CacheAdmin.vue    # 语义缓存管理与统计页
│   │   │   │   ├── Dashboard.vue    # 运营看板页
│   │   │   │   ├── Departments.vue    # 部门层级与成员管理页
│   │   │   │   ├── Evaluation.vue    # 评估集与运行结果页
│   │   │   │   ├── FeedbackAdmin.vue    # 反馈工单处理与转办页
│   │   │   │   ├── FrontendComponents.vue    # 前端展示组件开关配置页
│   │   │   │   ├── Knowledge.vue    # 知识库、文档版本与发布管理页
│   │   │   │   ├── KnowledgeGaps.vue    # 知识缺口统计页
│   │   │   │   ├── Logs.vue    # 系统、检索与审计日志页
│   │   │   │   ├── ModelConfig.vue    # 模型来源与参数配置页
│   │   │   │   ├── Strategy.vue    # 检索策略预设配置页
│   │   │   │   └── Users.vue    # 用户管理页
│   │   │   ├── mobile/    # 移动端页面
│   │   │   │   ├── Home.vue    # 移动端首页
│   │   │   │   └── Knowledge.vue    # 移动端知识库浏览页
│   │   │   ├── Chat.vue    # 用户问答页：流式回答、引用、决策轨迹与多轮会话
│   │   │   ├── Knowledge.vue    # 用户端知识库浏览页
│   │   │   ├── Login.vue    # 登录页
│   │   │   └── MyFeedback.vue    # 我的反馈与处理进度页
│   │   ├── App.vue    # 根组件
│   │   └── main.js    # 前端入口：挂载应用、注册 PWA 与主题初始化
│   ├── .env.example    # 前端环境变量模板
│   ├── .env.local    # 本地环境变量（不提交）
│   ├── index.html    # HTML 挂载入口
│   ├── package-lock.json    # 前端依赖版本锁定
│   ├── package.json    # 依赖、构建脚本与三端构建入口
│   └── vite.config.js    # Vite 配置：三端构建、代理与后端地址注入
├── indexes/    # 检索索引根目录（运行时产物）
│   ├── bm25/    # 按知识库隔离的 BM25 索引
│   │   ├── kb_3.pkl    # 知识库 3 的 BM25 索引（运行时产物）
│   │   └── kb_4.pkl    # 知识库 4 的 BM25 索引（运行时产物）
│   └── chroma/    # 按知识库隔离的向量库
│       ├── 4e58ab4c-02e4-4d7a-8d39-1215ddba1178/    # 某知识库的 Chroma 集合数据
│       │   └── index_metadata.pickle    # 集合元数据（运行时产物）
│       ├── d9e419b0-c0a4-4565-8854-31845b4f4736/    # 某知识库的 Chroma 集合数据
│       │   └── index_metadata.pickle    # 集合元数据（运行时产物）
│       ├── ff949f7e-a117-46b9-b4d0-3294698845a0/    # 某知识库的 Chroma 集合数据
│       │   └── index_metadata.pickle    # 集合元数据（运行时产物）
│       └── chroma.sqlite3    # Chroma 主库（运行时产物）
├── logs/    # 后端运行日志
│   └── backend.log    # 当前日志文件（运行时产物）
├── mobile-app/    # Capacitor 安卓壳工程
│   ├── scripts/    # 构建辅助脚本
│   │   └── sync-web.mjs    # 把前端构建产物同步到 www 目录
│   ├── .gitignore    # 移动端忽略规则
│   ├── capacitor.config.json    # Capacitor 配置：应用 ID、名称与 Web 目录
│   ├── package-lock.json    # 移动端依赖版本锁定
│   └── package.json    # 移动端脚本与 Capacitor 依赖
├── scripts/    # 本地开发脚本
│   └── dev.ps1    # Windows 本地开发启动脚本
├── storage/    # 已入库文档原件副本（运行时产物）
│   └── kb_3/    # 知识库 3 的原件
│       ├── 8cd259df37554bb280df70568db3c721.pdf    # 已入库 PDF 原件
│       ├── 9719acbd70df49f0a700b4ad6dd0d899.pdf    # 已入库 PDF 原件
│       └── fa84fcf348994be98e8240fc451f9120.pdf    # 已入库 PDF 原件
├── 云端服务器部署测试/    # 云端部署脚本、测试报告与结果
│   ├── scripts/    # 部署与评测脚本
│   │   ├── 00_restore_all.sh    # 一键串联环境、数据、模型恢复与服务启动
│   │   ├── 01_setup_env.sh    # 安装系统依赖与 Python 环境
│   │   ├── 02_download_models.sh    # 下载嵌入与重排模型
│   │   ├── 03_restore_data.sh    # 恢复数据库、索引与存储数据
│   │   ├── 04_start_services.sh    # 启动后端、前端与依赖服务
│   │   ├── 05_run_100.sh    # 批量跑 100 题评测
│   │   ├── common.sh    # 公共函数与变量
│   │   ├── config.env.example    # 部署配置模板
│   │   ├── make_data_bundle.sh    # 打包数据迁移包
│   │   └── score_100.py    # 100 题结果自动判分：1.0 / 0.5 / 0.0
│   ├── 测试结果/    # 评测输出
│   │   ├── results_qwen3_30b_100.jsonl    # 30B 模型 100 题原始回答
│   │   ├── scores_qwen3_30b_100.jsonl    # 逐题评分明细
│   │   └── scores_qwen3_30b_100_summary.json    # 评分汇总
│   ├── 数据包/    # 数据迁移包
│   │   └── rag-autodl-data.zip    # 数据库、索引与文档打包文件（二进制）
│   ├── 启动与运维手册.md    # 云端启动、运维与排错手册
│   ├── 服务器选型报告.md    # 本地化部署服务器选型与容量报告
│   ├── 校园RAG系统测试报告.html    # 测试报告（HTML）
│   └── README.md    # 云端部署测试说明
├── 测试语料/    # 离线评测：题库、结果、评分与复跑脚本
│   └── 问答测试_20261123/    # 100 题问答评测：题库、四轮结果、评分与报告
│       ├── scripts/    # 评测复跑脚本
│       │   ├── run_qa.py    # 批量问答：按题库逐题调用问答链路并输出 jsonl
│       │   ├── score_answers.py    # 按人工复核结果汇总评分并输出明细
│       │   └── test_multiturn.py    # 智能问答多轮回归：追问、检索开关与问题改写
│       ├── Ollama本地模型问答测试报告.md    # 本地 Ollama 模型问答测试报告
│       ├── dup_analysis.json    # 重复片段分析结果
│       ├── kb4_baseline_diagnosis.json    # 知识库 4 基线问题诊断
│       ├── pilot10_ollama_timing.json    # 10 题试跑的耗时数据
│       ├── qa_kb3.jsonl    # 知识库 3 题库
│       ├── qa_kb4.jsonl    # 知识库 4 题库
│       ├── recall_after_dedup_kb4.json    # 去重后的召回结果
│       ├── recall_after_fix.json    # 修复后的召回结果
│       ├── results_api_deepseek_100.jsonl    # DeepSeek API 100 题回答
│       ├── results_ollama_after_dedup.jsonl    # 去重后 Ollama 回答
│       ├── results_ollama_fast.jsonl    # 快速模式 Ollama 回答
│       ├── results_ollama_fast_after_fix.jsonl    # 修复后快速模式回答
│       ├── results_qwen3_30b_100.jsonl    # Qwen3-30B 100 题回答
│       ├── scores_after_dedup.json    # 去重后评分
│       ├── scores_after_fix_v2.json    # 修复后评分（第二版）
│       ├── scores_api_deepseek_100.json    # DeepSeek API 评分
│       ├── scores_baseline_v2.json    # 基线评分（第二版）
│       ├── scores_ollama.json    # Ollama 评分
│       ├── scores_qwen3_30b_100.jsonl    # Qwen3-30B 逐题评分
│       ├── scores_qwen3_30b_100_summary.json    # Qwen3-30B 评分汇总
│       ├── 校园RAG问答测试_200条模板.csv    # 200 条问答题库模板
│       ├── 测试总结摘要.md    # 测试总结摘要
│       ├── 评分与模型选型报告.md    # 评分结果与模型选型结论
│       ├── 评分明细.csv    # 基线评分明细
│       ├── 评分明细_after_dedup.csv    # 去重后评分明细
│       ├── 评分明细_after_fix_v2.csv    # 修复后评分明细
│       ├── 评分明细_api_deepseek_100.csv    # DeepSeek API 评分明细
│       ├── 评分明细_baseline_v2.csv    # 基线评分明细
│       └── 说明.md    # 题库结构与评分口径说明
├── .env    # 本地环境变量（含密钥，不提交）
├── .env.example    # 环境变量模板
├── .gitignore    # Git 忽略规则
├── README.md    # 项目总说明：三端、治理闭环、启动与验收
├── docker-compose.yml    # 依赖服务编排：MySQL 与 Redis
├── start_all.py    # 一键启动后端、管理端、用户端与移动端
├── 文档入库规范化说明.md    # 文档命名、格式与元数据规范
├── 文档入库规范报告书.md    # 入库规范执行报告与问题清单
└── 内部测试开放账号信息（100）.xlsx    # 100 个测试账号清单（敏感，不提交）
```

## 说明

1. **三端指同一套前端代码**：`frontend/src/views/admin`、`views/mobile` 与用户端页面通过三份路由表构建为管理端、移动端与 PC 用户端，构建产物再由 `mobile-app/scripts/sync-web.mjs` 同步进 Capacitor 壳。
2. **检索索引与文档原件属于运行时数据**：`indexes/`、`storage/`、`logs/` 与 `backend/data/app_release/` 中的二进制文件不应提交版本库，重建方式见 `docs/deployment/` 与 `云端服务器部署测试/`。
3. **评测资产与生产代码分离**：`测试语料/` 与 `云端服务器部署测试/` 保存了 100 题评测的题库、四轮回答、评分与报告，是复现模型选型结论的依据。
4. **敏感文件**：`.env`、`frontend/.env.local`、`内部测试开放账号信息（100）.xlsx`、`backend/data/app_release/xiaowen.apk` 均含敏感信息或大体积二进制，已在 `.gitignore` 中排除。
5. **未纳入本树的目录**：`node_modules`、`.venv`、`__pycache__`、`mobile-app/.tooling`（JDK 与 Android SDK）、`mobile-app/android`（原生工程）、`mobile-app/www`（前端构建产物，与 `frontend/src` 重复）、`frontend/dist`、`mobile-app/releases`、`.hf-cache`（模型缓存）。
