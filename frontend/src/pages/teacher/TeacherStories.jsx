import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../services/api'
import { BookOpen, Plus, Edit2, Trash2, Copy, Archive, Upload, Eye, History } from 'lucide-react'
import './TeacherStories.css'

export default function TeacherStories() {
  const [stories, setStories] = useState([])
  const [filter, setFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [actionMessage, setActionMessage] = useState('')
  const [workingStoryId, setWorkingStoryId] = useState(null)
  const [versionModal, setVersionModal] = useState({ open: false, loading: false, story: null, versions: [] })
  const navigate = useNavigate()

  const loadStories = () => {
    setLoading(true)
    api.listStories({ includeIncomplete: true }).then(setStories).catch(console.error).finally(() => setLoading(false))
  }

  useEffect(() => {
    api.listStories({ includeIncomplete: true }).then(setStories).catch(console.error).finally(() => setLoading(false))
  }, [])

  const handleDelete = async (id) => {
    if (!confirm('确认删除此剧本？')) return
    setWorkingStoryId(id)
    try {
      await api.deleteStory(id)
      setActionMessage('剧本已删除')
      loadStories()
    } finally {
      setWorkingStoryId(null)
    }
  }

  const handleDuplicate = async (id) => {
    setWorkingStoryId(id)
    try {
      const result = await api.duplicateStory(id)
      setActionMessage('已复制为新的草稿，正在打开编辑页')
      loadStories()
      navigate(result?.sessionId ? `/teacher/agent?session=${result.sessionId}` : `/teacher/agent?story=${result.draftId}`)
    } finally {
      setWorkingStoryId(null)
    }
  }

  const handleArchive = async (id) => {
    if (!confirm('确认下架此剧本？下架后学生端将不再展示该剧本。')) return
    setWorkingStoryId(id)
    try {
      await api.archiveStory(id)
      setActionMessage('剧本已下架')
      loadStories()
    } finally {
      setWorkingStoryId(null)
    }
  }

  const handleRestore = async (id) => {
    if (!confirm('确认重新上架此剧本？恢复后原已绑定班级会重新可见。')) return
    setWorkingStoryId(id)
    try {
      await api.restoreStory(id)
      setActionMessage('剧本已重新上架')
      loadStories()
    } finally {
      setWorkingStoryId(null)
    }
  }

  const handlePreview = (story) => {
    const target = story?.sessionId
      ? `/teacher/agent?session=${story.sessionId}&preview=student`
      : story?.id
        ? `/teacher/agent?story=${story.id}&preview=student`
        : ''
    if (!target) {
      setActionMessage('该剧本还没有可预览的发布版本')
      return
    }
    navigate(target)
  }

  const handlePreviewVersion = (story, publishedStoryId) => {
    const target = story?.sessionId
      ? `/teacher/agent?session=${story.sessionId}&previewPublished=${publishedStoryId}`
      : story?.id
        ? `/teacher/agent?story=${story.id}&previewPublished=${publishedStoryId}`
        : ''
    if (!target) {
      setActionMessage('该版本暂时无法预览')
      return
    }
    navigate(target)
  }

  const handleOpenVersions = async (story) => {
    setVersionModal({ open: true, loading: true, story, versions: [] })
    try {
      const result = await api.getStoryVersions(story.id)
      setVersionModal({ open: true, loading: false, story, versions: result.versions || [], versionCount: result.versionCount || 0 })
    } catch (error) {
      setVersionModal({ open: true, loading: false, story, versions: [], error: error.message || '版本历史加载失败', versionCount: 0 })
    }
  }

  const filtered = filter === 'all' ? stories : stories.filter(s => s.status === filter)

  const statusBadge = (status) => {
    const map = { published: 'success', draft: 'warning', archived: 'danger' }
    const label = { published: '已发布', draft: '草稿', archived: '已下架' }
    return <span className={`t-badge t-badge-${map[status]}`}>{label[status] || status}</span>
  }

  return (
    <div>
      <div className="t-page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <h1 className="t-page-title">我的剧本</h1>
          <p className="t-page-sub">管理已创建的课堂互动剧本与发布版本</p>
        </div>
        <button className="t-btn t-btn-primary" onClick={() => navigate('/teacher/agent')}>
          <Plus size={16} /> 新建剧本
        </button>
      </div>

      <div className="t-filter-tabs">
        {[['all', '全部'], ['draft', '草稿'], ['published', '已发布'], ['archived', '已下架']].map(([v, l]) => (
          <button key={v} className={`t-filter-tab ${filter === v ? 'active' : ''}`} onClick={() => setFilter(v)}>
            {l}
          </button>
        ))}
      </div>

      <div className="t-card">
        {actionMessage ? <div className="stories-tip">{actionMessage}</div> : null}
        {loading ? <div className="t-loading">加载中...</div> : filtered.length === 0 ? (
          <div className="t-empty">暂无剧本，点击上方按钮创建</div>
        ) : (
          <table className="t-table">
            <thead>
              <tr>
                <th>标题</th>
                <th>教材版本</th>
                <th>章节</th>
                <th>状态</th>
                <th>更新时间</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(story => (
                <tr key={story.id}>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <BookOpen size={16} color="#3182ce" />
                      <strong>{story.title}</strong>
                    </div>
                  </td>
                  <td>{story.textbookVersion || '-'}</td>
                  <td>{story.chapter || '-'}</td>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      {statusBadge(story.status)}
                      {story.latestVersionNumber ? <span className="t-badge t-badge-info">v{story.latestVersionNumber}</span> : null}
                    </div>
                  </td>
                  <td>{story.updatedAt ? new Date(story.updatedAt).toLocaleDateString('zh-CN') : '-'}</td>
                  <td>
                    <div className="story-actions">
                      <button
                        className="t-btn t-btn-secondary"
                        style={{ padding: '4px 8px' }}
                        disabled={workingStoryId === story.id}
                        onClick={() => navigate(story.sessionId ? `/teacher/agent?session=${story.sessionId}` : `/teacher/agent?story=${story.id}`)}
                      >
                        <Edit2 size={14} /> 编辑
                      </button>
                      {story.previewLink ? (
                        <button
                          className="t-btn t-btn-secondary"
                          style={{ padding: '4px 8px' }}
                          disabled={workingStoryId === story.id}
                          onClick={() => handlePreview(story)}
                        >
                          <Eye size={14} /> 预览
                        </button>
                      ) : null}
                      {story.publishedVersionCount ? (
                        <button
                          className="t-btn t-btn-secondary"
                          style={{ padding: '4px 8px' }}
                          disabled={workingStoryId === story.id}
                          onClick={() => handleOpenVersions(story)}
                        >
                          <History size={14} /> 版本历史
                        </button>
                      ) : null}
                      {story.status === 'published' ? (
                        <button
                          className="t-btn t-btn-secondary"
                          style={{ padding: '4px 8px' }}
                          disabled={workingStoryId === story.id}
                          onClick={() => handleArchive(story.id)}
                        >
                          <Archive size={14} /> {workingStoryId === story.id ? '处理中...' : '下架'}
                        </button>
                      ) : null}
                      {story.status === 'archived' ? (
                        <button
                          className="t-btn t-btn-primary"
                          style={{ padding: '4px 8px' }}
                          disabled={workingStoryId === story.id}
                          onClick={() => handleRestore(story.id)}
                        >
                          <Upload size={14} /> {workingStoryId === story.id ? '处理中...' : '重新上架'}
                        </button>
                      ) : null}
                      <button
                        className="t-btn t-btn-secondary"
                        style={{ padding: '4px 8px' }}
                        disabled={workingStoryId === story.id}
                        onClick={() => handleDuplicate(story.id)}
                      >
                        <Copy size={14} /> {workingStoryId === story.id ? '处理中...' : '复制为草稿'}
                      </button>
                      <button
                        className="t-btn t-btn-danger"
                        style={{ padding: '4px 8px' }}
                        disabled={workingStoryId === story.id}
                        onClick={() => handleDelete(story.id)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {versionModal.open ? (
        <div className="modal-overlay" onClick={() => setVersionModal({ open: false, loading: false, story: null, versions: [] })}>
          <div className="modal-box modal-box-versions" onClick={(event) => event.stopPropagation()}>
            <div className="story-versions-head">
              <div>
                <h2>版本历史</h2>
                <p>{versionModal.story?.title || ''}</p>
              </div>
              <button className="btn-secondary" onClick={() => setVersionModal({ open: false, loading: false, story: null, versions: [] })}>
                关闭
              </button>
            </div>

            {versionModal.loading ? <div className="t-empty">版本历史加载中...</div> : null}
            {!versionModal.loading && versionModal.error ? <div className="stories-tip">{versionModal.error}</div> : null}
            {!versionModal.loading && !versionModal.error ? (
              versionModal.versions.length ? (
                <div className="version-list">
                  {versionModal.versions.map((item) => (
                    <section key={item.publishedStoryId} className="version-card">
                      <div className="version-card-top">
                        <div className="version-title-group">
                          <strong>v{item.versionNumber}</strong>
                          <span className={`t-badge t-badge-${item.status === 'published' ? 'success' : item.status === 'archived' ? 'danger' : 'warning'}`}>
                            {item.status === 'published' ? '已发布' : item.status === 'archived' ? '已下架' : item.status}
                          </span>
                          <span className="t-badge t-badge-info">#{item.publishedStoryId}</span>
                        </div>
                        <button className="t-btn t-btn-secondary" style={{ padding: '4px 8px' }} onClick={() => handlePreviewVersion(versionModal.story, item.publishedStoryId)}>
                          <Eye size={14} /> 预览
                        </button>
                      </div>
                      <div className="version-meta">
                        <span>发布时间 {item.publishedAt ? new Date(item.publishedAt).toLocaleString('zh-CN') : '-'}</span>
                        <span>{item.activeClassroomCount} 个班级当前使用此版本</span>
                      </div>
                      <div className="version-targets">
                        {item.classroomTargets.length ? item.classroomTargets.map((target) => (
                          <div key={target.bindingId} className="version-target-row">
                            <div>
                              <strong>{target.classroomName}</strong>
                              <span>{target.classCode || '无班级码'}</span>
                            </div>
                            <span className={`t-badge t-badge-${target.status === 'active' ? 'success' : target.status === 'archived' ? 'warning' : 'info'}`}>
                              {target.status === 'active' ? '当前投放' : target.status === 'archived' ? '已替换' : target.status}
                            </span>
                          </div>
                        )) : <div className="t-empty version-empty">当前版本尚未投放到班级</div>}
                      </div>
                    </section>
                  ))}
                </div>
              ) : <div className="t-empty">该剧本还没有发布版本</div>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  )
}
