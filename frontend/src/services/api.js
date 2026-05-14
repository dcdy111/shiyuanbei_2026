const headers = {
  'Content-Type': 'application/json',
}

const responseCache = new Map()

function buildTeacherHeaders() {
  try {
    const saved = localStorage.getItem('teacher')
    if (!saved) return {}
    const teacher = JSON.parse(saved)
    if (!teacher?.id) return {}
    return {
      'X-Teacher-Id': String(teacher.id),
      'X-Teacher-Account': teacher.account || '',
    }
  } catch {
    return {}
  }
}

function buildTeacherCacheKey(path) {
  try {
    const saved = localStorage.getItem('teacher')
    if (!saved) return `guest::${path}`
    const teacher = JSON.parse(saved)
    return `${teacher?.id || 'guest'}::${path}`
  } catch {
    return `guest::${path}`
  }
}

function cloneJsonPayload(payload) {
  if (payload == null) return payload
  return JSON.parse(JSON.stringify(payload))
}

function invalidateCache(predicate) {
  for (const key of responseCache.keys()) {
    const normalizedKey = key.includes('::') ? key.split('::').slice(1).join('::') : key
    if (predicate(normalizedKey)) {
      responseCache.delete(key)
    }
  }
}

async function request(path, options = {}) {
  const requestHeaders =
    options.body instanceof FormData
      ? { ...buildTeacherHeaders(), ...(options.headers || {}) }
      : { ...headers, ...buildTeacherHeaders(), ...(options.headers || {}) }

  const response = await fetch(path, {
    headers: requestHeaders,
    ...options,
  })

  if (!response.ok) {
    let message = `请求失败: ${response.status}`
    try {
      const body = await response.json()
      message = body.message || message
    } catch {
      // ignore
    }
    throw new Error(message)
  }

  return response.json()
}

async function cachedRequest(path, { ttl = 30_000 } = {}) {
  const cacheKey = buildTeacherCacheKey(path)
  const now = Date.now()
  const cached = responseCache.get(cacheKey)

  if (cached?.data && cached.expiresAt > now) {
    return cloneJsonPayload(cached.data)
  }

  if (cached?.promise) {
    return cached.promise.then(cloneJsonPayload)
  }

  const promise = request(path)
    .then((data) => {
      responseCache.set(cacheKey, {
        data,
        expiresAt: Date.now() + ttl,
      })
      return data
    })
    .catch((error) => {
      responseCache.delete(cacheKey)
      throw error
    })

  responseCache.set(cacheKey, { promise })
  return promise.then(cloneJsonPayload)
}

async function requestStream(path, payload, handlers = {}) {
  const response = await fetch(path, {
    method: 'POST',
    headers: {
      ...headers,
      ...buildTeacherHeaders(),
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(payload),
  })

  if (!response.ok) {
    let message = `请求失败: ${response.status}`
    try {
      const body = await response.json()
      message = body.message || message
    } catch {
      // ignore
    }
    throw new Error(message)
  }

  const reader = response.body?.getReader()
  if (!reader) {
    throw new Error('当前环境不支持流式响应。')
  }

  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const dispatch = (chunk) => {
    const lines = chunk
      .split('\n')
      .map((line) => line.trimEnd())
      .filter(Boolean)
    let eventName = 'message'
    const dataLines = []
    lines.forEach((line) => {
      if (line.startsWith(':')) return
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim()
        return
      }
      if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    })
    if (!dataLines.length) return
    let data
    try {
      data = JSON.parse(dataLines.join('\n'))
    } catch {
      data = { raw: dataLines.join('\n') }
    }
    handlers.onEvent?.({ event: eventName, data })
  }

  while (true) {
    const { value, done } = await reader.read()
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    parts.forEach(dispatch)
    if (done) break
  }
}

