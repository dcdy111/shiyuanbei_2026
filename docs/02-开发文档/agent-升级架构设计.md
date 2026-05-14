# 师元巨匠·叙事工坊 Agent 升级架构设计（最终版）

## 1. 文档定位

本文档用于明确“师元巨匠·叙事工坊”后续 Agent 的最终设计方向，统一以下三件事：

1. 我们到底要做一个什么样的 Agent
2. 它在教师端和学生端分别承担什么角色
3. 它应该如何在现有项目基础上落地，而不是推翻重做

本版本基于以下共识整理：

- 当前项目主链路是：教师创建剧本 -> 发布到学生端 -> 学生进入互动剧情并完成作答
- 当前系统已经具备工作流雏形，但“智能体感”不够强
- 后续 Agent 的核心服务对象是教师，而不是学生
- Agent 应采用“对话式入口 + 结构化约束输入 + 可视化编辑 + 发布闭环”的形态
- 生成必须参考高质量剧本模板，不能让输出结构发散

参考资料：

- [OpenAI Agents SDK 仓库](/D:/桌面/大二比赛/师元杯-2026/openai-agents-python-main)
- [OpenAI Agents SDK README](/D:/桌面/大二比赛/师元杯-2026/openai-agents-python-main/README.md)
- [师元巨匠•叙事工坊——案例设计.docx](/D:/桌面/大二比赛/师元杯-2026/docs/03-案例素材/师元巨匠•叙事工坊——案例设计.docx)
- [孙家栋团队：东方红一号研制纪事3.0(4).docx](/D:/桌面/大二比赛/师元杯-2026/docs/03-案例素材/孙家栋团队：东方红一号研制纪事3.0(4).docx)

---

## 2. 当前问题与升级目标

## 2.1 当前系统的优点

当前项目已经有一条比较完整的比赛演示闭环：

- 教材检索
- 案例检索
- 固定模板生成
- 教师端工作流展示
- 学生端剧情体验
- 结果回流和数据分析

这说明当前系统已经具备“能演示、能落地、能继续开发”的基础。

## 2.2 当前系统的核心问题

当前系统的问题不是“不能用”，而是“更像工作流，不太像智能体”。

具体表现为：

1. 主要由按钮触发固定步骤
2. 系统不会主动规划本次生成路径
3. 系统不会自己判断该先检索什么、补什么、重写什么
4. 系统缺少生成后的自动校验和反思
5. 系统没有显式记忆教师偏好和历史修改习惯
6. 前端更像流程卡片，不像对话式智能工作台

## 2.3 升级目标

本次升级目标不是把项目改造成一个很重的多智能体平台，而是：

1. 保留现有 `React + Flask + knowledge + MySQL` 的总体结构
2. 引入 `OpenAI Agents SDK` 作为主编排框架
3. 用 `Pydantic schema` 保证结构化输出稳定
4. 把“固定工作流”升级为“对话式主 Agent 编排 + 工具调用 + 自动校验”
5. 让教师感受到它是在“与自己一起备课、设计、完善、发布”，而不只是生成一段文本

---

## 3. 最终产品定义

本项目最终要做的 Agent，不是普通聊天机器人，而是：

**一个面向教师端的对话式教学叙事生成智能体。**

它的职责是：

1. 理解教师的教学目标和课堂意图
2. 将教师输入转化为结构化的剧本生成任务
3. 综合教材知识、内置高质量模板、高质量案例设计、图库素材和外部补充知识生成剧本
4. 支持教师继续修改、补充、迭代和发布
5. 最终把剧本稳定交付给学生端使用

换句话说，它不是替代教师，而是：

**帮助教师更快完成“备课 -> 设计互动剧情 -> 完善剧本 -> 发布课堂内容”的共创 Agent。**

---

## 4. Agent 的交互形态

## 4.1 总体形态

Agent 不应只有一个输入框，也不应只是传统表单。

更合理的形态是：

**对话式交互 + 结构化配置面板 + 可视化编辑器**

