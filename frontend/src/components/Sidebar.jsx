import { NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../services/AuthContext'
import {
  LayoutDashboard, BookOpen, Users, BarChart2, LogOut,
  GraduationCap, Home as HomeIcon, Archive, Image
} from 'lucide-react'
import './Sidebar.css'

const teacherNav = [
  { to: '/teacher', label: '首页统计', icon: LayoutDashboard, end: true },
  { to: '/teacher/agent', label: '教学编排', icon: BookOpen },
  { to: '/teacher/stories', label: '我的剧本', icon: BookOpen },
  { to: '/teacher/classes', label: '班级管理', icon: Users },
  { to: '/teacher/analytics', label: '数据分析', icon: BarChart2 },
]

const studentNav = [
  { to: '/student', label: '学习任务', icon: HomeIcon, end: true },
  { to: '/student/archive', label: '知识资料', icon: Archive },
  { to: '/student/gallery', label: '我的图鉴', icon: Image },
]

export function TeacherSidebar() {
  const { logoutTeacher } = useAuth()
  const navigate = useNavigate()

  const handleLogout = () => {
    logoutTeacher()
    navigate('/')
  }

  return (
    <aside className="sidebar sidebar-teacher">
      <div className="sidebar-logo">
        <GraduationCap size={22} />
        <span>师元巨匠</span>
      </div>
      <nav className="sidebar-nav">
        {teacherNav.map(item => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) => `sidebar-item ${isActive ? 'active' : ''}`}
          >
            <item.icon size={18} />
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="sidebar-footer">
        <button className="sidebar-item sidebar-logout" onClick={handleLogout}>
          <LogOut size={18} />
          <span>退出登录</span>
        </button>
      </div>
    </aside>
  )
}

export function StudentSidebar() {
  const { classroom, logoutStudent } = useAuth()
  const navigate = useNavigate()

  const handleLogout = () => {
    logoutStudent()
    navigate('/')
  }

  return (
    <aside className="sidebar sidebar-student">
      <div className="sidebar-logo">
        <GraduationCap size={22} />
        <div className="sidebar-logo-text">
          <span className="sidebar-logo-title">师元巨匠</span>
          <span className="sidebar-logo-sub">{classroom?.name || '学生端'}</span>
        </div>
      </div>
      <nav className="sidebar-nav">
        {studentNav.map(item => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) => `sidebar-item ${isActive ? 'active' : ''}`}
          >
            <item.icon size={18} />
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="sidebar-footer">
        <button className="sidebar-item sidebar-logout" onClick={handleLogout}>
          <LogOut size={18} />
          <span>退出登录</span>
        </button>
      </div>
    </aside>
  )
}
