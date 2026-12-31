// The message to show for a failed request: FastAPI's own detail when the
// server gave one (a plain string, or the first check of a 422), else fallback.
export function errorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string' && detail) return detail;
  const msg = Array.isArray(detail) ? detail[0]?.msg : null;
  return typeof msg === 'string' && msg ? msg.replace(/^Value error, /, '') : fallback;
}
