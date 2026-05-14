import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, BarChart3, CalendarRange, Clock3, GitCompareArrows, Layers3, Users } from 'lucide-react'
import RadarChart from '../../components/RadarChart'
import { api } from '../../services/api'
import {
  ActivityFeed,
  ControlField,
  ControlToolbar,
  DashboardHero,
  DualAxisChart,
  MetricStrip,
  PhaseHeatmap,
  RankedBars,
  SegmentedTabs,
} from '../../components/analytics/AnalyticsWidgets'
import './TeacherAnalytics.css'

function pickPrimaryClass(classes = []) {
  if (!classes.length) return null
  return [...classes].sort((a, b) => {
    const scoreA = (a.attemptCount || 0) * 1000 + (a.approvedStudentCount || a.studentCount || 0)
    const scoreB = (b.attemptCount || 0) * 1000 + (b.approvedStudentCount || b.studentCount || 0)
    if (scoreB !== scoreA) return scoreB - scoreA
    return (b.id || 0) - (a.id || 0)
  })[0]
}

function pickPrimaryStory(stories = []) {
  if (!stories.length) return null
  return [...stories].sort((a, b) => {
    const scoreA = (a.attemptCount || 0) * 1000 + (a.publishedCount || 0)
    const scoreB = (b.attemptCount || 0) * 1000 + (b.publishedCount || 0)
    if (scoreB !== scoreA) return scoreB - scoreA
    return String(b.updatedAt || '').localeCompare(String(a.updatedAt || ''))
  })[0]
}

