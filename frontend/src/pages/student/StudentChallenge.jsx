import { useState, useEffect, useRef, useCallback } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { CheckCircle2, ChevronRight, Lightbulb, LoaderCircle, XCircle } from 'lucide-react'
import { api } from '../../services/api'
import { useAuth } from '../../services/AuthContext'
import { resolveTitleResult } from '../../services/titleCatalog'
import { buildSceneAssetMap, getSceneAssets } from './storyAssets'
import './StudentChallenge.css'

const SPIRIT_KEYS = ['爱国', '创新', '求实', '奉献', '协同', '育人']

function getOptionToken(id, index) {
  const match = String(id || '').match(/([a-z])$/i)
  if (match) return match[1].toUpperCase()
  return String.fromCharCode(65 + index)
}

export default function StudentChallenge() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { student, classroom } = useAuth()
  const [story, setStory] = useState(null)
  const [sceneIndex, setSceneIndex] = useState(0)
  const [phase, setPhase] = useState('loading')
  const [typedText, setTypedText] = useState('')
  const [selectedOption, setSelectedOption] = useState(null)
  const [showHint, setShowHint] = useState(false)
  const [spiritScores, setSpiritScores] = useState(Object.fromEntries(SPIRIT_KEYS.map((k) => [k, 0])))
  const [scienceCorrect, setScienceCorrect] = useState(0)
  const [scienceTotal, setScienceTotal] = useState(0)
  const [answers, setAnswers] = useState([])
  const [attemptId, setAttemptId] = useState(null)
  const [failedSceneImages, setFailedSceneImages] = useState({})
  const [transitioning, setTransitioning] = useState(false)
  const containerRef = useRef(null)
  const typeTimerRef = useRef(null)
  const selectLockRef = useRef(false)
  const advanceTimerRef = useRef(null)
  const typewriterStateRef = useRef({ text: '', onComplete: null, done: true })

  const finishChallenge = useCallback(async () => {
    if (!story) return
    const titleMeta = resolveTitleResult(scienceCorrect, scienceTotal, spiritScores, story?.titleCatalog)
    const payload = {
      storyPublishedId: story.id,
      studentId: student?.id,
      classroomId: classroom?.id,
      team: classroom?.name || 'default',
      scienceCorrect,
      scienceTotal,
      spiritScores,
      title: titleMeta.title,
      titleKey: titleMeta.key,
      resultSummary: titleMeta.summary,
      answers,
    }
    try {
      const res = await api.saveAttempt(payload)
      setAttemptId(res.attemptId)
    } catch {
      console.error('保存失败')
    }
    setPhase('ending')
  }, [answers, classroom?.id, classroom?.name, scienceCorrect, scienceTotal, spiritScores, story, student?.id])

  useEffect(() => {
    api.getPublishedStory(id).then(setStory).catch(() => navigate('/student'))
  }, [id, navigate])

  const startTypewriter = useCallback((text, onComplete) => {
    setTypedText('')
    setPhase('narrative')
    typewriterStateRef.current = { text, onComplete, done: false }
    let i = 0
    clearInterval(typeTimerRef.current)
    typeTimerRef.current = setInterval(() => {
      i += Math.max(1, Math.ceil(text.length / 90))
      setTypedText(text.slice(0, i))
      if (i >= text.length) {
        clearInterval(typeTimerRef.current)
        typewriterStateRef.current = { text, onComplete, done: true }
        onComplete?.()
      }
    }, 16)
  }, [])

  const skipTypewriter = useCallback(() => {
    const state = typewriterStateRef.current
    if (phase !== 'narrative' || state.done) return
    clearInterval(typeTimerRef.current)
    setTypedText(state.text)
    typewriterStateRef.current = { ...state, done: true }
    state.onComplete?.()
  }, [phase])

  useEffect(() => {
    if (!story?.story?.scenes?.length) return
    const scenes = story.story.scenes
    if (sceneIndex >= scenes.length) return
    if (phase !== 'loading' || transitioning) return
    const scene = scenes[sceneIndex]
    const timer = setTimeout(() => {
      startTypewriter(scene.narrative || '', () => {
        setPhase('choice')
      })
    }, 120)
    return () => {
      clearTimeout(timer)
    }
  }, [phase, sceneIndex, startTypewriter, story, transitioning])

  useEffect(() => {
    if (!containerRef.current) return
    containerRef.current.scrollTo({ top: 0, behavior: 'smooth' })
  }, [sceneIndex])

  useEffect(() => () => {
    clearInterval(typeTimerRef.current)
    clearTimeout(advanceTimerRef.current)
  }, [])

  const handleSelect = async (opt) => {
    if (!story?.story?.scenes?.length || selectLockRef.current) return
    selectLockRef.current = true
    const scene = story.story.scenes[sceneIndex]
    const challenge = scene.challenge || {}
    setSelectedOption(opt)
    setPhase('result')

    const newSpirit = { ...spiritScores }
    let spiritDelta = {}
    const rawSpiritDelta = opt.spiritDelta || opt.spiritScore || {}
    if (Object.keys(rawSpiritDelta).length) {
      Object.entries(rawSpiritDelta).forEach(([k, v]) => {
        newSpirit[k] = Math.max(0, (newSpirit[k] || 0) + (v || 0))
        spiritDelta[k] = v
      })
      setSpiritScores(newSpirit)
    }

    if (challenge.type === 'science') {
      setScienceTotal((prev) => prev + 1)
      if (opt.correct) setScienceCorrect((prev) => prev + 1)
    }

    setAnswers((prev) => [...prev, {
      sceneId: scene.id,
      sceneTitle: scene.title || `第${sceneIndex + 1}幕`,
      optionId: opt.id,
      optionLabel: opt.label,
      correct: opt.correct,
      resultText: opt.result,
      spiritDelta,
    }])

    clearTimeout(advanceTimerRef.current)
    advanceTimerRef.current = setTimeout(() => {
      const nextIndex = sceneIndex + 1
      setTransitioning(true)
      setTimeout(() => {
        setSelectedOption(null)
        setShowHint(false)
        if (nextIndex >= (story.story.scenes || []).length) {
          void finishChallenge()
          setTransitioning(false)
          selectLockRef.current = false
          return
        }
        setSceneIndex(nextIndex)
        setPhase('loading')
        setTransitioning(false)
        selectLockRef.current = false
      }, 260)
    }, 1800)
  }

  const handleShowHint = () => setShowHint((v) => !v)
  const markSceneImageFailed = (sceneId) => {
    setFailedSceneImages((current) => {
      if (current[sceneId]) return current
      return { ...current, [sceneId]: true }
    })
  }

  if (!story) return <div className="challenge-loading">加载剧本中...</div>

  const scenes = story.story.scenes || []
  const sceneAssetMap = buildSceneAssetMap(getSceneAssets(story))
  const currentScene = scenes[sceneIndex]
  const currentChallenge = currentScene?.challenge || {}
  const activeSceneAsset = currentScene?.id ? sceneAssetMap[currentScene.id] : null
  const currentSceneImage = activeSceneAsset?.filePath && !failedSceneImages[currentScene.id]
    ? activeSceneAsset.filePath
    : ''

  if (phase === 'ending' || (phase !== 'loading' && sceneIndex >= scenes.length)) {
    const titleMeta = resolveTitleResult(scienceCorrect, scienceTotal, spiritScores, story?.titleCatalog)
    return (
      <div className="challenge-ending">
        <div className="ending-card">
          <div className="ending-stars" />
          <h1>{titleMeta.title}</h1>
          <p>学习完成</p>
          <div className="ending-epilogue">{titleMeta.epilogue}</div>
          <div className="ending-stats">
            <div className="ending-stat">
              <span>科学正确</span>
              <strong>{scienceCorrect} / {scienceTotal}</strong>
            </div>
            {SPIRIT_KEYS.map((k) => (
              <div key={k} className="ending-stat">
                <span>{k}</span>
                <strong>{spiritScores[k] || 0}</strong>
              </div>
            ))}
          </div>
          <div className="ending-actions">
            <button className="ending-btn" onClick={() => navigate(`/student/result/${attemptId || 0}`)}>
              查看学习结果
            </button>
            <button className="ending-btn-secondary" onClick={() => navigate('/student')}>
              返回任务列表
            </button>
            <button className="ending-btn-secondary" onClick={() => navigate('/student')}>
              重新开始
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="challenge-page" ref={containerRef}>
      {currentSceneImage ? (
        <img
          className="challenge-backdrop-image"
          src={currentSceneImage}
          alt={currentScene?.title || '任务背景'}
          onError={() => markSceneImageFailed(currentScene.id)}
        />
      ) : null}
      <div className="challenge-bg" />
      <div className="challenge-stars" />
      <div className="challenge-vignette" />

      <div className="challenge-topbar">
        <div className="challenge-progress">
          <div className="challenge-progress-bar" style={{ width: `${((sceneIndex + 1) / scenes.length) * 100}%` }} />
        </div>
        <div className="challenge-progress-row">
          <div className="challenge-progress-text">第 {sceneIndex + 1} 幕 / 共 {scenes.length} 幕</div>
          <div className="challenge-progress-meta">{currentScene?.chapter || currentScene?.sceneLabel || '叙事推进中'}</div>
        </div>
      </div>

      <div className="challenge-stage">
        <div className="challenge-copy">
          {currentScene?.sceneLabel && <div className="challenge-seal">{currentScene.sceneLabel}</div>}
          <h2 className="challenge-scene-title">{currentScene?.title}</h2>
          <div
            className={`challenge-narrative ${phase === 'narrative' ? 'is-skippable' : ''}`}
            onClick={skipTypewriter}
            role={phase === 'narrative' ? 'button' : undefined}
            tabIndex={phase === 'narrative' ? 0 : undefined}
            onKeyDown={(event) => {
              if (phase !== 'narrative') return
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                skipTypewriter()
              }
            }}
          >
            <p>{typedText}<span className="typing-cursor">|</span></p>
            {phase === 'narrative' && <div className="challenge-skip-hint">点击正文可直接显示本幕全文</div>}
          </div>
        </div>

        <div className="challenge-choice-dock">
          <div className="challenge-choice-panel">
            <div className="challenge-choice-head">
              <div>
                <span className="challenge-choice-label">{currentChallenge.type === 'science' ? '科学判断' : '精神判断'}</span>
                {currentChallenge.prompt && <div className="challenge-choice-prompt">{currentChallenge.prompt}</div>}
              </div>
              {currentChallenge.type === 'science' && currentChallenge.hint?.length > 0 && (
                <button className="hint-toggle" onClick={handleShowHint}>
                  <Lightbulb size={15} />
                  {showHint ? '收起提示' : '查看提示'}
                </button>
              )}
            </div>

            {showHint && currentChallenge.hint?.length > 0 && (
              <div className="hint-box">
                <div className="hint-title">提示线索</div>
                {currentChallenge.hint.map((h, i) => <div key={i} className="hint-item">{h}</div>)}
              </div>
            )}

            {phase === 'choice' && (
              <div className="challenge-options">
                {currentChallenge.options?.map((opt, index) => (
                  <button
                    key={opt.id}
                    className="option-btn"
                    onClick={() => handleSelect(opt)}
                    disabled={selectLockRef.current}
                  >
                    <span className="option-token">{getOptionToken(opt.id, index)}</span>
                    <span className="option-content">
                      <span className="option-label">{opt.label}</span>
                      <span className="option-action">选择此方案 <ChevronRight size={14} /></span>
                    </span>
                  </button>
                ))}
              </div>
            )}

            {phase === 'result' && selectedOption && (
              <div className="result-popup">
                <div className={`result-icon ${selectedOption.correct === false ? 'wrong' : 'correct'}`}>
                  {selectedOption.correct === false ? <XCircle size={22} /> : <CheckCircle2 size={22} />}
                </div>
                <div className="result-copy">
                  <strong>{selectedOption.correct === false ? '这一步有偏差' : '判断成立'}</strong>
                  <p className="result-text">{selectedOption.result}</p>
                </div>
              </div>
            )}

            {(transitioning || phase === 'loading') && (
              <div className="scene-transition">
                <LoaderCircle size={18} className="spin" />
                <span>正在进入下一幕</span>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
