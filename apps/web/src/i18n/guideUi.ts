// Short guide texts used across the app, apart from guide.ts so that the full guide only loads on /guia.
import { catalanise, type Locale } from './index'

export type Text = { es: string; va: string; en: string }
export const l = (es: string, va: string, en: string): Text => ({ es, va, en })

export const guideUi = {
  nav: l('Guía', 'Guia', 'Guide'),
  title: l('Guía de EduCrea', 'Guia d’EduCrea', 'EduCrea guide'),
  lead: l('De la primera actividad a tenerla en Aules, paso a paso. Lee solo lo que necesites: cada apartado se entiende por separado.',
    'De la primera activitat a tindre-la en Aules, pas a pas. Llig només el que necessites: cada apartat s’entén per separat.',
    'From your first activity to having it in Aules, step by step. Read only what you need: each section stands on its own.'),
  contents: l('Contenido', 'Contingut', 'Contents'),
  start: l('Crear un material', 'Crear un material', 'Create a material'),
  tip: l('Consejo', 'Consell', 'Tip'),
  warn: l('Importante', 'Important', 'Important'),
  watch: l('Ver el vídeo', 'Mirar el vídeo', 'Watch the video (in Spanish)'),
  openVideo: l('Abrir el vídeo en otra pestaña', 'Obrir el vídeo en una altra pestanya', 'Open the video in a new tab'),
}

export function guideText(text: Text, language: Locale): string {
  return language === 'ca' ? catalanise(text.va) : text[language]
}
