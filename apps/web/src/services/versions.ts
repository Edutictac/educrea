import { checked } from './http'

/** The worksheet has nothing to reorder safely (422): the panel explains why instead of showing the raw reason. */
export class VersionsImpossible extends Error {}

export async function downloadVersions(projectId: string, fileId: string): Promise<void> {
  const response = await fetch(`/api/projects/${projectId}/files/${fileId}/export.versions.pdf`, { credentials: 'same-origin' })
  if (response.status === 422) throw new VersionsImpossible()
  await checked(response)
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = 'ficha-versiones.pdf'
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}
