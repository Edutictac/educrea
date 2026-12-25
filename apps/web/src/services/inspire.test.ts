import { describe, expect, it } from 'vitest'
import { filterItems, noFilter, subjectName, valuesOf, type InspireItem } from './inspire'

const item = (data: Partial<InspireItem>): InspireItem => ({ id: 'a', title: '', description: '', author: '', license: 'CC BY 4.0',
  template: 'ficha', language: 'va', subject: 'Musica', stage: 'Primaria', url: '', thumbnail: '', adaptable: true, ...data })
const items = [item({ title: 'Sopa de lletres', description: 'Instruments de percussió', template: 'sopa_letras' }),
  item({ title: "L'hort", subject: 'Ciencias Naturales' }), item({ title: 'El Palmeral', language: 'es', stage: '' })]

describe('inspire', () => {
  it('searches without accents and combines filters', () => {
    expect(filterItems(items, noFilter())).toHaveLength(3)
    expect(filterItems(items, { ...noFilter(), text: 'percussio SOPA' }).map(found => found.title)).toEqual(['Sopa de lletres'])
    expect(filterItems(items, { ...noFilter(), template: 'ficha', language: 'es' }).map(found => found.title)).toEqual(['El Palmeral'])
    expect(filterItems(items, { ...noFilter(), stage: 'Primaria', language: 'es' })).toEqual([])
  })
  it('offers only values in use and names subjects in each language', () => {
    expect(valuesOf(items, 'stage')).toEqual(['Primaria'])
    expect(['es', 'va', 'ca', 'en'].map(code => subjectName('Ingles', code as 'es'))).toEqual(['Inglés', 'Anglés', 'Anglès', 'English'])
    expect(subjectName('Nova', 'va')).toBe('Nova')
  })
})
