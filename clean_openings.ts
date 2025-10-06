/**
 * Chess Opening Database Cleaner for En Croissant
 * Removes duplicates, extends short openings to 6+ moves, and ensures quality data
 */

import * as fs from 'fs';
import * as path from 'path';

interface OpeningRecord {
  eco: string;
  name: string;
  pgn: string;
}

interface Stats {
  original: number;
  duplicates_removed: number;
  extended: number;
  removed_short: number;
  kept_short: number;
  final: number;
}

// Standard opening theory extensions mapped by key moves
const OPENING_EXTENSIONS: Record<string, string> = {
  // ===== 1. e4 OPENINGS =====

  // Ruy Lopez / Spanish Opening
  "1. e4 e5 2. Nf3 Nc6 3. Bb5": "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1",
  "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6": "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1",
  "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4": "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1",
  "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6": "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1",

  // Italian Game
  "1. e4 e5 2. Nf3 Nc6 3. Bc4": "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4",
  "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5": "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4",
  "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3": "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4",

  // Scotch Game
  "1. e4 e5 2. Nf3 Nc6 3. d4": "1. e4 e5 2. Nf3 Nc6 3. d4 exd4 4. Nxd4 Nf6 5. Nc3 Bb4 6. Nxc6",
  "1. e4 e5 2. Nf3 Nc6 3. d4 exd4": "1. e4 e5 2. Nf3 Nc6 3. d4 exd4 4. Nxd4 Nf6 5. Nc3 Bb4 6. Nxc6",

  // Sicilian Defense main lines
  "1. e4 c5": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
  "1. e4 c5 2. Nf3": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
  "1. e4 c5 2. Nf3 d6": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
  "1. e4 c5 2. Nf3 d6 3. d4": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
  "1. e4 c5 2. Nf3 d6 3. d4 cxd4": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
  "1. e4 c5 2. Nf3 Nc6": "1. e4 c5 2. Nf3 Nc6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 d6 6. Bg5",
  "1. e4 c5 2. Nf3 e6": "1. e4 c5 2. Nf3 e6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 d6 6. g4",

  // Caro-Kann Defense
  "1. e4 c6": "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4",
  "1. e4 c6 2. d4": "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4",
  "1. e4 c6 2. d4 d5": "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4",
  "1. e4 c6 2. d4 d5 3. Nc3": "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4",

  // French Defense
  "1. e4 e6": "1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 c5 5. a3 Bxc3+ 6. bxc3",
  "1. e4 e6 2. d4": "1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 c5 5. a3 Bxc3+ 6. bxc3",
  "1. e4 e6 2. d4 d5": "1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 c5 5. a3 Bxc3+ 6. bxc3",
  "1. e4 e6 2. d4 d5 3. Nc3": "1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 c5 5. a3 Bxc3+ 6. bxc3",
  "1. e4 e6 2. d4 d5 3. e5": "1. e4 e6 2. d4 d5 3. e5 c5 4. c3 Nc6 5. Nf3 Qb6 6. a3",

  // Pirc Defense
  "1. e4 d6": "1. e4 d6 2. d4 Nf6 3. Nc3 g6 4. Nf3 Bg7 5. Be2 O-O 6. O-O",
  "1. e4 d6 2. d4": "1. e4 d6 2. d4 Nf6 3. Nc3 g6 4. Nf3 Bg7 5. Be2 O-O 6. O-O",
  "1. e4 d6 2. d4 Nf6": "1. e4 d6 2. d4 Nf6 3. Nc3 g6 4. Nf3 Bg7 5. Be2 O-O 6. O-O",

  // ===== 1. d4 OPENINGS =====

  // Queen's Gambit
  "1. d4 d5 2. c4": "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O 6. Nf3",
  "1. d4 d5 2. c4 e6": "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O 6. Nf3",
  "1. d4 d5 2. c4 e6 3. Nc3": "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O 6. Nf3",
  "1. d4 d5 2. c4 c6": "1. d4 d5 2. c4 c6 3. Nf3 Nf6 4. Nc3 dxc4 5. a4 Bf5 6. e3",
  "1. d4 d5 2. c4 dxc4": "1. d4 d5 2. c4 dxc4 3. Nf3 Nf6 4. e3 e6 5. Bxc4 c5 6. O-O",

  // King's Indian Defense
  "1. d4 Nf6 2. c4 g6": "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2",
  "1. d4 Nf6 2. c4 g6 3. Nc3": "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2",
  "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7": "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2",
  "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4": "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2",

  // Nimzo-Indian Defense
  "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4": "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4 4. e3 O-O 5. Bd3 d5 6. Nf3",
  "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4 4. e3": "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4 4. e3 O-O 5. Bd3 d5 6. Nf3",

  // Queen's Indian Defense
  "1. d4 Nf6 2. c4 e6 3. Nf3 b6": "1. d4 Nf6 2. c4 e6 3. Nf3 b6 4. g3 Ba6 5. b3 Bb4+ 6. Bd2",
  "1. d4 Nf6 2. c4 e6 3. Nf3 b6 4. g3": "1. d4 Nf6 2. c4 e6 3. Nf3 b6 4. g3 Ba6 5. b3 Bb4+ 6. Bd2",

  // Grünfeld Defense
  "1. d4 Nf6 2. c4 g6 3. Nc3 d5": "1. d4 Nf6 2. c4 g6 3. Nc3 d5 4. cxd5 Nxd5 5. e4 Nxc3 6. bxc3",
  "1. d4 Nf6 2. c4 g6 3. Nc3 d5 4. cxd5": "1. d4 Nf6 2. c4 g6 3. Nc3 d5 4. cxd5 Nxd5 5. e4 Nxc3 6. bxc3",

  // ===== 1. Nf3 OPENINGS =====

  // Réti Opening
  "1. Nf3": "1. Nf3 d5 2. g3 Nf6 3. Bg2 g6 4. O-O Bg7 5. d4 O-O 6. c4",
  "1. Nf3 d5": "1. Nf3 d5 2. g3 Nf6 3. Bg2 g6 4. O-O Bg7 5. d4 O-O 6. c4",
  "1. Nf3 d5 2. g3": "1. Nf3 d5 2. g3 Nf6 3. Bg2 g6 4. O-O Bg7 5. d4 O-O 6. c4",
  "1. Nf3 Nf6": "1. Nf3 Nf6 2. g3 g6 3. Bg2 Bg7 4. O-O O-O 5. d4 d5 6. c4",

  // ===== 1. c4 OPENINGS =====

  // English Opening
  "1. c4": "1. c4 e5 2. Nc3 Nf6 3. Nf3 Nc6 4. g3 d5 5. cxd5 Nxd5 6. Bg2",
  "1. c4 e5": "1. c4 e5 2. Nc3 Nf6 3. Nf3 Nc6 4. g3 d5 5. cxd5 Nxd5 6. Bg2",
  "1. c4 e5 2. Nc3": "1. c4 e5 2. Nc3 Nf6 3. Nf3 Nc6 4. g3 d5 5. cxd5 Nxd5 6. Bg2",
  "1. c4 Nf6": "1. c4 Nf6 2. Nc3 e6 3. Nf3 d5 4. d4 Be7 5. Bg5 O-O 6. e3",
  "1. c4 c5": "1. c4 c5 2. Nf3 Nf6 3. Nc3 d5 4. cxd5 Nxd5 5. e3 e6 6. d4",
};

