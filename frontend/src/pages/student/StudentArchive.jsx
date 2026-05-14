import { useState, useEffect, useMemo } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api } from '../../services/api'
import { Archive, BookOpenText, Cpu, FileSearch, Orbit, ScrollText, UserRound } from 'lucide-react'
import './StudentArchive.css'

const CATEGORIES = ['全部', '科学家', '技术', '教材', '案例', '时间轴']

const CATEGORY_MAP = {
  scientist: '科学家',
  technology: '技术',
  textbook: '教材',
  case: '案例',
  timeline: '时间轴',
}

const SUGGESTED_QUESTIONS = [
  '孙家栋为什么适合作为主视角人物？',
  '第一宇宙速度和卫星入轨有什么关系？',
  '东方红一号的工程难点是什么？',
  '这个案例为什么适合课堂推演？',
]

export default function StudentArchive() {
  const [entries, setEntries] = useState([])
  const [activeCat, setActiveCat] = useState('全部')
  const [openEntry, setOpenEntry] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.listArchive().then(setEntries).catch(console.error).finally(() => setLoading(false))
  }, [])

  const filtered = useMemo(() => {
    if (activeCat === '全部') return entries
    return entries.filter((entry) => CATEGORY_MAP[entry.category] === activeCat)
  }, [entries, activeCat])

  const getCategorySymbol = (cat) => {
    if (cat === 'scientist') return <UserRound size={16} />
    if (cat === 'technology') return <Cpu size={16} />
    if (cat === 'textbook') return <BookOpenText size={16} />
    if (cat === 'case') return <ScrollText size={16} />
    if (cat === 'timeline') return <Orbit size={16} />
    return <Archive size={16} />
  }

  const getCategoryColor = (cat) => {
    const colors = {
      scientist: '#fbbf24',
      technology: '#60a5fa',
      textbook: '#34d399',
      case: '#f59e0b',
      timeline: '#8b5cf6',
    }
    return colors[cat] || '#94a3b8'
  }

  return (
    <div className="s-archive">
      <div className="s-archive-header">
        <div>
          <h1><Archive size={24} /> 知识资料</h1>
          <p>集中查看科学家资料、技术参数、教材节选、教学案例与时间脉络。</p>
        </div>
        <div className="s-archive-summary">
          <span><FileSearch size={14} /> 当前收录 {entries.length} 条资料</span>
        </div>
      </div>

      <div className="s-archive-suggestions">
        {SUGGESTED_QUESTIONS.map((item) => (
          <span key={item} className="s-archive-question">{item}</span>
        ))}
      </div>

      <div className="s-archive-tabs">
        {CATEGORIES.map((cat) => (
          <button
            key={cat}
            className={`s-archive-tab ${activeCat === cat ? 'active' : ''}`}
            onClick={() => setActiveCat(cat)}
          >
            {cat}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="s-loading">加载中...</div>
      ) : filtered.length === 0 ? (
        <div className="s-empty">暂无资料内容</div>
      ) : (
        <div className="s-archive-list">
          {filtered.map((entry) => (
            <div key={entry.id} className="archive-card">
              <button className="archive-card-header" onClick={() => setOpenEntry(openEntry === entry.id ? null : entry.id)}>
                <div className="archive-card-meta">
                  <span className="archive-cat-badge" style={{ color: getCategoryColor(entry.category) }}>
                    {getCategorySymbol(entry.category)}
                    {CATEGORY_MAP[entry.category] || entry.category}
                  </span>
                  {entry.sourcePath ? <small>{entry.sourcePath}</small> : null}
                </div>
                <h3>{entry.title}</h3>
                <span className="archive-toggle">{openEntry === entry.id ? '−' : '+'}</span>
              </button>
              {openEntry === entry.id && (
                <div className="archive-card-body">
                  <div className="markdown-content archive-markdown">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {entry.content || ''}
                    </ReactMarkdown>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
