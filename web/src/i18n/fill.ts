export function fill(message: string, values: Record<string, string>) {
  return message.replace(/\{(\w+)\}/g, (token, key: string) => values[key] ?? token)
}
