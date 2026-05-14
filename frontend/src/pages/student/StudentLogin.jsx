import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BadgeCheck, KeyRound, Orbit, Sparkles, Users } from 'lucide-react'
import { api } from '../../services/api'
import { useAuth } from '../../services/AuthContext'
import './StudentLogin.css'

export default function StudentLogin() {
  const [mode, setMode] = useState('register')
  const [name, setName] = useState('')
  const [studentNo, setStudentNo] = useState('')
  const [gender, setGender] = useState('')
  const [age, setAge] = useState('')
  const [classCode, setClassCode] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(false)
  const { joinClassroom } = useAuth()
  const navigate = useNavigate()

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setNotice('')
    setLoading(true)
    try {
      const res = await api.joinClassroom({
        mode,
        name: name.trim(),
        studentNo: studentNo.trim(),
        gender,
        age: age.trim(),
        classCode: classCode.trim().toUpperCase(),
      })
      if (res.requiresApproval) {
        setNotice(res.message || '注册申请已提交，请等待老师同意')
        if (mode === 'register') {
          setName('')
          setStudentNo('')
          setGender('')
          setAge('')
          setClassCode('')
        }
        return
      }
      joinClassroom(res)
      navigate('/student')
    } catch (err) {
      setError(err.message || '加入班级失败，请检查班级码是否正确')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="student-login-page">
      <div className="student-login-bg" />
      <div className="student-login-content">
        <div className="student-login-shell">
          <section className="student-login-intro">
            <span className="student-login-badge">学生端 · 班级入口</span>
            <div className="student-login-mark">
              <Users size={34} />
            </div>
            <div className="login-logo">
              <span>进入师元巨匠</span>
              <small>从班级入口进入学习空间，完成注册、加入与后续学习。</small>
            </div>

            <div className="student-login-feature-list">
              <div className="student-login-feature-item">
                <Sparkles size={18} />
                <div>
                  <strong>剧情式学习</strong>
                  <span>在教学情境中完成知识理解与价值判断。</span>
                </div>
              </div>
              <div className="student-login-feature-item">
                <Orbit size={18} />
                <div>
                  <strong>班级式组织</strong>
                  <span>通过班级码加入指定课堂，统一学习路径与发布内容。</span>
                </div>
              </div>
              <div className="student-login-feature-item">
                <BadgeCheck size={18} />
                <div>
                  <strong>结果可追踪</strong>
                  <span>挑战表现、结局图谱与个人档案会持续沉淀下来。</span>
                </div>
              </div>
            </div>

            <div className="student-login-guides">
              <div className="student-login-guide">
                <span>首次进入</span>
                <strong>姓名 + 学号 + 班级码</strong>
              </div>
              <div className="student-login-guide">
                <span>再次进入</span>
                <strong>学号 + 班级码</strong>
              </div>
            </div>
          </section>

          <section className="student-login-card">
            <div className="login-mode-switch" role="tablist" aria-label="登录模式切换">
              <button type="button" className={mode === 'register' ? 'active' : ''} onClick={() => setMode('register')}>
                首次注册
              </button>
              <button type="button" className={mode === 'join' ? 'active' : ''} onClick={() => setMode('join')}>
                已注册加入
              </button>
            </div>

            <div className="student-login-card-head">
              <h1>{mode === 'register' ? '创建你的班级身份' : '继续进入当前班级'}</h1>
              <p>
                {mode === 'register'
                  ? '填写基础身份信息后即可完成首次注册，并自动加入老师发布的班级空间。'
                  : '使用已登记的学号和班级码快速进入，继续当前学习任务。'}
              </p>
            </div>

            <form onSubmit={handleSubmit}>
              {mode === 'register' && (
                <div className="register-grid">
                  <div className="login-field">
                    <label>姓名</label>
                    <input
                      value={name}
                      onChange={e => setName(e.target.value)}
                      placeholder="请输入你的姓名"
                      required={mode === 'register'}
                    />
                  </div>
                  <div className="login-field">
                    <label>性别</label>
                    <select value={gender} onChange={e => setGender(e.target.value)}>
                      <option value="">请选择性别</option>
                      <option value="男">男</option>
                      <option value="女">女</option>
                    </select>
                  </div>
                  <div className="login-field">
                    <label>年龄</label>
                    <input
                      type="number"
                      min="1"
                      max="120"
                      value={age}
                      onChange={e => setAge(e.target.value)}
                      placeholder="请输入年龄"
                    />
                  </div>
                </div>
              )}

              <div className="login-field">
                <label>学号</label>
                <input
                  value={studentNo}
                  onChange={e => setStudentNo(e.target.value)}
                  placeholder="请输入学号（用于识别身份）"
                  required
                />
              </div>

              <div className="login-field">
                <label>班级码</label>
                <input
                  value={classCode}
                  onChange={e => setClassCode(e.target.value.toUpperCase())}
                  placeholder="请输入班级码（向老师索取）"
                  required
                  className="class-code-input"
                />
              </div>

              {error && <div className="login-error">{error}</div>}
              {notice && <div className="login-notice">{notice}</div>}

              <button type="submit" className="login-btn" disabled={loading}>
                <KeyRound size={16} />
                <span>{loading ? '加入中...' : '加入班级'}</span>
              </button>
            </form>

            <p className="login-tip">
              {mode === 'register' ? '首次使用请填写姓名、学号、性别、年龄和班级码提交申请，待老师同意后进入班级。' : '已被老师录用的同学可直接输入学号和班级码进入班级。'}
            </p>
          </section>
        </div>
      </div>
    </div>
  )
}
