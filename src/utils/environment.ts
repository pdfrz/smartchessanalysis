/**
 * Environment detection and compatibility utilities
 */

// Check if we're running in Tauri (desktop) or browser environment
export const isTauri = typeof window !== 'undefined' && '__TAURI__' in window;
export const isBrowser = !isTauri;

// Mock Tauri commands for browser environment
export const createMockCommands = () => ({
  closeSplashscreen: async () => Promise.resolve(),
  getBestMoves: async () => Promise.resolve(null),
  killEngines: async () => Promise.resolve(),
  stopEngine: async () => Promise.resolve(),
  killEngine: async () => Promise.resolve(),
  getEngineConfig: async () => Promise.resolve({ options: [] }),
  downloadFile: async () => Promise.resolve(),
  setFileAsExecutable: async () => Promise.resolve(),
  fileExists: async () => Promise.resolve(false),
  getFileMetadata: async () => Promise.resolve({ last_modified: 0 }),
  isBmi2Compatible: async () => Promise.resolve(false),
  analyzeGame: async () => Promise.resolve([]),
});

// Mock Tauri events for browser environment
export const createMockEvents = () => ({
  bestMovesPayload: {
    listen: () => Promise.resolve(() => {}),
  },
  engineLog: {
    listen: () => Promise.resolve(() => {}),
  },
  downloadProgress: {
    listen: () => Promise.resolve(() => {}),
  },
});

// Mock Tauri plugins for browser environment
export const createMockPlugins = () => ({
  attachConsole: async () => () => {},
  info: (message: string) => console.log(`[INFO] ${message}`),
  getMatches: async () => ({ args: { file: { occurrences: 0, value: null } } }),
  getCurrentWindow: () => ({
    setDecorations: () => {},
  }),
  ask: async (message: string) => confirm(message),
  message: async (message: string) => alert(message),
  open: async () => null,
  resolve: async (...paths: string[]) => paths.join('/'),
  appDataDir: async () => '/app-data',
  documentDir: async () => '/documents',
  appLogDir: async () => '/logs',
});

export const createBrowserCompatibleBindings = () => {
  if (isTauri) {
    // In Tauri environment, use actual bindings
    return {
      // These will be replaced by actual imports when in Tauri
      needsActualImports: true,
    };
  }

  // In browser environment, use mocks
  return {
    commands: createMockCommands(),
    events: createMockEvents(),
    plugins: createMockPlugins(),
  };
};
