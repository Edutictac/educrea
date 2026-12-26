"""Word search and crossword for paper, ported from the interactive engine (data/templates/pasatiempos.js).

Deterministic: the same words and seed give the same grid, so converting an activity twice prints the same sheet.
Paper uses only forward directions (right, down and the two diagonals going right): reversed words are a
screen game; on paper they mostly frustrate younger pupils.
The crossword is the one on screen, unless it would be wider than the sheet: then it may be turned on its side.
"""

import random

from .templates import puzzle_word

# Letters that fill the grid: the Ñ or the Ç of the language, as in the engine.
ALPHABET = "ABCÇDEFGHIJKLMNÑOPQRSTUVWXYZ"
SPECIAL = {"es": "Ñ", "ca": "Ç", "va": "Ç"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (-1, 1))


def filler(letters: list[str], language: str) -> str:
    """Alphabet for the empty squares. A letter of another language that is in the words is used too: if it only
    appeared in its word, it would give the word away."""
    wanted = SPECIAL.get(language, "") + "".join(letters)
    return "".join(letter for letter in ALPHABET if letter not in "ÇÑ" or letter in wanted)


def word_search(words: list[str], seed: str, language: str = "es") -> tuple[list[list[str]], list[dict]]:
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
    alphabet = filler(letters, language)
    for row in grid:
        for c, cell in enumerate(row):
            if not cell:
                row[c] = rng.choice(alphabet)
    return grid, [{"word": letters[i], **placed[i]} for i in range(len(letters))]


def cells(placement: dict) -> set[tuple[int, int]]:
    return {(placement["row"] + placement["dr"] * i, placement["col"] + placement["dc"] * i)
            for i in range(len(placement["word"]))}


PAPER_COLUMNS = 19  # squares of 8.5 mm that fit across an A4 worksheet


def _crossword_attempt(words: list[str], first: int) -> dict:
    """One layout, starting with words[first]. Same steps and tie-breaks as crosswordAttempt in the engine."""
    squares: dict[tuple[int, int], tuple[str, int]] = {}  # position: (letter, axes: 1 across, 2 down)
    placed: list[dict] = []
    pending = sorted(range(len(words)), key=lambda i: (-len(words[i]), i))

    def bounds(extra: list[dict]) -> tuple[int, int, int, int]:
        everything = placed + extra
        return (min(p["row"] for p in everything), min(p["col"] for p in everything),
                max(p["row"] + p["dr"] * (len(p["word"]) - 1) for p in everything),
                max(p["col"] + p["dc"] * (len(p["word"]) - 1) for p in everything))

    def place(index: int, row: int, col: int, dr: int, dc: int) -> dict:
        return {"word": words[index], "index": index, "row": row, "col": col, "dr": dr, "dc": dc}

    def put(p: dict) -> None:
        for i, letter in enumerate(p["word"]):
            where = p["row"] + p["dr"] * i, p["col"] + p["dc"] * i
            squares[where] = letter, squares.get(where, ("", 0))[1] | (2 if p["dr"] else 1)
        placed.append(p)

    def fits(p: dict) -> bool:
        row, col, dr, dc, size = p["row"], p["col"], p["dr"], p["dc"], len(p["word"])
        if (row - dr, col - dc) in squares or (row + dr * size, col + dc * size) in squares:
            return False
        crosses = 0
        for i, letter in enumerate(p["word"]):
            r, c = row + dr * i, col + dc * i
            if (r, c) in squares:
                there, axes = squares[r, c]
                if there != letter or axes & (2 if dr else 1):
                    return False
                crosses += 1
            elif (r + dc, c + dr) in squares or (r - dc, c - dr) in squares:
                return False
        return crosses > 0

    def best(index: int) -> dict | None:
        found, area = None, float("inf")
        for (row, col), (there, _) in squares.items():
            for i, letter in enumerate(words[index]):
                if letter != there:
                    continue
                for dr, dc in ((0, 1), (1, 0)):
                    p = place(index, row - dr * i, col - dc * i, dr, dc)
                    if fits(p):
                        top, left, bottom, right = bounds([p])
                        cost = (bottom - top + 1) * (right - left + 1)
                        if cost < area:
                            found, area = p, cost
        return found

    put(place(pending.pop(first), 0, 0, 0, 1))
    while pending:
        candidate = next((p for p in map(best, pending) if p), None)
        if candidate:
            put(candidate)
            pending.remove(candidate["index"])
        else:  # never drop a word that cannot cross: it goes in a separate group below
            put(place(pending.pop(0), bounds([])[2] + 2, 0, 0, 1))

    top, left, bottom, right = bounds([])
    parents = list(range(len(words)))
    owners: dict[tuple[int, int], int] = {}

    def root(i: int) -> int:
        while parents[i] != i:
            i = parents[i]
        return i

    for p in placed:
        p["row"], p["col"] = p["row"] - top, p["col"] - left
        for where in cells(p):
            if where in owners:
                parents[root(p["index"])] = root(owners[where])
            owners[where] = p["index"]
    return {"placements": placed, "rows": bottom - top + 1, "cols": right - left + 1,
            "groups": len({root(i) for i in range(len(words))})}


def _turned(board: dict) -> dict:
    return {**board, "rows": board["cols"], "cols": board["rows"], "placements": [
        {**p, "row": p["col"], "col": p["row"], "dr": p["dc"], "dc": p["dr"]} for p in board["placements"]]}


def crossword(words: list[str]) -> dict:
    """{placements: [{word, index, row, col, dr, dc, number}], rows, cols, groups}, words in the given order as index."""
    letters = [puzzle_word(word) for word in words]
    boards = [_crossword_attempt(letters, first) for first in range(len(letters))]
    boards += [_turned(board) for board in boards]
    board = min(boards, key=lambda b: (b["groups"], max(0, b["cols"] - PAPER_COLUMNS), b["rows"] * b["cols"]))
    board["placements"].sort(key=lambda p: (p["row"], p["col"], p["index"]))
    numbers: dict[tuple[int, int], int] = {}
    for p in board["placements"]:
        p["number"] = numbers.setdefault((p["row"], p["col"]), len(numbers) + 1)
    return board
