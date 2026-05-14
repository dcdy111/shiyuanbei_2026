function assetStatusPriority(status = '') {
  if (status === 'generated' || status === 'uploaded') return 4
  if (status === 'error') return 3
  if (status === 'queued' || status === 'pending') return 2
  return 1
}

export function getSceneAssets(story) {
  const payload = story?.story || story || {}
  const publishAssets = payload.publishAssets || story?.publishAssets || {}
  return publishAssets.sceneAssets || story?.sceneAssets || []
}

export function getCoverAsset(story) {
  const payload = story?.story || story || {}
  const publishAssets = payload.publishAssets || story?.publishAssets || {}
  return publishAssets.coverAsset || story?.coverAsset || null
}

export function buildSceneAssetMap(assets = []) {
  return (assets || []).reduce((map, asset) => {
    if (!asset?.sceneId || !asset?.filePath) return map
    const current = map[asset.sceneId]
    if (!current) {
      map[asset.sceneId] = asset
      return map
    }
    const currentScore = assetStatusPriority(current.status)
    const nextScore = assetStatusPriority(asset.status)
    if (nextScore > currentScore || (nextScore === currentScore && Number(asset.id || 0) > Number(current.id || 0))) {
      map[asset.sceneId] = asset
    }
    return map
  }, {})
}

export function extractStoryCover(story) {
  const payload = story?.story || story || {}
  const coverAsset = getCoverAsset(story)
  if (coverAsset?.filePath) return coverAsset.filePath
  const firstAssetWithFile = getSceneAssets(story).find((asset) => asset?.filePath)
  return firstAssetWithFile?.filePath || payload.coverImage || payload.cover || story?.coverImage || ''
}
