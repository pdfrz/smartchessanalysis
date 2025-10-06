# Build Modes Explained

## Current Setup: ✅ Windows Desktop App

Your project is **already configured** as a Windows desktop application using Tauri.

---

## Architecture

```
┌─────────────────────────────────────┐
│   Windows Application (.exe)        │
├─────────────────────────────────────┤
│  Tauri Window (Native)              │
│  ┌───────────────────────────────┐  │
│  │   WebView                     │  │
│  │   (React UI - Bundled)        │  │
│  └───────────────────────────────┘  │
├─────────────────────────────────────┤
│  Rust Backend                       │
│  - Game Analysis Engine             │
│  - Stockfish Integration            │
│  - Database Access                  │
└─────────────────────────────────────┘
```

**This is NOT a web app** - it's a desktop app that uses web technologies for UI.

---

## Build Commands

### 1. **Development Mode** (Hot Reload)
```bash
pnpm dev
```

**What happens**:
- Starts Vite dev server (localhost:1420)
- Opens Tauri window pointing to dev server
- **Runs as Windows application** (not browser)
- Hot reload enabled for development

**Use for**: Active development, debugging

---

### 2. **Production Build** (Standalone .exe)
```bash
pnpm build
```

**What happens**:
- Runs TypeScript compilation check
- Builds React app with Vite
- Compiles Rust backend
- Creates `en-croissant.exe` in `src-tauri/target/release/`

**Output**:
- ✅ Standalone Windows executable
- ✅ No web server required
- ✅ Fully offline capable
- ❌ No installer (just .exe file)

**Use for**: Quick testing of release build

---

### 3. **Full Build** (With Installer)
```bash
pnpm tauri build
```

**What happens**:
- Same as `pnpm build`
- PLUS creates Windows installer
- PLUS creates update artifacts

**Output locations**:
```
src-tauri/target/release/
├── en-croissant.exe              ← Standalone executable
└── bundle/
    ├── msi/
    │   └── en-croissant.msi      ← Windows installer
    └── nsis/
        └── en-croissant-setup.exe ← NSIS installer
```

**Use for**: Distribution to users

---

## Configuration Files

### `tauri.conf.json`
```json
{
  "build": {
    "beforeBuildCommand": "pnpm build-vite",  // Builds React
    "frontendDist": "../dist",                // Bundles React into .exe
    "devUrl": "http://localhost:1420"        // Dev server (dev mode only)
  },
  "bundle": {
    "active": true,                          // Enable bundling
    "targets": "all",                        // All Windows formats
    "resources": [
      "engines/stockfish.exe"                // Bundle Stockfish
    ]
  }
}
```

### `package.json` scripts
```json
{
  "dev": "tauri dev",              // Development mode
  "build": "tauri build --no-bundle", // Build .exe only
  "tauri": "tauri"                 // Full build with installer
}
```

---

## What's Bundled in the .exe

When you run `pnpm build`, the final `en-croissant.exe` contains:

✅ **Included (Embedded)**:
- Entire React application (HTML, CSS, JS)
- All chess piece images
- Board themes
- Sound effects
- Rust compiled code
- WebView runtime

✅ **Bundled Separately** (in same folder):
- Stockfish engine (`stockfish.exe`)
- Opening database files (`a.tsv`, `b.tsv`, etc.)

❌ **NOT Included**:
- Web server (not needed!)
- Node.js (not needed!)
- Source code (compiled only)

---

## Common Misconceptions

### ❌ "It's running in a browser"
**FALSE** - It runs in a native Windows window with embedded WebView (like Electron, but lighter)

### ❌ "I need a web server"
**FALSE** - Production build has all assets embedded

### ❌ "Users need to install Node.js"
**FALSE** - Final .exe is completely standalone

### ✅ "It's a native Windows app using web UI"
**TRUE** - Best of both worlds!

---

## Distribution Options

### Option 1: Portable .exe
```bash
pnpm build
```
Give users: `src-tauri/target/release/en-croissant.exe`

**Pros**:
- No installation needed
- Can run from USB drive
- No registry changes

**Cons**:
- User must manually place Stockfish
- No automatic updates
- No start menu integration

---

### Option 2: MSI Installer
```bash
pnpm tauri build
```
Give users: `src-tauri/target/release/bundle/msi/en-croissant.msi`

**Pros**:
- Proper installation (Program Files)
- Start menu shortcuts
- Automatic Stockfish bundling
- Clean uninstall

**Cons**:
- Requires installation
- Larger download size

---

### Option 3: NSIS Installer (Recommended)
```bash
pnpm tauri build
```
Give users: `src-tauri/target/release/bundle/nsis/en-croissant-setup.exe`

**Pros**:
- Professional installer experience
- Auto-update support configured
- Custom install location
- Desktop shortcuts

**Cons**:
- Slightly larger file size

---

## How to Verify It's NOT Web Mode

Run production build:
```bash
pnpm build
cd src-tauri/target/release
./en-croissant.exe
```

Then:
1. ✅ Disconnect from internet
2. ✅ Close all browsers
3. ✅ Run `en-croissant.exe`
4. ✅ Application still works perfectly

**This proves it's a standalone desktop app!**

---

## If You Want Pure CLI (No GUI)

If you want a **command-line only** version:

1. Remove React frontend
2. Build just the Rust backend:
```bash
cd src-tauri
cargo build --release --bin en-croissant
```

But this would lose all the UI - not recommended.

---

## Summary

| Feature | Current Setup | Web App | Pure Desktop |
|---------|--------------|---------|---------------|
| Runs offline | ✅ Yes | ❌ No | ✅ Yes |
| Needs browser | ❌ No | ✅ Yes | ❌ No |
| Standalone .exe | ✅ Yes | ❌ No | ✅ Yes |
| Web technologies | ✅ Yes (UI only) | ✅ Yes | ❌ No |
| Native performance | ✅ Yes (Rust) | ❌ No | ✅ Yes |
| Easy UI development | ✅ Yes (React) | ✅ Yes | ❌ No |

**Verdict**: You have the **best of both worlds** - native performance with modern UI!

---

## Quick Start

**To build Windows app right now**:

```bash
# Install dependencies (if not done)
pnpm install

# Build production .exe
pnpm build

# Find your .exe at:
# src-tauri/target/release/en-croissant.exe
```

**To create installer**:
```bash
pnpm tauri build

# Find installer at:
# src-tauri/target/release/bundle/nsis/en-croissant-setup.exe
```

Done! 🎉
