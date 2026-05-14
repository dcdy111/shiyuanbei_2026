/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useState } from 'react'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [teacher, setTeacher] = useState(() => {
    const saved = localStorage.getItem('teacher')
    return saved ? JSON.parse(saved) : null
  })
  const [student, setStudent] = useState(() => {
    const saved = localStorage.getItem('student')
    return saved ? JSON.parse(saved) : null
  })
  const [classroom, setClassroom] = useState(() => {
    const saved = localStorage.getItem('classroom')
    return saved ? JSON.parse(saved) : null
  })

  const loginTeacher = (data) => {
    setTeacher(data)
    localStorage.setItem('teacher', JSON.stringify(data))
  }

  const logoutTeacher = () => {
    setTeacher(null)
    localStorage.removeItem('teacher')
  }

  const joinClassroom = (data) => {
    setStudent(data.student)
    setClassroom(data.classroom)
    localStorage.setItem('student', JSON.stringify(data.student))
    localStorage.setItem('classroom', JSON.stringify(data.classroom))
  }

  const logoutStudent = () => {
    setStudent(null)
    setClassroom(null)
    localStorage.removeItem('student')
    localStorage.removeItem('classroom')
  }

  return (
    <AuthContext.Provider value={{
      teacher, loginTeacher, logoutTeacher,
      student, joinClassroom, logoutStudent,
      classroom, setClassroom,
    }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
