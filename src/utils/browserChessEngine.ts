/**
 * Browser-compatible chess engine using Web Workers or local analysis
 * This provides basic analysis functionality when Stockfish isn't available
 */

export interface BrowserBestMove {
  move: string;
  score: number;
  depth: number;
  nodes: number;
  pv: string[];
}

export interface BrowserAnalysisResult {
  bestMove: BrowserBestMove;
  evaluation: number;
  depth: number;
}

// Simple piece values for basic evaluation
const PIECE_VALUES = {
  'p': 100, 'n': 320, 'b': 330, 'r': 500, 'q': 900, 'k': 20000,
  'P': 100, 'N': 320, 'B': 330, 'R': 500, 'Q': 900, 'K': 20000
};

/**
 * Basic material evaluation function
 */
export function evaluatePosition(fen: string): number {
  const pieces = fen.split(' ')[0];
  let evaluation = 0;
  
  for (const char of pieces) {
    if (char in PIECE_VALUES) {
      const value = PIECE_VALUES[char as keyof typeof PIECE_VALUES];
      evaluation += char === char.toUpperCase() ? value : -value;
    }
  }
  
  return evaluation;
}

/**
 * Mock chess engine for browser environment
 * Provides basic analysis using simple evaluation
 */
export class BrowserChessEngine {
  private isRunning: boolean = false;

  async getBestMoves(
    fen: string,
    moves: string[],
    depth: number = 10,
    multiPv: number = 1
  ): Promise<BrowserBestMove[]> {
    this.isRunning = true;
    
    // Simulate engine thinking time
    await new Promise(resolve => setTimeout(resolve, 500));
    
    if (!this.isRunning) {
      throw new Error('Analysis stopped');
    }

    // Basic mock analysis - in a real implementation, you could use:
    // - A JavaScript chess engine like Stockfish.js
    // - A web worker for more complex analysis
    // - An online API for analysis
    
    const evaluation = evaluatePosition(fen);
    
    const mockMoves: BrowserBestMove[] = [];
    for (let i = 0; i < multiPv; i++) {
      mockMoves.push({
        move: `e2e4`, // Mock move
        score: evaluation + (i * -50), // Slightly different scores
        depth: depth,
        nodes: 1000 * depth,
        pv: [`e2e4`, `e7e5`] // Mock principal variation
      });
    }
    
    this.isRunning = false;
    return mockMoves;
  }

  stop(): void {
    this.isRunning = false;
  }

  isActive(): boolean {
    return this.isRunning;
  }
}

// Global instance for browser mode
export const browserEngine = new BrowserChessEngine();

/**
 * Create a notification for browser users about limited functionality
 */
export function showBrowserModeNotification(): void {
  const notification = document.createElement('div');
  notification.style.cssText = `
    position: fixed;
    top: 20px;
    right: 20px;
    background: #2c2e33;
    color: white;
    padding: 15px;
    border-radius: 8px;
    z-index: 1000;
    max-width: 300px;
    box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    font-family: system-ui, sans-serif;
    font-size: 14px;
  `;
  
  notification.innerHTML = `
    <div style="font-weight: bold; margin-bottom: 8px;">🌐 Browser Mode</div>
    <div style="margin-bottom: 8px;">Limited analysis available. For full Stockfish analysis, use the desktop app.</div>
    <button onclick="this.parentElement.remove()" style="
      background: #1976d2;
      color: white;
      border: none;
      padding: 6px 12px;
      border-radius: 4px;
      cursor: pointer;
      font-size: 12px;
    ">Got it</button>
  `;
  
  document.body.appendChild(notification);
  
  // Auto-remove after 10 seconds
  setTimeout(() => {
    if (notification.parentElement) {
      notification.remove();
    }
  }, 10000);
}
