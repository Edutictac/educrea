import { apiError } from '../i18n/apiErrors'
// «Ilustrar este recurso»: the text AI proposes ideas with words to look up; the teacher picks pictograms (one, or a
// strip of several) or any image of the free banks, and only generates an image when nothing fits. Everything chosen is saved in
// the project's library and placed by one proposal.
import { type Asset, uploadAsset } from './assets'
import { type AiStreamEvent, type Proposal, streamTeacherAction } from './ai'
import { estimateImage, generateImage, type GeneratedImage } from './images'
import { fromBank, type HubItem, type SearchLanguage } from './rebostHub'
import { importBankItem, searchImageBank } from './imageBanks'
import { temporaryKeyHeaders } from './temporaryKeys'

/** Same as the API's illustrations.MAX_ILLUSTRATIONS. */
export const MAX_ILLUSTRATIONS = 10
export type IllustrationStyle = 'plana' | 'acuarela' | 'realista' | 'colorear'
export interface IllustrationPrompt { alt: string; prompt: string; terms?: string[] }

async function checked(response: Response): Promise<Response> {
  if (!response.ok) {
    const data = await response.json().catch(() => ({})) as { detail?: string }
    throw apiError(data.detail ?? `Error ${response.status}`)
  }
  return response
}

// Templates whose data has no image field; used only if the API predates the catalog's «illustrable» flag.
const WITHOUT_IMAGES = ['sopa_letras', 'crucigrama', 'escucha']
export const templateIllustrable = (template: { id: string; illustrable?: boolean }): boolean =>
  template.illustrable ?? !WITHOUT_IMAGES.includes(template.id)

/** The file that holds the resource's content (same rule as the API's illustrations.main_path). */
export function illustrationTarget(brief: { kind?: string; template?: string }): string | null {
  if (brief.kind === 'situacion') return 'situacion.md'
  if (brief.kind === 'ficha') return 'ficha.md'
  if (brief.template === 'infografia') return 'infografia.html'
  if (brief.template) return WITHOUT_IMAGES.includes(brief.template) ? null : 'datos.js'
  return null
}

export async function illustrationPrompts(projectId: string, count: number, style: IllustrationStyle,
  csrf: string, fromContent = false): Promise<IllustrationPrompt[]> {
  return await (await checked(await fetch(`/api/projects/${projectId}/ai/illustrations/prompts`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf, ...temporaryKeyHeaders() },
    body: JSON.stringify({ count, style, from_content: fromContent }),
  }))).json() as IllustrationPrompt[]
}

function toFile(base64: string, mediaType: string, index: number): File {
  const bytes = Uint8Array.from(atob(base64), char => char.charCodeAt(0))
  return new File([bytes], `ilustracion-${index}.${mediaType === 'image/png' ? 'png' : 'jpg'}`, { type: mediaType })
}

/** Same as the API's pictograms.MAX_PICTOGRAMS. */
export const MAX_PICTOGRAMS = 4
const PER_TERM = 4

const plain = (text: string) => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase()

/** Results for one word, exact matches first. A word can mean several things («terra» is soil, but also floor), so the
 * pictograms that match in both languages come before the rest. */
async function lookUp(term: string, language: SearchLanguage): Promise<HubItem[]> {
  const [word, spanish] = term.split('=')
  const search = async (query: string, lang: SearchLanguage) => {
    const items = (await searchImageBank('arasaac', query, lang)).items.map(fromBank)
    const exact = items.filter(item => plain(item.title) === plain(query))
    return { exact, rest: items.filter(item => !exact.includes(item)) }
  }
  const own = await search(word, language).catch(cause => { if (spanish) return { exact: [], rest: [] }; throw cause })
  if (!spanish || language === 'es') return [...own.exact, ...own.rest]
  const other = await search(spanish, 'es').catch(() => ({ exact: [], rest: [] }))
  const both = own.exact.filter(item => other.exact.some(known => known.key === item.key))
  return [...both, ...own.exact, ...other.exact, ...own.rest, ...other.rest]
}

/** Pictograms for each word of an idea, plus the best one of each word already picked, in reading order. */
export async function pictogramsFor(terms: string[], language: SearchLanguage): Promise<{ options: HubItem[]; picked: HubItem[] }> {
  const settled = await Promise.allSettled(terms.map(term => lookUp(term, language)))
  const options: HubItem[] = []
  const picked: HubItem[] = []
  for (const outcome of settled) {
    if (outcome.status === 'rejected') continue
    const found = outcome.value.filter((item, index, all) => !options.some(known => known.key === item.key)
      && all.findIndex(other => other.key === item.key) === index)
    if (found.length) picked.push(found[0])
    options.push(...found.slice(0, PER_TERM))
  }
  return { options, picked: picked.slice(0, MAX_PICTOGRAMS) }
}

/** Pictograms add up into a strip, in the order they are picked; any other image replaces the choice. */
export function togglePick(picked: HubItem[], item: HubItem): HubItem[] {
  if (picked.some(known => known.key === item.key)) return picked.filter(known => known.key !== item.key)
  const combines = item.source === 'arasaac' && picked.every(known => known.source === 'arasaac')
  if (!combines) return [item]
  return picked.length < MAX_PICTOGRAMS ? [...picked, item] : picked
}

/** The API refuses to store the same image twice and names the stored one: reuse it. */
async function orExisting(save: Promise<Asset>): Promise<string> {
  try { return (await save).path } catch (cause) {
    const known = /(imagenes\/[A-Za-z0-9._-]+\.(?:png|jpg))/.exec(cause instanceof Error ? cause.message : '')
    if (known) return known[1]
    throw cause
  }
}

/** Saves the chosen bank image or pictogram strip in the project; returns its path. No AI and no quota. */
export async function savePicked(projectId: string, picked: HubItem[], alt: string, arrows: boolean, csrf: string): Promise<string> {
  if (picked.length > 1) {
    return await orExisting((async () => await (await checked(await fetch(`/api/projects/${projectId}/assets/pictogram-strip`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
      body: JSON.stringify({ ids: picked.map(item => Number(item.raw.id)), alt, arrows }),
    }))).json() as Asset)())
  }
  const [item] = picked
  return await orExisting(importBankItem(projectId, item.raw, alt, csrf))
}

export async function generateForIdea(projectId: string, prompt: string, model: string, csrf: string): Promise<GeneratedImage> {
  // paid = false: only IA EduCrea; the API refuses to charge the teacher's own key from here.
  return await generateImage(projectId, prompt, model, '1:1', await estimateImage(projectId, prompt, model, '1:1', csrf), csrf, false)
}

export async function saveGenerated(projectId: string, image: GeneratedImage, alt: string, index: number, csrf: string): Promise<string> {
  return await orExisting(uploadAsset(projectId, toFile(image.image_base64, image.media_type, index), alt, image.suggested_credit, csrf))
}

/** Proposal (applied, with history and «Deshacer») that inserts the saved images into the resource. */
export async function placeIllustrations(projectId: string, paths: string[], choice: object, csrf: string,
  signal: AbortSignal, onEvent: (event: AiStreamEvent) => void): Promise<Proposal> {
  return await streamTeacherAction(projectId, 'illustrations/place', { ...choice, paths }, csrf, signal, onEvent)
}