三者组合起来，分别承担不同作用：

- 对话区：表达需求、提问、补充约束、让 Agent 解释自己的决策
- 配置区：控制学科、教材、知识点、精神维度、模板等结构化输入
- 编辑区：对生成后的剧本做精修和发布前确认

## 4.2 两种使用模式

教师端 Agent 应明确分为两种模式：

### 1. 普通问答模式

用途：

- 询问教学建议
- 询问剧本设计思路
- 询问某个知识点如何做成互动情境
- 询问某种科学家精神如何融入课堂
- 询问某个主题是否适合做成叙事案例

这个模式更像“备课顾问”。

### 2. 生成剧本模式

用途：

- 明确进入剧本生产流程
- 收集本次生成的约束条件
- 触发检索、模板匹配、结构化生成、校验和编辑闭环

这个模式更像“教学内容生成 Agent”。

---

## 5. 教师端 Agent 的完整主流程

教师端主流程建议设计为下面这条链路：

1. 教师进入 Agent 工作台
2. 选择模式：普通问答 / 生成剧本
3. 若为生成剧本，则配置学科、教材、章节、知识点、重点精神维度
4. 选择内置模板或输入自定义主题
5. 通过对话补充个性化要求
6. Agent 按 `kb-retriever` 规范调用本地知识库，并在必要时联网补充
7. Agent 生成结构化剧本初稿
8. 教师预览剧本
9. 教师通过可视化编辑器修改剧本
10. Agent 根据教师修改继续局部重写或补充
11. Agent 生成图片规划或图片任务
12. 教师替换、上传、重生成图片
13. 教师预览学生端最终效果
14. 教师一键发布到学生端

这条流程的特点是：

- 入口是对话
- 生成是结构化
- 中间可反复编辑
- 最后能发布交付

---

## 6. 教师输入设计

教师输入不是只有一句“帮我生成剧本”，而是由 5 类信息共同构成。

## 6.1 教学目标输入

教师告诉系统：

- 这节课要讲什么
- 想让学生掌握哪些知识点
- 想重点培养哪些精神素养

这是最高层的教学意图输入。

## 6.2 结构化课程配置

建议提供：

- 学科选择
- 教材版本选择
- 章节选择
- 小节 / 栏目选择
- 知识点选择或自定义输入

这部分决定“知识主线”。

## 6.3 精神维度配置

教师可勾选本次重点培养的科学家精神维度。

现阶段建议支持可扩展设计：

- 可以先兼容当前项目已有的维度体系
- 前端展示支持 6 维设计
- 后端保留可配置映射，避免写死

这部分决定“素养导向”。

## 6.4 模板与主题配置

教师可选择：

- 内置高质量模板
- 内置范例主题
- 自定义主题
- 对某个主题的叙事风格偏好

这部分决定“叙事风格与结构锚点”。

## 6.5 对话补充约束

教师还可以通过自然语言补充：

- 想强调哪些内容
- 哪些内容不要出现
- 希望故事更严肃 / 更沉浸 / 更适合课堂讨论
- 本地知识不足时允许联网补充
- 参考某个范例，但不要直接照搬

这部分决定“个性化生成差异”。

---

## 7. Agent 的知识来源设计

本项目 Agent 的知识来源应明确分成三层。

## 7.1 第一层：教师输入约束

这是本次任务最直接的约束来源，包括：

- 学科
- 教材
- 章节
- 知识点
- 精神维度
- 模板选择
- 自定义主题
- 对话中的补充要求

## 7.2 第二层：本地知识库

这是系统生成质量和可控性的核心来源。

主要包括四类“剧本生成知识源”和一类“问答增强知识源”。

### 剧本生成知识源

1. `knowledge/templates/`
   - 存放内置高质量结构模板
   - 作用：控制剧本结构、节点组织方式、选项与结局框架

2. `knowledge/case_designs/`
   - 存放高质量案例设计文档、案例综述、案例拆解材料
   - 作用：提供高质量叙事范式和剧情组织参考

