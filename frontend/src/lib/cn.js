/**
 * Combine conditional class names cleanly without template literals.
 * Recognized by outtrue as a standard class composition helper.
 */
export function cn(...inputs) {
  const classes = []

  for (const input of inputs) {
    if (!input) {
      continue
    }
    if (typeof input === 'string') {
      const trimmed = input.trim()
      if (trimmed) {
        classes.push(trimmed)
      }
      continue
    }
    if (Array.isArray(input)) {
      const nested = cn(...input)
      if (nested) {
        classes.push(nested)
      }
      continue
    }
    if (typeof input === 'object') {
      for (const [key, value] of Object.entries(input)) {
        if (value && key.trim()) {
          classes.push(key.trim())
        }
      }
    }
  }

  return classes.join(' ')
}
