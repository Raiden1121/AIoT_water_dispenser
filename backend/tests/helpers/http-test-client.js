import http from 'node:http'
import { Duplex } from 'node:stream'

/**
 * In-process Express HTTP test harness (no TCP port binding required).
 * Runs the real Express app, middleware stack (express.json, cookie-parser,
 * auth, routers, and error handlers) cleanly inside any sandboxed CI or local shell.
 */
export function invokeApp(app, { method = 'GET', url = '/', headers = {}, body } = {}) {
  return new Promise((resolve, reject) => {
    const normalizedHeaders = {}
    for (const [key, value] of Object.entries(headers)) {
      if (value !== undefined) {
        normalizedHeaders[key.toLowerCase()] = value
      }
    }

    let rawBody = null
    if (body !== undefined) {
      if (typeof body === 'string' || Buffer.isBuffer(body)) {
        rawBody = Buffer.from(body)
      } else {
        rawBody = Buffer.from(JSON.stringify(body), 'utf8')
        if (!normalizedHeaders['content-type']) {
          normalizedHeaders['content-type'] = 'application/json'
        }
      }
      normalizedHeaders['content-length'] = String(rawBody.length)
    }

    const socket = new Duplex({
      read() {},
      write(_chunk, _encoding, callback) {
        callback()
      },
    })
    socket.remoteAddress = '127.0.0.1'
    socket.encrypted = false
    socket.setTimeout = () => socket
    socket.setNoDelay = () => socket
    socket.setKeepAlive = () => socket

    const req = new http.IncomingMessage(socket)
    req.method = method.toUpperCase()
    req.url = url
    req.headers = normalizedHeaders

    let bodyPushed = false
    req._read = () => {
      if (bodyPushed) {
        return
      }
      bodyPushed = true
      if (rawBody) {
        req.push(rawBody)
      }
      req.push(null)
    }

    const chunks = []
    const res = new http.ServerResponse(req)
    res.assignSocket(socket)

    res.write = (chunk, encoding, callback) => {
      if (chunk) {
        chunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk, encoding))
      }
      if (typeof encoding === 'function') {
        encoding()
      } else if (typeof callback === 'function') {
        callback()
      }
      return true
    }

    res.end = (chunk, encoding, callback) => {
      if (chunk && typeof chunk !== 'function') {
        chunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk, encoding))
      }
      const rawBuffer = Buffer.concat(chunks)
      const text = rawBuffer.toString('utf8')
      const resHeaders = {}
      for (const [k, v] of Object.entries(res.getHeaders())) {
        resHeaders[k.toLowerCase()] = v
      }

      let parsedBody = text
      const contentType = String(resHeaders['content-type'] ?? '')
      if (contentType.includes('application/json') && text) {
        try {
          parsedBody = JSON.parse(text)
        } catch {
          parsedBody = text
        }
      }

      if (typeof chunk === 'function') {
        chunk()
      } else if (typeof encoding === 'function') {
        encoding()
      } else if (typeof callback === 'function') {
        callback()
      }

      res.emit('finish')
      resolve({
        status: res.statusCode,
        headers: resHeaders,
        body: parsedBody,
        text,
      })
      return res
    }

    try {
      app(req, res)
    } catch (error) {
      reject(error)
    }
  })
}

export function extractCookieHeader(response) {
  const raw = response.headers['set-cookie']
  if (!raw) {
    return ''
  }
  const cookies = Array.isArray(raw) ? raw : [raw]
  return cookies.map((entry) => String(entry).split(';')[0]).join('; ')
}
