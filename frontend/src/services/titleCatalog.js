export const TITLE_SLOTS = [
  {
    key: 'perfect_patriot_dedication',
    scienceRule: '3/3',
    spiritRule: ['爱国', '奉献'],
    title: '星火擎旗者',
    epilogue: '你把判断、担当与行动拧成了一股绳，在关键节点上稳稳扛起了使命。',
    summary: '科学判断满分，精神高点落在爱国与奉献。',
  },
  {
    key: 'perfect_innovation_collaboration',
    scienceRule: '3/3',
    spiritRule: ['创新', '协同'],
    title: '轨道开拓者',
    epilogue: '你既敢提出新方案，也能把团队真正组织起来，把复杂任务一步步推到终点。',
    summary: '科学判断满分，精神高点落在创新与协同。',
  },
  {
    key: 'perfect_truth_teaching',
    scienceRule: '3/3',
    spiritRule: ['求实', '育人'],
    title: '求实引航者',
    epilogue: '你尊重证据、尊重规律，也愿意把理解传递给同伴，让探索更扎实地发生。',
    summary: '科学判断满分，精神高点落在求实与育人。',
  },
  {
    key: 'good_patriot_truth',
    scienceRule: '2/3',
    spiritRule: ['爱国', '求实'],
    title: '问天求索者',
    epilogue: '你在修正里继续前进，没有被一时偏差带走方向，反而更靠近真正的答案。',
    summary: '科学判断接近满分，精神高点落在爱国与求实。',
  },
  {
    key: 'good_collaboration_teaching',
    scienceRule: '2/3',
    spiritRule: ['协同', '育人'],
    title: '共研引路人',
    epilogue: '你擅长连接同伴、分享理解，让一次次判断不只属于自己，也属于整个团队。',
    summary: '科学判断接近满分，精神高点落在协同与育人。',
  },
  {
    key: 'resilient_guardian',
    scienceRule: '1/3 或 0/3',
    spiritRule: [],
    title: '韧性守望者',
    epilogue: '结果不是终点。你保住了继续追问、继续修正的勇气，这正是探索者最难得的品质。',
    summary: '仍在摸索阶段，但保持了继续探索的韧性。',
  },
]

export function normalizeTitleCatalog(catalog = []) {
  const slotMap = new Map(TITLE_SLOTS.map((item) => [item.key, { ...item }]))
  ;(catalog || []).forEach((item) => {
    if (!item?.key || !slotMap.has(item.key)) return
    const current = slotMap.get(item.key)
    slotMap.set(item.key, {
      ...current,
      title: item.title || current.title,
      summary: item.summary || current.summary,
      epilogue: item.epilogue || current.epilogue,
    })
  })
  return TITLE_SLOTS.map((item) => slotMap.get(item.key))
}

export function resolveTitleResult(scienceCorrect = 0, scienceTotal = 0, spiritScores = {}, catalog = TITLE_SLOTS) {
  const normalizedCatalog = normalizeTitleCatalog(catalog)
  const topSpirits = Object.entries(spiritScores || {})
    .sort((a, b) => (b[1] - a[1]) || a[0].localeCompare(b[0], 'zh-CN'))
    .slice(0, 2)
    .map(([key]) => key)
  const topSet = new Set(topSpirits)

  if (scienceTotal && scienceCorrect === scienceTotal) {
    const matched = matchSlot('perfect_patriot_dedication', topSet, normalizedCatalog)
      || matchSlot('perfect_innovation_collaboration', topSet, normalizedCatalog)
      || matchSlot('perfect_truth_teaching', topSet, normalizedCatalog)
    if (matched) return { ...matched, topSpirits }
  }

  if (scienceTotal && scienceCorrect === Math.max(scienceTotal - 1, 0)) {
    const matched = matchSlot('good_patriot_truth', topSet, normalizedCatalog)
      || matchSlot('good_collaboration_teaching', topSet, normalizedCatalog)
    if (matched) return { ...matched, topSpirits }
  }

  const fallback = normalizedCatalog.find((item) => item.key === 'resilient_guardian') || normalizedCatalog[normalizedCatalog.length - 1]
  return { ...fallback, topSpirits }
}

function matchSlot(key, topSet, catalog) {
  const base = TITLE_SLOTS.find((item) => item.key === key)
  const matched = catalog.find((item) => item.key === key)
  if (!base || !matched) return null
  return base.spiritRule.every((spirit) => topSet.has(spirit)) ? matched : null
}
