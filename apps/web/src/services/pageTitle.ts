import { ref } from 'vue'
import { locale, t } from '../i18n'
import { guideText, guideUi } from '../i18n/guideUi'

/** Name of the open project. The other pages are named after their address. */
export const projectTitle = ref('')

/** Name of the page, or nothing for the cover and while a project loads. */
export function pageName(path: string): string {
  if (path.startsWith('/projects/')) return projectTitle.value
  switch (path) {
    case '/login': return t('login')
    case '/projects': return t('projects')
    case '/eduprompt': return 'EduTicTac Prompt'
    case '/guia': return guideText(guideUi.nav, locale.value)
    case '/ai/providers': return t('myProviders')
    case '/beta': return t('betaRequestPageTitle')
    case '/admin/beta': return t('adminBeta')
    default: return ''
  }
}
export const pageTitle = (path: string) => [pageName(path), 'EduCrea'].filter(Boolean).join(' · ')
