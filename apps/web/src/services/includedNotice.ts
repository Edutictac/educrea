// Which external service processes the included AI. Null while it is not active, so nothing is announced early.
export interface IncludedNotice {
  provider: 'azure'
  gemini_fallback: boolean
  credit: { es: string; va: string; en: string }
}

export async function includedNotice(): Promise<IncludedNotice | null> {
  try {
    const response = await fetch('/api/ai/included/notice')
    if (!response.ok) return null
    const data = await response.json() as IncludedNotice | null
    return data?.provider === 'azure' ? data : null
  } catch { return null }
}
