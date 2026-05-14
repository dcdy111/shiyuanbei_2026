import { useEffect, useMemo, useState } from 'react'
import {
  BookOpen,
  Check,
  Copy,
  Eye,
  Pencil,
  Plus,
  RefreshCcw,
  Search,
  Trash2,
  UserPlus,
  Users,
  X,
} from 'lucide-react'
import { api } from '../../services/api'
import { useAuth } from '../../services/AuthContext'
import { getManagedClassrooms } from '../../services/classrooms'
import './TeacherClasses.css'

const defaultStudentForm = {
  name: '',
  studentNo: '',
  gender: '',
  age: '',
  status: 'approved',
}

const statusMeta = {
  pending: { label: '待审批', badge: 'warning' },
  approved: { label: '已录用', badge: 'success' },
  rejected: { label: '已拒绝', badge: 'danger' },
}

export default function TeacherClasses() {
  const [classes, setClasses] = useState([])
  const [stories, setStories] = useState([])
  const [activeClassId, setActiveClassId] = useState(null)
  const [students, setStudents] = useState([])
  const [loading, setLoading] = useState(true)
  const [studentsLoading, setStudentsLoading] = useState(false)
  const [classModal, setClassModal] = useState({ open: false, mode: 'create', id: null, name: '', classCode: '' })
  const [studentModal, setStudentModal] = useState({ open: false, mode: 'create', studentId: null, form: defaultStudentForm })
  const [publishModal, setPublishModal] = useState(null)
  const [keyword, setKeyword] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')

  const { teacher } = useAuth()

  const activeClass = useMemo(
    () => classes.find((item) => item.id === activeClassId) || null,
    [classes, activeClassId],
  )

  const filteredStudents = useMemo(() => {
    return students.filter((item) => {
      const matchesStatus = statusFilter === 'all' ? true : item.status === statusFilter
      const text = `${item.name} ${item.studentNo || ''} ${item.gender || ''}`.toLowerCase()
      const matchesKeyword = keyword.trim() ? text.includes(keyword.trim().toLowerCase()) : true
      return matchesStatus && matchesKeyword
    })
  }, [students, keyword, statusFilter])

  const counts = useMemo(() => {
    return students.reduce(
      (acc, item) => {
        acc.total += 1
        acc[item.status] += 1
        return acc
      },
      { total: 0, pending: 0, approved: 0, rejected: 0 },
    )
  }, [students])

  const loadStudents = async (classId, classList = classes) => {
    if (!classId) {
      setStudents([])
      return
    }
    setStudentsLoading(true)
    try {
      const rows = await api.getClassStudents(classId)
      setStudents(rows)
      const exists = classList.some((item) => item.id === classId)
      if (!exists && classList[0]) {
        setActiveClassId(classList[0].id)
      } else {
        setActiveClassId(classId)
      }
    } finally {
      setStudentsLoading(false)
    }
  }

  const loadAll = async (preferredClassId = activeClassId, { silent = false } = {}) => {
    if (!silent) {
      setLoading(true)
    }
    try {
      const [cls, sto] = await Promise.all([api.listClasses(), api.listStories()])
      const normalized = getManagedClassrooms(cls)
      setClasses(normalized)
      setStories(sto)
      const nextClassId = preferredClassId && normalized.some((item) => item.id === preferredClassId)
        ? preferredClassId
        : normalized[0]?.id ?? null
      setActiveClassId(nextClassId)
      if (nextClassId) {
        const rows = await api.getClassStudents(nextClassId)
        setStudents(rows)
      } else {
        setStudents([])
      }
    } catch (error) {
      alert(error.message || '加载班级失败')
    } finally {
      if (!silent) {
        setLoading(false)
      }
      setStudentsLoading(false)
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  const openCreateClass = () => {
    setClassModal({ open: true, mode: 'create', id: null, name: '', classCode: '' })
  }

  const openEditClass = (item) => {
    setClassModal({ open: true, mode: 'edit', id: item.id, name: item.name, classCode: item.classCode })
  }

  const submitClass = async () => {
    const payload = {
      name: classModal.name.trim(),
      classCode: classModal.classCode.trim().toUpperCase(),
      teacher_id: teacher?.id,
    }
    if (!payload.name) {
      alert('请输入班级名称')
      return
    }
    try {
      if (classModal.mode === 'create') {
        const result = await api.createClassroom(payload)
        setClassModal({ open: false, mode: 'create', id: null, name: '', classCode: '' })
        await loadAll(result.classroom?.id, { silent: true })
      } else {
        await api.updateClassroom(classModal.id, payload)
        setClassModal({ open: false, mode: 'create', id: null, name: '', classCode: '' })
        await loadAll(classModal.id, { silent: true })
      }
    } catch (error) {
      alert(error.message || '保存班级失败')
    }
  }

  const handleDeleteClass = async (item) => {
    if (!window.confirm(`确认删除班级“${item.name}”吗？`)) return
    try {
      await api.deleteClassroom(item.id)
      const nextClassId = item.id === activeClassId ? null : activeClassId
      await loadAll(nextClassId, { silent: true })
    } catch (error) {
      alert(error.message || '删除班级失败')
    }
  }

  const handleCopyCode = (code) => {
    navigator.clipboard.writeText(code)
    alert(`班级码 ${code} 已复制`)
  }

  const handlePublish = async (storyId, classroomId) => {
    try {
      const result = await api.publishStory(storyId, [classroomId])
      setPublishModal(null)
      alert(result.message || '发布成功')
      await loadAll(classroomId, { silent: true })
    } catch (error) {
      alert(error.message || '发布失败')
    }
  }

  const openCreateStudent = () => {
    if (!activeClass) return
    setStudentModal({
      open: true,
      mode: 'create',
      studentId: null,
      form: { ...defaultStudentForm, status: 'approved' },
    })
  }

  const openEditStudent = (student) => {
    setStudentModal({
      open: true,
      mode: 'edit',
      studentId: student.id,
      form: {
        name: student.name || '',
        studentNo: student.studentNo || '',
        gender: student.gender || '',
        age: student.age ?? '',
        status: student.status || 'approved',
      },
    })
  }

  const submitStudent = async () => {
    if (!activeClass) return
    const payload = {
      ...studentModal.form,
      age: studentModal.form.age === '' ? '' : Number(studentModal.form.age),
    }
    try {
      if (studentModal.mode === 'create') {
        await api.createClassStudent(activeClass.id, payload)
      } else {
        await api.updateClassStudent(activeClass.id, studentModal.studentId, payload)
      }
      setStudentModal({ open: false, mode: 'create', studentId: null, form: defaultStudentForm })
      await loadAll(activeClass.id, { silent: true })
    } catch (error) {
      alert(error.message || '保存学生失败')
    }
  }

  const handleDeleteStudent = async (student) => {
    if (!activeClass || !window.confirm(`确认删除学生“${student.name}”吗？`)) return
    try {
      await api.deleteClassStudent(activeClass.id, student.id)
      await loadAll(activeClass.id, { silent: true })
    } catch (error) {
      alert(error.message || '删除学生失败')
    }
  }

  const handleAudit = async (student, action) => {
    if (!activeClass) return
    try {
      if (action === 'approve') {
        await api.approveClassStudent(activeClass.id, student.id)
      } else {
        await api.rejectClassStudent(activeClass.id, student.id)
      }
      await loadAll(activeClass.id, { silent: true })
    } catch (error) {
      alert(error.message || '处理申请失败')
    }
  }

  if (loading) return <div className="t-loading">加载中...</div>

  return (
    <div className="classes-page">
      <div className="t-page-header classes-page-header">
        <div>
          <h1 className="t-page-title">班级管理</h1>
        </div>
        <div className="classes-page-actions">
          <button className="t-btn t-btn-secondary" onClick={() => loadAll()}>
            <RefreshCcw size={15} />
            刷新
          </button>
          <button className="t-btn t-btn-primary" onClick={openCreateClass}>
            <Plus size={16} />
            创建班级
          </button>
        </div>
      </div>

      <div className="classes-layout">
        <section className="classes-sidebar">
          <div className="classes-grid">
            {classes.length === 0 ? (
              <div className="t-empty t-card">暂无班级</div>
            ) : classes.map((cls) => (
              <div
                key={cls.id}
                className={`class-card t-card ${activeClassId === cls.id ? 'active' : ''}`}
                onClick={() => loadStudents(cls.id, classes)}
              >
                <div className="class-card-header">
                  <div className="class-card-title">
                    <Users size={18} color="#3182ce" />
                    <strong>{cls.name}</strong>
                  </div>
                  <span className="t-badge t-badge-info">{cls.studentCount} 人</span>
                </div>

                <div className="class-card-code">
                  <span>班级码：</span>
                  <code>{cls.classCode}</code>
                  <button
                    className="copy-btn"
                    onClick={(event) => {
                      event.stopPropagation()
                      handleCopyCode(cls.classCode)
                    }}
                  >
                    <Copy size={14} />
                  </button>
                </div>

                <div className="class-card-actions">
                  <button
                    className="t-btn t-btn-secondary"
                    onClick={(event) => {
                      event.stopPropagation()
                      loadStudents(cls.id, classes)
                    }}
                  >
                    <Eye size={14} />
                    查看学生
                  </button>
                  <button
                    className="t-btn t-btn-secondary"
                    onClick={(event) => {
                      event.stopPropagation()
                      openEditClass(cls)
                    }}
                  >
                    <Pencil size={14} />
                    编辑
                  </button>
                </div>

                <div className="class-card-actions">
                  <button
                    className="t-btn t-btn-primary"
                    onClick={(event) => {
                      event.stopPropagation()
                      setPublishModal({ classId: cls.id })
                    }}
                  >
                    <BookOpen size={14} />
                    发布剧本
                  </button>
                  <button
                    className="t-btn t-btn-danger"
                    onClick={(event) => {
                      event.stopPropagation()
                      handleDeleteClass(cls)
                    }}
                  >
                    <Trash2 size={14} />
                    删除
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="students-workspace">
          {!activeClass ? (
            <div className="t-card student-empty-card">
              <div className="t-empty">请先选择或创建一个班级</div>
            </div>
          ) : (
            <>
              <div className="students-head t-card">
                <div>
                  <div className="students-head-title">
                    <h2>{activeClass.name}</h2>
                    <span className="t-badge t-badge-info">班级码 {activeClass.classCode}</span>
                  </div>
                </div>
                <div className="students-head-actions">
                  <button className="t-btn t-btn-secondary" onClick={() => openEditClass(activeClass)}>
                    <Pencil size={14} />
                    编辑班级
                  </button>
                  <button className="t-btn t-btn-primary" onClick={openCreateStudent}>
                    <UserPlus size={15} />
                    新增学生
                  </button>
                </div>
              </div>

              <div className="students-stats">
                <div className="t-stat-card">
                  <div className="t-stat-label">学生总数</div>
                  <div className="t-stat-value">{counts.total}</div>
                </div>
                <div className="t-stat-card">
                  <div className="t-stat-label">待审批</div>
                  <div className="t-stat-value">{counts.pending}</div>
                </div>
                <div className="t-stat-card">
                  <div className="t-stat-label">已录用</div>
                  <div className="t-stat-value">{counts.approved}</div>
                </div>
                <div className="t-stat-card">
                  <div className="t-stat-label">已拒绝</div>
                  <div className="t-stat-value">{counts.rejected}</div>
                </div>
              </div>

              <div className="t-card">
                <div className="student-toolbar">
                  <div className="student-search">
                    <Search size={16} />
                    <input
                      value={keyword}
                      onChange={(event) => setKeyword(event.target.value)}
                      placeholder="按姓名、学号、性别搜索"
                    />
                  </div>

                  <div className="student-filters">
                    {['all', 'pending', 'approved', 'rejected'].map((item) => (
                      <button
                        key={item}
                        className={`student-filter-chip ${statusFilter === item ? 'active' : ''}`}
                        onClick={() => setStatusFilter(item)}
                      >
                        {item === 'all' ? '全部' : statusMeta[item].label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="student-table-wrap">
                  <table className="t-table student-table">
                    <thead>
                      <tr>
                        <th>学号</th>
                        <th>姓名</th>
                        <th>性别</th>
                        <th>年龄</th>
                        <th>加入方式</th>
                        <th>状态</th>
                        <th>操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredStudents.map((item) => (
                        <tr key={item.id}>
                          <td>{item.studentNo || '-'}</td>
                          <td>{item.name}</td>
                          <td>{item.gender || '-'}</td>
                          <td>{item.age ?? '-'}</td>
                          <td>{item.joinSource === 'teacher_added' ? '教师添加' : '学生申请'}</td>
                          <td>
                            <span className={`t-badge t-badge-${statusMeta[item.status]?.badge || 'info'}`}>
                              {statusMeta[item.status]?.label || item.status}
                            </span>
                          </td>
                          <td>
                            <div className="student-row-actions">
                              {item.status === 'pending' && (
                                <>
                                  <button className="t-btn t-btn-primary" onClick={() => handleAudit(item, 'approve')}>
                                    <Check size={14} />
                                    同意
                                  </button>
                                  <button className="t-btn t-btn-danger" onClick={() => handleAudit(item, 'reject')}>
                                    <X size={14} />
                                    拒绝
                                  </button>
                                </>
                              )}
                              <button className="t-btn t-btn-secondary" onClick={() => openEditStudent(item)}>
                                <Pencil size={14} />
                                编辑
                              </button>
                              <button className="t-btn t-btn-danger" onClick={() => handleDeleteStudent(item)}>
                                <Trash2 size={14} />
                                删除
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                  {!studentsLoading && filteredStudents.length === 0 && (
                    <div className="t-empty student-table-empty">当前筛选条件下暂无学生</div>
                  )}
                  {studentsLoading && <div className="t-empty student-table-empty">学生列表加载中...</div>}
                </div>
              </div>
            </>
          )}
        </section>
      </div>

      {classModal.open && (
        <div className="modal-overlay" onClick={() => setClassModal({ open: false, mode: 'create', id: null, name: '', classCode: '' })}>
          <div className="modal-box" onClick={(event) => event.stopPropagation()}>
            <h2>{classModal.mode === 'create' ? '创建班级' : '编辑班级'}</h2>
            <div className="modal-form-grid">
              <div className="modal-field">
                <label>班级名称</label>
                <input
                  className="t-input"
                  value={classModal.name}
                  onChange={(event) => setClassModal((prev) => ({ ...prev, name: event.target.value }))}
                  placeholder="例如：高二（3）班"
                />
              </div>
              <div className="modal-field">
                <label>班级码</label>
                <input
                  className="t-input"
                  value={classModal.classCode}
                  onChange={(event) => setClassModal((prev) => ({ ...prev, classCode: event.target.value.toUpperCase() }))}
                  placeholder="留空则自动生成"
                />
              </div>
            </div>
            <div className="modal-actions">
              <button className="t-btn t-btn-secondary" onClick={() => setClassModal({ open: false, mode: 'create', id: null, name: '', classCode: '' })}>取消</button>
              <button className="t-btn t-btn-primary" onClick={submitClass}>保存班级</button>
            </div>
          </div>
        </div>
      )}

      {studentModal.open && activeClass && (
        <div className="modal-overlay" onClick={() => setStudentModal({ open: false, mode: 'create', studentId: null, form: defaultStudentForm })}>
          <div className="modal-box modal-box-wide" onClick={(event) => event.stopPropagation()}>
            <h2>{studentModal.mode === 'create' ? `新增学生 - ${activeClass.name}` : '编辑学生信息'}</h2>
            <div className="modal-form-grid modal-form-grid-student">
              <div className="modal-field">
                <label>学号</label>
                <input
                  className="t-input"
                  value={studentModal.form.studentNo}
                  onChange={(event) => setStudentModal((prev) => ({ ...prev, form: { ...prev.form, studentNo: event.target.value } }))}
                  placeholder="请输入学号"
                />
              </div>
              <div className="modal-field">
                <label>姓名</label>
                <input
                  className="t-input"
                  value={studentModal.form.name}
                  onChange={(event) => setStudentModal((prev) => ({ ...prev, form: { ...prev.form, name: event.target.value } }))}
                  placeholder="请输入姓名"
                />
              </div>
              <div className="modal-field">
                <label>性别</label>
                <select
                  className="t-input"
                  value={studentModal.form.gender}
                  onChange={(event) => setStudentModal((prev) => ({ ...prev, form: { ...prev.form, gender: event.target.value } }))}
                >
                  <option value="">未填写</option>
                  <option value="男">男</option>
                  <option value="女">女</option>
                </select>
              </div>
              <div className="modal-field">
                <label>年龄</label>
                <input
                  className="t-input"
                  type="number"
                  min="1"
                  max="120"
                  value={studentModal.form.age}
                  onChange={(event) => setStudentModal((prev) => ({ ...prev, form: { ...prev.form, age: event.target.value } }))}
                  placeholder="请输入年龄"
                />
              </div>
              <div className="modal-field">
                <label>状态</label>
                <select
                  className="t-input"
                  value={studentModal.form.status}
                  onChange={(event) => setStudentModal((prev) => ({ ...prev, form: { ...prev.form, status: event.target.value } }))}
                >
                  <option value="approved">已录用</option>
                  <option value="pending">待审批</option>
                  <option value="rejected">已拒绝</option>
                </select>
              </div>
            </div>
            <div className="modal-actions">
              <button className="t-btn t-btn-secondary" onClick={() => setStudentModal({ open: false, mode: 'create', studentId: null, form: defaultStudentForm })}>取消</button>
              <button className="t-btn t-btn-primary" onClick={submitStudent}>保存学生</button>
            </div>
          </div>
        </div>
      )}

      {publishModal && (
        <div className="modal-overlay" onClick={() => setPublishModal(null)}>
          <div className="modal-box" style={{ maxWidth: 520 }} onClick={(event) => event.stopPropagation()}>
            <h2>发布剧本到班级</h2>
            <div className="publish-list">
              {stories.filter((item) => item.status === 'published').length === 0 ? (
                <div className="t-empty">暂无可发布剧本</div>
              ) : stories.filter((item) => item.status === 'published').map((item) => (
                <button key={item.id} className="publish-item" onClick={() => handlePublish(item.id, publishModal.classId)}>
                  <BookOpen size={16} />
                  <span>{item.title}</span>
                  {item.latestVersionNumber ? <span className="t-badge t-badge-warning">v{item.latestVersionNumber}</span> : null}
                  <span className="t-badge t-badge-info">{item.textbookVersion || '通用'}</span>
                </button>
              ))}
            </div>
            <button className="btn-secondary" style={{ marginTop: 16, width: '100%' }} onClick={() => setPublishModal(null)}>关闭</button>
          </div>
        </div>
      )}
    </div>
  )
}