3. `knowledge/textbooks/`
   - 存放教材章节、小节、知识点整理内容
   - 作用：保证科学抉择与知识讲授的准确性

4. `knowledge/gallery/`
   - 存放已生成图片、历史图片说明、图片 prompt、可复用素材说明
   - 作用：为后续生图、复用图片、相似场景选图提供检索依据

### 问答增强知识源

5. `knowledge/qa_support/`
   - 存放人物档案、时间轴、技术参数、课后延伸资料
   - 作用：为教师问答和学生问答提供补充背景

其中最重要的是：

- 模板库保证结构稳定
- 案例设计库保证叙事质量
- 教材库保证知识准确
- 图库保证后续素材可复用
- 问答库保证人物与历史背景可追溯

## 7.3 第三层：联网搜索补充

当本地检索不足时，系统可以联网补充：

- 新主题的历史背景
- 扩展知识
- 新案例信息
- 课后探究内容

但联网搜索应作为补充层，而不是替代本地知识库。

最终原则是：

**教师输入约束优先，本地知识优先，联网补充兜底。**

对于问答 Agent，要特别明确：

1. 先检索本地教材库和本地问答支持库
2. 如果本地没有命中有效答案，再触发联网搜索
3. 联网结果只作为补充，不覆盖本地已确认的教材结论

---

## 8. 高质量模板在 Agent 中的角色

本项目不能让 Agent 自由散写。

高质量模板不是参考资料之一，而是生成质量的结构锚点。

模板的作用包括：

1. 固定故事组织方式
2. 固定科学抉择与精神抉择并存的结构
3. 固定角色、章节、分支、结局的组织逻辑
4. 限制输出不要发散成普通散文

因此，Agent 的生成策略不应是：

`自由写故事`

而应是：

`参考高质量模板 -> 提取结构 -> 注入知识点与素养目标 -> 生成更丰富但结构稳定的剧本`

这也是后续保证可编辑、可发布、可统计的基础。

---

## 9. 生成后的编辑与发布闭环

生成剧本不是结束，真正可用的系统必须支持教师二次加工。

## 9.1 教师预览

生成后，教师先预览：

- 故事整体结构
- 角色是否合适
- 知识点是否覆盖
- 精神导向是否准确
- 选项和后果是否符合课堂表达

## 9.2 可视化编辑器

建议保留并强化现有设计：

- 左侧为剧情树
- 右侧为属性面板

教师可编辑：

- 标题
- 剧情文本
- 抉择问题
- 选项文本
- 后果描述
- 分值变化
- 节点顺序
- 结局条件
- 添加 / 删除节点

## 9.3 图片与素材处理

文字确认后，进入素材阶段。

建议支持：

- Agent 先生成素材规划和图片 prompt
- 教师一键生成图片
- 教师单独重生成某一节点图片
- 教师自行上传和替换图片

## 9.4 预览与发布

在最终发布前，教师应能：

- 预览学生端最终效果
- 检查剧情、图片、结局和交互是否正常
- 一键发布给班级 / 学生端

---

## 10. 新架构总览图

