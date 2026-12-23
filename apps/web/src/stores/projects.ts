import { apiError } from '../i18n/apiErrors'
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { allTags, emptyFilter, sameTag, type ProjectFilter } from '../services/projectFilter'
import { useAuthStore } from './auth'

export interface Project { id: string; slug: string; title: string; description: string; tags: string[]; kind: string; created_at: string; updated_at: string }

export const useProjectsStore = defineStore('projects', () => {
  const items = ref<Project[]>([])
  // Kept here so the list looks the same when coming back from a project.
  const filter = ref<ProjectFilter>(emptyFilter())
  const auth = useAuthStore()

  async function request(path: string, method = 'GET', body?: object): Promise<Response> {
    const response = await fetch(`/api/projects${path}`, { method, credentials: 'same-origin',
      headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(method !== 'GET' ? { 'X-CSRF-Token': auth.csrf } : {}) },
      body: body ? JSON.stringify(body) : undefined })
    if (!response.ok) throw apiError((await response.json()).detail ?? 'Error')
    return response
  }

  async function load() {
    items.value = await (await request('')).json() as Project[]
    dropUnusedTags()
  }
  // A tag that no project has any more must not keep the list empty.
  function dropUnusedTags() {
    const used = allTags(items.value)
    if (filter.value.tags.some(tag => !used.some(item => sameTag(item.name, tag)))) {
      filter.value.tags = filter.value.tags.filter(tag => used.some(item => sameTag(item.name, tag)))
    }
  }
  async function create(title: string, description: string) {
    const project = await (await request('', 'POST', { title, description })).json() as Project
    items.value.unshift(project)
    return project
  }
  async function update(id: string, data: { title?: string; description?: string; tags?: string[] }) {
    const project = await (await request(`/${id}`, 'PATCH', data)).json() as Project
    items.value = items.value.map(item => item.id === id ? project : item)
    dropUnusedTags()
    return project
  }
  async function remove(id: string) {
    await request(`/${id}`, 'DELETE')
    items.value = items.value.filter(item => item.id !== id)
    dropUnusedTags()
  }
  async function duplicate(id: string) {
    const project = await (await request(`/${id}/duplicate`, 'POST')).json() as Project
    items.value.unshift(project)
    return project
  }
  return { items, filter, load, create, update, remove, duplicate }
})

