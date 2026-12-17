# SPDX-License-Identifier: Apache-2.0
"""test_g2048.py: 2048 in the hub on the real firmware code in the emulator (apps/_lib/apprig.py). Boards are set through the save file. Checks the slides and merges in the four
directions (one merge per tile per move), the new tile after a move and none after a move that changes nothing, the score and best, 2048, game over, that the board does not
pass its swipes to the screen (the gesture-bubble flag), "Hold: new game", the save file and the unload."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_lib"))
from apprig import AppRig, Results, need, f3x, GESTURE, LONG
F3X = f3x("g2048"); SAV = "/user/2048.sav"; L, R, U, D = 1, 2, 4, 8

def board(rows): return bytes(sum(rows, []))
def save(cells, score=0, best=0): return struct.pack("<3I", 0x38343032, score, best) + cells

def main():
    if not need(F3X): return 0
    ok = Results(); r = AppRig(F3X)
    def open_with(cells, score=0, best=0):
        r.files[SAV] = save(cells, score, best); root = r.open(); k = r.children(root)
        b = k[2]; tiles = r.children(b); return root, k[0], k[1], b, tiles, k[3]
    def grid(tiles): return [[r.text(r.labels(tiles[4 * y + x])[0]) for x in range(4)] for y in range(4)]
    def cells(): return list(r.files[SAV][12:28])
    def swipe(b, d): r.gest = d; r.ev(b, GESTURE)
    root, top, sc, b, tiles, new = open_with(board([[1, 1, 2, 2], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]))
    ok("opens a saved board: 2 2 4 4 in the top row", grid(tiles)[0] == ["2", "2", "4", "4"] and r.text(sc) == "Score 0  Best 0", (grid(tiles)[0], r.text(sc)))
    ok("the board's gesture-bubble flag (bit 15) is cleared, so LVGL gives its swipes to the board, not the screen (on the watch: untested)", not (r.e.u32(b + 0x24) & (1 << 15)) and (r.e.u32(r.children(b)[0] + 0x24) & 2) == 0)
    swipe(b, L); g = grid(tiles)
    ok("swipe left: 4 8 in the top row (2+2, 4+4: each tile merges once), score 12", g[0][:2] == ["4", "8"] and r.text(sc) == "Score 12  Best 12", (g, r.text(sc)))
    ok("... one new tile (2 or 4) in a free cell", sum(1 for row in g for v in row if v) == 3 and [v for i, v in enumerate(sum(g, [])) if i > 1 and v] in (["2"], ["4"]), g)
    r.gesture(2); r.calls.clear()
    root, top, sc, b, tiles, new = open_with(board([[1, 0, 0, 0], [1, 0, 0, 0], [2, 0, 0, 0], [3, 0, 0, 0]]))
    swipe(b, L); g = grid(tiles)
    ok("a swipe that changes nothing adds no tile", [row[0] for row in g] == ["2", "2", "4", "8"] and sum(1 for row in g for v in row if v) == 4, g)
    swipe(b, U); g = grid(tiles)
    ok("swipe up: 4 4 8 in the first column (2+2 at the top), plus one new tile", [row[0] for row in g][:3] == ["4", "4", "8"] and sum(1 for row in g for v in row if v) == 4, g)
    r.gesture(2)
    root, top, sc, b, tiles, new = open_with(board([[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [1, 1, 1, 0]]))
    swipe(b, R); g = grid(tiles)
    ok("swipe right on 2 2 2 _: _ _ 2 4 (the pair nearest the wall merges)", g[3] == ["", "", "2", "4"] or g[3][2:] == ["2", "4"], g[3])
    swipe(b, D); r.gesture(2)
    root, top, sc, b, tiles, new = open_with(board([[10, 10, 0, 0], [0] * 4, [0] * 4, [0] * 4]), 5000, 9000)
    r.calls.clear(); swipe(b, L)
    ok("1024 + 1024: 2048, title '2048!', score +2048", grid(tiles)[0][0] == "2048" and r.text(top) == "2048!" and r.text(sc) == "Score 7048  Best 9000", (grid(tiles)[0], r.text(top), r.text(sc)))
    r.gesture(2)
    stuck = board([[1, 2, 1, 2], [2, 1, 2, 1], [1, 2, 1, 2], [2, 1, 2, 1]])
    root, top, sc, b, tiles, new = open_with(stuck)
    ok("a saved full board with no move: 'Game over' on opening", r.text(top) == "Game over", r.text(top)); r.gesture(2)
    last = board([[3, 4, 3, 4], [4, 3, 4, 3], [3, 4, 3, 4], [0, 6, 5, 6]])
    root, top, sc, b, tiles, new = open_with(last)
    r.calls.clear(); swipe(b, R); ok("a swipe that cannot move anything: still playing", r.text(top) == "2048" and not r.motors(4))
    swipe(b, L)
    ok("the last move (left): the new tile fills the board, no move is left: 'Game over', a long buzz", r.text(top) == "Game over" and r.motors(4) and grid(tiles)[3][:3] == ["64", "32", "64"], (r.text(top), r.calls, grid(tiles)[3]))
    r.click(new); ok("a tap on 'Hold: new game' does nothing", r.text(top) == "Game over")
    r.ev(new, LONG); g = grid(tiles)
    ok("hold it: a new game, two tiles, score 0, best kept", r.text(top) == "2048" and sum(1 for row in g for v in row if v) == 2 and r.text(sc).startswith("Score 0  Best "), (g, r.text(sc)))
    swipe(b, L); swipe(b, U); r.run(3500, 500)
    c = cells(); ok("saved 3 s after a move, the same board as shown", [("" if v == 0 else str(1 << v)) for v in c] == sum(grid(tiles), []), (c, grid(tiles)))
    st, code = r.close(); ok("closing: freed", st in r.freed and code in r.freed)
    ok("no callback into the unloaded code", r.unloaded_ok(code) is None)
    shown = None; root = r.open(); k = r.children(root)
    ok("reopened: the game goes on (same board)", [("" if v == 0 else str(1 << v)) for v in c] == sum(grid(r.children(k[2])), []))
    return ok.done()
sys.exit(main())