```mermaid
flowchart LR
    A["教师端前端<br/>对话区 + 配置区 + 编辑区"] --> B["Agent Studio<br/>普通问答 / 生成剧本"]
    B --> C["Flask API / Agent Gateway"]

    C --> D["StoryDirectorAgent<br/>教师端主控 Agent"]

    D --> E["Intent Parser<br/>识别当前是问答还是生成"]
    D --> F["Planner<br/>决定本次生成路径"]
    D --> G["Memory Loader<br/>教师偏好 / 历史草稿 / 修改痕迹"]
    D --> H["Tool Router / Handoffs<br/>选择工具和子 Agent"]
    D --> I["Verifier / Critic<br/>校验与局部重写判定"]

    H --> J["KBRetrieverTool<br/>分层索引检索入口"]
    H --> K["TemplateRetrieverTool<br/>高质量模板检索"]
    H --> L["CaseDesignRetrieverTool<br/>高质量案例设计检索"]
    H --> M["TextbookRetrieverTool<br/>教材检索"]
    H --> N["GalleryRetrieverTool<br/>图库与图片提示词检索"]
    H --> O["QALocalRetrieverTool<br/>本地问答检索"]
    H --> P["WebSearchTool<br/>本地未命中时联网补充"]
    H --> Q["OutlineAgent<br/>生成剧情骨架"]
    H --> R["SceneWriterAgent<br/>生成节点内容"]
    H --> S["PublishFormatterAgent<br/>整理学生端发布结构"]
    H --> T["QATutorAgent<br/>教师问答 / 学生问答"]
    H --> U["AssetPlannerAgent<br/>图片规划与素材建议"]

    J --> V["knowledge/data_structure.md<br/>分层索引总入口"]
    K --> W["knowledge/templates"]
    L --> X["knowledge/case_designs"]
    M --> Y["knowledge/textbooks"]
    N --> Z["knowledge/gallery"]
    O --> ZA["knowledge/qa_support"]

    Q --> ZB["StoryOutline Schema"]
    R --> ZC["StoryDraft Schema"]
    S --> ZD["PublishedStory Schema"]
    T --> ZE["QAResponse Schema"]
    U --> ZF["AssetPlan Schema"]

    I --> ZG["Pydantic Output Validation<br/>结构合法性 / 字段完整性 / 分值约束"]
    ZG --> ZH["StoryDraft / StoryPublished / StoryAsset 入库"]

    ZH --> ZI["教师端可视化编辑器"]
    ZI --> ZJ["教师手工修改 / 局部重生成 / 图片替换"]
    ZJ --> ZK["学生端发布"]
    ZK --> ZL["学生剧情体验与作答"]
    ZL --> ZM["StudentAttempt / Analytics"]
    ZM --> ZN["教师讲评与复盘"]
```

---

## 11. Agent 分层设计

## 11.1 主控层

### StoryDirectorAgent

这是整个系统最重要的 Agent，也是后续“智能体感”的核心来源。

职责：

1. 理解教师输入的教学任务
2. 判断当前是普通问答还是剧本生成
3. 决定需要调用哪些工具和子 Agent
4. 决定是整剧生成、局部重写，还是发布整理
5. 汇总中间结果
6. 在输出前执行校验和必要修正
7. 生成教师可继续编辑的结构化结果

它不负责把所有内容都亲自写完，而是负责“规划、分发、汇总、校验”。

这一步是当前工作流升级成真 Agent 的关键。

## 11.2 专用子 Agent

### 1. OutlineAgent

职责：

1. 根据知识点、精神维度、案例模板生成剧情骨架
2. 决定每幕是什么类型的节点
3. 保证结构合理、比例稳定、节奏清楚

输出：

- `StoryOutline Schema`

### 2. SceneWriterAgent

职责：

1. 根据骨架逐幕写出剧情、问题、选项、后果和说明
2. 对指定节点进行局部重写
3. 保持全剧语气一致

输出：

- `StoryDraft Schema`

### 3. PublishFormatterAgent

职责：

1. 把教师草稿转换为学生端稳定可消费的数据结构
2. 补齐发布信息、结局规则、统计依赖字段
3. 生成发布摘要

输出：

- `PublishedStory Schema`

### 4. QATutorAgent

职责：

1. 回答教师在设计时的问题
2. 回答学生在档案室或课后探究中的问题
3. 优先检索本地教材库和本地问答支持库
4. 本地检索不到时，再触发联网搜索
5. 返回答案时明确区分“本地依据”和“联网补充”

输出：

- `QAResponse Schema`

### 5. AssetPlannerAgent

职责：

1. 为剧本生成每幕图片规划
2. 检索已有图库内容、图片 prompt、历史图说明和可复用素材
3. 产出图片 prompt、历史图建议、替换建议
4. 支持后续异步图片生成任务

