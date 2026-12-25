// One place to turn a failed response into an error the teacher can read.
import { apiError } from '../i18n/apiErrors'

/** Returns the response, or throws the server's message. A proxy may answer with HTML: then only the status is known. */
export async function checked(response: Response): Promise<Response> {
  if (response.ok) return response
  const data = await response.json().catch(() => null) as { detail?: unknown } | null
  throw apiError(typeof data?.detail === 'string' ? data.detail : `Error ${response.status}`)
}
