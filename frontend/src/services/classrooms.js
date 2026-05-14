export function normalizeClassroom(item = {}) {
  return {
    id: item.id,
    name: item.name || '',
    classCode: item.classCode || item.class_code || '',
    status: item.status || 'active',
    studentCount: Number(item.studentCount ?? item.student_count ?? 0),
  }
}

export function getManagedClassrooms(items = []) {
  return (Array.isArray(items) ? items : [])
    .map(normalizeClassroom)
    .filter((item) => item.id != null)
    .sort((a, b) => a.id - b.id)
}
