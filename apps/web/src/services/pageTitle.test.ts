import { afterEach, expect, it } from 'vitest'
import { locale } from '../i18n'
import { pageTitle, projectTitle } from './pageTitle'

afterEach(() => { locale.value = 'es'; projectTitle.value = '' })

it('names every page, in the language of the interface', () => {
  locale.value = 'es'
  const paths = ['/login', '/projects', '/eduprompt', '/guia', '/ai/providers', '/beta', '/admin/beta']
  expect(new Set(paths.map(pageTitle)).size).toBe(paths.length)
  for (const path of paths) expect(pageTitle(path)).toMatch(/. · EduCrea$/)
  expect(pageTitle('/projects')).toBe('Mis proyectos · EduCrea')
  locale.value = 'va'
  expect(pageTitle('/projects')).toBe('Els meus projectes · EduCrea')
  expect(pageTitle('/')).toBe('EduCrea')
})
it('names a project after its title once it is known', () => {
  expect(pageTitle('/projects/1')).toBe('EduCrea')
  projectTitle.value = 'El cicle de l’aigua'
  expect(pageTitle('/projects/1')).toBe('El cicle de l’aigua · EduCrea')
})
