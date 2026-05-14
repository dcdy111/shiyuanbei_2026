import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { BookMarked, ChevronDown, ChevronUp, Image, Trophy } from 'lucide-react'
import { api } from '../../services/api'
import { useAuth } from '../../services/AuthContext'
import './StudentGallery.css'

export default function StudentGallery() {
  const { student } = useAuth()
  const navigate = useNavigate()
  const [analytics, setAnalytics] = useState(null)
  const [loading, setLoading] = useState(true)
  const [openStories, setOpenStories] = useState({})

  useEffect(() => {
    if (!student?.id) return
    api.getStudentAnalytics(student.id)
      .then((data) => {
        setAnalytics(data)
        const firstStory = data?.gallery?.stories?.[0]?.storyId
        if (firstStory != null) {
          setOpenStories({ [firstStory]: true })
        }
      })
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [student?.id])

  if (loading) return <div className="s-loading">加载中...</div>

  const gallery = analytics?.gallery || { stories: [], storyCount: 0, earnedTitleCount: 0, totalTitleCount: 0 }
  const stories = gallery.stories || []

  const toggleStory = (storyId) => {
    setOpenStories((prev) => ({ ...prev, [storyId]: !prev[storyId] }))
  }

  return (
    <div className="s-gallery">
      <div className="s-gallery-header">
        <h1><Image size={24} /> 我的图鉴</h1>
        <p>每个学习任务都有独立的 6 种称号，你的解锁记录会按任务分别保存。</p>
      </div>

      <div className="s-gallery-progress">
        <div className="gallery-progress-label">
          <span>总解锁称号：{gallery.earnedTitleCount} / {gallery.totalTitleCount}</span>
          <span>已参与剧情：{gallery.storyCount}</span>
        </div>
        <div className="gallery-progress-bar">
          <div className="gallery-progress-fill" style={{ width: `${gallery.totalTitleCount ? (gallery.earnedTitleCount / gallery.totalTitleCount) * 100 : 0}%` }} />
        </div>
      </div>

      {stories.length === 0 ? (
          <div className="s-empty">暂无学习记录</div>
      ) : (
        <div className="gallery-story-groups">
          {stories.map((story) => {
            const expanded = !!openStories[story.storyId]
            return (
              <section key={story.storyId} className="gallery-story-group">
                <button className="gallery-story-head" onClick={() => toggleStory(story.storyId)}>
                  <div className="gallery-story-copy">
                    <div className="gallery-story-title">{story.storyTitle}</div>
                    <div className="gallery-story-meta">
                      <span><Trophy size={13} /> {story.earnedCount}/{story.titleCount} 已解锁</span>
                      {story.latest?.completedAt ? <span>最近完成：{new Date(story.latest.completedAt).toLocaleDateString('zh-CN')}</span> : null}
                    </div>
                    {story.storySubtitle ? <p>{story.storySubtitle}</p> : null}
                  </div>
                  <div className="gallery-story-toggle">
                    {expanded ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
                  </div>
                </button>

                {expanded && (
                  <div className="gallery-story-body">
                    <div className="gallery-titles">
                      {story.titles.map((title) => (
                        <div key={title.key} className={`gallery-title-card ${title.earned ? 'earned' : 'locked'}`}>
                          <div className="gallery-title-icon">{title.earned ? '★' : '?'}</div>
                          <div className="gallery-title-name">{title.title}</div>
                          <div className="gallery-title-rule">
                            <span>{title.scienceRule}</span>
                            <span>{title.spiritRule?.length ? title.spiritRule.join(' · ') : '任意组合'}</span>
                          </div>
                          <div className="gallery-title-epilogue">{title.epilogue}</div>
                          <div className="gallery-title-status">
                            {title.earned
                              ? `已获得${title.unlockedAt ? ` · ${new Date(title.unlockedAt).toLocaleDateString('zh-CN')}` : ''}`
                              : '未获得'}
                          </div>
                        </div>
                      ))}
                    </div>

                    <div className="s-gallery-section-title">
                      <BookMarked size={16} />
                      学习记录
                    </div>

                    {story.history.length === 0 ? (
                      <div className="s-empty">暂无学习记录</div>
                    ) : (
                      <div className="gallery-history">
                        {story.history.map((item) => (
                          <div key={item.id} className="history-card">
                            <div className="history-info">
                              <div className="history-title">{item.title || '未知称号'}</div>
                              <div className="history-meta">
                                <span>正确率 {item.scienceTotal ? Math.round((item.scienceCorrect / item.scienceTotal) * 100) : 0}%</span>
                                <span>·</span>
                                <span>{item.titleMeta?.topSpirits?.join(' / ') || '未记录'}</span>
                                <span>·</span>
                                <span>{item.completedAt ? new Date(item.completedAt).toLocaleDateString('zh-CN') : '-'}</span>
                              </div>
                            </div>
                            <button className="history-btn" onClick={() => navigate(`/student/result/${item.id}`)}>
                              查看图谱
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </section>
            )
          })}
        </div>
      )}
    </div>
  )
}
