import { Outlet, Navigate } from 'react-router-dom'
import { TeacherSidebar } from '../../components/Sidebar'
import { useAuth } from '../../services/AuthContext'
import './TeacherLayout.css'

export default function TeacherLayout() {
  const { teacher } = useAuth()
  if (!teacher) return <Navigate to="/" replace />

  return (
    <div className="teacher-layout">
      <TeacherSidebar />
      <main className="teacher-main">
        <Outlet />
      </main>
    </div>
  )
}