export default function TeacherAnalytics() {
  const [classes, setClasses] = useState([])
  const [stories, setStories] = useState([])
  const [selectedClass, setSelectedClass] = useState(null)
  const [selectedStory, setSelectedStory] = useState(null)
  const [classData, setClassData] = useState(null)
  const [storyData, setStoryData] = useState(null)
  const [overview, setOverview] = useState(null)
  const [range, setRange] = useState('7d')
  const [granularity, setGranularity] = useState('day')
  const [compareMode, setCompareMode] = useState('class')
  const [bootLoading, setBootLoading] = useState(true)
  const [storyLoading, setStoryLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setBootLoading(true)
    setError('')
    Promise.all([api.listAnalyticsClasses(), api.getAnalyticsOverview(range, granularity)])
      .then(([classRows, overviewData]) => {
        setClasses(classRows)
        setOverview(overviewData)
        setSelectedClass((current) => {
          if (current && classRows.some((item) => item.id === current)) return current
          return pickPrimaryClass(classRows)?.id || null
        })
      })
      .catch((err) => {
        console.error(err)
        setClasses([])
        setStories([])
        setOverview(null)
        setSelectedClass(null)
        setSelectedStory(null)
        setError(err.message || '数据分析加载失败')
      })
      .finally(() => setBootLoading(false))
  }, [range, granularity])

  useEffect(() => {
    if (!selectedClass) return
    api.getClassAnalytics(selectedClass, range, granularity).then(setClassData).catch((err) => {
      console.error(err)
      setClassData(null)
      setError(err.message || '班级分析加载失败')
    })
  }, [selectedClass, range, granularity])

  useEffect(() => {
    if (!selectedClass) {
      setStories([])
      setSelectedStory(null)
      setStoryData(null)
      return
    }
    setStories([])
    setSelectedStory(null)
    setStoryData(null)
    setStoryLoading(true)
    api.getAnalyticsClassStories(selectedClass)
      .then((rows) => {
        setStories(rows)
        setSelectedStory((current) => {
          if (current && rows.some((item) => item.draftId === current)) return current
          return pickPrimaryStory(rows)?.draftId || null
        })
      })
      .catch((err) => {
        console.error(err)
        setStories([])
        setSelectedStory(null)
        setError(err.message || '班级剧本加载失败')
      })
      .finally(() => setStoryLoading(false))
  }, [selectedClass])

  useEffect(() => {
    if (!selectedStory) {
      setStoryData(null)
      return
    }
    api.getDraftAnalyticsWithRange(selectedStory, selectedClass, range, granularity).then(setStoryData).catch((err) => {
      console.error(err)
      setStoryData(null)
      setError(err.message || '剧本分析加载失败')
    })
  }, [selectedClass, selectedStory, range, granularity])

  const selectedClassItem = useMemo(() => classes.find((item) => item.id === selectedClass) || null, [classes, selectedClass])
  const selectedStoryItem = useMemo(() => stories.find((item) => item.draftId === selectedStory) || null, [stories, selectedStory])
  const trendItems = storyData?.timeline || []

  const compareItems = useMemo(() => {
    if (compareMode === 'story') return overview?.storyComparison || []
    if (compareMode === 'student') return classData?.studentAccuracy || []
    return overview?.classComparison || []
  }, [compareMode, overview, classData])

  if (bootLoading) {
    return (
      <div className="t-state-card" role="status" aria-live="polite">
        <div className="t-state-spinner" aria-hidden="true" />
        <div className="t-state-copy">
          <strong>数据分析加载中</strong>
          <p>正在汇总班级、剧本和作答表现。</p>
        </div>
      </div>
    )
  }

  if (error && !selectedClassItem) {
    return (
      <div className="t-state-card t-state-card-error">
        <div className="t-state-copy">
          <strong>数据分析暂时打不开</strong>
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
          <p>先创建班级并投放剧本，分析台才会显示真实统计。</p>
        </div>
      </div>
    )
  }

  return (
    <div className="analytics-shell">
      <div className="t-page-header">
        <h1 className="t-page-title">数据分析</h1>
        <p className="t-page-sub">运行趋势层、场景诊断层、对比决策层共用一套真实数据模型。这里不再是零散卡片，而是一个完整的分析台。</p>
      </div>

      <DashboardHero
        eyebrow="三层分析台"
        title={selectedStoryItem?.title || '请选择剧本进入分析'}
        meta={[
          selectedClassItem?.name || '未选择班级',
          `${storyData?.managementSummary?.sceneCount || 0} 个场景`,
          `${storyData?.managementSummary?.publishedCount || 0} 个发布版本`,
          `${storyData?.managementSummary?.publishClassCount || 0} 个投放班级`,
        ]}
      >
        <ControlToolbar>
          <ControlField label="班级" wide>
            <select className="t-select" value={selectedClass || ''} onChange={(e) => setSelectedClass(Number(e.target.value))}>
              {classes.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </ControlField>
          <ControlField label="剧本" wide>
            <select className="t-select" value={selectedStory || ''} onChange={(e) => setSelectedStory(Number(e.target.value))} disabled={storyLoading || stories.length === 0}>
              {stories.length
                ? stories.map((item) => <option key={item.draftId} value={item.draftId}>{item.versionNumber ? `${item.title} · v${item.versionNumber}` : item.title}</option>)
                : <option value="">{storyLoading ? '剧本加载中...' : '当前班级暂无已投放剧本'}</option>}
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
        </ControlToolbar>
      </DashboardHero>

      {error ? (
        <div className="t-inline-notice" role="status">
          {error}
        </div>
      ) : null}

      <MetricStrip
        items={[
          { label: '班级学生数', value: classData?.studentCount ?? 0, hint: `已通过 ${classData?.managementSummary?.approvedStudentCount ?? 0}` },
          { label: '剧本尝试次数', value: storyData?.attemptCount ?? 0, hint: `当前${granularity === 'week' ? '周聚合' : '日聚合'}窗口` },
          { label: '平均正确率', value: `${storyData?.averageScienceCorrectRate ?? 0}%`, hint: `峰值时段 ${storyData?.diagnosticSummary?.peakTime || '暂无'}` },
          { label: '高风险场景', value: storyData?.diagnosticSummary?.worstScene || '暂无', hint: `错误率 ${storyData?.diagnosticSummary?.worstSceneRate ?? 0}%` },
        ]}
      />

      <section className="analytics-section">
        <div className="analytics-section-head">
          <div>
            <span className="analytics-kicker"><BarChart3 size={14} /> 运行趋势层</span>
            <h3 className="t-card-title">尝试次数与正确率双轴趋势</h3>
          </div>
        </div>
        <div className="analytics-grid analytics-grid-primary">
          <div className="t-card analytics-panel">
            <DualAxisChart items={trendItems} barKey="attemptCount" lineKey="averageCorrectRate" labelsKey="label" />
          </div>
          <div className="t-card analytics-panel">
            <RankedBars
              items={trendItems}
              getLabel={(item) => item.label}
              getValue={(item) => item.attemptCount}
              suffix=" 次"
              tone="blue"
              emptyText="暂无趋势数据"
            />
          </div>
        </div>
      </section>

      <section className="analytics-section">
        <div className="analytics-section-head">
          <div>
            <span className="analytics-kicker"><AlertTriangle size={14} /> 场景诊断层</span>
            <h3 className="t-card-title">学生卡在哪一段，为什么卡</h3>
          </div>
        </div>
        <div className="analytics-grid analytics-grid-primary">
          <div className="t-card analytics-panel">
            <div className="analytics-panel-head">
              <div>
                <span className="analytics-kicker"><Layers3 size={14} /> 分层热力图</span>
                <h3 className="t-card-title">按剧情阶段 / 场景阶段的失误热度</h3>
              </div>
            </div>
            <PhaseHeatmap phases={storyData?.phaseHeatmap || []} scenes={storyData?.sceneDiagnostics || []} />
          </div>
          <div className="t-card analytics-panel">
            <div className="analytics-panel-head">
              <div>
                <span className="analytics-kicker"><Clock3 size={14} /> 误差线索</span>
                <h3 className="t-card-title">错误选项、时段与精神波动</h3>
              </div>
            </div>
            <RankedBars
              items={storyData?.topWrongOptions || []}
              getLabel={(item) => `${item.sceneTitle} · ${item.optionLabel}`}
              getValue={(item) => item.count}
              suffix=" 次"
              tone="red"
              emptyText="暂无错误选项数据"
            />
            <div style={{ marginTop: 18 }}>
              <RankedBars
                items={storyData?.errorTimeBuckets || []}
                getLabel={(item) => item.label}
                getValue={(item) => item.count}
                suffix=" 次"
                tone="blue"
                emptyText="暂无时段数据"
              />
            </div>
          </div>
        </div>
        <div className="analytics-grid analytics-grid-secondary">
          <div className="t-card analytics-panel">
            <div className="analytics-panel-head">
              <div>
                <span className="analytics-kicker"><Users size={14} /> 精神维度波动</span>
                <h3 className="t-card-title">当前剧本整体精神偏移</h3>
              </div>
            </div>
            <div className="t-chart-center">
              <RadarChart scores={storyData?.spiritDrift?.total || {}} size={280} animated={true} />
            </div>
          </div>
          <div className="t-card analytics-panel">
            <div className="analytics-panel-head">
              <div>
                <span className="analytics-kicker"><Layers3 size={14} /> 分幕波动</span>
                <h3 className="t-card-title">按剧情阶段汇总的精神变化</h3>
              </div>
            </div>
            <RankedBars
              items={storyData?.spiritDrift?.byPhase || []}
              getLabel={(item) => item.phase}
              getValue={(item) => ['爱国', '创新', '求实', '奉献', '协同', '育人'].reduce((sum, key) => sum + Math.abs(Number(item[key] || 0)), 0)}
              suffix=""
              tone="green"
              emptyText="暂无精神波动数据"
            />
          </div>
        </div>
      </section>

      <section className="analytics-section">
        <div className="analytics-section-head">
          <div>
            <span className="analytics-kicker"><GitCompareArrows size={14} /> 对比决策层</span>
            <h3 className="t-card-title">班级、剧本、学生梯队统一切换</h3>
          </div>
          <SegmentedTabs
            value={compareMode}
            onChange={setCompareMode}
            options={[
              { label: '班级对比', value: 'class' },
              { label: '剧本对比', value: 'story' },
              { label: '学生梯队', value: 'student' },
            ]}
          />
        </div>
        <div className="analytics-grid analytics-grid-primary">
          <div className="t-card analytics-panel">
            <RankedBars
              items={compareItems}
              getLabel={(item) => {
                if (compareMode === 'story') return `${item.title} · ${item.publishClassCount || 0} 班`
                if (compareMode === 'student') return `${item.studentName}${item.studentNo ? ` · ${item.studentNo}` : ''}`
                return `${item.name} · 剧本 ${item.storyCount || 0}`
              }}
              getValue={(item) => {
                if (compareMode === 'story') return item.attemptCount || item.publishClassCount || 0
                if (compareMode === 'student') return item.averageCorrectRate || 0
                return item.averageCorrectRate || item.studentCount || 0
              }}
              suffix={compareMode === 'student' || compareMode === 'class' ? '%' : ' 次'}
              tone={compareMode === 'student' ? 'green' : 'blue'}
              emptyText="暂无对比数据"
            />
          </div>
          <div className="t-card analytics-panel">
            <ActivityFeed items={compareMode === 'story' ? storyData?.recentActivities || [] : classData?.recentActivities || []} />
          </div>
        </div>
      </section>
    </div>
  )
}
