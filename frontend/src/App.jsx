import { Suspense, lazy } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider } from './services/AuthContext'
import './route-loading.css'

const Home = lazy(() => import('./pages/Home'))
const TeacherLayout = lazy(() => import('./pages/teacher/TeacherLayout'))
const TeacherDashboard = lazy(() => import('./pages/teacher/TeacherDashboard'))
const TeacherAgent = lazy(() => import('./pages/teacher/TeacherAgent'))
const TeacherStories = lazy(() => import('./pages/teacher/TeacherStories'))
const TeacherClasses = lazy(() => import('./pages/teacher/TeacherClasses'))
const TeacherAnalytics = lazy(() => import('./pages/teacher/TeacherAnalytics'))
const StudentLayout = lazy(() => import('./pages/student/StudentLayout'))
const StudentLogin = lazy(() => import('./pages/student/StudentLogin'))
const StudentHall = lazy(() => import('./pages/student/StudentHall'))
const StudentStory = lazy(() => import('./pages/student/StudentStory'))
const StudentChallenge = lazy(() => import('./pages/student/StudentChallenge'))
const StudentResult = lazy(() => import('./pages/student/StudentResult'))
const StudentArchive = lazy(() => import('./pages/student/StudentArchive'))
const StudentGallery = lazy(() => import('./pages/student/StudentGallery'))

function RouteLoading() {
  return (
    <div className="route-loading-screen" role="status" aria-live="polite" aria-label="页面加载中">
      <div className="route-loading-backdrop" />
      <div className="route-loading-panel">
        <div className="route-loading-badge">师元巨匠</div>
        <div className="route-loading-mark" aria-hidden="true">
          <span className="route-loading-orbit route-loading-orbit-outer" />
          <span className="route-loading-orbit route-loading-orbit-inner" />
          <span className="route-loading-core" />
        </div>
        <div className="route-loading-copy">
          <strong>正在进入教学辅助系统</strong>
          <p>页面与教学内容正在准备，请稍候片刻。</p>
        </div>
        <div className="route-loading-progress" aria-hidden="true">
          <span />
        </div>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<RouteLoading />}>
          <Routes>
            <Route path="/" element={<Home />} />

            <Route path="/teacher" element={<TeacherLayout />}>
              <Route index element={<TeacherDashboard />} />
              <Route path="agent" element={<TeacherAgent />} />
              <Route path="stories" element={<TeacherStories />} />
              <Route path="classes" element={<TeacherClasses />} />
              <Route path="analytics" element={<TeacherAnalytics />} />
            </Route>

            <Route path="/student" element={<StudentLayout />}>
              <Route index element={<StudentHall />} />
              <Route path="story/:id" element={<StudentStory />} />
              <Route path="published/:id" element={<StudentStory />} />
              <Route path="archive" element={<StudentArchive />} />
              <Route path="gallery" element={<StudentGallery />} />
            </Route>

            <Route path="/student/login" element={<StudentLogin />} />
            <Route path="/student/challenge/:id" element={<StudentChallenge />} />
            <Route path="/student/result/:id" element={<StudentResult />} />

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  )
}
