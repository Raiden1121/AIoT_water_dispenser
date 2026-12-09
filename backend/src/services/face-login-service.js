export async function recognizeFaceFrame(frame, workerUrl) {
  const response = await fetch(`${workerUrl}/recognize`, {
    method: 'POST',
    headers: { 'content-type': 'image/jpeg' },
    body: frame,
    signal: AbortSignal.timeout(4000),
  })
  if (!response.ok) {
    throw new Error('Face recognition worker unavailable')
  }
  const result = await response.json()
  if (result?.person_id !== null &&
      (!Number.isInteger(result?.person_id) || result.person_id <= 0)) {
    throw new Error('Invalid face recognition response')
  }
  return result
}