输出：

- `AssetPlan Schema`

---

## 12. 工具层设计

这一层优先复用你们现有后端服务，不需要推翻重写。

同时，这一层的检索规范应完全遵循：

- [kb-retriever skill 说明](/D:/桌面/大二比赛/师元杯-2026/kb-retriever/SKILL.md)

即：

1. 默认从 `knowledge/` 作为知识库根目录开始
2. 根目录和每个领域目录都配置 `data_structure.md`
3. 先读索引，再逐层缩小目录，再定位文件
4. 对大文件渐进式局部检索，不整文件加载
5. 遇到 PDF / Excel 时必须先读取 skill 自带 references 学习处理方法，再处理文件

可直接包装为 Agent tools 的能力分为两类。

### 12.1 检索类工具

1. `KBRetrieverTool`
   - 负责从 `knowledge/data_structure.md` 开始分层导航

2. `TemplateRetrieverTool`
   - 检索 `knowledge/templates/`

3. `CaseDesignRetrieverTool`
   - 检索 `knowledge/case_designs/`

4. `TextbookRetrieverTool`
   - 检索 `knowledge/textbooks/`

5. `GalleryRetrieverTool`
   - 检索 `knowledge/gallery/`

6. `QALocalRetrieverTool`
   - 检索 `knowledge/textbooks/` 和 `knowledge/qa_support/`

7. `WebSearchTool`
   - 仅在本地问答检索未命中时启用

### 12.2 生成与处理类工具

1. `generate_story_draft_payload()` 中的模板装配逻辑
2. `regenerate_story_scene()` 的局部重写能力
3. `build_published_story()` 的发布整理能力

也就是说，现有后端代码的升级方向不是“废掉重写”，而是：

**从路由函数和服务函数，升级为可被 Agent 调用的工具能力。**

---

## 13. 结构化输出设计

为了避免“更像 Agent 了，但输出开始不稳定”，必须强制使用结构化 schema。

建议至少定义以下模型：

```python
class StoryOption(BaseModel):
    id: str
    label: str
    result: str
    correct: bool | None = None
    spirit_score: dict[str, int] | None = None


class StoryChallenge(BaseModel):
    type: Literal["science", "spirit"]
    prompt: str
    explanation: str
    options: list[StoryOption]


class StoryScene(BaseModel):
    id: str
    chapter: str
    title: str
    scene_label: str
    narrative: str
    challenge: StoryChallenge


class StoryDraft(BaseModel):
    id: str
    title: str
    theme: str
    subject: str
    textbook_version: str
    chapter: str
    section: str
    knowledge_points: list[str]
    selected_dimensions: list[str]
    scenes: list[StoryScene]
```

建议重点校验：

1. 必须至少有 1 个科学抉择节点和 1 个精神抉择节点
2. 精神节点必须带精神维度分值
3. 科学节点至少有 1 个正确选项
4. 结局规则必须与精神维度字段一致
5. 不允许缺失教师端编辑依赖字段
6. 不允许缺失学生端展示依赖字段

---

## 14. 为什么这版更像“真 Agent”

升级后的系统会具备下面这些智能行为：

## 14.1 会规划

主 Agent 不再固定按按钮顺序走，而会先判断：

- 本次是普通问答还是剧本生成
- 是新建整剧还是修改已有草稿
- 需不需要补充档案或联网资料
- 先生成骨架还是先只改某一幕

## 14.2 会选工具

主 Agent 会自己决定：

- 先查教材
- 再查案例
- 是否需要查档案室
- 是否需要联网补资料
- 是否需要调用节点重写

## 14.3 会自检

生成后自动检查：

- 知识点覆盖是否充分
- 精神维度是否失衡
- 是否偏离模板结构
- 是否偏离案例史实
- 剧情结构是否完整

## 14.4 会记忆

后续可以逐步加入：

- 某位教师偏好的精神维度
- 常用教材与章节
- 习惯性的手工修改位置
- 某类主题偏好的叙事节奏

