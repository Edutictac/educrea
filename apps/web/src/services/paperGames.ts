// Paper games made from the pairs of an activity (same ids as the API's paper_games.GAMES).
export const GAMES = ['memory', 'domino', 'bingo'] as const
export type Game = typeof GAMES[number]

export function gameUrl(projectId: string, format: 'pdf' | 'html', game: Game, seed: number, cards: number): string {
  const query = new URLSearchParams({ game, seed: String(seed), ...(game === 'bingo' ? { cards: String(cards) } : {}) })
  return `/api/projects/${projectId}/export.game.${format}?${query}`
}
