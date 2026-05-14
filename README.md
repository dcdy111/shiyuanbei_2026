# 师元巨匠·叙事工坊

当前仓库按“前后端代码 / 知识库 / 运行数据 / 项目文档 / 原始素材”做了基础整理，方便比赛展示、继续开发和后续联调。

## 目录结构

```text
师元杯-2026/
├─ backend/                       Flask 后端
├─ frontend/                      React + Vite 前端
├─ knowledge/                     知识库与案例素材
├─ storage/                       运行数据与生成结果
├─ docs/                          需求/开发/案例文档
├─ materials/                     原始教材表与参考素材
└─ start-dev.ps1                  一键启动前后端
```

## 启动方式

### 方式 1：根目录一键启动

```powershell
powershell -ExecutionPolicy Bypass -File .\start-dev.ps1
```

### 方式 2：分别启动

先使用根目录 Python 3.12 环境：

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .\openai-agents-python-main
```

后端：

```powershell
.\.venv\Scripts\python.exe .\backend\run.py
```

前端：

```powershell
cd .\frontend
npm install
npm run dev
```

## Agent 运行说明

- 当前教师端剧本链路已经接入 `openai-agents-python-main`
- 主链路目标为：
  `理解教师意图 -> 规划检索路径 -> 本地知识检索 -> 剧情骨架生成 -> 逐幕生成/改写 -> 自动校验`
- 如果 `backend/.env` 中未配置 `DASHSCOPE_API_KEY`，剧本生成与单幕改写接口会直接报错，不再回退到本地模板兜底
- 可通过 `GET /api/agent/status` 查看当前是否真的启用了 `openai-agents-python` 运行时

## 默认访问地址

- 前端：http://127.0.0.1:3000
- 后端健康检查：http://127.0.0.1:5000/health

## 文档与素材归档

- `docs/01-需求文档/`：需求相关 Markdown
- `docs/02-开发文档/`：实施与开发说明
- `docs/03-案例素材/`：案例设计、剧情文稿、提取文本、参考 PDF
- `materials/textbook_workbooks/`：教材内容载体 Excel 原表

## 说明

- 后端 `backend/scripts/build_knowledge_assets.py` 已兼容新的教材表目录。
- 当前后端仅保留 MySQL 配置，不再启用 SQLite fallback。
