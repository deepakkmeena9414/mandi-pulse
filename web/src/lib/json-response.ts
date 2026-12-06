export function jsonResponse(value: unknown, headers?: Record<string, string>): Response {
  const body = JSON.stringify(value)
  if (body === undefined) throw new TypeError('Value is not JSON serializable')
  return new Response(body, { headers: { 'Content-Type': 'application/json', ...headers } })
}
