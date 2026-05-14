import { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { api } from '../../services/api'
import { Rocket } from 'lucide-react'
import { extractStoryCover } from './storyAssets'
import './StudentStory.css'

export default function StudentStory() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [story, setStory] = useState(null)
  const [loading, setLoading] = useState(true)
  const [coverFailed, setCoverFailed] = useState(false)

  useEffect(() => {
    setCoverFailed(false)
    api.getPublishedStory(id)
      .then(setStory)
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [id])

  if (loading) return <div className="s-loading">加载中...</div>
  if (!story) return <div className="s-empty">剧本不存在</div>

  const meta = story.story || {}
  const cover = extractStoryCover(story)
  const showCover = Boolean(cover) && !coverFailed

  return (
    <div className="s-story-page">
      <div className="s-story-hero">
        <div className="s-story-hero-bg">
          {showCover ? (
            <img
              className="s-story-hero-image"
              src={cover}
              alt={meta.title || story.title}
              onError={() => setCoverFailed(true)}
            />
          ) : null}
          <div className="s-story-hero-overlay" />
        </div>
        <div className="s-story-hero-content">
          <div className="s-story-hero-inner">
            <div className="s-story-title-wrap">
              <h1>{meta.title || story.title}</h1>
              <p className="s-story-subtitle">{meta.subtitle || '课堂互动学习任务'}</p>
              {meta.intro && <p className="s-story-intro">{meta.intro}</p>}
            </div>
            <button className="s-start-btn" onClick={() => navigate(`/student/challenge/${id}`)}>
              <Rocket size={20} />
              开始学习
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
