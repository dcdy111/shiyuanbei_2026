import { Outlet, Navigate } from 'react-router-dom'
import { StudentSidebar } from '../../components/Sidebar'
import FloatingAI from '../../components/FloatingAI'
import { useAuth } from '../../services/AuthContext'
import './StudentLayout.css'

export default function StudentLayout() {
  const { student } = useAuth()
  if (!student) return <Navigate to="/student/login" replace />

  return (
    <div className="student-layout">
      <StudentSidebar />
      <main className="student-main">
        <Outlet />
      </main>
      <FloatingAI />
    </div>
  )
}
