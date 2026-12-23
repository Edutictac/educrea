"""Word search grid for paper, ported from the interactive engine (data/templates/pasatiempos.js, searchGrid).

Deterministic: the same words and seed give the same grid, so converting an activity twice prints the same sheet.
Paper uses only forward directions (right, down and the two diagonals going right): reversed words are a
screen game; on paper they mostly frustrate younger pupils.
"""

import random

from .templates import puzzle_word

ALPHABET = "ABCDEFGHIJKLMNÑOPQRSTUVWXYZ"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (-1, 1))


def word_search(words: list[str], seed: str) -> tuple[list[list[str]], list[dict]]:
    """Grid of letters and, per word (in the given order), where it starts and its direction."""
    letters = [puzzle_word(word) for word in words]
    size = max(10, len(letters), max(len(word) for word in letters)) + 2
    rng = random.Random(seed)

    def attempt() -> tuple[list[list[str]], dict] | None:
        grid = [[""] * size for _ in range(size)]
        placed: dict[int, dict] = {}
        for index in sorted(range(len(letters)), key=lambda i: -len(letters[i])):
            word, candidates = letters[index], []
            for dr, dc in DIRECTIONS:
                for r in range(size):
                    for c in range(size):
                        end_r, end_c = r + dr * (len(word) - 1), c + dc * (len(word) - 1)
                        if not (0 <= end_r < size and 0 <= end_c < size):
                            continue
                        if all(grid[r + dr * i][c + dc * i] in ("", word[i]) for i in range(len(word))):
                            candidates.append((r, c, dr, dc))
            if not candidates:
                return None
            r, c, dr, dc = rng.choice(candidates)
            for i, letter in enumerate(word):
                grid[r + dr * i][c + dc * i] = letter
            placed[index] = {"row": r, "col": c, "dr": dr, "dc": dc}
        return grid, placed

    result = None
    for _ in range(20):
        result = attempt()
        if result:
            break
    if result is None:  # guaranteed fallback, as in the engine: one row per word
        grid, placed = [[""] * size for _ in range(size)], {}
        for row, index in enumerate(rng.sample(range(len(letters)), len(letters))):
            col = rng.randrange(size - len(letters[index]) + 1)
            for i, letter in enumerate(letters[index]):
                grid[row][col + i] = letter
            placed[index] = {"row": row, "col": col, "dr": 0, "dc": 1}
        result = grid, placed
    grid, placed = result
    for row in grid:
        for c, cell in enumerate(row):
            if not cell:
                row[c] = rng.choice(ALPHABET)
    return grid, [{"word": letters[i], **placed[i]} for i in range(len(letters))]


def cells(placement: dict) -> set[tuple[int, int]]:
    return {(placement["row"] + placement["dr"] * i, placement["col"] + placement["dc"] * i)
            for i in range(len(placement["word"]))}