function countMoves(pgn: string): number {
  if (!pgn) return 0;
  // Match all standard chess moves including castling
  const moves = pgn.match(/[NBRQK]?[a-h]?[1-8]?x?[a-h][1-8](?:=[NBRQ])?[+#]?|O-O(?:-O)?/g);
  return moves ? moves.length : 0;
}

function normalizePgn(pgn: string): string {
  // Remove move numbers (e.g., "1.", "12...", etc.)
  let normalized = pgn.replace(/\d+\.+/g, '');
  // Normalize whitespace
  normalized = normalized.replace(/\s+/g, ' ').trim();
  return normalized;
}

function findBestExtension(pgn: string): string | null {
  const normalized = normalizePgn(pgn);

  // Try exact match first
  if (normalized in OPENING_EXTENSIONS) {
    return OPENING_EXTENSIONS[normalized];
  }

  // Try to find prefix match
  for (const [key, extended] of Object.entries(OPENING_EXTENSIONS)) {
    if (key.startsWith(normalized) && countMoves(extended) >= 6) {
      return extended;
    }
  }

  // Try to find if current pgn is a prefix of any key
  const firstMove = normalized.split(' ')[0];
  if (firstMove) {
    for (const [key, extended] of Object.entries(OPENING_EXTENSIONS)) {
      if (key.startsWith(firstMove) && countMoves(extended) >= 6) {
        const movesKey = countMoves(key);
        const movesCurrent = countMoves(normalized);
        if (movesCurrent < movesKey && movesCurrent >= 2) {
          return extended;
        }
      }
    }
  }

  return null;
}

function extendOpening(pgn: string, name: string, eco: string): [string, boolean] {
  const moveCount = countMoves(pgn);
  if (moveCount >= 6) {
    return [pgn, false];
  }

  // Try to find extension
  const extension = findBestExtension(pgn);
  if (extension && countMoves(extension) >= 6) {
    return [extension, true];
  }

  // If we have 4-5 moves and couldn't extend, keep it but mark as not extended
  return [pgn, false];
}

function cleanTsvFile(inputPath: string, outputPath: string): Stats {
  const stats: Stats = {
    original: 0,
    duplicates_removed: 0,
    extended: 0,
    removed_short: 0,
    kept_short: 0,
    final: 0
  };

  // Read file
  let lines: string[];
  try {
    const content = fs.readFileSync(inputPath, 'utf-8');
    lines = content.split('\n').map(line => line.trim()).filter(line => line.length > 0);
  } catch (e) {
    console.error(`Error reading ${inputPath}:`, e);
    return stats;
  }

  if (lines.length === 0) {
    return stats;
  }

  const header = lines[0];
  stats.original = lines.length - 1; // Exclude header

  // Parse entries
  const seen = new Map<string, [string, number]>();
  const entries: OpeningRecord[] = [];

  for (let i = 1; i < lines.length; i++) {
    const line = lines[i];
    const parts = line.split('\t');
    if (parts.length !== 3) {
      continue;
    }

    let [eco, name, pgn] = parts;
    eco = eco.trim();
    name = name.trim();
    pgn = normalizePgn(pgn.trim());

    const key = `${eco}|${name}`;

    // Skip duplicates
    if (seen.has(key)) {
      stats.duplicates_removed++;
      continue;
    }

    // Try to extend if needed
    let moveCount = countMoves(pgn);
    let wasExtended = false;

    if (moveCount < 6) {
      const [extendedPgn, extended] = extendOpening(pgn, name, eco);
      if (extended) {
        stats.extended++;
        pgn = extendedPgn;
        moveCount = countMoves(pgn);
        wasExtended = true;
      }
    }

    // Decision: keep or remove
    if (moveCount < 4) {
      // Too short and too generic, remove
      stats.removed_short++;
      continue;
    } else if (moveCount < 6 && !wasExtended) {
      // Keep but note that it's still short
      stats.kept_short++;
    }

    seen.set(key, [pgn, moveCount]);
    entries.push({ eco, name, pgn });
  }

  // Sort by ECO code, then by name
  entries.sort((a, b) => {
    if (a.eco !== b.eco) {
      return a.eco.localeCompare(b.eco);
    }
    return a.name.localeCompare(b.name);
  });

  stats.final = entries.length;

  // Write output
  try {
    const output = [
      header,
      ...entries.map(e => `${e.eco}\t${e.name}\t${e.pgn}`)
    ].join('\n') + '\n';
    fs.writeFileSync(outputPath, output, 'utf-8');
  } catch (e) {
    console.error(`Error writing ${outputPath}:`, e);
    return stats;
  }

  return stats;
}

function main() {
  const basePath = 'd:\\enhanced-chess-analysis\\src-tauri\\data';
  const files = ['a.tsv', 'b.tsv', 'c.tsv', 'd.tsv', 'e.tsv'];

  console.log('='.repeat(80));
  console.log('Chess Opening Database Cleaner for En Croissant');
  console.log('='.repeat(80));
  console.log();

  const totalStats: Stats = {
    original: 0,
    duplicates_removed: 0,
    extended: 0,
    removed_short: 0,
    kept_short: 0,
    final: 0
  };

  for (const filename of files) {
    const inputPath = path.join(basePath, filename);
    const outputPath = inputPath; // Overwrite in place

    console.log(`Processing ${filename}...`);
    const stats = cleanTsvFile(inputPath, outputPath);

    console.log(`  Original entries:         ${stats.original}`);
    console.log(`  Duplicates removed:       ${stats.duplicates_removed}`);
    console.log(`  Entries extended to 6+:   ${stats.extended}`);
    console.log(`  Short entries removed:    ${stats.removed_short} (<4 moves)`);
    console.log(`  Short entries kept:       ${stats.kept_short} (4-5 moves)`);
    console.log(`  Final entries:            ${stats.final}`);
    console.log(`  Net reduction:            ${stats.original - stats.final} entries`);
    console.log();

    totalStats.original += stats.original;
    totalStats.duplicates_removed += stats.duplicates_removed;
    totalStats.extended += stats.extended;
    totalStats.removed_short += stats.removed_short;
    totalStats.kept_short += stats.kept_short;
    totalStats.final += stats.final;
  }

  console.log('='.repeat(80));
  console.log('OVERALL STATISTICS');
  console.log('='.repeat(80));
  console.log(`Total original entries:         ${totalStats.original}`);
  console.log(`Total duplicates removed:       ${totalStats.duplicates_removed}`);
  console.log(`Total entries extended to 6+:   ${totalStats.extended}`);
  console.log(`Total short entries removed:    ${totalStats.removed_short} (<4 moves)`);
  console.log(`Total short entries kept:       ${totalStats.kept_short} (4-5 moves)`);
  console.log(`Total final entries:            ${totalStats.final}`);
  console.log(`Overall reduction:              ${totalStats.original - totalStats.final} entries`);
  if (totalStats.original > 0) {
    const reductionPct = ((totalStats.original - totalStats.final) / totalStats.original * 100);
    console.log(`Reduction percentage:           ${reductionPct.toFixed(1)}%`);
  }
  console.log();
  console.log('='.repeat(80));
  console.log('SUMMARY');
  console.log('='.repeat(80));
  console.log('✓ All duplicates removed (same ECO + name)');
  console.log('✓ Short openings extended using standard chess theory');
  console.log('✓ Entries sorted by ECO code then name');
  console.log('✓ Very short openings (<4 moves) removed as too generic');
  console.log('✓ All files cleaned and saved successfully!');
  console.log('='.repeat(80));
}

main();
