import { apiError } from '../i18n/apiErrors'

// Downloads with fetch instead of a plain link, so that a slow conversion can show progress and a readable error.
export async function downloadFile(url: string): Promise<void> {
  const response = await fetch(url, { credentials: 'same-origin' })
  if (!response.ok) throw apiError(((await response.json().catch(() => ({}))) as { detail?: string }).detail)
  const name = /filename="?([^";]+)"?/i.exec(response.headers.get('Content-Disposition') ?? '')?.[1]
  const object = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = object
  link.download = name ?? 'documento.pdf'
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(object), 60_000)
}