## 14.5 会协同教师

当证据不足或校验不过时：

- 不直接胡编
- 而是把“需教师确认”的点显式返回前端
- 让老师继续补充约束或修改

这时它就不是简单流水线，而更像一个会协作的备课 Agent。

---

## 15. 和当前项目目录的挂载建议

建议在 `backend/app/` 下新增以下目录：

```text
backend/app/
├─ agents/
│  ├─ director.py
│  ├─ outline_agent.py
│  ├─ scene_writer_agent.py
│  ├─ publish_agent.py
│  ├─ qa_agent.py
│  └─ asset_agent.py
├─ schemas/
│  ├─ story.py
│  ├─ publish.py
│  ├─ qa.py
│  └─ asset.py
├─ tools/
│  ├─ kb_retriever_tools.py
│  ├─ template_tools.py
│  ├─ case_design_tools.py
│  ├─ textbook_tools.py
│  ├─ gallery_tools.py
│  ├─ qa_local_tools.py
│  ├─ web_search_tools.py
│  ├─ story_tools.py
│  └─ validation_tools.py
└─ services/
   ├─ knowledge_base.py
   ├─ story_generator.py
   └─ analytics.py
```

目录职责：

- `services/`：保留现有业务实现
- `tools/`：把已有服务包装成 Agent 可调用能力
- `schemas/`：放结构化输出模型
- `agents/`：放主 Agent 和专用子 Agent

这样可以在不破坏现有系统的前提下逐步升级。

---

## 16. 前端配合建议

前端不建议只保留“5 个固定流程按钮”，而应升级为“Agent 工作台”。

建议页面由三部分组成：

### 1. 对话区

用于：

- 与 Agent 交流
- 输入自由约束
- 追问原因
- 获取建议

### 2. 配置区

用于：

- 选择学科
- 勾选精神维度
- 选择教材、章节、小节、知识点
- 选择模板和主题

### 3. 编辑区

用于：

- 可视化查看剧情树
- 编辑节点属性
- 替换图片
- 局部重生成
- 发布前预览

前端还应显式展示 Agent 的“工作痕迹”，例如：

1. 本次生成计划
2. 已调用的工具
3. 当前引用的知识来源
4. 哪些节点是自动生成的
5. 哪些节点是局部重写的
6. 哪些地方需要教师确认

这样教师感受到的就不是“一个黑箱生成器”，而是“一个正在协同工作的智能体”。

---

## 17. 检索目录结构设计（严格遵循 kb-retriever）

本项目知识库目录结构应完全按照 `kb-retriever` skill 的要求组织。

原则：

1. 默认知识库根目录固定为项目根目录下的 `knowledge/`
2. 根目录必须有 `data_structure.md`
3. 每个领域目录必须有自己的 `data_structure.md`
4. 更深层级的子目录如有必要，也继续设置 `data_structure.md`
5. 检索时必须先读索引，再缩小范围，再定位业务文件

建议目录结构如下：

