import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { GraduationCap, Users, Shield, KeyRound, Orbit, Sparkles, ScrollText, Waypoints, BadgeCheck } from 'lucide-react'
import { api } from '../services/api'
import { useAuth } from '../services/AuthContext'
import './Home.css'

function TeacherLoginModal({ onClose }) {
  const [account, setAccount] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { loginTeacher } = useAuth()
  const navigate = useNavigate()
  const accountInputId = 'teacher-login-account'
  const passwordInputId = 'teacher-login-password'

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await api.loginTeacher({ account, password })
      if (res.teacher) {
        loginTeacher({
          account: res.teacher.account,
          name: res.teacher.name,
          id: res.teacher.id,
          title: res.teacher.title,
        })
        onClose()
        navigate('/teacher')
      } else {
        setError('账号或密码错误')
      }
    } catch (error) {
      setError(error.message || '登录失败，请检查账号密码')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="home-modal-overlay" onClick={onClose}>
      <div className="home-modal-box" onClick={e => e.stopPropagation()}>
        <div className="home-modal-panel">
          <div className="home-modal-aside">
            <span className="home-modal-kicker">教师端入口</span>
            <h2>登录教师端</h2>
            <p className="home-modal-desc">
              进入教学辅助智能系统，完成课堂内容编排、班级任务组织、学习过程追踪与结果分析。
            </p>
            <div className="home-modal-feature-list">
              <div className="home-modal-feature-item">
                <ScrollText size={18} />
                <span>教学脚本编排与任务发布</span>
              </div>
              <div className="home-modal-feature-item">
                <Waypoints size={18} />
                <span>班级组织、进度追踪与结果回看</span>
              </div>
              <div className="home-modal-feature-item">
                <BadgeCheck size={18} />
                <span>课堂数据沉淀与复盘分析</span>
              </div>
            </div>
          </div>

          <div className="home-modal-form-wrap">
            <form onSubmit={handleSubmit}>
              <div className="home-form-group">
                <label htmlFor={accountInputId}>账号</label>
                <input
                  id={accountInputId}
                  value={account}
                  onChange={e => setAccount(e.target.value)}
                  placeholder="请输入账号"
                  required
                />
              </div>
              <div className="home-form-group">
                <label htmlFor={passwordInputId}>密码</label>
                <input
                  id={passwordInputId}
                  type="password"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder="请输入密码"
                  required
                />
              </div>
              {error && <div className="home-form-error">{error}</div>}
              <button type="submit" className="home-btn-primary" disabled={loading}>
                <KeyRound size={16} />
                <span>{loading ? '登录中...' : '进入教师端'}</span>
              </button>
              <button type="button" className="home-btn-secondary" onClick={onClose}>关闭</button>
            </form>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function Home() {
  const [showTeacherLogin, setShowTeacherLogin] = useState(false)
  const { student } = useAuth()
  const navigate = useNavigate()

  const handleStudentEnter = () => {
    if (student) {
      navigate('/student')
    } else {
      navigate('/student/login')
    }
  }

  return (
    <div className="home-page">
      <div className="home-stars" />
      <div className="home-grid" />
      <div className="home-content">
        <div className="home-title-area">
          <span className="home-eyebrow">科研叙事学习平台</span>
          <div className="home-icon">
            <GraduationCap size={48} />
          </div>
          <h1>师元巨匠教学辅助智能系统</h1>
          <p className="home-subtitle">一曲东方红，万里家国情</p>
          <p className="home-desc">
            围绕课堂教学、学习任务与过程分析构建统一系统，让教师编排内容、学生完成学习、班级数据形成闭环。
          </p>
        </div>

        <div className="home-metrics">
          <div className="home-metric">
            <span>双端协同</span>
            <strong>教师管理 + 学生学习</strong>
          </div>
          <div className="home-metric">
            <span>学习路径</span>
            <strong>任务学习 · 判断作答 · 结果沉淀</strong>
          </div>
          <div className="home-metric">
            <span>课堂交付</span>
            <strong>班级组织、案例发布、反馈追踪一体化</strong>
          </div>
        </div>

        <div className="home-cards">
          <button className="home-card home-card-teacher" onClick={() => setShowTeacherLogin(true)}>
            <div className="home-card-icon">
              <Shield size={32} />
            </div>
            <h2>教师端</h2>
            <p>教学编排 · 剧本创作 · 班级管理 · 数据分析</p>
            <div className="home-card-points">
              <span><ScrollText size={14} /> 剧本编辑与发布</span>
              <span><Orbit size={14} /> 班级码与课堂组织</span>
              <span><Sparkles size={14} /> 数据回看与课堂复盘</span>
            </div>
            <span className="home-card-arrow">进入管理 &rarr;</span>
          </button>

          <button className="home-card home-card-student" onClick={handleStudentEnter}>
            <div className="home-card-icon">
              <Users size={32} />
            </div>
            <h2>学生端</h2>
            <p>任务学习 · 科学判断 · 精神图谱 · 资料查看</p>
            <div className="home-card-points">
              <span><Sparkles size={14} /> 情境化学习任务</span>
              <span><Waypoints size={14} /> 任务挑战与选择反馈</span>
              <span><BadgeCheck size={14} /> 个人成长结果留痕</span>
            </div>
            <span className="home-card-arrow">进入学习 &rarr;</span>
          </button>
        </div>

        <div className="home-footer">
          基于教材知识 · 融合科学家精神 · 面向真实课堂交付
        </div>
      </div>

      {showTeacherLogin && <TeacherLoginModal onClose={() => setShowTeacherLogin(false)} />}
    </div>
  )
}
