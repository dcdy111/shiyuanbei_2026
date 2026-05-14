# 师元巨匠·叙事工坊 后端

这是比赛版后端骨架，提供：

- 教师、班级、学生、剧本、发布、挑战记录 API
- MySQL 数据模型
- `knowledge/` 本地知识库的教材 / 案例 / 问答检索
- 基于东方红一号模板的剧情生成
- 档案室与问答的本地优先检索
- 面向教师端的 `StoryDirectorAgent` 主控层
- 基于 `openai-agents-python-main` 的教师端多阶段 Agent Runtime
- DashScope `deepseek-v4-flash` 文本模型接入
- LinAPI `image2` 生图接口接入

## 运行

1. 创建并配置环境变量，参考 `.env.example`
2. 建议直接使用项目根目录 `.venv`

推荐直接在项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .\openai-agents-python-main
.\.venv\Scripts\python.exe .\backend\run.py
```

默认启动地址：

- `http://127.0.0.1:5000`

## Agent 接口

- `POST /api/agent/chat`：统一问答 / 剧本生成入口
- `POST /api/agent/qa`：教师问答入口
- `POST /api/agent/stories/generate`：剧本生成入口
- `POST /api/agent/stories/<id>/regenerate-scene`：节点重写
- `POST /api/agent/stories/<id>/asset-plan`：图片规划
- `POST /api/agent/images/generate`：单次生图
- `GET /api/agent/skills`：查看当前 Agent Runtime 的阶段能力清单

## Agent Runtime 架构

- `backend/app/services/openai_agents_runtime.py` 是当前教师端主链路
- `backend/app/agents/director.py` 统一调度问答、剧本生成、单幕改写、发布和素材规划
- 剧本生成链路按以下阶段执行：
  - `TeacherIntentParser`
  - `RetrievalPlanner`
  - 本地教材 / 案例 / 模板检索
  - `OutlineAgent`
  - `SceneWriterAgent`
  - `StoryDraft` 自动校验
- 单幕改写链路按以下阶段执行：
  - `SceneRewritePlanner`
  - 本地教材 / 案例检索
  - `SceneRewriter`
  - `StoryDraft` 自动校验

## 数据库说明

- 当前后端仅使用 `DATABASE_URL` 指定的 MySQL
- 连接串格式示例：`mysql+pymysql://root:password@127.0.0.1:3306/shiyuan_workshop`

## 知识库说明

- 默认知识库根目录为项目根目录下的 `knowledge/`
- 默认本地素材与运行数据目录为项目根目录下的 `storage/`

## 模型配置

- 文本模型默认走阿里云百炼 OpenAI 兼容接口
- 生图默认走 LinAPI 的 `/v1/image` 端点
- `DASHSCOPE_API_KEY` 和 `DASHSCOPE_BASE_URL` 配好后，`/api/agent/status` 中 `agentRuntime.enabled` 才会变为 `true`
- 未配置文本模型密钥时，剧本生成与单幕改写接口会返回 `503`，不再回退到旧模板逻辑；生图接口仍会返回禁用状态但不让服务报错
