# 🔄 HOW TO RESTART AFTER PYTHON CODE CHANGES

## The Problem
When you change Python code (in `python_chess_plugin/`), the dev server's hot-reload **does NOT restart the Python process**. The Python plugin is managed by the Rust backend and only restarts when you restart the entire application.

## Solution: Full Restart

### Step 1: Stop the Dev Server
In the terminal where `npm run dev` is running:
- Press **Ctrl+C**
- Wait for it to say "Command failed with exit code..."

### Step 2: Close the Application
- Close the En-Croissant window (click X)

### Step 3: Restart
```bash
npm run dev
```

### Step 4: Wait
- Wait for the app to reopen automatically
- Wait for the Python backend to log: "Chess Plugin starting"

### Step 5: Test Again
- Paste your PGN
- Click "Analyze Position"

---

## ✅ WHAT CHANGED

**File**: `python_chess_plugin/src/chess_plugin/game_analyzer.py`
**Line**: 280
**Change**: `game.mainline()` → `game.mainline_moves()`

This fix extracts the actual chess moves from the PGN correctly.

---

## 🧪 EXPECTED RESULT

After restart, when you paste your 42-move Chess.com PGN:

**Backend logs should show**:
```
[chess_plugin.game_analyzer] Extracting moves from mainline
[chess_plugin.game_analyzer] Extracted 83 moves from PGN  ← Should be 83, not 0!
[chess_plugin.game_analyzer] Starting game analysis: 83 moves, depth=22, mode=balanced
```

Then you'll see move-by-move analysis progress:
```
[chess_plugin.game_analyzer] Analyzed move 1 white: d4
[chess_plugin.game_analyzer] Analyzed move 1 black: e6
...
```

Finally:
```
[chess_plugin.game_analyzer] Game analysis complete: White ACPL=X, Black ACPL=Y
```

---

## 🎯 VERIFICATION

**You'll know it worked when**:
1. Backend shows "Extracted 83 moves from PGN" (not 0!)
2. You see move-by-move classifications in the UI
3. Player accuracy percentages appear
4. No more "Game has no moves" error

---

**DO THIS NOW**: Restart the dev server and try again!
