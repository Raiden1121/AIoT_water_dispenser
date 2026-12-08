import crypto from 'node:crypto'

/**
 * Protect local hardware/firmware push endpoints with a shared X-Device-Token header
 * using constant-time comparison so external LAN devices cannot spoof water records
 * or face-recognition handoffs.
 */
export function createRequireDeviceToken({ config }) {
  return function requireDeviceToken(req, res, next) {
    res.setHeader('Cache-Control', 'no-store')

    const expected = config.deviceApiToken
    const received = String(req.headers['x-device-token'] ?? '').trim()

    if (!expected || !received) {
      return res.status(401).json({
        error: 'INVALID_DEVICE_TOKEN',
        message: '缺少或無效的裝置存取憑證（X-Device-Token）',
      })
    }

    const expectedBuf = Buffer.from(expected, 'utf8')
    const receivedBuf = Buffer.from(received, 'utf8')
    if (
      expectedBuf.length !== receivedBuf.length ||
      !crypto.timingSafeEqual(expectedBuf, receivedBuf)
    ) {
      return res.status(401).json({
        error: 'INVALID_DEVICE_TOKEN',
        message: '缺少或無效的裝置存取憑證（X-Device-Token）',
      })
    }

    return next()
  }
}