export const api = {
  health: () => request('/health'),
  loginTeacher: (payload) =>
    request('/api/auth/teacher/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  agentStatus: () => cachedRequest('/api/agent/status', { ttl: 15_000 }),
  agentChat: (payload) =>
    request('/api/agent/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  agentChatStream: (payload, handlers) => requestStream('/api/agent/chat/stream', payload, handlers),
  agentQA: (payload) =>
    request('/api/agent/qa', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  agentGenerateStory: (payload) =>
    request('/api/agent/stories/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  agentRegenerateScene: (id, payload) =>
    request(`/api/agent/stories/${id}/regenerate-scene`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  agentAssetPlan: (id, payload = {}) =>
    request(`/api/agent/stories/${id}/asset-plan`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  agentGenerateImage: (payload) =>
    request('/api/agent/images/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listCaseThemes: () => cachedRequest('/api/cases/themes', { ttl: 10 * 60_000 }),
  listTextbooks: () => cachedRequest('/api/textbooks', { ttl: 10 * 60_000 }),
  listSessions: () => cachedRequest('/api/sessions', { ttl: 5_000 }),
  createSession: (payload) =>
    request('/api/sessions', {
      method: 'POST',
      body: JSON.stringify(payload),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/sessions'))
      return data
    }),
  updateSession: (id, payload) =>
    request(`/api/sessions/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/sessions'))
      return data
    }),
  deleteSession: (id) =>
    request(`/api/sessions/${id}`, {
      method: 'DELETE',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/sessions'))
      return data
    }),
  listChapters: (version) => request(`/api/textbooks/${encodeURIComponent(version)}/chapters`),
  retrieveTextbook: (payload) =>
    request('/api/kb/textbook/retrieve', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  retrieveCase: (payload) =>
    request('/api/kb/case/retrieve', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  retrieveQA: (payload) =>
    request('/api/kb/qa/retrieve', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  generateStory: (payload) =>
    request('/api/stories/generate-from-kb', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listStories: (options = {}) => {
    const params = new URLSearchParams()
    if (options.includeIncomplete) params.set('includeIncomplete', 'true')
    const query = params.toString()
    return cachedRequest(`/api/stories${query ? `?${query}` : ''}`, { ttl: 30_000 })
  },
  getStoryVersions: (id) => cachedRequest(`/api/stories/${id}/versions`, { ttl: 5_000 }),
  getStory: (id) => cachedRequest(`/api/stories/${id}`, { ttl: 5_000 }),
  updateStory: (id, story) =>
    request(`/api/stories/${id}`, {
      method: 'PUT',
      body: JSON.stringify({ story }),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/stories'))
      return data
    }),
  createAssetTasks: (payload) =>
    request('/api/assets/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listStoryAssets: (id) => request(`/api/stories/${id}/assets`),
  executeAsset: (id, payload = {}) =>
    request(`/api/assets/${id}/execute`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  uploadAssetFile: ({ file, draftId, publishedStoryId, sceneId, assetType = 'scene', prompt }) => {
    const form = new FormData()
    form.append('file', file)
    if (draftId != null) form.append('draftId', String(draftId))
    if (publishedStoryId != null) form.append('publishedStoryId', String(publishedStoryId))
    if (sceneId != null) form.append('sceneId', sceneId)
    if (assetType) form.append('assetType', assetType)
    if (prompt) form.append('prompt', prompt)
    return request('/api/assets/upload', {
      method: 'POST',
      body: form,
    })
  },
  regenerateScene: (id, payload) =>
    request(`/api/stories/${id}/regenerate-scene`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  generateStoryTitleCatalog: (id) =>
    request(`/api/stories/${id}/title-catalog/generate`, {
      method: 'POST',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/stories'))
      return data
    }),
  publishStory: (id, classroomIds) =>
    request(`/api/stories/${id}/publish`, {
      method: 'POST',
      body: JSON.stringify({ classroomIds }),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/stories') || key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  duplicateStory: (id) =>
    request(`/api/stories/${id}/duplicate`, {
      method: 'POST',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/stories'))
      return data
    }),
  archiveStory: (id) =>
    request(`/api/stories/${id}/archive`, {
      method: 'POST',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/stories') || key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  restoreStory: (id) =>
    request(`/api/stories/${id}/restore`, {
      method: 'POST',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/stories') || key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  deleteStory: (id) =>
    request(`/api/stories/${id}`, {
      method: 'DELETE',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/stories') || key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  listClasses: () => cachedRequest('/api/classes', { ttl: 30_000 }),
  createClassroom: (payload) =>
    request('/api/classes', {
      method: 'POST',
      body: JSON.stringify(payload),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  updateClassroom: (id, payload) =>
    request(`/api/classes/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  deleteClassroom: (id) =>
    request(`/api/classes/${id}`, {
      method: 'DELETE',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  getPublishedStory: (id) => cachedRequest(`/api/published/${id}`, { ttl: 30_000 }),
  joinClassroom: (payload) =>
    request('/api/classes/join', {
      method: 'POST',
      body: JSON.stringify(payload),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  getAttempt: (id) => request(`/api/attempts/${id}`),
  getClassStories: (id) => cachedRequest(`/api/classes/${id}/stories`, { ttl: 30_000 }),
  getClassStudents: (id) => request(`/api/classes/${id}/students`),
  createClassStudent: (classId, payload) =>
    request(`/api/classes/${classId}/students`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  updateClassStudent: (classId, studentId, payload) =>
    request(`/api/classes/${classId}/students/${studentId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  deleteClassStudent: (classId, studentId) =>
    request(`/api/classes/${classId}/students/${studentId}`, {
      method: 'DELETE',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  approveClassStudent: (classId, studentId) =>
    request(`/api/classes/${classId}/students/${studentId}/approve`, {
      method: 'POST',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  rejectClassStudent: (classId, studentId) =>
    request(`/api/classes/${classId}/students/${studentId}/reject`, {
      method: 'POST',
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/classes') || key.startsWith('/api/analytics/classes'))
      return data
    }),
  saveAttempt: (payload) =>
    request('/api/attempts', {
      method: 'POST',
      body: JSON.stringify(payload),
    }).then((data) => {
      invalidateCache((key) => key.startsWith('/api/analytics'))
      return data
    }),
  listAnalyticsClasses: () => cachedRequest('/api/analytics/classes', { ttl: 15_000 }),
  getAnalyticsOverview: (range = '7d', granularity = 'day') => cachedRequest(`/api/analytics/overview?range=${encodeURIComponent(range)}&granularity=${encodeURIComponent(granularity)}`, { ttl: 15_000 }),
  getAnalyticsClassStories: (id) => request(`/api/analytics/classroom/${id}/stories`),
  getDraftAnalytics: (id, classroomId) => {
    const query = classroomId ? `?classroomId=${encodeURIComponent(classroomId)}` : ''
    return request(`/api/analytics/draft/${id}${query}`)
  },
  getDraftAnalyticsWithRange: (id, classroomId, range = '7d', granularity = 'day') => {
    const params = new URLSearchParams()
    if (classroomId) params.set('classroomId', classroomId)
    params.set('range', range)
    params.set('granularity', granularity)
    return request(`/api/analytics/draft/${id}?${params.toString()}`)
  },
  getStoryAnalytics: (id) => request(`/api/analytics/story/${id}`),
  getClassAnalytics: (id, range = '7d', granularity = 'day') => request(`/api/analytics/classroom/${id}?range=${encodeURIComponent(range)}&granularity=${encodeURIComponent(granularity)}`),
  getStudentAnalytics: (id) => cachedRequest(`/api/analytics/student/${id}`, { ttl: 15_000 }),
  listArchive: () => request('/api/archive'),
}

export function downloadCsv(filename, rows) {
  const escapeCell = (value) => {
    const text = String(value ?? '')
    if (/[",\n]/.test(text)) {
      return `"${text.replace(/"/g, '""')}"`
    }
    return text
  }

  const csvText = rows.map((row) => row.map(escapeCell).join(',')).join('\n')
  const blob = new Blob([`\ufeff${csvText}`], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.click()
  URL.revokeObjectURL(url)
}
