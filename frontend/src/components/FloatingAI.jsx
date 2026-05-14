import { useMemo, useRef, useState, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import { api } from '../services/api'
import { MessageCircle, X, Send, Loader, Sparkles } from 'lucide-react'
import './FloatingAI.css'

const SUGGESTED_QUESTIONS = [
  '科学家精神有哪些？',
  '东方红一号为什么重要？',
  '第一宇宙速度怎么理解？',
  '孙家栋团队做了什么关键决策？',
]

function normalizeMarkdownMath(content = '') {
  return String(content || '')
    .replace(/\\\[((?:.|\r?\n)*?)\\\]/g, (_, expr) => `\n$$\n${String(expr).trim()}\n$$\n`)
    .replace(/\\\(((?:.|\r?\n)*?)\\\)/g, (_, expr) => `$${String(expr).trim()}$`)
}

function MarkdownBubble({ content = '' }) {
  const normalized = useMemo(() => normalizeMarkdownMath(content), [content])
  return (
    <div className="markdown-content floating-ai-markdown">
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

export default function FloatingAI() {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const messagesRef = useRef(null)

  useEffect(() => {
    if (!messagesRef.current) return
    messagesRef.current.scrollTop = messagesRef.current.scrollHeight
  }, [messages, loading, open])

  const handleSend = async (presetQuestion) => {
    const content = typeof presetQuestion === 'string' ? presetQuestion : input.trim()
    if (!content || loading) return

    const userMsg = { role: 'user', text: content }
    setInput('')
    setLoading(true)

    let assistantIndex = -1
    setMessages((prev) => {
      assistantIndex = prev.length + 1
      return [...prev, userMsg, { role: 'assistant', text: '', streaming: true }]
    })

    try {
      let finalAnswer = ''
      await api.agentChatStream(
        { mode: 'qa', question: userMsg.text, userPrompt: userMsg.text },
        {
          onEvent: ({ event, data }) => {
            if (event === 'delta') {
              finalAnswer += data.delta || ''
              setMessages((prev) => prev.map((item, index) => (
                index === assistantIndex ? { ...item, text: finalAnswer, streaming: true } : item
              )))
            }
            if (event === 'final') {
              finalAnswer = data?.result?.answer || finalAnswer || '抱歉，我暂时无法回答这个问题。'
              setMessages((prev) => prev.map((item, index) => (
                index === assistantIndex ? { ...item, text: finalAnswer, streaming: false } : item
              )))
            }
            if (event === 'error') {
              setMessages((prev) => prev.map((item, index) => (
                index === assistantIndex ? { ...item, text: data.message || '网络异常，请稍后再试。', streaming: false } : item
              )))
            }
          },
        },
      )
    } catch {
      setMessages((prev) => prev.map((item, index) => (
        index === assistantIndex ? { ...item, text: '网络异常，请稍后再试。', streaming: false } : item
      )))
    } finally {
      setLoading(false)
    }
  }

  const renderAssistantBubble = (message) => {
    if (!message.text && message.streaming) {
      return (
        <div className="floating-ai-msg-bubble assistant">
          <Loader size={14} className="spin" /> 正在整理答案...
        </div>
      )
    }
    return (
      <div className="floating-ai-msg-bubble assistant">
        <MarkdownBubble content={message.text} />
      </div>
    )
  }

  return (
    <div className="floating-ai">
      {open && (
        <div className="floating-ai-panel">
          <div className="floating-ai-header">
            <div className="floating-ai-header-copy">
              <span>AI 助手</span>
              <small>支持知识问答、概念解释与剧情追问</small>
            </div>
            <button onClick={() => setOpen(false)}><X size={16} /></button>
          </div>

          <div className="floating-ai-messages" ref={messagesRef}>
            {messages.length === 0 && (
              <div className="floating-ai-empty">
                <div className="floating-ai-empty-copy">
                  <Sparkles size={16} />
                  <strong>先从一个问题开始</strong>
                  <p>支持科学知识、科学家精神、剧情背景和技术原理的追问。</p>
                </div>
                <div className="floating-ai-suggestions">
                  {SUGGESTED_QUESTIONS.map((question) => (
                    <button key={question} type="button" className="floating-ai-suggestion" onClick={() => handleSend(question)}>
                      {question}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((message, index) => (
              <div key={`${message.role}-${index}`} className={`floating-ai-msg floating-ai-msg-${message.role}`}>
                {message.role === 'assistant'
                  ? renderAssistantBubble(message)
                  : <div className="floating-ai-msg-bubble user">{message.text}</div>}
              </div>
            ))}
          </div>

          <div className="floating-ai-input">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSend()}
              placeholder="输入问题，例如：第一宇宙速度为什么是 7.9km/s？"
            />
            <button onClick={() => handleSend()} disabled={loading || !input.trim()}><Send size={16} /></button>
          </div>
        </div>
      )}
      <button className="floating-ai-btn" onClick={() => setOpen((v) => !v)}>
        {open ? <X size={24} /> : <MessageCircle size={24} />}
      </button>
    </div>
  )
}
