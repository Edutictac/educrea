import { afterEach, describe, expect, it } from 'vitest'
import { locale } from '../i18n'
import { apiMessage } from '../i18n/apiErrors'
import { gameUrl } from './paperGames'

afterEach(() => { locale.value = 'es' })

describe('paper games', () => {
  it('asks for the number of cards only in the bingo', () => {
    expect(gameUrl('p', 'pdf', 'domino', 3, 24)).toBe('/api/projects/p/export.game.pdf?game=domino&seed=3')
    expect(gameUrl('p', 'html', 'bingo', 1, 20)).toBe('/api/projects/p/export.game.html?game=bingo&seed=1&cards=20')
  })

  it('explains in every language why a list of pairs is not enough', () => {
    const few = 'Para este juego hacen falta al menos 6 parejas distintas y hay 3. Añade más parejas.'
    const cards = 'Con 6 respuestas distintas solo salen 15 cartones diferentes. Pide menos cartones o añade parejas.'
    const long = 'Hay un texto demasiado largo para este juego (máximo 90 caracteres): «Un texto…»'
    expect(apiMessage(few)).toBe(few)
    locale.value = 'va'
    expect(apiMessage(few)).toBe('Per a este joc fan falta almenys 6 parelles diferents i n’hi ha 3. Afig més parelles.')
    expect(apiMessage(cards)).toContain('15 cartons')
    expect(apiMessage(long)).toContain('«Un texto…»')
    locale.value = 'ca'
    expect(apiMessage(few)).toBe('Per a aquest joc fan falta almenys 6 parelles diferents i n’hi ha 3. Afegeix més parelles.')
    locale.value = 'en'
    expect(apiMessage(few)).toContain('at least 6 different pairs')
    expect(apiMessage(cards)).toContain('15 different cards')
    expect(apiMessage(long)).toContain('90 characters')
  })
})
