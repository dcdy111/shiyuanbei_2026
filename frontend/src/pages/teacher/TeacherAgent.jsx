import { useEffect, useMemo, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import {
  ArrowLeft,
  BookOpen,
  Bot,
  ChevronRight,
  Compass,
  Eye,
  Layers3,
  LoaderCircle,
  MessageSquare,
  MoreHorizontal,
  PanelLeft,
  PencilRuler,
  Pin,
  Plus,
  RefreshCw,
  Save,
  Search,
  Send,
  Sparkles,
  SquarePen,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import 'katex/dist/katex.min.css'
import '../../App.css'
import { api } from '../../services/api'
import { getManagedClassrooms } from '../../services/classrooms'
import { normalizeTitleCatalog } from '../../services/titleCatalog'

const modeOptions = [
  { key: 'qa', label: '问答', icon: MessageSquare },
  { key: 'story', label: '剧本生成', icon: Sparkles },
]

const dimensionOptions = [
  { key: '爱国', shortLabel: '爱国', fullLabel: '胸怀祖国、服务人民的爱国精神' },
  { key: '创新', shortLabel: '创新', fullLabel: '勇攀高峰、敢为人先的创新精神' },
  { key: '求实', shortLabel: '求实', fullLabel: '追求真理、严谨治学的求实精神' },
  { key: '奉献', shortLabel: '奉献', fullLabel: '淡泊名利、潜心研究的奉献精神' },
  { key: '协同', shortLabel: '协同', fullLabel: '集智攻关、团结协作的协同精神' },
  { key: '育人', shortLabel: '育人', fullLabel: '甘为人梯、奖掖后学的育人精神' },
]

const styleOptions = ['课堂推演', '纪实叙事', '任务驱动', '讨论引导']
const rewriteModeOptions = [
  { key: 'teaching_flow', label: '强化教师追问' },
  { key: 'difficulty', label: '只改问题难度' },
  { key: 'narrative_style', label: '只改叙述风格' },
  { key: 'spirit_focus', label: '只改精神维度' },
]
const rewriteDifficultyOptions = ['保持当前', '降低一点', '适合高二讨论', '提高一点']
const rewriteModeHints = {
  teaching_flow: '例如：把教师追问改得更有层次，增加学生停顿与追问衔接。',
  difficulty: '例如：只把选项区分度拉开，其他叙事与精神映射不动。',
  narrative_style: '例如：只把旁白改成更像课堂推演，不改题目判断点。',
  spirit_focus: '例如：只把这一幕更突出“协同”，不要改知识问题难度。',
}

const quickPrompts = [
  '解释第一宇宙速度为什么与卫星质量无关',
  '根据当前教材范围设计一个更适合课堂讨论的物理剧情',
  '把所选知识点转成一版任务驱动式课堂推演',
]

const curatedThemeSuggestions = [
  '第一宇宙速度与卫星发射',
  '卫星为什么不会掉下来',
  '平抛运动与投篮轨迹',
  '动量守恒与碰撞决策',
  '电磁感应与发电系统',
  '能源与可持续发展',
  '东方红一号',
  '嫦娥探月工程',
  '北斗导航系统',
  '中国空间站建造',
]

const defaultStoryConfig = {
  subject: '物理',
  textbookVersion: '',
  textbookVolume: '',
  chapter: '',
  section: '',
  chapterPath: '',
  sectionPath: '',
  knowledgePath: '',
  knowledgePoints: [],
  theme: '',
  selectedDimensions: [],
  requirements: '围绕当前教材内容设计可讨论、可追问、可复盘的课堂剧情。',
  style: '课堂推演',
}

const COVER_ASSET_SCENE_ID = 'story-cover'

function asArray(value) {
  return Array.isArray(value) ? value : []
}

function buildKnowledgePath(version, volume, sectionPath, chapterPath = '') {
  const tail = sectionPath || chapterPath
  if (!version || !tail) return ''
  if (tail.startsWith(`${version}/`)) {
    return `textbooks/${tail}`.replace(/\/+/g, '/')
  }
  return `textbooks/${version}/${tail}`.replace(/\/+/g, '/')
}

function resolveStoryFocus(config = {}) {
  const theme = config.theme?.trim()
  if (theme) return theme
  const firstKnowledgePoint = config.knowledgePoints?.find(Boolean)
  if (firstKnowledgePoint) return firstKnowledgePoint
  return config.section || config.chapter || '当前教材内容'
}

function buildDefaultStoryPrompt(config = {}) {
  const focus = resolveStoryFocus(config)
  const style = config.style || '课堂推演'
  return `请围绕${focus}生成一版${style}剧本`
}

function buildStoryPromptPresets(config = {}) {
  const focus = resolveStoryFocus(config)
  const style = config.style || '课堂推演'
  const firstKnowledgePoint = config.knowledgePoints?.find(Boolean) || focus
  const dimension = config.selectedDimensions?.[0] || '协同'
  return [
    `围绕${focus}生成一版${style}剧本`,
    `请围绕${firstKnowledgePoint}生成一版任务驱动式课堂剧情`,
    `在不偏离${focus}的前提下，生成一版更强调${dimension}的互动剧本`,
  ]
}

function formatAssetStatus(status = '') {
  const statusMap = {
    queued: '待生成',
    pending: '待处理',
    generated: '已生成',
    uploaded: '已替换',
    error: '生成失败',
  }
  return statusMap[status] || status || '未知状态'
}

function renderAssetPromptSummary(asset) {
  const meta = asset.meta || {}
  const hasStructuredPrompt = meta.storyPhase || meta.globalPrompt || meta.localPrompt
  if (!hasStructuredPrompt) {
    return <p className="asset-prompt-full">{asset.prompt}</p>
  }
  return (
    <div className="asset-prompt-layout">
      <div className="asset-visual-summary">
        {!!meta.storyPhase && <span className="asset-phase-chip">{meta.storyPhase}</span>}
        {!!meta.shotType && <span className="asset-visual-chip">{meta.shotType}</span>}
        {!!meta.strictVisualIntent && <span className="asset-visual-chip accent">优先按画面意图</span>}
        {!!meta.composition && <span className="asset-visual-note">{meta.composition}</span>}
      </div>
      {!!meta.visualIntentMissing && <div className="asset-auto-note">未指定画面意图，当前使用剧情自动提炼</div>}
      {!!meta.globalPrompt && (
        <div className="asset-prompt-block">
          <span className="asset-prompt-label">总体提示词</span>
          <p>{meta.globalPrompt}</p>
        </div>
      )}
      {!!meta.localPrompt && (
        <div className="asset-prompt-block">
          <span className="asset-prompt-label">局部提示词</span>
          <p>{meta.localPrompt}</p>
        </div>
      )}
      <details className="asset-prompt-details">
        <summary>查看完整生图提示词</summary>
        <p>{asset.prompt}</p>
      </details>
    </div>
  )
}

function findTextbookSelection(options = [], config = {}) {
  const versionNode =
    options.find((item) => item.version === config.textbookVersion) ||
    options[0] ||
    null
  if (!versionNode) {
    return {
      versionNode: null,
      volumeNode: null,
      chapterNode: null,
      sectionNode: null,
    }
  }

  const volumeNode =
    versionNode.volumes?.find((item) => item.name === config.textbookVolume) ||
    versionNode.volumes?.find((item) => (config.chapterPath || '').startsWith(`${item.name}/`)) ||
    versionNode.volumes?.[0] ||
    null

  const chapterNode =
    volumeNode?.chapters?.find((item) => item.path === config.chapterPath) ||
    volumeNode?.chapters?.find((item) => item.label === config.chapter || item.title === config.chapter) ||
    volumeNode?.chapters?.find((item) => (config.sectionPath || '').startsWith(`${item.path}/`)) ||
    volumeNode?.chapters?.[0] ||
    null

  const sectionNode =
    chapterNode?.sections?.find((item) => item.path === config.sectionPath) ||
    chapterNode?.sections?.find((item) => item.label === config.section || item.title === config.section) ||
    chapterNode?.sections?.[0] ||
    null

  return { versionNode, volumeNode, chapterNode, sectionNode }
}

function createId(prefix) {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return `${prefix}-${crypto.randomUUID()}`
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function nowLabel() {
  return new Date().toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatMessageTime(value) {
  if (!value) return nowLabel()
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return nowLabel()
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function buildDraftPlaceholderMessage(createdAt) {
  return {
    id: createId('msg'),
    role: 'assistant',
    kind: 'system',
    content: '这是一个已存在的剧本草稿。点开后可继续编辑、重生成节点或补图片规划。',
    createdAt: createdAt || new Date().toISOString(),
  }
}

function inflateStoredMessages(chatHistory = [], story = null, fallbackCreatedAt = '', placeholderOnEmpty = false) {
  const normalized = (chatHistory || [])
    .filter((item) => item && typeof item === 'object')
    .filter((item) => {
      const content = String(item.content || '').trim()
      const hasPayload = !!item.payload && typeof item.payload === 'object' && Object.keys(item.payload).length > 0
      if (item.kind === 'system') return true
      return Boolean(content || hasPayload)
    })
    .map((item) => {
      const payload =
        item.kind === 'story-result' && item.payload
          ? {
              ...item.payload,
              story: item.payload.story || story,
            }
          : item.payload || null
      return {
        id: item.id || createId('msg'),
        role: item.role || 'assistant',
        kind: item.kind || 'system',
        content: item.content || '',
        meta: item.meta || null,
        payload,
        createdAt: item.createdAt || fallbackCreatedAt || new Date().toISOString(),
        isStreaming: false,
        streamPhase: 'done',
        skipAnimation: true,
      }
    })
  if (normalized.length) return normalized
  return placeholderOnEmpty ? [buildDraftPlaceholderMessage(fallbackCreatedAt)] : []
}

function serializeSessionMessages(messages = []) {
  return (messages || []).map((message) => {
    const payload =
      message.kind === 'story-result' && message.payload
        ? {
            ...message.payload,
            story: undefined,
          }
        : message.payload
    return {
      id: message.id,
      role: message.role,
      kind: message.kind,
      content: message.fullContent || message.content || '',
      meta: message.meta || null,
      payload: payload || null,
      createdAt: message.createdAt || new Date().toISOString(),
    }
  })
}

function normalizeStoryResult(draftId, result) {
  const scenes = (result.scenes || []).map((scene) => ({
    ...scene,
    sceneVisualIntent: scene.sceneVisualIntent || '',
  }))
  return {
    draftId,
    id: result.id || String(draftId),
    title: result.title,
    theme: result.theme,
    subject: result.subject,
    textbookVersion: result.textbookVersion,
    textbookVolume: result.textbookVolume || '',
    chapter: result.chapter,
    section: result.section,
    chapterPath: result.chapterPath || '',
    sectionPath: result.sectionPath || '',
    knowledgePath: result.knowledgePath || '',
    knowledgePoints: result.knowledgePoints || [],
    selectedDimensions: result.selectedDimensions || [],
    teacherNotes: result.teacherNotes || [],
    knowledgeSummary: result.knowledgeSummary || '',
    caseSummary: result.caseSummary || '',
    sourceTemplate: result.sourceTemplate || '',
    coverVisualIntent: result.coverVisualIntent || '',
    card: result.card || null,
    verification: result.verification || {},
    endingConditions: result.endingConditions || [],
    titleCatalog: normalizeTitleCatalog(result.titleCatalog || []),
    publishAssets: result.publishAssets || null,
    scenes,
    chatHistory: result.chatHistory || [],
  }
}

function serializeSession(session) {
  return {
    id: session.id,
    type: session.type,
    composerMode: session.composerMode || (session.type === 'story' ? 'story' : 'qa'),
    title: session.title,
    subtitle: session.subtitle,
    createdAt: session.createdAt,
    draftId: session.draftId || null,
    pinned: !!session.pinned,
    messages: serializeSessionMessages(session.messages),
  }
}

function hydrateServerSession(rawSession = {}) {
  const draftId = rawSession.draftId || null
  const type = rawSession.type === 'story' ? 'story' : 'qa'
  const createdAt = rawSession.createdAt || rawSession.updatedAt || new Date().toISOString()
  const messages = inflateStoredMessages(rawSession.messages || [], null, createdAt, Boolean(draftId))
  return {
    id: rawSession.id,
    type,
    composerMode: rawSession.composerMode === 'story' ? 'story' : 'qa',
    title: rawSession.title || (type === 'story' ? '新剧本会话' : '新编排会话'),
    subtitle: rawSession.subtitle || (type === 'story' ? '等待生成内容' : '等待输入需求'),
    createdAt,
    draftId,
    story: null,
    pinned: !!rawSession.pinned,
    messages,
  }
}

function humanizeMode(mode = '') {
  if (mode === 'qa') return '普通问答'
  if (mode === 'generate_story') return '生成剧本'
  if (mode === 'rewrite_scene') return '单幕改写'
  return mode || '未判定'
}

function formatErrorMessage(message = '', composerMode = 'qa', agentStatus = null) {
  const raw = String(message || '').trim()
  if (!raw) {
    return composerMode === 'story' ? '当前生成失败，请稍后重试。' : '当前问答失败，请稍后重试。'
  }
  if (raw.includes('OpenAI Agents Runtime 未启用') || raw.includes('未配置 DASHSCOPE_API_KEY')) {
    return '当前文本模型未启用，请先配置 DASHSCOPE 相关密钥与地址，再进行剧本生成或单幕改写。'
  }
  if (raw.includes('未找到场景')) {
    return '当前要改写的节点不存在，请刷新草稿后重试。'
  }
  if (raw.includes('本地知识库') && raw.includes('没有命中')) {
    return '当前本地知识命中不足，建议补充更明确的教材范围、知识点或主题。'
  }
  if (!agentStatus?.agentRuntime?.enabled && composerMode === 'story') {
    return '当前文本模型未启用，剧本生成暂不可用。'
  }
  return raw
}

function shouldAnimateMessage(message = {}) {
  if (message.skipAnimation) return false
  if (message.role !== 'assistant' || message.kind === 'system') return false
  if (typeof message.content !== 'string' || message.content.length === 0) return false
  return message.kind !== 'story-result'
}

function normalizeMarkdownMath(content = '') {
  return String(content || '')
    .replace(/\\\[((?:.|\r?\n)*?)\\\]/g, (_, expr) => `\n$$\n${String(expr).trim()}\n$$\n`)
    .replace(/\\\(((?:.|\r?\n)*?)\\\)/g, (_, expr) => `$${String(expr).trim()}$`)
}

function MarkdownContent({ content = '', className = '' }) {
  const normalized = useMemo(() => normalizeMarkdownMath(content), [content])

  return (
    <div className={className ? `markdown-content ${className}` : 'markdown-content'}>
        <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          a: (props) => <a {...props} target="_blank" rel="noreferrer" />,
        }}
      >
        {normalized}
      </ReactMarkdown>
    </div>
  )
}

const THINKING_PLACEHOLDER = '正在思考'
const STREAM_THINKING_DELAY = 120
const STREAM_BASE_DELAY = 12

function getStreamChunkSize(fullContent = '') {
  const length = String(fullContent || '').length
  if (length > 600) return 24
  if (length > 300) return 16
  if (length > 120) return 8
  return 4
}

function renderVerificationPanel(verification, compact = false) {
  if (!verification || typeof verification !== 'object') return null
  const missingKnowledge = verification.knowledgeCoverageMissing || []
  const knowledgeStats = verification.knowledgeCoverageStats || []
  const knowledgeMinScenes = verification.knowledgeCoverageMinScenes || 1
  const missingDimensions = verification.dimensionCoverageMissing || []
  const issueGroups = [
    { key: 'viewpoint', label: '主视角', items: verification.viewpointIssues || [] },
    { key: 'science', label: '科学判断', items: verification.scienceChallengeIssues || [] },
    { key: 'spirit', label: '精神判断', items: verification.spiritChallengeIssues || [] },
    { key: 'rhythm', label: '节奏闭环', items: verification.rhythmIssues || [] },
    { key: 'evidence', label: '细节证据', items: verification.evidenceIssues || [] },
  ]
  const issueCount = issueGroups.reduce((count, group) => count + group.items.length, 0)
  const hasVerification =
    verification.sourceTemplate ||
    missingKnowledge.length ||
    missingDimensions.length ||
    knowledgeStats.length ||
    issueCount ||
    verification.needsTeacherConfirmation !== undefined
  if (!hasVerification) return null

  return (
    <div className={compact ? 'verification-card compact' : 'verification-card'}>
      <div className="verification-head">
        <strong>自动校验</strong>
        <span className={verification.needsTeacherConfirmation ? 'verification-status warn' : 'verification-status ok'}>
          {verification.needsTeacherConfirmation ? '需教师确认' : '通过基础复核'}
        </span>
      </div>
      {!!verification.sourceTemplate && (
        <div className="verification-row">
          <span>结构锚点</span>
          <em>{verification.sourceTemplate}</em>
        </div>
      )}
      <div className="verification-grid">
        <div>
          <span>缺失知识点</span>
          <strong>{missingKnowledge.length ? missingKnowledge.join('、') : '无'}</strong>
        </div>
        <div>
          <span>缺失精神维度</span>
          <strong>{missingDimensions.length ? missingDimensions.join('、') : '无'}</strong>
        </div>
      </div>
      {!!knowledgeStats.length && (
        <div className="verification-knowledge-list">
          {knowledgeStats.map((item) => (
            <div key={item.knowledgePoint} className={item.sceneHits >= knowledgeMinScenes ? 'verification-knowledge-item ok' : 'verification-knowledge-item warn'}>
              <strong>{item.knowledgePoint}</strong>
              <span>
                已明确覆盖 {item.sceneHits} 个场景 / 建议至少覆盖 {item.requiredSceneHits} 个场景
              </span>
            </div>
          ))}
        </div>
      )}
      {!!issueCount && (
        <div className="verification-issue-list">
          {issueGroups.filter((group) => group.items.length).map((group) => (
            <section key={group.key} className="verification-issue-group">
              <div className="verification-issue-head">
                <strong>{group.label}</strong>
                <span>{group.items.length} 项待确认</span>
              </div>
              <ul>
                {group.items.map((item, index) => (
                  <li key={`${group.key}-${index}`}>{item}</li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
      {verification.needsTeacherConfirmation && (
        <p className="verification-note">当前草稿仍可编辑，建议教师重点检查知识点覆盖幕数和精神维度覆盖是否符合课堂目标。</p>
      )}
    </div>
  )
}

function renderAgentPlan(plan = [], toolCalls = []) {
  if (!plan.length && !toolCalls.length) return null
  return (
    <div className="agent-plan-card">
      {!!plan.length && (
        <div className="agent-plan-block">
          <span>执行链路</span>
          <ol>
            {plan.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ol>
        </div>
      )}
      {!!toolCalls.length && (
        <div className="agent-plan-block">
          <span>调用知识源 / 工具</span>
          <div className="agent-tool-pills">
            {toolCalls.map((item) => (
              <em key={item}>{item}</em>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function renderStoryCard(card, compact = false) {
  if (!card) return null
  return (
    <div className={compact ? 'story-card-preview compact' : 'story-card-preview'}>
      <div className="story-card-preview-head">
        <span>{compact ? '学生端卡片' : '案例卡片'}</span>
        <strong>{card.name}</strong>
      </div>
      {!!card.intro && <p>{card.intro}</p>}
      {!!card.tags?.length && (
        <div className="story-card-tags">
          {card.tags.map((item) => (
            <i key={item}>{item}</i>
          ))}
        </div>
      )}
    </div>
  )
}

function summarizeSceneForCover(scene = {}) {
  const parts = [
    scene.sceneLabel,
    scene.title,
    scene.sceneVisualIntent,
    scene.narrative,
    scene.challenge?.prompt,
  ]
  return parts.map((item) => String(item || '').trim()).filter(Boolean).join('；')
}

function buildStoryCoverPrompt(story, manualIntent = '') {
  const title = String(story?.title || story?.theme || '课堂互动剧本').trim()
  const theme = String(story?.theme || '').trim()
  const chapter = [story?.textbookVersion, story?.textbookVolume, story?.chapter, story?.section].filter(Boolean).join(' · ')
  const cardIntro = String(story?.card?.intro || '').trim()
  const leadingScenes = (story?.scenes || []).slice(0, 3).map(summarizeSceneForCover).filter(Boolean).join('；')
  const visualIntent = String(manualIntent || story?.coverVisualIntent || '').trim()
  const promptParts = [
    `为课堂互动剧情《${title}》设计一张电影感横版封面主视觉`,
    theme ? `主题聚焦：${theme}` : '',
    chapter ? `教材语境：${chapter}` : '',
    visualIntent
      ? `教师指定画面：${visualIntent}`
      : `请根据剧情自动提炼封面画面，优先突出最有戏剧张力的开场冲突、时代环境与核心人物状态`,
    leadingScenes ? `剧情线索：${leadingScenes}` : '',
    cardIntro ? `案例基调：${cardIntro}` : '',
    '画面要求：适合作为学习任务卡片和开始页共用封面，主体明确，留出标题可读空间，避免分镜拼贴、避免信息面板遮挡主体、避免卡通化。',
    '风格要求：真实叙事、电影光影、细节可信、环境完整、情绪有张力。',
  ]
  return promptParts.filter(Boolean).join('。')
}

function getBestCoverAsset(assets = []) {
  return (assets || [])
    .filter((asset) => asset?.assetType === 'cover')
    .sort((a, b) => {
      const score = assetStatusPriority(b?.status) - assetStatusPriority(a?.status)
      if (score !== 0) return score
      return Number(b?.id || 0) - Number(a?.id || 0)
    })[0] || null
}

function renderStudentPreviewContent(story, sceneAssetMap = {}, coverAsset = null) {
  if (!story) return null
  return (
    <div className="student-preview-stage">
      {!!coverAsset?.filePath && <img src={coverAsset.filePath} alt={story.title || '剧情封面'} className="student-scene-image" />}
      <h3>{story.title}</h3>
      <p>{story.theme} · {story.chapter}</p>
      {renderStoryCard(story.card, true)}
      {story.scenes.map((scene, index) => (
        <article className="student-scene-card" key={`preview-${scene.id}`}>
          <span>{String(index + 1).padStart(2, '0')} · {scene.sceneLabel}</span>
          <strong>{scene.title}</strong>
          {!!getScenePreviewAsset(scene, sceneAssetMap)?.filePath && (
            <img
              src={getScenePreviewAsset(scene, sceneAssetMap).filePath}
              alt={scene.title || scene.sceneLabel || '场景配图'}
              className="student-scene-image"
            />
          )}
          <p>{scene.narrative}</p>
          <div className="student-question">
            <b>{scene.challenge.prompt}</b>
            <ul>
              {scene.challenge.options.map((option) => (
                <li key={`preview-${option.id}`}>{option.label}</li>
              ))}
            </ul>
          </div>
        </article>
      ))}
    </div>
  )
}

function createEmptyScene(index, dimensions = []) {
  return {
    id: createId('scene'),
    chapter: `第${index + 1}幕`,
    title: `新节点 ${index + 1}`,
    sceneLabel: `场景 ${index + 1}`,
    sceneVisualIntent: '',
    narrative: '',
    challenge: {
      type: index % 2 === 0 ? 'science' : 'spirit',
      prompt: '',
      explanation: '',
      options: [
        {
          id: createId('option'),
          label: '选项 A',
          result: '',
          correct: index % 2 === 0 ? true : null,
          spiritScore: index % 2 === 0 ? {} : Object.fromEntries((dimensions || []).slice(0, 1).map((item) => [item, 1])),
        },
      ],
    },
  }
}

function parsePublishedStoryId(pathname = '', hash = '') {
  const route = String(hash || '').startsWith('#/') ? String(hash).slice(1) : String(pathname || '')
  const match = route.match(/^\/student\/published\/(\d+)$/)
  return match ? Number(match[1]) : null
}

function parseRequestedDraftId(search = '') {
  const params = new URLSearchParams(String(search || ''))
  const raw = params.get('story')
  if (!raw) return null
  const value = Number(raw)
  return Number.isFinite(value) && value > 0 ? value : null
}

function parseRequestedSessionId(search = '') {
  const params = new URLSearchParams(String(search || ''))
  const raw = params.get('session')
  if (!raw) return null
  const value = Number(raw)
  return Number.isFinite(value) && value > 0 ? value : null
}

function parseRequestedPreviewMode(search = '') {
  const params = new URLSearchParams(String(search || ''))
  return params.get('preview') || ''
}

function parseRequestedPreviewPublishedId(search = '') {
  const params = new URLSearchParams(String(search || ''))
  const raw = params.get('previewPublished')
  if (!raw) return null
  const value = Number(raw)
  return Number.isFinite(value) && value > 0 ? value : null
}

function assetStatusPriority(status = '') {
  if (status === 'generated' || status === 'uploaded') return 4
  if (status === 'error') return 3
  if (status === 'queued' || status === 'pending') return 2
  return 1
}

function dedupeAssets(assets = []) {
  const uniqueById = new Map()
  assets.forEach((asset) => {
    const assetId = asset?.id
    if (!assetId) return
    const current = uniqueById.get(assetId)
    if (!current) {
      uniqueById.set(assetId, asset)
      return
    }
    const currentScore = assetStatusPriority(current.status)
    const nextScore = assetStatusPriority(asset.status)
    if (nextScore > currentScore || (nextScore === currentScore && String(asset.filePath || '').length > String(current.filePath || '').length)) {
      uniqueById.set(assetId, asset)
    }
  })
  const bestByKey = new Map()
  ;(assets || []).forEach((asset) => {
    const normalizedAsset = uniqueById.get(asset?.id) || asset
    const key = [normalizedAsset.draftId || normalizedAsset.publishedStoryId || 'none', normalizedAsset.sceneId || 'none', normalizedAsset.assetType || 'scene'].join('::')
    const current = bestByKey.get(key)
    if (!current) {
      bestByKey.set(key, normalizedAsset)
      return
    }
    const currentScore = assetStatusPriority(current.status)
    const nextScore = assetStatusPriority(normalizedAsset.status)
    if (nextScore > currentScore || (nextScore === currentScore && Number(normalizedAsset.id || 0) > Number(current.id || 0))) {
      bestByKey.set(key, normalizedAsset)
    }
  })
  return [...bestByKey.values()].sort((a, b) => Number(b.id || 0) - Number(a.id || 0))
}

function getAssetErrorMessage(asset = {}) {
  const generation = asset.meta?.generation || {}
  const detail = generation.message || generation.detail || ''
  if (!detail) return '当前生图失败，请重试或改用上传替换。'
  if (detail.includes('RemoteDisconnected') || detail.includes('Connection aborted')) {
    return '图片服务连接中断，本次生图未完成。请直接重试。'
  }
  return detail
}

function buildSceneAssetMap(assets = []) {
  return (assets || []).reduce((map, asset) => {
    if (asset?.assetType !== 'scene' || !asset?.sceneId || !asset?.filePath) return map
    map[asset.sceneId] = asset
    return map
  }, {})
}

function buildOrderedSceneAssets(scenes = [], assets = []) {
  const bestBySceneId = new Map()
  ;(assets || []).forEach((asset) => {
    if (asset?.assetType !== 'scene' || !asset?.sceneId) return
    const current = bestBySceneId.get(asset.sceneId)
    if (!current) {
      bestBySceneId.set(asset.sceneId, asset)
      return
    }
    const currentScore = assetStatusPriority(current.status)
    const nextScore = assetStatusPriority(asset.status)
    if (nextScore > currentScore || (nextScore === currentScore && Number(asset.id || 0) > Number(current.id || 0))) {
      bestBySceneId.set(asset.sceneId, asset)
    }
  })

  return (scenes || []).map((scene, index) => {
    const matched = bestBySceneId.get(scene.id)
    if (matched) {
      return {
        ...matched,
        sceneId: scene.id,
        meta: {
          ...(matched.meta || {}),
          sceneTitle: matched.meta?.sceneTitle || scene.title || scene.sceneLabel || `scene-${index + 1}`,
        },
      }
    }
    return {
      id: `scene-placeholder-${scene.id || index}`,
      draftId: null,
      sceneId: scene.id,
      assetType: 'scene',
      prompt: scene.sceneVisualIntent || scene.imagePrompt || '',
      filePath: '',
      status: 'pending',
      meta: {
        sceneTitle: scene.title || scene.sceneLabel || `scene-${index + 1}`,
        visualIntentMissing: !scene.sceneVisualIntent,
      },
    }
  })
}

function getScenePreviewAsset(scene = {}, sceneAssetMap = {}) {
  if (!scene?.id) return null
  return sceneAssetMap[scene.id] || null
}

function messageSummary(session) {
  if (session.story?.scenes?.length) {
    return `${session.story.scenes.length} 个剧情节点`
  }
  const last = [...session.messages].reverse().find((item) => item.role === 'assistant')
  return last?.content || '新会话'
}

function buildQaFollowUpSuggestions(message) {
  const payload = message?.payload || {}
  return (payload.followUpQuestions || [])
    .map((item) => String(item || '').trim())
  .filter(Boolean)
    .slice(0, 3)
}

function humanizeTraceStep(step = '') {
  const labelMap = {
    root_index: '根索引定位',
    version_index: '教材版本定位',
    volume_index: '教材册别定位',
    chapter_index: '章节定位',
    section_entry: '小节定位',
    route_detection: '路由判定',
    candidate_root: '候选目录',
    template_select: '模板装配',
    outline_build: '大纲生成',
  }
  return labelMap[step] || step || 'trace'
}

function buildTraceMeta(item = {}) {
  return [
    item.route ? `route: ${item.route}` : '',
    item.domain ? `domain: ${item.domain}` : '',
    item.theme ? `theme: ${item.theme}` : '',
    item.chapter ? `chapter: ${item.chapter}` : '',
    item.sceneCount ? `scenes: ${item.sceneCount}` : '',
  ].filter(Boolean)
}

function renderTraceItems(items = []) {
  if (!items.length) return null
  return (
    <div className="trace-list">
      {items.map((item, index) => (
        <div className="trace-item" key={`${item.step || 'step'}-${index}`}>
          <div className="trace-item-head">
            <strong>{humanizeTraceStep(item.step)}</strong>
            <span className="trace-step-code">{item.step || 'trace'}</span>
          </div>
          {!!(item.note || item.route || item.domain || item.theme || item.chapter) && (
            <span>{item.note || item.route || item.domain || item.theme || item.chapter}</span>
          )}
          {!!buildTraceMeta(item).length && (
            <div className="trace-meta-row">
              {buildTraceMeta(item).map((meta) => (
                <i key={meta}>{meta}</i>
              ))}
            </div>
          )}
          {!!item.path && <em>{item.path}</em>}
        </div>
      ))}
    </div>
  )
}

function ExpandableTextEditor({
  value = '',
  onChange,
  placeholder = '',
  minRows = 4,
  emptyText = '暂无内容',
}) {
  const [editing, setEditing] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const textareaRef = useRef(null)
  const text = String(value || '')

  useEffect(() => {
    if (!editing || !textareaRef.current) return
    const node = textareaRef.current
    node.style.height = 'auto'
    node.style.height = `${node.scrollHeight}px`
  }, [editing, text])

  if (editing) {
    return (
      <div className="long-text-shell">
        <textarea
          ref={textareaRef}
          className="long-text-editor"
          rows={minRows}
          value={text}
          placeholder={placeholder}
          onChange={(event) => onChange(event.target.value)}
        />
        <div className="long-text-actions">
          <button className="ghost-button slim" onClick={() => setExpanded(true)}>
            <Eye size={14} />
            切到预览
          </button>
          <button className="ghost-button slim" onClick={() => setEditing(false)}>
            <SquarePen size={14} />
            完成编辑
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="long-text-shell">
      <div className={expanded ? 'long-text-preview expanded' : 'long-text-preview'}>
        {text || emptyText}
      </div>
      <div className="long-text-actions">
        {!!text && (
          <button className="ghost-button slim" onClick={() => setExpanded((current) => !current)}>
            <Eye size={14} />
            {expanded ? '收起预览' : '展开预览'}
          </button>
        )}
        <button className="ghost-button slim" onClick={() => setEditing(true)}>
          <SquarePen size={14} />
          编辑内容
        </button>
      </div>
    </div>
  )
}

export default function TeacherAgent() {
  const publishedStoryId = useMemo(() => parsePublishedStoryId(window.location.pathname, window.location.hash), [])
  const requestedSessionId = useMemo(() => parseRequestedSessionId(window.location.search), [])
  const requestedDraftId = useMemo(() => parseRequestedDraftId(window.location.search), [])
  const requestedPreviewMode = useMemo(() => parseRequestedPreviewMode(window.location.search), [])
  const requestedPreviewPublishedId = useMemo(() => parseRequestedPreviewPublishedId(window.location.search), [])
  const [sessions, setSessions] = useState([])
  const [activeSessionId, setActiveSessionId] = useState(null)
  const [view, setView] = useState('workspace')
  const [composerMode, setComposerMode] = useState('qa')
  const [inputValue, setInputValue] = useState('')
  const [sessionSearch, setSessionSearch] = useState('')
  const [storyConfig, setStoryConfig] = useState(defaultStoryConfig)
  const [agentStatus, setAgentStatus] = useState(null)
  const [textbookOptions, setTextbookOptions] = useState([])
  const [caseThemeOptions, setCaseThemeOptions] = useState([])
  const [storyLoading, setStoryLoading] = useState(false)
  const [statusLoading, setStatusLoading] = useState(true)
  const [loadingSceneId, setLoadingSceneId] = useState(null)
  const [error, setError] = useState('')
  const [storyPanel, setStoryPanel] = useState(null)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [menuSessionId, setMenuSessionId] = useState(null)
  const [editingSessionId, setEditingSessionId] = useState(null)
  const [renameValue, setRenameValue] = useState('')
  const [sceneRewriteConfig, setSceneRewriteConfig] = useState({
    mode: 'teaching_flow',
    difficulty: '适合高二讨论',
    style: '课堂推演',
    dimension: '爱国',
    extra: '',
  })
  const [classes, setClasses] = useState([])
  const [selectedClassroomIds, setSelectedClassroomIds] = useState([])
  const [savingStory, setSavingStory] = useState(false)
  const [titleCatalogGenerating, setTitleCatalogGenerating] = useState(false)
  const [publishLoading, setPublishLoading] = useState(false)
  const [deletingSessionId, setDeletingSessionId] = useState(null)
  const [renamingSessionId, setRenamingSessionId] = useState(null)
  const [pinningSessionId, setPinningSessionId] = useState(null)
  const [assetPlanning, setAssetPlanning] = useState(false)
  const [strictAssetIntent, setStrictAssetIntent] = useState(true)
  const [assetExecutingId, setAssetExecutingId] = useState(null)
  const [assetUploadingSceneId, setAssetUploadingSceneId] = useState(null)
  const [assetPlan, setAssetPlan] = useState(null)
  const [storyAssets, setStoryAssets] = useState([])
  const [showStudentPreview, setShowStudentPreview] = useState(false)
  const [publishedPreview, setPublishedPreview] = useState(null)
  const [studentPreviewOverride, setStudentPreviewOverride] = useState(null)
  const [publishNotice, setPublishNotice] = useState('')
  const [publishedStoryPage, setPublishedStoryPage] = useState(null)
  const [publishedStoryLoading, setPublishedStoryLoading] = useState(false)
  const [publishedStoryError, setPublishedStoryError] = useState('')
  const streamTimerRef = useRef(null)
  const persistedSessionRef = useRef(new Map())
  const sessionsRef = useRef([])
  const assetUploadInputRefs = useRef({})
  const requestedDraftHandledRef = useRef(false)

  const activeSession = useMemo(
    () => sessions.find((session) => session.id === activeSessionId) || sessions[0],
    [activeSessionId, sessions],
  )
  const filteredSessions = useMemo(() => {
    const keyword = sessionSearch.trim().toLowerCase()
    if (!keyword) return sessions
    return sessions.filter((session) => {
      const haystacks = [
        session.title,
        session.subtitle,
        messageSummary(session),
        session.story?.theme,
        session.story?.chapter,
        session.story?.section,
      ]
      return haystacks.some((item) => String(item || '').toLowerCase().includes(keyword))
    })
  }, [sessionSearch, sessions])

  useEffect(() => {
    sessionsRef.current = sessions
  }, [sessions])

  useEffect(() => {
    if (!sessions.length) return
    if (sessions.some((session) => session.id === activeSessionId)) return
    setActiveSessionId(sessions[0].id)
  }, [activeSessionId, sessions])

  const activeStory = activeSession?.story || null
  const activeRewriteHint = rewriteModeHints[sceneRewriteConfig.mode] || '补充本次单幕改写要求'
  const composerHints =
    composerMode === 'qa'
      ? quickPrompts
        : composerMode === 'story'
          ? buildStoryPromptPresets(storyConfig)
          : quickPrompts
  const textbookSelection = useMemo(() => findTextbookSelection(textbookOptions, storyConfig), [textbookOptions, storyConfig])
  const activeVersionNode = textbookSelection.versionNode
  const activeVolumeNode = textbookSelection.volumeNode
  const activeChapterNode = textbookSelection.chapterNode
  const activeSectionNode = textbookSelection.sectionNode
  const autoKnowledgePoints = activeSectionNode?.knowledgePoints || []
  const matchedCaseTheme = useMemo(
    () => caseThemeOptions.find((item) => item.theme === storyConfig.theme) || null,
    [caseThemeOptions, storyConfig.theme],
  )
  const selectedDimensionDetails = useMemo(
    () => dimensionOptions.filter((item) => storyConfig.selectedDimensions.includes(item.key)),
    [storyConfig.selectedDimensions],
  )
  const themeSuggestions = useMemo(() => {
    const merged = [...curatedThemeSuggestions, ...caseThemeOptions.map((item) => item.theme)].filter(Boolean)
    return merged.filter((item, index) => merged.indexOf(item) === index)
  }, [caseThemeOptions])
  const visibleStoryAssets = useMemo(() => dedupeAssets(storyAssets), [storyAssets])
  const coverAsset = useMemo(() => getBestCoverAsset(visibleStoryAssets), [visibleStoryAssets])
  const orderedStoryAssets = useMemo(() => buildOrderedSceneAssets(activeStory?.scenes || [], visibleStoryAssets), [activeStory, visibleStoryAssets])
  const editorSceneAssetMap = useMemo(() => buildSceneAssetMap(visibleStoryAssets), [visibleStoryAssets])
  const publishedSceneAssetMap = useMemo(
    () => buildSceneAssetMap(publishedStoryPage?.publishAssets?.sceneAssets || []),
    [publishedStoryPage],
  )
  const publishedCoverAsset = useMemo(
    () => getBestCoverAsset([publishedStoryPage?.publishAssets?.coverAsset].filter(Boolean)),
    [publishedStoryPage],
  )
  const previewOverrideSceneAssetMap = useMemo(
    () => buildSceneAssetMap(studentPreviewOverride?.publishAssets?.sceneAssets || []),
    [studentPreviewOverride],
  )
  const previewOverrideCoverAsset = useMemo(
    () => getBestCoverAsset([studentPreviewOverride?.publishAssets?.coverAsset].filter(Boolean)),
    [studentPreviewOverride],
  )
  const studentPreviewStory = studentPreviewOverride || activeStory
  const studentPreviewSceneAssetMap = studentPreviewOverride ? previewOverrideSceneAssetMap : editorSceneAssetMap
  const studentPreviewCover = studentPreviewOverride ? previewOverrideCoverAsset : coverAsset

  useEffect(() => {
    if (!publishNotice) return undefined
    const timer = window.setTimeout(() => setPublishNotice(''), 3200)
    return () => window.clearTimeout(timer)
  }, [publishNotice])

  useEffect(() => {
    if (composerMode !== 'story' && storyPanel) {
      setStoryPanel(null)
    }
  }, [composerMode, storyPanel])

  useEffect(() => {
    if (!publishedStoryId) return
    async function loadPublishedStory() {
      setPublishedStoryLoading(true)
      setPublishedStoryError('')
      try {
        const payload = await api.getPublishedStory(publishedStoryId)
        setPublishedStoryPage(payload.story)
      } catch (err) {
        setPublishedStoryError(err.message || '读取已发布剧本失败')
      } finally {
        setPublishedStoryLoading(false)
      }
    }
    loadPublishedStory()
  }, [publishedStoryId])

  useEffect(() => {
    if (publishedStoryId || !requestedSessionId || !sessions.length) return
    const targetSession = sessions.find((session) => Number(session.id) === requestedSessionId)
    if (!targetSession) return
    setActiveSessionId(targetSession.id)
    setComposerMode(targetSession.composerMode || (targetSession.type === 'story' ? 'story' : 'qa'))
    setView(targetSession.draftId ? 'editor' : 'workspace')
  }, [publishedStoryId, requestedSessionId, sessions])

  useEffect(() => {
    if (publishedStoryId || requestedSessionId || !requestedDraftId || !sessions.length || requestedDraftHandledRef.current) return

    async function openRequestedDraft() {
      const existingSession = sessions.find((session) => Number(session.draftId) === requestedDraftId)
      if (existingSession) {
        requestedDraftHandledRef.current = true
        setActiveSessionId(existingSession.id)
        setComposerMode('story')
        setView('editor')
        return
      }

      try {
        const payload = await api.getStory(requestedDraftId)
        const story = normalizeStoryResult(requestedDraftId, payload.story)
        const created = await api.createSession({
          type: 'story',
          composerMode: 'story',
          title: story.title || '剧本会话',
          subtitle: story.theme || story.chapter || '可视化编辑',
          draftId: requestedDraftId,
        })
        const session = hydrateServerSession(created.session)
        const hydratedSession = {
          ...session,
          type: 'story',
          composerMode: 'story',
          draftId: requestedDraftId,
          story,
          title: story.title,
          subtitle: story.theme || story.chapter || session.subtitle,
          pinned: payload.pinned ?? session.pinned,
          messages: inflateStoredMessages(story.chatHistory, story, session.createdAt, true),
        }
        persistedSessionRef.current.set(hydratedSession.id, JSON.stringify(serializeSession(hydratedSession)))
        requestedDraftHandledRef.current = true
        setSessions((current) => [hydratedSession, ...current])
        setActiveSessionId(hydratedSession.id)
        setComposerMode('story')
        setView('editor')
      } catch (err) {
        requestedDraftHandledRef.current = true
        setError(err.message || '读取指定草稿失败')
      }
    }

    openRequestedDraft()
  }, [publishedStoryId, requestedDraftId, requestedSessionId, sessions])

  useEffect(() => {
    if (!showStudentPreview) return undefined

    const previousOverflow = document.body.style.overflow
    const handleKeydown = (event) => {
      if (event.key === 'Escape') {
        setShowStudentPreview(false)
      }
    }

    document.body.style.overflow = 'hidden'
    window.addEventListener('keydown', handleKeydown)

    return () => {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', handleKeydown)
    }
  }, [showStudentPreview])

  useEffect(() => {
    if (publishedStoryId || requestedPreviewMode !== 'student' || !activeStory) return
    setStudentPreviewOverride(null)
    setShowStudentPreview(true)
  }, [activeStory, publishedStoryId, requestedPreviewMode])

  useEffect(() => {
    if (publishedStoryId || !requestedPreviewPublishedId) return

    async function loadRequestedPreviewStory() {
      try {
        const payload = await api.getPublishedStory(requestedPreviewPublishedId)
        setStudentPreviewOverride(payload.story || null)
        setShowStudentPreview(true)
      } catch (err) {
        setError(err.message || '读取预览版本失败')
      }
    }

    loadRequestedPreviewStory()
  }, [publishedStoryId, requestedPreviewPublishedId])

  useEffect(() => {
    if (publishedStoryId) return
    async function bootstrap() {
      setStatusLoading(true)
      try {
        const [status, textbooks, caseThemes, remoteSessions] = await Promise.all([
          api.agentStatus(),
          api.listTextbooks().catch(() => []),
          api.listCaseThemes().catch(() => []),
          api.listSessions().catch(() => []),
        ])
        setAgentStatus(status)
        setTextbookOptions(asArray(textbooks))
        setCaseThemeOptions(asArray(caseThemes))
        let normalizedSessions = asArray(remoteSessions).map((item) => hydrateServerSession(item))
        if (!normalizedSessions.length) {
          const created = await api.createSession({
            type: 'qa',
            composerMode: 'qa',
            title: '教学编排中心',
            subtitle: '围绕教材、任务与课堂目标完成内容编排',
          })
          normalizedSessions = [hydrateServerSession(created.session)]
        }
        persistedSessionRef.current = new Map(
          normalizedSessions.map((session) => [session.id, JSON.stringify(serializeSession(session))]),
        )
        setSessions(normalizedSessions)
        setActiveSessionId((current) => {
          if (current && normalizedSessions.some((item) => item.id === current)) return current
          return normalizedSessions[0]?.id || null
        })
      } catch (err) {
        setError(err.message || '初始化失败')
      } finally {
        setStatusLoading(false)
      }
    }
    bootstrap()
  }, [publishedStoryId])

  useEffect(() => {
    if (!textbookOptions.length) return
    setStoryConfig((current) => {
      const { versionNode, volumeNode, chapterNode, sectionNode } = findTextbookSelection(textbookOptions, current)
      if (!versionNode || !volumeNode || !chapterNode || !sectionNode) return current
      const nextConfig = {
        ...current,
        textbookVersion: versionNode.version,
        textbookVolume: volumeNode.name,
        chapter: chapterNode.label,
        section: sectionNode.label,
        chapterPath: chapterNode.path,
        sectionPath: sectionNode.path,
        knowledgePath: buildKnowledgePath(versionNode.version, volumeNode.name, sectionNode.path, chapterNode.path),
        knowledgePoints: sectionNode.knowledgePoints?.length ? sectionNode.knowledgePoints : current.knowledgePoints,
      }
      const same =
        nextConfig.textbookVersion === current.textbookVersion &&
        nextConfig.textbookVolume === current.textbookVolume &&
        nextConfig.chapter === current.chapter &&
        nextConfig.section === current.section &&
        nextConfig.chapterPath === current.chapterPath &&
        nextConfig.sectionPath === current.sectionPath &&
        nextConfig.knowledgePath === current.knowledgePath
      return same ? current : nextConfig
    })
  }, [textbookOptions])

  useEffect(() => {
    if (!activeSession) return
    const nextMode = activeSession.composerMode || (activeSession.type === 'story' ? 'story' : 'qa')
    if (composerMode !== nextMode) {
      setComposerMode(nextMode)
    }
  }, [activeSession, composerMode])

  useEffect(() => {
    async function hydrateDraft() {
      if (!activeSession?.draftId || activeSession.story) return
      try {
        const payload = await api.getStory(activeSession.draftId)
        const normalized = normalizeStoryResult(activeSession.draftId, payload.story)
        const hydratedMessages =
          activeSession.messages?.length
            ? activeSession.messages.map((item) =>
                item.kind === 'story-result' && item.payload
                  ? { ...item, payload: { ...item.payload, story: item.payload.story || normalized } }
                  : item,
              )
            : inflateStoredMessages(normalized.chatHistory, normalized, activeSession.createdAt, true)
        setSessions((current) =>
          current.map((session) =>
            session.id === activeSession.id
              ? {
                  ...session,
                  story: normalized,
                  title: normalized.title,
                  subtitle: normalized.theme,
                  pinned: payload.pinned ?? session.pinned,
                  composerMode: 'story',
                  messages: hydratedMessages,
                }
              : session,
          ),
        )
      } catch (err) {
        setError(err.message || '读取剧本失败')
      }
    }
    hydrateDraft()
  }, [activeSession])

  useEffect(() => {
    async function loadEditorSupports() {
      if (!activeSession?.draftId) return
      try {
        const [classrooms, assets] = await Promise.all([
          api.listClasses().catch(() => []),
          api.listStoryAssets(activeSession.draftId).catch(() => []),
        ])
        setClasses(getManagedClassrooms(classrooms))
        setStoryAssets(dedupeAssets(asArray(assets)))
      } catch (err) {
        setError(err.message || '读取编辑器支持数据失败')
      }
    }
    loadEditorSupports()
  }, [activeSession?.draftId])

  useEffect(() => {
    const pending = sessions
      .flatMap((session) => session.messages.map((message) => ({ sessionId: session.id, message })))
      .find(({ message }) => message.isStreaming && !message.skipAnimation && message.fullContent)

    if (!pending) {
      if (streamTimerRef.current) {
        clearTimeout(streamTimerRef.current)
        streamTimerRef.current = null
      }
      return undefined
    }

    streamTimerRef.current = setTimeout(() => {
      setSessions((current) =>
        current.map((session) => {
          if (session.id !== pending.sessionId) return session
          return {
            ...session,
            messages: session.messages.map((message) => {
              if (message.id !== pending.message.id || !message.isStreaming) return message
              if (message.streamPhase === 'thinking') {
                return {
                  ...message,
                  content: '',
                  streamPhase: 'typing',
                  isStreaming: true,
                }
              }
              const nextLength = Math.min(
                (message.content || '').length + getStreamChunkSize(message.fullContent),
                (message.fullContent || '').length,
              )
              const nextContent = (message.fullContent || '').slice(0, nextLength)
              return {
                ...message,
                content: nextContent,
                streamPhase: nextContent !== message.fullContent ? 'typing' : 'done',
                isStreaming: nextContent !== message.fullContent,
              }
            }),
          }
        }),
      )
    }, pending.message.streamPhase === 'thinking' ? STREAM_THINKING_DELAY : STREAM_BASE_DELAY)

    return () => {
      if (streamTimerRef.current) {
        clearTimeout(streamTimerRef.current)
        streamTimerRef.current = null
      }
    }
  }, [sessions])

  useEffect(() => {
    const changedSessions = sessions.filter((session) => {
      if (!session.id) return false
      if (session.messages.some((message) => message.isStreaming)) return false
      const signature = JSON.stringify(serializeSession(session))
      const previous = persistedSessionRef.current.get(session.id)
      if (previous === signature) return false
      persistedSessionRef.current.set(session.id, signature)
      return true
    })

    if (!changedSessions.length) return undefined

    let cancelled = false
    ;(async () => {
      for (const session of changedSessions) {
        try {
          await api.updateSession(session.id, serializeSession(session))
          if (cancelled) return
        } catch (err) {
          if (cancelled) return
          persistedSessionRef.current.delete(session.id)
          setError((current) => current || formatErrorMessage(err.message, 'story', agentStatus))
        }
      }
    })()

    return () => {
      cancelled = true
    }
  }, [agentStatus, sessions])

  function updateActiveSession(patch) {
    setSessions((current) => current.map((session) => (session.id === activeSessionId ? { ...session, ...patch } : session)))
  }

  function updateActiveStory(mutator) {
    setSessions((current) =>
      current.map((session) => {
        if (session.id !== activeSessionId || !session.story) return session
        const nextStory = mutator(session.story)
        return {
          ...session,
          story: nextStory,
          title: nextStory.title || session.title,
          subtitle: [nextStory.textbookVersion, nextStory.textbookVolume, nextStory.chapter || nextStory.theme].filter(Boolean).join(' · '),
        }
      }),
    )
  }

  function appendMessage(message, sessionId = activeSessionId) {
    const messageId = message.id || createId('msg')
    const normalizedMessage =
      shouldAnimateMessage(message)
        ? {
            ...message,
            fullContent: message.content,
            content: THINKING_PLACEHOLDER,
            isStreaming: true,
            streamPhase: 'thinking',
            createdAt: message.createdAt || new Date().toISOString(),
          }
        : { ...message, isStreaming: false, createdAt: message.createdAt || new Date().toISOString() }
    setSessions((current) =>
      current.map((session) =>
        session.id === sessionId
          ? {
              ...session,
              messages: [...session.messages, { ...normalizedMessage, id: messageId }],
            }
          : session,
      ),
    )
    return messageId
  }

  function updateSessionMessage(sessionId, messageId, updater) {
    setSessions((current) =>
      current.map((session) => {
        if (session.id !== sessionId) return session
        return {
          ...session,
          messages: session.messages.map((message) => {
            if (message.id !== messageId) return message
            return typeof updater === 'function' ? updater(message) : { ...message, ...updater }
          }),
        }
      }),
    )
  }

  async function createSession(type = 'qa') {
    setError('')
    try {
      const payload = await api.createSession({
        type,
        composerMode: type === 'story' ? 'story' : 'qa',
        title: type === 'story' ? '新剧本会话' : '新编排会话',
        subtitle: type === 'story' ? '等待生成内容' : '等待输入需求',
      })
      const session = hydrateServerSession(payload.session)
      persistedSessionRef.current.set(session.id, JSON.stringify(serializeSession(session)))
      setSessions((current) => [session, ...current])
      setActiveSessionId(session.id)
      setComposerMode(session.composerMode)
      setView('workspace')
    } catch (err) {
      setError(err.message || '创建会话失败')
    }
  }

  function selectSession(sessionId) {
    if (editingSessionId === sessionId) return
    setMenuSessionId(null)
    const targetSession = sessionsRef.current.find((session) => session.id === sessionId)
    setActiveSessionId(sessionId)
    if (targetSession) {
      setComposerMode(targetSession.composerMode || (targetSession.type === 'story' ? 'story' : 'qa'))
    }
    setView('workspace')
  }

  function handleComposerModeChange(mode) {
    setComposerMode(mode)
    if (!activeSessionId) return
    setSessions((current) =>
      current.map((session) =>
        session.id === activeSessionId
          ? {
              ...session,
              composerMode: mode,
            }
          : session,
      ),
    )
  }

  function removeSessionLocally(sessionId) {
    const currentSessions = sessionsRef.current
    const remaining = currentSessions.filter((s) => s.id !== sessionId)
    persistedSessionRef.current.delete(sessionId)
    setSessions(remaining)
    if (activeSessionId === sessionId) {
      setActiveSessionId(remaining[0]?.id || null)
    }
    return remaining
  }

  async function deleteSession(sessionId) {
    const targetSession = sessionsRef.current.find((session) => session.id === sessionId)
    setMenuSessionId(null)
    if (!targetSession) return

    const confirmed = window.confirm(
      `确定删除“${targetSession.title}”吗？\n\n删除后会同时清理关联草稿与发布记录。若该内容已经产生学生作答记录，系统将阻止删除。`,
    )
    if (!confirmed) return

    setDeletingSessionId(sessionId)
    try {
      await api.deleteSession(sessionId)
      const remaining = removeSessionLocally(sessionId)
      if (!remaining.length) {
        await createSession('qa')
      }
    } catch (err) {
      setError(err.message || '删除会话失败')
    } finally {
      setDeletingSessionId(null)
    }
  }

  async function pinSession(sessionId) {
    const targetSession = sessionsRef.current.find((session) => session.id === sessionId)
    setMenuSessionId(null)
    if (!targetSession) return

    const nextPinned = !targetSession.pinned
    setSessions((current) => {
      const session = current.find((s) => s.id === sessionId)
      if (!session) return current
      const others = current.filter((s) => s.id !== sessionId)
      const updated = { ...session, pinned: nextPinned }
      return nextPinned ? [updated, ...others] : [...others, updated]
    })

    setPinningSessionId(sessionId)
    try {
      await api.updateSession(sessionId, { pinned: nextPinned })
      persistedSessionRef.current.set(
        sessionId,
        JSON.stringify(serializeSession({ ...targetSession, pinned: nextPinned })),
      )
    } catch (err) {
      setError(err.message || '置顶会话失败')
      setSessions((current) => {
        const session = current.find((s) => s.id === sessionId)
        if (!session) return current
        const others = current.filter((s) => s.id !== sessionId)
        const reverted = { ...session, pinned: targetSession.pinned }
        return targetSession.pinned ? [reverted, ...others] : [...others, reverted]
      })
    } finally {
      setPinningSessionId(null)
    }
  }

  function startRename(session) {
    setMenuSessionId(null)
    setEditingSessionId(session.id)
    setRenameValue(session.title)
  }

  async function confirmRename(sessionId) {
    const trimmed = renameValue.trim()
    if (!trimmed) {
      setEditingSessionId(null)
      setRenameValue('')
      return
    }

    const targetSession = sessionsRef.current.find((session) => session.id === sessionId)
    if (!targetSession) {
      setEditingSessionId(null)
      setRenameValue('')
      return
    }

    setSessions((current) => current.map((s) => (s.id === sessionId ? { ...s, title: trimmed } : s)))
    setEditingSessionId(null)
    setRenameValue('')

    setRenamingSessionId(sessionId)
    try {
      await api.updateSession(sessionId, { title: trimmed })
      persistedSessionRef.current.set(
        sessionId,
        JSON.stringify(serializeSession({ ...targetSession, title: trimmed })),
      )
      setSessions((current) =>
        current.map((session) =>
          session.id === sessionId
            ? {
                ...session,
                title: trimmed,
                story: session.story ? { ...session.story, title: trimmed } : session.story,
              }
            : session,
        ),
      )
    } catch (err) {
      setError(err.message || '重命名会话失败')
    } finally {
      setRenamingSessionId(null)
    }
  }

  function handleRenameKeyDown(event, sessionId) {
    if (event.key === 'Enter') confirmRename(sessionId)
    if (event.key === 'Escape') {
      setEditingSessionId(null)
      setRenameValue('')
    }
  }

  function handleVersionChange(version) {
    const versionNode = textbookOptions.find((item) => item.version === version)
    const volumeNode = versionNode?.volumes?.[0]
    const chapterNode = volumeNode?.chapters?.[0]
    const sectionNode = chapterNode?.sections?.[0]
    setStoryConfig((prev) => ({
      ...prev,
      textbookVersion: version,
      textbookVolume: volumeNode?.name || '',
      chapter: chapterNode?.label || '',
      section: sectionNode?.label || '',
      chapterPath: chapterNode?.path || '',
      sectionPath: sectionNode?.path || '',
      knowledgePath: buildKnowledgePath(version, volumeNode?.name || '', sectionNode?.path || '', chapterNode?.path || ''),
      knowledgePoints: sectionNode?.knowledgePoints?.length ? sectionNode.knowledgePoints : [],
    }))
  }

  function handleVolumeChange(volume) {
    const volumeNode = activeVersionNode?.volumes?.find((item) => item.name === volume) || null
    const chapterNode = volumeNode?.chapters?.[0]
    const sectionNode = chapterNode?.sections?.[0]
    setStoryConfig((prev) => ({
      ...prev,
      textbookVolume: volume,
      chapter: chapterNode?.label || '',
      section: sectionNode?.label || '',
      chapterPath: chapterNode?.path || '',
      sectionPath: sectionNode?.path || '',
      knowledgePath: buildKnowledgePath(prev.textbookVersion, volume, sectionNode?.path || '', chapterNode?.path || ''),
      knowledgePoints: sectionNode?.knowledgePoints?.length ? sectionNode.knowledgePoints : [],
    }))
  }

  function handleChapterChange(chapterPath) {
    const chapterNode = activeVolumeNode?.chapters?.find((item) => item.path === chapterPath) || null
    const sectionNode = chapterNode?.sections?.[0]
    setStoryConfig((prev) => ({
      ...prev,
      chapter: chapterNode?.label || '',
      section: sectionNode?.label || '',
      chapterPath: chapterNode?.path || '',
      sectionPath: sectionNode?.path || '',
      knowledgePath: buildKnowledgePath(prev.textbookVersion, prev.textbookVolume, sectionNode?.path || '', chapterNode?.path || ''),
      knowledgePoints: sectionNode?.knowledgePoints?.length ? sectionNode.knowledgePoints : [],
    }))
  }

  function handleSectionChange(sectionPath) {
    const sectionNode = activeChapterNode?.sections?.find((item) => item.path === sectionPath) || null
    setStoryConfig((prev) => ({
      ...prev,
      section: sectionNode?.label || '',
      sectionPath: sectionNode?.path || '',
      knowledgePath: buildKnowledgePath(prev.textbookVersion, prev.textbookVolume, sectionNode?.path || '', prev.chapterPath || ''),
      knowledgePoints: sectionNode?.knowledgePoints?.length ? sectionNode.knowledgePoints : [],
    }))
  }

  function toggleStoryDimension(dimensionKey) {
    setStoryConfig((prev) => ({
      ...prev,
      selectedDimensions: prev.selectedDimensions.includes(dimensionKey)
        ? prev.selectedDimensions.filter((value) => value !== dimensionKey)
        : [...prev.selectedDimensions, dimensionKey],
    }))
  }

  function toggleKnowledgePoint(point) {
    setStoryConfig((prev) => {
      const currentPoints = prev.knowledgePoints || []
      return {
        ...prev,
        knowledgePoints: currentPoints.includes(point) ? currentPoints.filter((item) => item !== point) : [...currentPoints, point],
      }
    })
  }

  async function handleSend() {
    const trimmed = inputValue.trim()
    if (!trimmed && composerMode === 'qa') return
    if (!activeSession) return

    setError('')
    setStoryLoading(true)

    const userContent =
      composerMode === 'story'
        ? trimmed || buildDefaultStoryPrompt(storyConfig)
        : trimmed

    appendMessage({
      role: 'user',
      kind: composerMode,
      content: userContent,
      meta: composerMode === 'story' ? storyConfig : null,
    })
    setInputValue('')

    try {
      const mergedRequirements = [storyConfig.requirements, trimmed].filter(Boolean).join('\n')
      const payload =
        composerMode === 'story'
          ? {
              sessionId: activeSession.id,
              subject: storyConfig.subject,
              textbookVersion: storyConfig.textbookVersion,
              textbookVolume: storyConfig.textbookVolume,
              chapter: storyConfig.chapter,
              section: storyConfig.section,
              chapterPath: storyConfig.chapterPath,
              sectionPath: storyConfig.sectionPath,
              knowledgePath: storyConfig.knowledgePath,
              knowledgePoints: (storyConfig.knowledgePoints || []).filter(Boolean),
              theme: storyConfig.theme,
              selectedDimensions: storyConfig.selectedDimensions,
              requirements: [mergedRequirements, `表达风格：${storyConfig.style}`].filter(Boolean).join('\n'),
              userPrompt: trimmed,
            }
          : { sessionId: activeSession.id, question: userContent, userPrompt: userContent }

      const streamMessageId = createId('msg')
      appendMessage(
        {
          id: streamMessageId,
          role: 'assistant',
          kind: composerMode === 'story' ? 'story-stream' : 'qa-stream',
          content: '',
          isStreaming: true,
          streamPhase: 'thinking',
          skipAnimation: true,
        },
        activeSessionId,
      )

      let streamFailed = false
      await api.agentChatStream(payload, {
        onEvent: ({ event, data }) => {
          if (event === 'status') {
            updateSessionMessage(activeSessionId, streamMessageId, (message) => {
              const line = data.message || '正在处理中'
              const nextContent =
                message.kind === 'story-stream'
                  ? [message.content, `• ${line}`].filter(Boolean).join('\n')
                  : message.streamPhase === 'thinking'
                    ? line
                    : message.content
              return {
                ...message,
                content: nextContent,
                isStreaming: true,
                streamPhase: 'thinking',
              }
            })
            return
          }

          if (event === 'delta') {
            updateSessionMessage(activeSessionId, streamMessageId, (message) => ({
              ...message,
              content: `${message.streamPhase === 'thinking' ? '' : message.content || ''}${data.delta || ''}`,
              isStreaming: true,
              streamPhase: 'typing',
            }))
            return
          }

          if (event === 'final') {
            const result = data
            if (result.mode === 'qa') {
              const finalMessage = {
                kind: 'qa-result',
                content: result.result.answer,
                payload: {
                  ...result.result,
                  mode: result.mode,
                  plan: result.plan || [],
                  toolCalls: result.toolCalls || [],
                },
                isStreaming: false,
                streamPhase: 'done',
              }
              updateSessionMessage(activeSessionId, streamMessageId, finalMessage)
              return
            }

            if (result.mode === 'generate_story') {
              const story = normalizeStoryResult(result.draftId, result.result)
              updateActiveSession({
                type: 'story',
                composerMode: 'story',
                draftId: result.draftId,
                story,
                title: story.title,
                subtitle: [story.textbookVersion, story.textbookVolume, story.chapter].filter(Boolean).join(' · '),
              })
              const finalMessage = {
                kind: 'story-result',
                content: `Agent 已完成任务判定、知识检索和结构化生成，共产出 ${story.scenes.length} 个剧情节点。`,
                payload: {
                  mode: result.mode,
                  plan: result.plan || [],
                  toolCalls: result.toolCalls || [],
                  outline: result.outline,
                  story,
                  skillRuns: result.skillRuns || [],
                },
                isStreaming: false,
                streamPhase: 'done',
              }
              updateSessionMessage(activeSessionId, streamMessageId, finalMessage)
            }
            return
          }

          if (event === 'error') {
            streamFailed = true
            const message = formatErrorMessage(data.message, composerMode, agentStatus)
            setError(message)
            updateSessionMessage(activeSessionId, streamMessageId, {
              kind: 'error',
              content: message,
              isStreaming: false,
              streamPhase: 'done',
            })
          }
        },
      })

      if (!streamFailed) {
        updateSessionMessage(activeSessionId, streamMessageId, (message) => ({
          ...message,
          isStreaming: false,
          streamPhase: message.streamPhase === 'done' ? 'done' : 'typing',
        }))
      }
    } catch (err) {
      const message = formatErrorMessage(err.message, composerMode, agentStatus)
      setError(message)
      appendMessage({
        role: 'assistant',
        kind: 'error',
        content: message,
      })
    } finally {
      setStoryLoading(false)
    }
  }

  async function handleRegenerateScene(scene) {
    if (!activeSession?.draftId) return
    setLoadingSceneId(scene.id)
    setError('')
    try {
      const modeLabel = rewriteModeOptions.find((item) => item.key === sceneRewriteConfig.mode)?.label || '强化教师追问'
      const requirements = [
        storyConfig.requirements,
        `改写模式：${modeLabel}`,
        sceneRewriteConfig.mode === 'difficulty' ? `难度目标：${sceneRewriteConfig.difficulty}` : '',
        sceneRewriteConfig.mode === 'narrative_style' ? `叙述风格：${sceneRewriteConfig.style}` : '',
        sceneRewriteConfig.mode === 'spirit_focus' ? `精神维度：${sceneRewriteConfig.dimension}` : '',
        sceneRewriteConfig.mode === 'teaching_flow' ? '重点加强教师追问、学生思考停顿和课堂引导语。' : '',
        `改写边界：${activeRewriteHint}`,
        sceneRewriteConfig.extra,
      ]
        .filter(Boolean)
        .join('\n')
      const storyPayload = await api.agentRegenerateScene(activeSession.draftId, {
        sceneId: scene.id,
        story: activeStory,
        requirements,
        rewriteMode: sceneRewriteConfig.mode,
        rewriteModeLabel: modeLabel,
        rewriteDimension: sceneRewriteConfig.mode === 'spirit_focus' ? sceneRewriteConfig.dimension : '',
        difficultyLevel: sceneRewriteConfig.mode === 'difficulty' ? sceneRewriteConfig.difficulty : '',
        styleTarget: sceneRewriteConfig.mode === 'narrative_style' ? sceneRewriteConfig.style : '',
        userPrompt: sceneRewriteConfig.extra,
      })
      const story = normalizeStoryResult(activeSession.draftId, storyPayload.story)
      updateActiveSession({ story, title: story.title, subtitle: story.theme })
      appendMessage({
        role: 'assistant',
        kind: 'rewrite-result',
        content: `已完成“${storyPayload.agent?.rewriteSummary?.modeLabel || modeLabel}”改写，并自动复核当前剧本结构。`,
        payload: {
          story,
          mode: storyPayload.agent?.mode || 'rewrite_scene',
          plan: storyPayload.agent?.plan || [],
          toolCalls: storyPayload.agent?.toolCalls || [],
          rewriteSummary: storyPayload.agent?.rewriteSummary || {},
        },
      })
    } catch (err) {
      setError(formatErrorMessage(err.message, 'story', agentStatus))
    } finally {
      setLoadingSceneId(null)
    }
  }

  function updateStoryField(field, value) {
    updateActiveStory((story) => ({ ...story, [field]: value }))
  }

  function updateSceneField(sceneId, field, value) {
    updateActiveStory((story) => ({
      ...story,
      scenes: story.scenes.map((scene) => (scene.id === sceneId ? { ...scene, [field]: value } : scene)),
    }))
  }

  function updateChallengeField(sceneId, field, value) {
    updateActiveStory((story) => ({
      ...story,
      scenes: story.scenes.map((scene) =>
        scene.id === sceneId ? { ...scene, challenge: { ...scene.challenge, [field]: value } } : scene,
      ),
    }))
  }

  function updateOptionField(sceneId, optionId, field, value) {
    updateActiveStory((story) => ({
      ...story,
      scenes: story.scenes.map((scene) =>
        scene.id === sceneId
          ? {
              ...scene,
              challenge: {
                ...scene.challenge,
                options: scene.challenge.options.map((option) => (option.id === optionId ? { ...option, [field]: value } : option)),
              },
            }
          : scene,
      ),
    }))
  }

  function moveScene(sceneId, delta) {
    updateActiveStory((story) => {
      const index = story.scenes.findIndex((scene) => scene.id === sceneId)
      const target = index + delta
      if (index < 0 || target < 0 || target >= story.scenes.length) return story
      const scenes = [...story.scenes]
      const [item] = scenes.splice(index, 1)
      scenes.splice(target, 0, item)
      return { ...story, scenes }
    })
  }

  function addScene() {
    updateActiveStory((story) => ({
      ...story,
      scenes: [...story.scenes, createEmptyScene(story.scenes.length, story.selectedDimensions)],
    }))
  }

  function deleteScene(sceneId) {
    updateActiveStory((story) => ({ ...story, scenes: story.scenes.filter((scene) => scene.id !== sceneId) }))
  }

  function addOption(sceneId) {
    updateActiveStory((story) => ({
      ...story,
      scenes: story.scenes.map((scene) =>
        scene.id === sceneId
          ? {
              ...scene,
              challenge: {
                ...scene.challenge,
                options: [
                  ...scene.challenge.options,
                  {
                    id: createId('option'),
                    label: `选项 ${String.fromCharCode(65 + scene.challenge.options.length)}`,
                    result: '',
                    correct: scene.challenge.type === 'science' ? false : null,
                    spiritScore:
                      scene.challenge.type === 'spirit'
                        ? Object.fromEntries((story.selectedDimensions || []).slice(0, 1).map((item) => [item, 1]))
                        : {},
                  },
                ],
              },
            }
          : scene,
      ),
    }))
  }

  function deleteOption(sceneId, optionId) {
    updateActiveStory((story) => ({
      ...story,
      scenes: story.scenes.map((scene) =>
        scene.id === sceneId
          ? {
              ...scene,
              challenge: { ...scene.challenge, options: scene.challenge.options.filter((option) => option.id !== optionId) },
            }
          : scene,
      ),
    }))
  }

  async function handleSaveStory() {
    if (!activeSession?.draftId || !activeStory) return
    setSavingStory(true)
    setError('')
    try {
      const payload = await api.updateStory(activeSession.draftId, activeStory)
      const story = normalizeStoryResult(activeSession.draftId, payload.story)
      updateActiveSession({ story, title: story.title, subtitle: story.theme })
    } catch (err) {
      setError(formatErrorMessage(err.message, 'story', agentStatus))
    } finally {
      setSavingStory(false)
    }
  }

  async function handleLoadAssetPlan() {
    if (!activeSession?.draftId) return
    setAssetPlanning(true)
    setError('')
    try {
      const plan = await api.agentAssetPlan(activeSession.draftId, {
        ...activeStory,
        strictVisualIntent: strictAssetIntent,
      })
      setAssetPlan(plan)
      const created = await api.createAssetTasks({ draftId: activeSession.draftId, prompts: plan.tasks })
      setStoryAssets((current) => dedupeAssets([...created.assets, ...current]))
    } catch (err) {
      setError(formatErrorMessage(err.message, 'story', agentStatus))
    } finally {
      setAssetPlanning(false)
    }
  }

  async function createCoverAssetTask(mode = 'auto') {
    if (!activeSession?.draftId || !activeStory) return
    const manualIntent = String(activeStory.coverVisualIntent || '').trim()
    const prompt = buildStoryCoverPrompt(activeStory, mode === 'manual' ? manualIntent : '')
    const meta = {
      sceneTitle: activeStory.title || activeStory.theme || '剧情封面',
      promptMode: mode,
      coverIntent: manualIntent,
      storyTheme: activeStory.theme || '',
      chapterLabel: [activeStory.textbookVersion, activeStory.textbookVolume, activeStory.chapter].filter(Boolean).join(' · '),
    }
    const created = await api.createAssetTasks({
      draftId: activeSession.draftId,
      prompts: [
        {
          sceneId: COVER_ASSET_SCENE_ID,
          assetType: 'cover',
          prompt,
          meta,
        },
      ],
    })
    setStoryAssets((current) => dedupeAssets([...created.assets, ...current]))
    return created.assets?.[0] || null
  }

  async function handleCreateCoverAsset(mode = 'auto') {
    setAssetPlanning(true)
    setError('')
    try {
      await createCoverAssetTask(mode)
    } catch (err) {
      setError(formatErrorMessage(err.message, 'story', agentStatus))
    } finally {
      setAssetPlanning(false)
    }
  }

  async function handleExecuteAsset(asset) {
    setAssetExecutingId(asset.id)
    setError('')
    try {
      const result = await api.executeAsset(asset.id, { prompt: asset.prompt })
      setStoryAssets((current) => dedupeAssets(current.map((item) => (item.id === asset.id ? { ...item, ...(result.asset || {}) } : item))))
      if (result.asset?.status === 'error') {
        setError(getAssetErrorMessage(result.asset))
      }
    } catch (err) {
      setError(formatErrorMessage(err.message, 'story', agentStatus))
    } finally {
      setAssetExecutingId(null)
    }
  }

  async function handleGenerateCover(mode = 'auto') {
    setError('')
    try {
      let asset = coverAsset
      if (!asset || !Number(asset.id)) {
        asset = await createCoverAssetTask(mode)
      }
      if (!asset?.id) {
        setError('封面素材任务创建失败，请重试。')
        return
      }
      await handleExecuteAsset(asset)
    } catch (err) {
      setError(formatErrorMessage(err.message, 'story', agentStatus))
    }
  }

  async function handleUploadAsset(event, sceneId, assetType = 'scene') {
    const file = event.target.files?.[0]
    if (!file || !activeSession?.draftId) return
    setAssetUploadingSceneId(sceneId)
    setError('')
    try {
      await api.uploadAssetFile({
        file,
        draftId: activeSession.draftId,
        sceneId,
        assetType,
      })
      const assets = await api.listStoryAssets(activeSession.draftId)
      setStoryAssets(dedupeAssets(assets))
    } catch (err) {
      setError(formatErrorMessage(err.message, 'story', agentStatus))
    } finally {
      setAssetUploadingSceneId(null)
      event.target.value = ''
    }
  }

  function openAssetUpload(sceneId, assetType = 'scene') {
    assetUploadInputRefs.current[`${assetType}:${sceneId}`]?.click()
  }

  async function handlePublishStory() {
    if (!activeSession?.draftId) return
    setPublishLoading(true)
    setError('')
    setPublishNotice('')
    try {
      const result = await api.publishStory(activeSession.draftId, selectedClassroomIds)
      setPublishedPreview(result.story)
      setStudentPreviewOverride(null)
      updateActiveStory(() => normalizeStoryResult(activeSession.draftId, result.story))
      const classCodes = (result.story?.publishAssets?.classCodes || []).join('、') || result.story?.publishAssets?.classCode || '未绑定班级'
      setPublishNotice(`发布成功，已同步到 ${classCodes}`)
      setShowStudentPreview(true)
    } catch (err) {
      setError(formatErrorMessage(err.message, 'story', agentStatus))
    } finally {
      setPublishLoading(false)
    }
  }

  async function handleGenerateTitleCatalog() {
    if (!activeSession?.draftId) return
    setTitleCatalogGenerating(true)
    setError('')
    setPublishNotice('')
    try {
      const result = await api.generateStoryTitleCatalog(activeSession.draftId)
      updateActiveStory(() => normalizeStoryResult(activeSession.draftId, result.story))
      setPublishNotice('剧情专属称号包已生成')
    } catch (err) {
      setError(formatErrorMessage(err.message, 'story', agentStatus))
    } finally {
      setTitleCatalogGenerating(false)
    }
  }

  function enterEditorFromMessage(story) {
    if (!story) return
    updateActiveSession({ story, title: story.title, subtitle: story.theme, type: 'story' })
    setView('editor')
  }

  if (publishedStoryId) {
    return (
      <div className="student-route-shell">
        <main className="student-route-main">
          <header className="student-route-header">
            <p>已发布课堂互动剧本</p>
            <h1>{publishedStoryPage?.title || '师元巨匠'}</h1>
            <span>{publishedStoryPage?.theme || '学生端任务页'}</span>
          </header>
          {publishedStoryLoading && <div className="info-banner">正在加载学生端页面…</div>}
          {publishedStoryError && <div className="error-banner">{publishedStoryError}</div>}
          {publishedStoryPage && (
            <section className="student-route-content">
              <div className="student-route-summary">
                {!!publishedCoverAsset?.filePath && <img src={publishedCoverAsset.filePath} alt={publishedStoryPage.title || '剧情封面'} className="student-scene-image" />}
                <p>{publishedStoryPage.chapter} · {publishedStoryPage.section}</p>
                {renderStoryCard(publishedStoryPage.card)}
                <div className="student-route-meta">
                  <span>班级码：{(publishedStoryPage.publishAssets?.classCodes || []).join('、') || publishedStoryPage.publishAssets?.classCode || '待分配'}</span>
                  <span>剧情节点：{publishedStoryPage.scenes?.length || 0}</span>
                </div>
              </div>
              <div className="student-route-scenes">
                {(publishedStoryPage.scenes || []).map((scene, index) => (
                  <article className="student-scene-card" key={scene.id || index}>
                    <span>{String(index + 1).padStart(2, '0')} · {scene.sceneLabel}</span>
                    <strong>{scene.title}</strong>
                    {!!getScenePreviewAsset(scene, publishedSceneAssetMap)?.filePath && (
                      <img
                        src={getScenePreviewAsset(scene, publishedSceneAssetMap).filePath}
                        alt={scene.title || scene.sceneLabel || '场景配图'}
                        className="student-scene-image"
                      />
                    )}
                    <p>{scene.narrative}</p>
                    <div className="student-question">
                      <b>{scene.challenge?.prompt}</b>
                      <ul>
                        {(scene.challenge?.options || []).map((option) => (
                          <li key={option.id || option.label}>{option.label}</li>
                        ))}
                      </ul>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          )}
        </main>
      </div>
    )
  }

  function renderAssistantPayload(message) {
    if (message.isStreaming) return null

    if (message.kind === 'qa-result' && message.payload) {
      return (
        <div className="message-extra">
          <div className="agent-result-banner">
            <strong>主 Agent 判定</strong>
            <span>{humanizeMode(message.payload.mode)}</span>
          </div>
          {renderAgentPlan(message.payload.plan, message.payload.toolCalls)}
          {!!message.payload.directAnswer && (
            <div className="qa-structured-card">
              <div className="qa-block">
                <span className="qa-block-label">直接回答</span>
                <MarkdownContent content={message.payload.directAnswer} className="qa-markdown" />
              </div>
              {!!message.payload.summary && (
                <div className="qa-block">
                  <span className="qa-block-label">摘要</span>
                  <MarkdownContent content={message.payload.summary} className="qa-markdown" />
                </div>
              )}
              {!!message.payload.keyPoints?.length && (
                <div className="qa-block">
                  <span className="qa-block-label">要点</span>
                  <ul className="qa-points">
                    {message.payload.keyPoints.slice(0, 4).map((item, index) => (
                      <li key={`${index}-${item}`}>
                        <MarkdownContent content={item} className="qa-markdown" />
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {!!message.payload.sourceItems?.length && (
                <div className="qa-block">
                  <span className="qa-block-label">来源</span>
                  <div className="qa-sources">
                    {message.payload.sourceItems.slice(0, 3).map((item, index) => (
                      <em key={item.path || item.title || `source-${index}`}>{item.title}</em>
                    ))}
                  </div>
                </div>
              )}
              {!!message.payload.retrievalTrace?.length && (
                <div className="qa-block">
                  <span className="qa-block-label">检索过程</span>
                  {renderTraceItems(message.payload.retrievalTrace)}
                </div>
              )}
              {!!message.payload.onlineSources?.length && (
                <div className="qa-block">
                  <span className="qa-block-label">联网来源</span>
                  <div className="qa-sources">
                    {message.payload.onlineSources.slice(0, 3).map((item, index) => (
                      <em key={item.path || item.title || `online-${index}`}>
                        {item.title}
                        {item.credibility ? `（可信度${item.credibility}）` : ''}
                      </em>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
          {!!message.payload.qaStrategy && (
            <div className="evidence-group">
              <span>问答策略</span>
              <em>{message.payload.qaStrategy === 'online_first' ? '联网优先' : message.payload.qaStrategy === 'hybrid' ? '本地+联网混合' : '本地优先'}</em>
            </div>
          )}
          {!!message.payload.localEvidence?.length && (
            <div className="evidence-group">
              <span>本地证据</span>
              {message.payload.localEvidence.slice(0, 2).map((item, index) => (
                <MarkdownContent key={`local-${index}`} content={item} className="evidence-markdown" />
              ))}
            </div>
          )}
          {!!message.payload.onlineEvidence?.length && (
            <div className="evidence-group">
              <span>联网补充</span>
              {message.payload.onlineEvidence.slice(0, 2).map((item, index) => (
                <MarkdownContent key={`online-evidence-${index}`} content={item} className="evidence-markdown" />
              ))}
            </div>
          )}
          {message.payload.needsTeacherConfirmation && (
            <div className="warning-inline">
              当前本地证据仍偏弱，建议教师补充更明确的教材范围或二次确认答案口径。
            </div>
          )}
        </div>
      )
    }

    if (message.kind === 'story-result' && message.payload?.story) {
      const story = message.payload.story
      return (
        <div className="story-preview-card">
          <div className="agent-result-banner">
            <strong>主 Agent 判定</strong>
            <span>{humanizeMode(message.payload.mode)}</span>
          </div>
          <div className="story-preview-head">
            <div>
              <strong>{story.title}</strong>
              <span>
                {story.textbookVersion} · {story.chapter}
              </span>
            </div>
            <div className="story-preview-tags">
              {story.selectedDimensions.slice(0, 3).map((item) => (
                <i key={item}>{item}</i>
              ))}
            </div>
          </div>
          <div className="story-preview-stats">
            <div>
              <span>剧情节点</span>
              <strong>{story.scenes.length}</strong>
            </div>
            <div>
              <span>知识点</span>
              <strong>{story.knowledgePoints.length}</strong>
            </div>
            <div>
              <span>主题</span>
              <strong>{story.theme}</strong>
            </div>
          </div>
          {renderStoryCard(story.card, true)}
          {renderAgentPlan(message.payload.plan, message.payload.toolCalls)}
          {renderVerificationPanel(story.verification, true)}
          <div className="story-preview-actions">
            <button className="text-button" onClick={() => enterEditorFromMessage(story)}>
              进入可视化编辑
              <ChevronRight size={16} />
            </button>
          </div>
          {!!message.payload.skillRuns?.length && (
            <div className="skill-run-card">
              <span>生成链路</span>
              {message.payload.skillRuns.map((item, index) => (
                <div className="skill-run-block" key={`${item.skill?.name || 'skill'}-${index}`}>
                  <div className="skill-run-head">
                    <strong>{item.skill?.name || 'unknown-skill'}</strong>
                    <span>{item.skill?.category || 'skill'}</span>
                  </div>
                  {renderTraceItems(item.trace || [])}
                </div>
              ))}
            </div>
          )}
        </div>
      )
    }

    if (message.kind === 'rewrite-result' && message.payload?.story) {
      return (
        <div className="story-preview-card">
          <div className="agent-result-banner">
            <strong>局部重写已完成</strong>
            <span>{message.payload.rewriteSummary?.modeLabel || humanizeMode(message.payload.mode)}</span>
          </div>
          {renderAgentPlan(message.payload.plan, message.payload.toolCalls)}
          {!!message.payload.rewriteSummary?.focus && (
            <div className="rewrite-summary-card">
              <div>
                <span>本次改写重点</span>
                <strong>{message.payload.rewriteSummary.focus}</strong>
              </div>
              {!!message.payload.rewriteSummary.scopeNote && <p>{message.payload.rewriteSummary.scopeNote}</p>}
            </div>
          )}
          {renderVerificationPanel(message.payload.story.verification, true)}
          {message.payload.rewriteSummary?.needsTeacherConfirmation && (
            <div className="warning-inline">
              改写后仍有待确认项，建议教师在发布前检查缺失知识点与精神维度覆盖。
            </div>
          )}
        </div>
      )
    }

    return null
  }

  return (
    <div className={sidebarOpen ? 'agent-workbench' : 'agent-workbench sidebar-collapsed'}>
      <aside className={sidebarOpen ? 'agent-sidebar' : 'agent-sidebar collapsed'}>
        <div className="sidebar-top">
          <div className="sidebar-brand">
            <div className="brand-avatar">师</div>
            <div>
              <strong>师元巨匠</strong>
              <p>教学辅助智能系统</p>
            </div>
          </div>
          <button className="icon-button" onClick={() => setSidebarOpen((value) => !value)} aria-label="折叠侧栏">
            <PanelLeft size={16} />
          </button>
        </div>

        <div className="sidebar-actions">
          <button className="primary-button slim" onClick={() => createSession('qa')}>
            <Plus size={16} />
            新建会话
          </button>
          <div className="search-box">
            <Search size={16} />
            <input
              placeholder="搜索会话"
              value={sessionSearch}
              onChange={(event) => setSessionSearch(event.target.value)}
            />
          </div>
        </div>

        <div className="session-section">
          <div className="session-caption">
            <span>最近会话</span>
            <em>{sessionSearch.trim() ? `${filteredSessions.length}/${sessions.length}` : sessions.length}</em>
          </div>
          <div className="session-list">
            {filteredSessions.length ? (
              filteredSessions.map((session) => (
                <div
                  key={session.id}
                  className={session.id === activeSessionId ? 'session-card active' : 'session-card'}
                  onClick={() => selectSession(session.id)}
                >
                  <div className="session-card-head">
                    {editingSessionId === session.id ? (
                      <input
                        className="session-rename-input"
                        value={renameValue}
                        autoFocus
                        onChange={(event) => setRenameValue(event.target.value)}
                        onKeyDown={(event) => handleRenameKeyDown(event, session.id)}
                        onBlur={() => confirmRename(session.id)}
                        onClick={(event) => event.stopPropagation()}
                      />
                    ) : (
                      <strong>
                        {session.pinned && <Pin size={12} style={{ marginRight: 4, verticalAlign: 'middle', opacity: 0.6 }} />}
                        {session.title}
                      </strong>
                    )}
                    <div className="session-card-actions">
                      <button
                        className="session-more-btn"
                        aria-label="更多"
                        disabled={renamingSessionId === session.id || pinningSessionId === session.id}
                        onClick={(event) => {
                          event.stopPropagation()
                          setMenuSessionId(menuSessionId === session.id ? null : session.id)
                        }}
                      >
                        <MoreHorizontal size={14} />
                      </button>
                      {menuSessionId === session.id && (
                        <div className="session-menu">
                          <button
                            disabled={pinningSessionId === session.id}
                            onClick={(event) => {
                              event.stopPropagation()
                              pinSession(session.id)
                            }}
                          >
                            <Pin size={13} />
                            {pinningSessionId === session.id ? '处理中...' : session.pinned ? '取消置顶' : '置顶'}
                          </button>
                          <button
                            disabled={renamingSessionId === session.id || pinningSessionId === session.id}
                            onClick={(event) => {
                              event.stopPropagation()
                              startRename(session)
                            }}
                          >
                            <PencilRuler size={13} />
                            重命名
                          </button>
                          <button
                            className="danger"
                            disabled={deletingSessionId === session.id || renamingSessionId === session.id || pinningSessionId === session.id}
                            onClick={(event) => {
                              event.stopPropagation()
                              deleteSession(session.id)
                            }}
                          >
                            <Trash2 size={13} />
                            {deletingSessionId === session.id ? '删除中...' : '删除'}
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                  <p>{session.subtitle || messageSummary(session)}</p>
                  <small>{messageSummary(session)}</small>
                </div>
              ))
            ) : (
              <div className="empty-state">
                <strong>没有匹配的会话</strong>
                <p>换个关键词试试，或清空搜索后查看全部会话。</p>
              </div>
            )}
          </div>
        </div>

        <div className="status-panel">
          <div className="status-panel-head">
            <strong>模型状态</strong>
            {statusLoading && <LoaderCircle className="spin" size={14} />}
          </div>
          <div className="status-row">
            <span>文本</span>
            <b>{agentStatus?.llm?.model || '加载中'}</b>
          </div>
        </div>
      </aside>

      <main className="workspace-shell">
        <header className="workspace-header">
          <div className="workspace-header-main">
            <p>当前会话</p>
            <h1>{activeSession?.title || '教学编排中心'}</h1>
            <span>{activeSession?.subtitle || '围绕教材知识、内容设计与课堂任务联动工作。'}</span>
          </div>
          <div className="header-meta">
            <div className="header-model-pills">
              <span className="header-pill">文本 {agentStatus?.llm?.model || 'deepseek-v4-flash'}</span>
              <span className="header-pill">{storyConfig.textbookVersion}</span>
            </div>
            <div className="header-actions">
              <button className={view === 'workspace' ? 'toggle-button active' : 'toggle-button'} onClick={() => setView('workspace')}>
                <Bot size={16} />
                智能编排
              </button>
              <button
                className={view === 'editor' ? 'toggle-button active' : 'toggle-button'}
                onClick={() => setView('editor')}
                disabled={!activeStory}
                title={!activeStory ? '先生成剧本后才可进入可视化编辑' : '切换到可视化编辑'}
              >
                <PencilRuler size={16} />
                可视化编辑
              </button>
            </div>
          </div>
        </header>

        {error && <div className="error-banner">{error}</div>}
        {!agentStatus?.agentRuntime?.enabled && (
          <div className="warning-banner">
            当前文本模型未启用。问答仍可优先使用本地知识库，但剧本生成与单幕改写需要先配置 DASHSCOPE 密钥后再使用。
          </div>
        )}

        {view === 'workspace' ? (
          <section className="chat-shell">
            <div className="chat-stage">
              <div className="message-stream">
                {activeSession?.messages.length ? (
                  activeSession.messages.map((message, index) => (
                    <article key={message.id} className={message.role === 'user' ? 'message-row user' : 'message-row'}>
                      {message.role !== 'user' && <div className="message-avatar">师元</div>}
                      <div className="message-body">
                          <div className={message.role === 'user' ? 'message-bubble user' : 'message-bubble'}>
                          {message.role !== 'user' && (
                            <div className="message-head">
                              <strong>{message.kind === 'system' ? '系统消息' : '教学助理'}</strong>
                              <span>{formatMessageTime(message.createdAt)}</span>
                            </div>
                          )}
                          <div className={message.isStreaming ? 'streaming-text' : ''}>
                            <MarkdownContent content={message.content} />
                            {message.streamPhase === 'thinking' && (
                              <span className="thinking-dots" aria-hidden="true">
                                <i />
                                <i />
                                <i />
                              </span>
                            )}
                            {message.isStreaming && (
                              <span
                                className={message.streamPhase === 'thinking' ? 'streaming-caret thinking' : 'streaming-caret'}
                                aria-hidden="true"
                              />
                            )}
                          </div>
                          {renderAssistantPayload(message)}
                        </div>
                        {message.role !== 'user' &&
                          index === activeSession.messages.length - 1 &&
                          composerMode === 'qa' &&
                          buildQaFollowUpSuggestions(message).length > 0 && (
                          <div className="assistant-suggestions">
                            {buildQaFollowUpSuggestions(message).map((prompt, promptIndex) => (
                              <button key={`${promptIndex}-${prompt}`} className="suggestion-chip" onClick={() => setInputValue(prompt)}>
                                {prompt}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    </article>
                  ))
                ) : (
                  <div className="empty-state">
                    <Sparkles size={20} />
                    <strong>还没有消息</strong>
                    <span>可以先问知识问题，或者直接生成一版新的剧情草稿。</span>
                  </div>
                )}
              </div>

              <div className="composer-dock">
                <div className={composerMode === 'story' ? 'composer-shell story-composer-shell' : 'composer-shell'}>
                  <div className="composer-mode-row">
                    <div className="mode-chip-group">
                      {modeOptions.map((mode) => {
                        const Icon = mode.icon
                        return (
                          <button
                            key={mode.key}
                            className={composerMode === mode.key ? 'mode-chip active' : 'mode-chip'}
                            onClick={() => handleComposerModeChange(mode.key)}
                          >
                            <Icon size={15} />
                            {mode.label}
                          </button>
                        )
                      })}
                    </div>
                  </div>

                  {composerHints.length > 0 && (
                    <div className={composerMode === 'story' ? 'composer-hints composer-hints-top story' : 'composer-hints composer-hints-top'}>
                      {composerHints.map((prompt, promptIndex) => (
                        <button key={`${promptIndex}-${prompt}`} className="ghost-chip" onClick={() => setInputValue(prompt)}>
                          {prompt}
                        </button>
                      ))}
                    </div>
                  )}

                  <div className={composerMode === 'story' ? 'composer-input-panel story' : 'composer-input-panel'}>
                    <div className="composer-input-wrap">
                      <textarea
                        value={inputValue}
                        onChange={(event) => setInputValue(event.target.value)}
                        placeholder={
                          composerMode === 'qa'
                            ? '输入问题，直接开始问答'
                            : composerMode === 'story'
                              ? '补充这次剧本的教学目标、节奏、难度或限制'
                              : '输入问题，直接开始问答'
                        }
                      />
                      <button className="send-button" onClick={handleSend} disabled={storyLoading}>
                        {storyLoading ? <LoaderCircle className="spin" size={16} /> : <Send size={16} />}
                      </button>
                    </div>

                    {composerMode === 'story' && (
                      <>
                        <div className="story-toolbar-scroll">
                          <div className="story-toolbar-row story-toolbar-actions">
                            <button
                              className={storyPanel === 'scope' ? 'ghost-chip active' : 'ghost-chip'}
                              onClick={() => setStoryPanel((current) => (current === 'scope' ? null : 'scope'))}
                            >
                              <BookOpen size={14} />
                              教材范围
                            </button>
                            <button
                              className={storyPanel === 'theme' ? 'ghost-chip active' : 'ghost-chip'}
                              onClick={() => setStoryPanel((current) => (current === 'theme' ? null : 'theme'))}
                            >
                              <Sparkles size={14} />
                              主题案例
                            </button>
                            <button
                              className={storyPanel === 'knowledge' ? 'ghost-chip active' : 'ghost-chip'}
                              onClick={() => setStoryPanel((current) => (current === 'knowledge' ? null : 'knowledge'))}
                            >
                              <Layers3 size={14} />
                              知识点
                            </button>
                            <button
                              className={storyPanel === 'spirit' ? 'ghost-chip active' : 'ghost-chip'}
                              onClick={() => setStoryPanel((current) => (current === 'spirit' ? null : 'spirit'))}
                            >
                              <Compass size={14} />
                              科学家精神
                            </button>
                            <button className="ghost-chip composer-more" onClick={() => setInputValue(composerHints[0] || '')}>
                              <Plus size={14} />
                              快速填充
                            </button>
                            <div className="story-toolbar-pill story-toolbar-summary">
                              <Bot size={14} />
                              <span>{storyConfig.textbookVersion} / {storyConfig.textbookVolume} / {storyConfig.style}</span>
                            </div>
                          </div>
                        </div>

                        {storyPanel && (
                          <div className="story-floating-panel">
                            {storyPanel === 'scope' && (
                              <div className="story-panel-grid">
                                <div className="story-panel-head">
                                  <strong>教材范围</strong>
                                  <span>{storyConfig.chapter} · {storyConfig.section}</span>
                                </div>
                                <div className="story-panel-controls">
                                  <select className="story-toolbar-control compact" value={storyConfig.textbookVersion} onChange={(event) => handleVersionChange(event.target.value)}>
                                    {[storyConfig.textbookVersion, ...textbookOptions.map((item) => item.version)]
                                      .filter((value, index, arr) => value && arr.indexOf(value) === index)
                                      .map((value) => (
                                        <option key={value} value={value}>
                                          {value}
                                        </option>
                                      ))}
                                  </select>
                                  <select className="story-toolbar-control compact" value={storyConfig.textbookVolume} onChange={(event) => handleVolumeChange(event.target.value)}>
                                    {[storyConfig.textbookVolume, ...(activeVersionNode?.volumes || []).map((item) => item.name)]
                                      .filter((value, index, arr) => value && arr.indexOf(value) === index)
                                      .map((value) => (
                                        <option key={value} value={value}>
                                          {value}
                                        </option>
                                      ))}
                                  </select>
                                  <select className="story-toolbar-control chapter" value={storyConfig.chapterPath} onChange={(event) => handleChapterChange(event.target.value)}>
                                    {[storyConfig.chapterPath, ...(activeVolumeNode?.chapters || []).map((item) => item.path)]
                                      .filter((value, index, arr) => value && arr.indexOf(value) === index)
                                      .map((value) => {
                                        const chapterItem = (activeVolumeNode?.chapters || []).find((item) => item.path === value)
                                        return (
                                          <option key={value} value={value}>
                                            {chapterItem?.label || value}
                                          </option>
                                        )
                                      })}
                                  </select>
                                  <select className="story-toolbar-control section" value={storyConfig.sectionPath} onChange={(event) => handleSectionChange(event.target.value)}>
                                    {[storyConfig.sectionPath, ...(activeChapterNode?.sections || []).map((item) => item.path)]
                                      .filter((value, index, arr) => value && arr.indexOf(value) === index)
                                      .map((value) => {
                                        const sectionItem = (activeChapterNode?.sections || []).find((item) => item.path === value)
                                        return (
                                          <option key={value} value={value}>
                                            {sectionItem?.label || value}
                                          </option>
                                        )
                                      })}
                                  </select>
                                </div>
                                <div className="config-path-pill" title={storyConfig.knowledgePath || '尚未定位到知识路径'}>
                                  <Layers3 size={14} />
                                  <span>{storyConfig.knowledgePath || 'knowledge/textbooks/等待定位'}</span>
                                </div>
                              </div>
                            )}

                            {storyPanel === 'theme' && (
                              <div className="story-panel-grid">
                                <div className="story-panel-head">
                                  <strong>主题案例</strong>
                                  <span>决定剧本叙事对象与风格</span>
                                </div>
                                <div className="story-panel-controls story-panel-controls-tight">
                                  <select
                                    className="story-toolbar-control compact"
                                    value={storyConfig.style}
                                    onChange={(event) => setStoryConfig((prev) => ({ ...prev, style: event.target.value }))}
                                  >
                                    {styleOptions.map((item) => (
                                      <option key={item} value={item}>
                                        {item}
                                      </option>
                                    ))}
                                  </select>
                                  <input
                                    className="story-toolbar-control theme"
                                    list="case-theme-suggestions"
                                    value={storyConfig.theme}
                                    onChange={(event) => setStoryConfig((prev) => ({ ...prev, theme: event.target.value }))}
                                    placeholder="剧本主题 / 案例主题"
                                  />
                                </div>
                                <datalist id="case-theme-suggestions">
                                  {caseThemeOptions.map((item) => (
                                    <option key={item.theme} value={item.theme} />
                                  ))}
                                </datalist>
                                <div className="theme-suggestion-list">
                                  {themeSuggestions.map((theme) => (
                                    <button
                                      key={theme}
                                      className={storyConfig.theme === theme ? 'dimension-chip active' : 'dimension-chip'}
                                      onClick={() => setStoryConfig((prev) => ({ ...prev, theme }))}
                                    >
                                      {theme}
                                    </button>
                                  ))}
                                </div>
                                <div className="config-pill" title={matchedCaseTheme?.summary || '当前主题未命中本地案例库，将按教材与补充要求生成'}>
                                  <BookOpen size={14} />
                                  {matchedCaseTheme ? `知识库参考案例：${matchedCaseTheme.label}` : '知识库参考案例：未命中，按通用主题生成'}
                                </div>
                              </div>
                            )}

                            {storyPanel === 'knowledge' && (
                              <div className="story-panel-grid">
                                <div className="story-panel-head">
                                  <strong>知识点模块</strong>
                                  <span>{storyConfig.knowledgePoints?.length || 0} 个已选</span>
                                </div>
                                <div className="knowledge-picker">
                                  {(autoKnowledgePoints.length ? autoKnowledgePoints : storyConfig.knowledgePoints || []).map((point) => (
                                    <button
                                      key={point}
                                      className={storyConfig.knowledgePoints?.includes(point) ? 'dimension-chip active' : 'dimension-chip'}
                                      onClick={() => toggleKnowledgePoint(point)}
                                    >
                                      {point}
                                    </button>
                                  ))}
                                </div>
                              </div>
                            )}

                            {storyPanel === 'spirit' && (
                              <div className="story-panel-grid">
                                <div className="story-panel-head">
                                  <strong>科学家精神</strong>
                                  <span>{selectedDimensionDetails.length ? selectedDimensionDetails.map((item) => item.shortLabel).join('、') : '点击选择重点维度'}</span>
                                </div>
                                <div className="dimension-picker">
                                  {dimensionOptions.map((item) => (
                                    <button
                                      key={item.key}
                                      title={item.fullLabel}
                                      className={storyConfig.selectedDimensions.includes(item.key) ? 'dimension-chip active' : 'dimension-chip'}
                                      onClick={() => toggleStoryDimension(item.key)}
                                    >
                                      {item.shortLabel}
                                    </button>
                                  ))}
                                </div>
                                <div className="dimension-guide-list">
                                  {dimensionOptions.map((item) => (
                                    <div key={item.key} className={storyConfig.selectedDimensions.includes(item.key) ? 'dimension-guide-item active' : 'dimension-guide-item'}>
                                      <strong>{item.shortLabel}</strong>
                                      <span>{item.fullLabel}</span>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        )}
                      </>
                    )}
                  </div>

                  <div className="composer-footer">
                    <div className="composer-config">
                      {composerMode === 'qa' && (
                        <>
                          <div className="config-pill">
                            <BookOpen size={14} />
                            上下文：{activeStory ? activeStory.theme : '通用教材问答'}
                          </div>
                          <div className="config-pill">
                            <Compass size={14} />
                            知识优先检索
                          </div>
                        </>
                      )}

                      {composerMode === 'story' && (
                        <div className="story-config-summary">
                          <div className="config-pill">
                            <BookOpen size={14} />
                            当前主题：{storyConfig.theme || '未设置'} / {storyConfig.style}
                          </div>
                          <div className="config-pill">
                            <Compass size={14} />
                            知识点 {storyConfig.knowledgePoints?.length || 0} 个，精神维度 {storyConfig.selectedDimensions?.length || 0} 个
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </section>
        ) : (
          <section className="editor-shell">
            <div className="editor-topbar">
              <button className="back-button" onClick={() => setView('workspace')}>
                <ArrowLeft size={16} />
                返回对话
              </button>
              <div className="editor-title">
                <p>可视化编辑</p>
                <strong>{activeStory?.title || '当前没有可编辑剧本'}</strong>
              </div>
            </div>

            {activeStory ? (
              <div className="editor-layout">
                <section className="editor-summary">
                  <div className="summary-card">
                    <p>剧本概览</p>
                    <strong>{activeStory.theme}</strong>
                    <span>
                      {activeStory.textbookVersion} · {activeStory.chapter}
                    </span>
                  </div>
                  {renderStoryCard(activeStory.card)}
                  <div className="summary-grid">
                    <div>
                      <span>知识点</span>
                      <textarea
                        value={activeStory.knowledgePoints.join('、')}
                        onChange={(event) => updateStoryField('knowledgePoints', event.target.value.split(/[、，,]/).map((item) => item.trim()).filter(Boolean))}
                      />
                    </div>
                    <div>
                      <span>精神维度</span>
                      <div className="dimension-picker compact">
                        {dimensionOptions.map((item) => (
                          <button
                            key={item.key}
                            title={item.fullLabel}
                            className={activeStory.selectedDimensions.includes(item.key) ? 'dimension-chip active' : 'dimension-chip'}
                            onClick={() =>
                              updateStoryField(
                                'selectedDimensions',
                                activeStory.selectedDimensions.includes(item.key)
                                  ? activeStory.selectedDimensions.filter((value) => value !== item.key)
                                  : [...activeStory.selectedDimensions, item.key],
                              )
                            }
                          >
                            {item.shortLabel}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                  <div className="summary-grid story-meta-grid">
                    <div>
                      <span>标题</span>
                      <input value={activeStory.title} onChange={(event) => updateStoryField('title', event.target.value)} />
                    </div>
                    <div>
                      <span>主题</span>
                      <input value={activeStory.theme} onChange={(event) => updateStoryField('theme', event.target.value)} />
                    </div>
                    <div>
                      <span>教材版本</span>
                      <input value={activeStory.textbookVersion} onChange={(event) => updateStoryField('textbookVersion', event.target.value)} />
                    </div>
                    <div>
                      <span>册别</span>
                      <input value={activeStory.textbookVolume || ''} onChange={(event) => updateStoryField('textbookVolume', event.target.value)} />
                    </div>
                    <div>
                      <span>章节</span>
                      <input value={activeStory.chapter} onChange={(event) => updateStoryField('chapter', event.target.value)} />
                    </div>
                    <div>
                      <span>小节</span>
                      <input value={activeStory.section} onChange={(event) => updateStoryField('section', event.target.value)} />
                    </div>
                    <div className="story-meta-span">
                      <span>知识路径</span>
                      <input value={activeStory.knowledgePath || ''} onChange={(event) => updateStoryField('knowledgePath', event.target.value)} />
                    </div>
                    <div>
                      <span>结局条件</span>
                      <ExpandableTextEditor
                        value={(activeStory.endingConditions || []).join('\n')}
                        placeholder="每行一个结局条件"
                        minRows={3}
                        emptyText="暂无结局条件"
                        onChange={(nextValue) => updateStoryField('endingConditions', nextValue.split('\n').map((item) => item.trim()).filter(Boolean))}
                      />
                    </div>
                  </div>
                  {!!activeStory.teacherNotes?.length && (
                    <div className="teacher-note-list">
                      {activeStory.teacherNotes.map((item, index) => (
                        <div className="teacher-note" key={`${index}-${item}`}>
                          {item}
                        </div>
                      ))}
                    </div>
                  )}
                  {renderVerificationPanel(activeStory.verification)}
                  <div className="editor-toolbar">
                    <button className="primary-button slim" onClick={handleSaveStory} disabled={savingStory}>
                      {savingStory ? <LoaderCircle className="spin" size={14} /> : <Save size={14} />}
                      保存草稿
                    </button>
                    <button className="ghost-button slim" onClick={addScene}>
                      <Plus size={14} />
                      新增节点
                    </button>
                    <button className="ghost-button slim" onClick={() => {
                      setStudentPreviewOverride(null)
                      setShowStudentPreview(true)
                    }}>
                      <Eye size={14} />
                      预览学生端
                    </button>
                  </div>
                </section>

                <section className="scene-list">
                  {activeStory.scenes.map((scene, index) => (
                    <article className="scene-card" key={scene.id}>
                      <div className="scene-card-head">
                        <div className="scene-index">{String(index + 1).padStart(2, '0')}</div>
                        <div>
                          <input value={scene.sceneLabel} onChange={(event) => updateSceneField(scene.id, 'sceneLabel', event.target.value)} />
                          <input value={scene.title} onChange={(event) => updateSceneField(scene.id, 'title', event.target.value)} />
                        </div>
                        <div className={scene.challenge.type === 'science' ? 'scene-type' : 'scene-type warm'}>
                          {scene.challenge.type === 'science' ? '科学判断' : '精神判断'}
                        </div>
                      </div>
                      <ExpandableTextEditor
                        value={scene.narrative}
                        placeholder="输入本幕叙事内容"
                        minRows={6}
                        emptyText="暂无本幕叙事"
                        onChange={(nextValue) => updateSceneField(scene.id, 'narrative', nextValue)}
                      />
                      <div className="scene-block">
                        <span>画面意图</span>
                        <ExpandableTextEditor
                          value={scene.sceneVisualIntent || ''}
                          placeholder="输入这一幕希望画出来的具体画面，例如人物、动作、场景、镜头重心"
                          minRows={4}
                          emptyText="未单独指定画面意图，将回退到本幕叙事与题目"
                          onChange={(nextValue) => updateSceneField(scene.id, 'sceneVisualIntent', nextValue)}
                        />
                      </div>
                      <div className="scene-block">
                        <span>问题</span>
                        <ExpandableTextEditor
                          value={scene.challenge.prompt}
                          placeholder="输入本幕问题"
                          minRows={3}
                          emptyText="暂无问题"
                          onChange={(nextValue) => updateChallengeField(scene.id, 'prompt', nextValue)}
                        />
                      </div>
                      <div className="scene-block">
                        <span>解释</span>
                        <ExpandableTextEditor
                          value={scene.challenge.explanation}
                          placeholder="输入本幕解释"
                          minRows={4}
                          emptyText="暂无解释"
                          onChange={(nextValue) => updateChallengeField(scene.id, 'explanation', nextValue)}
                        />
                      </div>
                      <div className="scene-inline-config">
                        <label>
                          节点类型
                          <select value={scene.challenge.type} onChange={(event) => updateChallengeField(scene.id, 'type', event.target.value)}>
                            <option value="science">科学判断</option>
                            <option value="spirit">精神判断</option>
                          </select>
                        </label>
                        <label>
                          章节标签
                          <input value={scene.chapter} onChange={(event) => updateSceneField(scene.id, 'chapter', event.target.value)} />
                        </label>
                      </div>
                      <div className="option-list">
                        {scene.challenge.options.map((option) => (
                          <div className="option-row" key={option.id}>
                            <div className="option-edit-grid">
                              <input value={option.label} onChange={(event) => updateOptionField(scene.id, option.id, 'label', event.target.value)} />
                              <ExpandableTextEditor
                                value={option.result}
                                placeholder="输入该选项反馈"
                                minRows={3}
                                emptyText="暂无选项反馈"
                                onChange={(nextValue) => updateOptionField(scene.id, option.id, 'result', nextValue)}
                              />
                              {scene.challenge.type === 'science' ? (
                                <label className="checkbox-inline">
                                  <input
                                    type="checkbox"
                                    checked={!!option.correct}
                                    onChange={(event) => updateOptionField(scene.id, option.id, 'correct', event.target.checked)}
                                  />
                                  正确选项
                                </label>
                              ) : (
                                <input
                                  value={Object.entries(option.spiritScore || {}).map(([key, value]) => `${key}:${value}`).join('、')}
                                  onChange={(event) => {
                                    const nextScore = {}
                                    event.target.value
                                      .split(/[、,，]/)
                                      .map((item) => item.trim())
                                      .filter(Boolean)
                                      .forEach((item) => {
                                        const [key, rawValue] = item.split(':')
                                        if (key) nextScore[key.trim()] = Number(rawValue || 1)
                                      })
                                    updateOptionField(scene.id, option.id, 'spiritScore', nextScore)
                                  }}
                                  placeholder="如：爱国:2、协同:1"
                                />
                              )}
                            </div>
                            <button className="ghost-button slim danger-inline" onClick={() => deleteOption(scene.id, option.id)}>
                              <Trash2 size={14} />
                              删除选项
                            </button>
                          </div>
                        ))}
                      </div>
                      <div className="scene-actions">
                        <button className="ghost-button slim" onClick={() => moveScene(scene.id, -1)} disabled={index === 0}>
                          上移
                        </button>
                        <button className="ghost-button slim" onClick={() => moveScene(scene.id, 1)} disabled={index === activeStory.scenes.length - 1}>
                          下移
                        </button>
                        <button className="ghost-button slim" onClick={() => addOption(scene.id)}>
                          <Plus size={14} />
                          新增选项
                        </button>
                        <button className="ghost-button slim" onClick={() => handleRegenerateScene(scene)} disabled={loadingSceneId === scene.id}>
                          {loadingSceneId === scene.id ? <LoaderCircle className="spin" size={14} /> : <RefreshCw size={14} />}
                          重生成本节点
                        </button>
                        <button className="ghost-button slim danger-inline" onClick={() => deleteScene(scene.id)}>
                          <Trash2 size={14} />
                          删除节点
                        </button>
                      </div>
                    </article>
                  ))}
                </section>

                <aside className="editor-side">
                  <div className="editor-side-card">
                    <div className="editor-side-head">
                      <RefreshCw size={16} />
                      <strong>单幕改写设置</strong>
                    </div>
                    <div className="composer-config">
                      <select value={sceneRewriteConfig.mode} onChange={(event) => setSceneRewriteConfig((prev) => ({ ...prev, mode: event.target.value }))}>
                        {rewriteModeOptions.map((item) => (
                          <option key={item.key} value={item.key}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                      {sceneRewriteConfig.mode === 'difficulty' && (
                        <>
                          <span>难度目标</span>
                          <select value={sceneRewriteConfig.difficulty} onChange={(event) => setSceneRewriteConfig((prev) => ({ ...prev, difficulty: event.target.value }))}>
                            {rewriteDifficultyOptions.map((item) => (
                              <option key={item} value={item}>
                                {item}
                              </option>
                            ))}
                          </select>
                        </>
                      )}
                      {sceneRewriteConfig.mode === 'narrative_style' && (
                        <>
                          <span>叙述风格</span>
                          <select value={sceneRewriteConfig.style} onChange={(event) => setSceneRewriteConfig((prev) => ({ ...prev, style: event.target.value }))}>
                            {styleOptions.map((item) => (
                              <option key={item} value={item}>
                                {item}
                              </option>
                            ))}
                          </select>
                        </>
                      )}
                      {sceneRewriteConfig.mode === 'spirit_focus' && (
                        <>
                          <span>精神维度</span>
                          <select value={sceneRewriteConfig.dimension} onChange={(event) => setSceneRewriteConfig((prev) => ({ ...prev, dimension: event.target.value }))}>
                            {dimensionOptions.map((item) => (
                              <option key={item.key} value={item.key}>
                                {item.fullLabel}
                              </option>
                            ))}
                          </select>
                        </>
                      )}
                      <div className="config-pill">
                        <SquarePen size={14} />
                        {activeRewriteHint}
                      </div>
                      <div className="config-pill">
                        <Compass size={14} />
                        只改本幕表达，不改整剧结构
                      </div>
                      <input
                        value={sceneRewriteConfig.extra}
                        onChange={(event) => setSceneRewriteConfig((prev) => ({ ...prev, extra: event.target.value }))}
                        placeholder="补充教师约束，只作用于当前选中的改写模式"
                      />
                    </div>
                  </div>
                  <div className="editor-side-card">
                    <div className="editor-side-head">
                      <Layers3 size={16} />
                      <strong>素材闭环</strong>
                    </div>
                    <div className="asset-cover-panel">
                      <div className="asset-cover-head">
                        <strong>剧情封面</strong>
                        <span>任务卡片与开始页共用</span>
                      </div>
                      <ExpandableTextEditor
                        value={activeStory.coverVisualIntent || ''}
                        placeholder="输入老师希望的封面画面，例如时代场景、核心人物、情绪、镜头关系"
                        minRows={4}
                        emptyText="未填写时可直接按剧情自动生成封面提示词"
                        onChange={(nextValue) => updateStoryField('coverVisualIntent', nextValue)}
                      />
                      <div className="asset-cover-actions">
                        <button className="ghost-button slim" onClick={() => handleCreateCoverAsset('manual')} disabled={assetPlanning}>
                          {assetPlanning ? <LoaderCircle className="spin" size={14} /> : <SquarePen size={14} />}
                          按老师描述生成提示词
                        </button>
                        <button className="ghost-button slim" onClick={() => handleCreateCoverAsset('auto')} disabled={assetPlanning}>
                          {assetPlanning ? <LoaderCircle className="spin" size={14} /> : <Sparkles size={14} />}
                          按剧情自动生成提示词
                        </button>
                      </div>
                      {coverAsset ? (
                        <div className="asset-item cover-item">
                          <div className="asset-item-head">
                            <strong>当前封面素材</strong>
                            <span className={coverAsset.status === 'error' ? 'asset-status error' : 'asset-status'}>{formatAssetStatus(coverAsset.status)}</span>
                          </div>
                          {renderAssetPromptSummary(coverAsset)}
                          {coverAsset.status === 'error' && <div className="asset-error-note">{getAssetErrorMessage(coverAsset)}</div>}
                          {!!coverAsset.filePath && <img src={coverAsset.filePath} alt="剧情封面" className="asset-thumb cover-thumb" />}
                          <div className="asset-actions">
                            <button
                              className="ghost-button slim"
                              onClick={() => handleGenerateCover(coverAsset.meta?.promptMode === 'manual' ? 'manual' : 'auto')}
                              disabled={assetExecutingId === coverAsset.id}
                            >
                              {assetExecutingId === coverAsset.id ? <LoaderCircle className="spin" size={14} /> : <Sparkles size={14} />}
                              生图
                            </button>
                            <button
                              className="ghost-button slim"
                              onClick={() => openAssetUpload(COVER_ASSET_SCENE_ID, 'cover')}
                              disabled={assetUploadingSceneId === COVER_ASSET_SCENE_ID}
                            >
                              {assetUploadingSceneId === COVER_ASSET_SCENE_ID ? <LoaderCircle className="spin" size={14} /> : <Upload size={14} />}
                              {assetUploadingSceneId === COVER_ASSET_SCENE_ID ? '上传中' : '上传替换'}
                            </button>
                            <input
                              ref={(node) => {
                                if (node) {
                                  assetUploadInputRefs.current[`cover:${COVER_ASSET_SCENE_ID}`] = node
                                } else {
                                  delete assetUploadInputRefs.current[`cover:${COVER_ASSET_SCENE_ID}`]
                                }
                              }}
                              type="file"
                              accept="image/*"
                              hidden
                              onChange={(event) => handleUploadAsset(event, COVER_ASSET_SCENE_ID, 'cover')}
                            />
                          </div>
                        </div>
                      ) : (
                        <div className="asset-cover-empty">先生成封面提示词，再点击生图或直接上传封面。</div>
                      )}
                    </div>
                    <div className="asset-plan-toolbar">
                      <button className="primary-button slim" onClick={handleLoadAssetPlan} disabled={assetPlanning}>
                        {assetPlanning ? <LoaderCircle className="spin" size={14} /> : <Sparkles size={14} />}
                        生成素材规划
                      </button>
                      <label className="asset-plan-toggle">
                        <input
                          type="checkbox"
                          checked={strictAssetIntent}
                          onChange={(event) => setStrictAssetIntent(event.target.checked)}
                        />
                        <span>优先按已填写的画面意图生成</span>
                      </label>
                    </div>
                    {!!assetPlan?.gallerySummary && <p>{assetPlan.gallerySummary}</p>}
                    <div className="asset-list">
                      {orderedStoryAssets.map((asset) => (
                        <div className="asset-item" key={asset.id}>
                          <div className="asset-item-head">
                            <strong>{asset.meta?.sceneTitle || asset.sceneId || `素材 ${asset.id}`}</strong>
                            <span className={asset.status === 'error' ? 'asset-status error' : 'asset-status'}>{formatAssetStatus(asset.status)}</span>
                          </div>
                          {renderAssetPromptSummary(asset)}
                          {asset.status === 'error' && <div className="asset-error-note">{getAssetErrorMessage(asset)}</div>}
                          {!!asset.filePath && (
                            asset.filePath.startsWith('http') ? <img src={asset.filePath} alt={asset.sceneId} className="asset-thumb" /> : <img src={asset.filePath} alt={asset.sceneId} className="asset-thumb" />
                          )}
                          <div className="asset-actions">
                            <button
                              className="ghost-button slim"
                              onClick={() => handleExecuteAsset(asset)}
                              disabled={assetExecutingId === asset.id || !Number(asset.id)}
                            >
                              {assetExecutingId === asset.id ? <LoaderCircle className="spin" size={14} /> : <Sparkles size={14} />}
                              生图
                            </button>
                            <button
                              className="ghost-button slim"
                              onClick={() => openAssetUpload(asset.sceneId)}
                              disabled={assetUploadingSceneId === asset.sceneId}
                            >
                              {assetUploadingSceneId === asset.sceneId ? <LoaderCircle className="spin" size={14} /> : <Upload size={14} />}
                              {assetUploadingSceneId === asset.sceneId ? '上传中' : '上传替换'}
                            </button>
                            <input
                              ref={(node) => {
                                if (node) {
                                  assetUploadInputRefs.current[`scene:${asset.sceneId}`] = node
                                } else {
                                  delete assetUploadInputRefs.current[`scene:${asset.sceneId}`]
                                }
                              }}
                              type="file"
                              accept="image/*"
                              hidden
                              onChange={(event) => handleUploadAsset(event, asset.sceneId)}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="editor-side-card">
                    <div className="editor-side-head">
                      <Eye size={16} />
                      <strong>发布与预览</strong>
                    </div>
                    <div className="title-catalog-toolbar">
                      <button className="ghost-button slim" onClick={handleGenerateTitleCatalog} disabled={titleCatalogGenerating || !activeSession?.draftId}>
                        {titleCatalogGenerating ? <LoaderCircle className="spin" size={14} /> : <Sparkles size={14} />}
                        {titleCatalogGenerating ? '生成中' : 'AI 生成称号包'}
                      </button>
                    </div>
                    <div className="title-catalog-list">
                      {(activeStory.titleCatalog || []).map((item) => (
                        <div key={item.key} className="title-catalog-item">
                          <div className="title-catalog-head">
                            <strong>{item.title}</strong>
                            <span>{item.scienceRule} · {item.spiritRule?.length ? item.spiritRule.join(' / ') : '任意组合'}</span>
                          </div>
                          <p>{item.summary}</p>
                        </div>
                      ))}
                    </div>
                    <div className="classroom-picker">
                      {classes.length ? classes.map((item) => (
                        <label key={item.id} className="checkbox-inline">
                          <input
                            type="checkbox"
                            checked={selectedClassroomIds.includes(item.id)}
                            onChange={(event) =>
                              setSelectedClassroomIds((current) =>
                                event.target.checked ? [...current, item.id] : current.filter((value) => value !== item.id),
                              )
                            }
                          />
                          {item.name}（{item.classCode}）
                        </label>
                      )) : <div className="t-empty">暂无班级，请先在班级管理中创建班级。</div>}
                    </div>
                    <button className="primary-button slim" onClick={handlePublishStory} disabled={publishLoading}>
                      {publishLoading ? <LoaderCircle className="spin" size={14} /> : <Send size={14} />}
                      一键发布
                    </button>
                    {publishNotice ? <div className="publish-notice success-banner">{publishNotice}</div> : null}
                    {!!(publishedPreview || activeStory.publishAssets) && (
                      <div className="publish-result">
                        <strong>发布结果</strong>
                        <span>链接：{(publishedPreview || activeStory).publishAssets?.shareLink}</span>
                        <span>班级码：{((publishedPreview || activeStory).publishAssets?.classCodes || []).join('、') || (publishedPreview || activeStory).publishAssets?.classCode}</span>
                      </div>
                    )}
                  </div>
                </aside>
              </div>
            ) : (
              <div className="empty-editor">
                <PencilRuler size={20} />
                <strong>当前没有可编辑剧本</strong>
                <span>先在智能编排区生成一版剧本，再通过消息卡片进入可视化编辑。</span>
              </div>
            )}
            {studentPreviewStory && showStudentPreview && (
              <div className="student-preview-modal" onClick={() => setShowStudentPreview(false)}>
                <div className="student-preview-dialog" onClick={(event) => event.stopPropagation()}>
                  <div className="student-preview-modal-head">
                    <div className="editor-side-head">
                      <Eye size={16} />
                      <strong>学生端最终效果预览</strong>
                    </div>
                    <button className="ghost-button slim icon-only" onClick={() => setShowStudentPreview(false)} aria-label="关闭预览">
                      <X size={16} />
                    </button>
                  </div>
                  <div className="student-preview-modal-body">
                    {renderStudentPreviewContent(studentPreviewStory, studentPreviewSceneAssetMap, studentPreviewCover)}
                  </div>
                </div>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  )
}
