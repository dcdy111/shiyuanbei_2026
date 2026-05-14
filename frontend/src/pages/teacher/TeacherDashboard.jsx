import { useEffect, useMemo, useState } from 'react'
import { Activity, CalendarRange, Layers3, ShieldCheck, Users } from 'lucide-react'
import { api } from '../../services/api'
import { useAuth } from '../../services/AuthContext'
import {
  ControlField,
  ControlToolbar,
  DashboardHero,
  DonutGauge,
  DualAxisChart,
  MetricStrip,
  RankedBars,
  SegmentedTabs,
} from '../../components/analytics/AnalyticsWidgets'
import './TeacherDashboard.css'

function pickPrimaryClass(classes = []) {
  if (!classes.length) return null
  return [...classes].sort((a, b) => {
    const scoreA = (a.attemptCount || 0) * 1000 + (a.approvedStudentCount || a.studentCount || 0)
    const scoreB = (b.attemptCount || 0) * 1000 + (b.approvedStudentCount || b.studentCount || 0)
    if (scoreB !== scoreA) return scoreB - scoreA
    return (b.id || 0) - (a.id || 0)
  })[0]
}

export default function TeacherDashboard() {
  const { teacher } = useAuth()
  const [classes, setClasses] = useState([])
  const [selectedClass, setSelectedClass] = useState(null)
  const [classData, setClassData] = useState(null)
  const [overview, setOverview] = useState(null)
  const [range, setRange] = useState('7d')
  const [granularity, setGranularity] = useState('day')
  const [bootLoading, setBootLoading] = useState(true)
  const [classLoading, setClassLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setBootLoading(true)
    setError('')
    Promise.all([
      api.listAnalyticsClasses(),
      api.getAnalyticsOverview(range, granularity),
    ])
      .then(([items, overviewData]) => {
        setClasses(items)
        setOverview(overviewData)
        setSelectedClass((current) => {
          if (current && items.some((item) => item.id === current)) return current
          return pickPrimaryClass(items)?.id || null
        })
      })
      .catch((err) => {
        console.error(err)
        setClasses([])
        setOverview(null)
        setSelectedClass(null)
        setError(err.message || '首页统计加载失败')
      })
      .finally(() => setBootLoading(false))
  }, [range, granularity])

  useEffect(() => {
    if (!selectedClass) {
      setClassData(null)
      return
    }
    setClassLoading(true)
    api.getClassAnalytics(selectedClass, range, granularity)
      .then(setClassData)
      .catch((err) => {
        console.error(err)
        setClassData(null)
        setError(err.message || '班级统计加载失败')
      })
      .finally(() => setClassLoading(false))
  }, [selectedClass, range, granularity])

  const selectedClassItem = useMemo(() => classes.find((item) => item.id === selectedClass) || null, [classes, selectedClass])

  if (bootLoading) {
    return (
      <div className="t-state-card" role="status" aria-live="polite">
        <div className="t-state-spinner" aria-hidden="true" />
        <div className="t-state-copy">
          <strong>首页统计加载中</strong>
          <p>正在读取班级、学生和作答数据。</p>
        </div>
      </div>
    )
  }

  if (error && !selectedClassItem) {
    return (
      <div className="t-state-card t-state-card-error">
        <div className="t-state-copy">
          <strong>首页统计暂时打不开</strong>
          <p>{error}</p>
        </div>
      </div>
    )
  }

  if (!selectedClassItem) {
    return (
      <div className="t-state-card">
        <div className="t-state-copy">
          <strong>还没有可分析的班级</strong>
          <p>先到班级管理创建班级或导入学生，首页统计才会生成真实数据。</p>
        </div>
      </div>
    )
  }

  if (classLoading && !classData) {
    return (
      <div className="t-state-card" role="status" aria-live="polite">
        <div className="t-state-spinner" aria-hidden="true" />
        <div className="t-state-copy">
          <strong>班级统计加载中</strong>
          <p>正在计算当前班级的学生规模、作答次数和正确率。</p>
        </div>
      </div>
    )
  }

  return (
    <div className="dashboard-shell">
      <div className="t-page-header">
        <h1 className="t-page-title">首页统计</h1>
        <p className="t-page-sub">欢迎回来，{teacher?.name || '教师'}。首页统计与数据分析现在共用一套时间模型和控制带。</p>
      </div>

      <DashboardHero
        eyebrow="班级总览"
        title={`${selectedClassItem.name} 当前完成率 ${classData?.completionRate ?? 0}%`}
        meta={[
          selectedClassItem.classCode || '未配置班级码',
          `${selectedClassItem.storyCount || 0} 个投放剧本`,
          `${classData?.attemptCount || 0} 次累计尝试`,
        ]}
      >
        <ControlToolbar>
          <ControlField label="观察班级" wide>
            <select className="t-select" value={selectedClass || ''} onChange={(e) => setSelectedClass(Number(e.target.value))}>
              {classes.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </ControlField>
          <ControlField label="时间窗口">
            <SegmentedTabs
              value={range}
              onChange={setRange}
              options={[
                { label: '最近7天', value: '7d' },
                { label: '最近30天', value: '30d' },
              ]}
            />
          </ControlField>
          <ControlField label="聚合方式">
            <SegmentedTabs
              value={granularity}
              onChange={setGranularity}
              options={[
                { label: '按日', value: 'day' },
                { label: '按周', value: 'week' },
              ]}
            />
          </ControlField>
          <DonutGauge value={classData?.completionRate ?? 0} label={classLoading ? '刷新中' : '完成率'} hint="按当前班级学生参与情况计算" accent="#1f6fb2" />
        </ControlToolbar>
      </DashboardHero>

      {error ? (
        <div className="t-inline-notice" role="status">
          {error}
        </div>
      ) : null}

      <MetricStrip
        items={[
          { label: '学生总数', value: classData?.studentCount ?? 0, hint: '当前班级纳管学生' },
          { label: '尝试次数', value: classData?.attemptCount ?? 0, hint: `${granularity === 'week' ? '周聚合' : '日聚合'}窗口` },
          { label: '平均正确率', value: `${classData?.averageScienceCorrectRate ?? 0}%`, hint: '当前班级表现' },
          { label: '投放剧本', value: classData?.managementSummary?.publishedStoryCount ?? 0, hint: '班级已绑定剧本' },
        ]}
      />

      <div className="dashboard-grid dashboard-grid-primary">
        <div className="t-card dashboard-panel">
          <div className="dashboard-panel-head">
            <div>
              <span className="dashboard-kicker"><CalendarRange size={14} /> 运行趋势</span>
              <h3 className="t-card-title">尝试次数与正确率双轴趋势</h3>
            </div>
          </div>
          <DualAxisChart items={classData?.timeline || []} barKey="attemptCount" lineKey="averageCorrectRate" labelsKey="label" />
        </div>
        <div className="t-card dashboard-panel">
          <div className="dashboard-panel-head">
            <div>
              <span className="dashboard-kicker"><Activity size={14} /> 风险排行</span>
              <h3 className="t-card-title">班级失误节点热度</h3>
            </div>
          </div>
          <RankedBars
            items={classData?.failureNodes || []}
            getLabel={(item) => item.sceneTitle}
            getValue={(item) => item.count}
            suffix=" 次"
            tone="red"
            emptyText="暂无失败节点"
          />
        </div>
      </div>

      <div className="dashboard-grid dashboard-grid-secondary">
        <div className="t-card dashboard-panel">
          <div className="dashboard-panel-head">
            <div>
              <span className="dashboard-kicker"><Users size={14} /> 班级横向对比</span>
              <h3 className="t-card-title">班级正确率与学生规模</h3>
            </div>
          </div>
          <RankedBars
            items={overview?.classComparison || []}
            getLabel={(item) => `${item.name} · ${item.studentCount} 人`}
            getValue={(item) => item.averageCorrectRate}
            suffix="%"
            tone="green"
            emptyText="暂无班级对比数据"
          />
        </div>
        <div className="t-card dashboard-panel">
          <div className="dashboard-panel-head">
            <div>
              <span className="dashboard-kicker"><Layers3 size={14} /> 剧本投放</span>
              <h3 className="t-card-title">班级内剧本热度</h3>
            </div>
          </div>
          <RankedBars
            items={classData?.storyLinks || []}
            getLabel={(item) => `${item.title} · ${item.sceneCount || 0} 场景`}
            getValue={(item) => item.attemptCount}
            suffix=" 次"
            tone="blue"
            emptyText="暂无剧本互动"
          />
        </div>
      </div>

      <div className="dashboard-grid dashboard-grid-secondary">
        <div className="t-card dashboard-panel">
          <div className="dashboard-panel-head">
            <div>
              <span className="dashboard-kicker"><ShieldCheck size={14} /> 学生梯队</span>
              <h3 className="t-card-title">学生正确率排行</h3>
            </div>
          </div>
          <RankedBars
            items={classData?.studentAccuracy || []}
            getLabel={(item) => `${item.studentName}${item.studentNo ? ` · ${item.studentNo}` : ''}`}
            getValue={(item) => item.averageCorrectRate}
            suffix="%"
            tone="green"
            emptyText="暂无学生数据"
          />
        </div>
        <div className="t-card dashboard-panel">
          <div className="dashboard-panel-head">
            <div>
              <span className="dashboard-kicker"><Users size={14} /> 名册状态</span>
              <h3 className="t-card-title">通过 / 待审 / 拒绝</h3>
            </div>
          </div>
          <RankedBars
            items={classData?.rosterStatus || []}
            getLabel={(item) => item.label}
            getValue={(item) => item.count}
            suffix=" 人"
            tone="blue"
            emptyText="暂无名册数据"
          />
        </div>
      </div>
    </div>
  )
}