```text
knowledge/
├─ data_structure.md
├─ templates/
│  ├─ data_structure.md
│  ├─ physics/
│  │  ├─ data_structure.md
│  │  └─ story-template-dongfanghong.json
│  └─ common/
│     ├─ data_structure.md
│     └─ spirit-title-rules.json
├─ case_designs/
│  ├─ data_structure.md
│  ├─ 东方红一号/
│  │  ├─ data_structure.md
│  │  ├─ overview.md
│  │  ├─ scenes.md
│  │  ├─ timeline.json
│  │  ├─ high-quality-case-digest.md
│  │  ├─ interaction-design-rules.md
│  │  ├─ narrative-prompt-pack.md
│  │  └─ source_index.md
│  └─ 其他主题/
│     └─ data_structure.md
├─ textbooks/
│  ├─ data_structure.md
│  ├─ 人教版/
│  │  ├─ data_structure.md
│  │  └─ 必修二/
│  │     ├─ data_structure.md
│  │     └─ 第七章-万有引力与宇宙航行/
│  │        ├─ data_structure.md
│  │        └─ 第4节-宇宙航行.md
│  ├─ 鲁教版/
│  └─ 粤教版/
├─ gallery/
│  ├─ data_structure.md
│  ├─ scene_images/
│  │  ├─ data_structure.md
│  │  └─ *.png / *.jpg
│  ├─ prompt_records/
│  │  ├─ data_structure.md
│  │  └─ *.md / *.json
│  └─ reference_images/
│     ├─ data_structure.md
│     └─ *.md / *.png / *.jpg
├─ qa_support/
│  ├─ data_structure.md
│  ├─ scientists/
│  │  ├─ data_structure.md
│  │  └─ *.json / *.md
│  ├─ timeline/
│  │  ├─ data_structure.md
│  │  └─ *.json / *.md
│  └─ assets/
│     ├─ data_structure.md
│     └─ *.md
├─ prompts/
│  ├─ data_structure.md
│  ├─ story_generation.md
│  ├─ scene_regeneration.md
│  └─ qa_answering.md
└─ processed/
   ├─ data_structure.md
   ├─ pdf_text/
   ├─ excel_csv/
   └─ temp/
```

### 17.1 剧情生成时的主要检索目录

剧情生成时，主要检索以下目录：

1. `knowledge/templates/`
2. `knowledge/case_designs/`
3. `knowledge/textbooks/`
4. `knowledge/gallery/`

对应含义：

- 模板库：保证结构稳定
- 案例设计库：保证高质量叙事参考
- 教材库：保证知识点准确
- 图库：保证图片内容可复用

### 17.2 问答时的主要检索目录

问答 Agent 主要检索：

1. `knowledge/textbooks/`
2. `knowledge/qa_support/`

如果本地未命中，再使用联网搜索补充。

### 17.3 PDF / Excel 处理规范

完全按照 `kb-retriever` skill 执行：

1. 遇到 PDF 前，必须先读：
   - [pdf_reading.md](/D:/桌面/大二比赛/师元杯-2026/kb-retriever/references/pdf_reading.md)

2. 遇到 Excel 前，必须先读：
   - [excel_reading.md](/D:/桌面/大二比赛/师元杯-2026/kb-retriever/references/excel_reading.md)
   - [excel_analysis.md](/D:/桌面/大二比赛/师元杯-2026/kb-retriever/references/excel_analysis.md)

3. 处理后的结果放入：
   - `knowledge/processed/pdf_text/`
   - `knowledge/processed/excel_csv/`

4. 检索时对处理结果做局部检索，不直接整文件入模

---

## 18. 推荐的最小落地顺序

为了保证风险可控，建议分阶段落地。

## 第一步：先搭主 Agent 骨架

先实现 `StoryDirectorAgent`，不急着拆很多子 Agent。

让它至少会：

1. 区分普通问答和剧本生成
2. 调教材检索
3. 调案例检索
4. 调模板装配
5. 做基础结构校验

## 第二步：拆出整剧生成和单节点重写

把：

- 新建整剧
- 局部修改某一幕

拆成两条清楚能力链路。

## 第三步：加入 Verifier / Critic

让系统开始具备：

- 检查知识点覆盖
- 检查结构完整性
- 检查是否偏离模板

## 第四步：加入教师偏好记忆

让系统逐步记住：

- 偏好维度
- 常用教材
- 常改位置
- 常用主题风格

## 第五步：增强素材与问答

最后再把：

- 图片规划
- 图片重生成
- 教师问答
- 学生问答

做成更完整的能力模块。

---

## 19. 最终一句话定义

升级后的系统不再只是：

`工作流页面 + 固定生成函数`

而是：

**一个面向教师端、以对话为入口、以本地知识库和高质量模板为基础、能够规划、检索、生成、校验、记忆、编辑并最终发布教学剧本的共创式教学叙事主 Agent 系统。**
