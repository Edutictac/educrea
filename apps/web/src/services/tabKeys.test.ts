import { expect, it, vi } from 'vitest'
import { tabFromKey } from './tabKeys'

const press = (key: string, current: number) => tabFromKey({ key, preventDefault: vi.fn() } as unknown as KeyboardEvent, current, 4)

it('moves between tabs like the ARIA pattern', () => {
  expect([press('ArrowRight', 0), press('ArrowRight', 3), press('ArrowLeft', 0), press('Home', 2), press('End', 1)]).toEqual([1, 0, 3, 0, 3])
  expect([press('Tab', 1), press('Enter', 1), press('ArrowDown', 1)]).toEqual([null, null, null])
})
