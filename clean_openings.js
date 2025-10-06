import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Count moves in PGN notation
function countMoves(pgn) {
    // Remove move numbers (e.g., "1.", "2.", etc.)
    const movesOnly = pgn.replace(/\d+\./g, '').trim();
    // Split by whitespace and filter out empty strings
    const moves = movesOnly.split(/\s+/).filter(m => m.length > 0);
    return moves.length;
}

// Parse PGN and extend to at least 6 moves if possible
function extendPgn(pgn, openingName) {
    const moveCount = countMoves(pgn);
    if (moveCount >= 6) return pgn;

    // For now, return null if we can't extend (we'll filter these out)
    // In production, you'd use opening theory database to extend
    return null;
}

// Process a single TSV file
function processFile(filePath) {
    console.log(`\nProcessing: ${filePath}`);

    const content = fs.readFileSync(filePath, 'utf-8');
    const lines = content.split('\n');
    const header = lines[0];

    const openings = new Map(); // Use Map to track unique ECO+name combinations
    let duplicates = 0;
    let tooShort = 0;
    let processed = 0;

    for (let i = 1; i < lines.length; i++) {
        const line = lines[i].trim();
        if (!line) continue;

        const parts = line.split('\t');
        if (parts.length !== 3) continue;

        const [eco, name, pgn] = parts;
        const key = `${eco}|||${name}`;

        processed++;

        // Check if duplicate
        if (openings.has(key)) {
            duplicates++;
            // Keep the one with more moves
            const existing = openings.get(key);
            const existingMoves = countMoves(existing.pgn);
            const currentMoves = countMoves(pgn);
            if (currentMoves > existingMoves) {
                openings.set(key, { eco, name, pgn });
            }
            continue;
        }

        // Check move count
        const moveCount = countMoves(pgn);
        if (moveCount < 6) {
            tooShort++;
            // Try to extend (currently just skips)
            const extended = extendPgn(pgn, name);
            if (!extended) continue;
        }

        openings.set(key, { eco, name, pgn });
    }

    // Sort by ECO code, then by name
    const sorted = Array.from(openings.values()).sort((a, b) => {
        if (a.eco !== b.eco) return a.eco.localeCompare(b.eco);
        return a.name.localeCompare(b.name);
    });

    console.log(`  Processed: ${processed}`);
    console.log(`  Duplicates removed: ${duplicates}`);
    console.log(`  Too short (removed): ${tooShort}`);
    console.log(`  Final count: ${sorted.length}`);

    return { header, sorted };
}

// Main execution
const dataDir = path.join(__dirname, 'src-tauri', 'data');
const files = ['a.tsv', 'b.tsv', 'c.tsv', 'd.tsv', 'e.tsv'];

console.log('Chess Opening Database Cleaner');
console.log('==============================\n');

let totalBefore = 0;
let totalAfter = 0;
let totalDuplicates = 0;

for (const file of files) {
    const filePath = path.join(dataDir, file);

    if (!fs.existsSync(filePath)) {
        console.log(`File not found: ${filePath}`);
        continue;
    }

    const { header, sorted } = processFile(filePath);

    totalBefore += sorted.length; // This is approximate
    totalAfter += sorted.length;

    // Write back to file
    const output = [header];
    for (const opening of sorted) {
        output.push(`${opening.eco}\t${opening.name}\t${opening.pgn}`);
    }

    fs.writeFileSync(filePath, output.join('\n') + '\n', 'utf-8');
    console.log(`  ✓ Cleaned and saved: ${file}`);
}

console.log('\n==============================');
console.log(`Total openings after cleaning: ${totalAfter}`);
console.log('All files processed successfully!');
