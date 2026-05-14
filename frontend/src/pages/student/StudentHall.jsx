import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../services/api'
import { useAuth } from '../../services/AuthContext'
import { BookOpen, CheckCircle } from 'lucide-react'
import { extractStoryCover } from './storyAssets'
import './StudentHall.css'

export default function StudentHall() {
  const { classroom, student } = useAuth()
  const [stories, setStories] = useState([])
  const [myAttempts, setMyAttempts] = useState([])
  const [failedCovers, setFailedCovers] = useState({})
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    if (!classroom?.id) return
    let cancelled = false

    setLoading(true)
    api.getClassStories(classroom.id)
      .then((cls) => {
        if (cancelled) return
        setStories(cls)
      })
      .catch(console.error)
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    if (student?.id) {
      api.getStudentAnalytics(student.id)
        .then((analytics) => {
          if (cancelled) return
          setMyAttempts(analytics.history || [])
        })
        .catch(() => {
          if (cancelled) return
          setMyAttempts([])
        })
    } else {
      setMyAttempts([])
    }

    return () => {
      cancelled = true
    }
  }, [classroom?.id, student?.id])

  const hasCompleted = (storyId) => myAttempts.some((attempt) => {
    const attemptStoryId = attempt.storyId ?? attempt.story_id ?? attempt.publishedStoryId ?? attempt.published_story_id ?? attempt.id
    const completedAt = attempt.completedAt ?? attempt.completed_at
    return String(attemptStoryId) === String(storyId) && Boolean(completedAt)
  })

  const markCoverFailed = (storyId) => {
    setFailedCovers((current) => {
      if (current[storyId]) return current
      return { ...current, [storyId]: true }
    })
  }

  if (loading) return <div className="s-loading">加载中...</div>

  return (
    <div className="s-hall">
      <div className="s-hall-header">
        <h1>学习任务</h1>
        <p>选择老师发布的任务，开始当前学习内容</p>
      </div>

      {stories.length === 0 ? (
        <div className="s-empty">
          <BookOpen size={48} />
          <p>当前班级暂无发布剧本</p>
          <small>请等待老师发布学习任务后再进入</small>
        </div>
      ) : (
        <div className="s-stories-grid">
          {stories.map(story => {
            const cover = extractStoryCover(story)
            const showCover = Boolean(cover) && !failedCovers[story.id]
            return (
            <div key={story.id} className="s-story-card" onClick={() => navigate(`/student/story/${story.id}`)}>
              <div className="s-story-cover">
                {showCover ? (
                  <>
                    <img
                      className="s-story-cover-image"
                      src={cover}
                      alt={story.title}
                      loading="lazy"
                      onError={() => markCoverFailed(story.id)}
                    />
                    <div className="s-story-cover-tint" />
                  </>
                ) : (
                  <div className="s-story-cover-placeholder">
                    <BookOpen size={40} />
                  </div>
                )}
              </div>
              <div className="s-story-info">
                <h2>{story.title}</h2>
                <p>{story.story?.subtitle || '课堂互动学习任务'}</p>
                <div className="s-story-meta">
                  <span className={`s-story-status ${hasCompleted(story.id) ? 'completed' : 'available'}`}>
                    {hasCompleted(story.id) ? (
                      <><CheckCircle size={14} /> 已完成</>
                    ) : (
                      <><BookOpen size={14} /> 开始学习</>
                    )}
                  </span>
                </div>
              </div>
            </div>
          )})}
        </div>
      )}
    </div>
  )
}
