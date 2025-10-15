# 🧪 TESTING GUIDE - EPL Classification System

## ✅ CRITICAL FIX APPLIED

**Fixed**: PGN detection now works with or without spaces (e.g., both `"1. e4"` and `"1.e4"`)

---

## 🎯 TEST NOW

### Step 1: Open the Application
The dev server is starting. Open: **http://localhost:1420/**

### Step 2: Navigate to "Python Analysis"
Click on "Python Analysis" in the navigation menu.

### Step 3: Paste This Test PGN
```
1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4 Bb4+
```

### Step 4: Click "Analyze Position"

### Step 5: Check Browser Console (F12)
You should see:
```
=== ANALYSIS DEBUG ===
isPGN: true
  hasPGNHeaders: false
  hasMoveNotation: true
  hasMultipleMoves: true
=== RUNNING GAME ANALYSIS ===
```

**If you see `=== RUNNING POSITION ANALYSIS ===` instead, the PGN detection still failed!**

### Step 6: Check Backend Logs (Terminal)
You should see:
```
[chess_plugin.game_analyzer] Analyzing game: mode=balanced, include_leela=False
[chess_plugin.game_analyzer] Move 1 (white): e4 - BEST (EPL: 0.000)
[chess_plugin.game_analyzer] Move 1 (black): e5 - EXCELLENT (EPL: 0.015)
...
[chess_plugin.game_analyzer] Game analysis complete: 12 moves analyzed
```

### Step 7: Check Frontend Display
You should see:
- **✅ Player Statistics Card** with accuracy percentages
- **✅ Move-by-Move List** with classifications (BEST, EXCELLENT, GOOD, etc.)
- **✅ EPL Values** for each move
- **✅ Move Count Badges** (e.g., "5 Best", "3 Excellent", etc.)

---

## ❌ TROUBLESHOOTING

### Problem 1: Still seeing "best lines"
**Cause**: PGN detection still failing
**Check**: Browser console - does it say `isPGN: true` or `isPGN: false`?
**Fix**: Make sure the dev server reloaded with the new code

### Problem 2: "result.data.substring is not a function"
**Cause**: Backend returning null or object instead of string
**Check**: Browser console - what does `result.data type:` say?
**Fix**: Already fixed in the code with try/catch

### Problem 3: Backend shows "analyze" not "analyze_game"
**Cause**: PGN detection regex not matching your input
**Solution**: Add PGN headers like `[Event "Test"]` before the moves

---

## 📋 NEXT FEATURES TO IMPLEMENT

Once game analysis works:

### Feature 1: Enhanced Leela Integration
- Full WDL (Win/Draw/Loss) output
- Policy network values
- Strategic insights
- See: `IMPLEMENTATION_PLAN.md` Step 2

### Feature 2: Move-by-Move Progress Logging
- Real-time progress updates
- Terminal logging of each move
- Progress bar in UI
- See: `IMPLEMENTATION_PLAN.md` Step 3

---

## 🚀 QUICK REFERENCE

**Test PGN** (paste into input):
```
1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6
```

**Expected Console Output**:
- ` isPGN: true`
- `=== RUNNING GAME ANALYSIS ===`
- `result.status: success`
- `Parsed game analysis: {moveCount: 12, ...}`

**Expected Backend Output**:
- `Analyzing game: mode=balanced`
- `Move 1 (white): e4 - BEST (EPL: 0.000)`
- `Game analysis complete: 12 moves analyzed`

**Expected Frontend Output**:
- Player accuracy: "98.5%"
- Move classifications visible
- EPL values shown
- Statistics badges present

---

**TRY IT NOW!** The dev server should be ready at http://localhost:1420/
