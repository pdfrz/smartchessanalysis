import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Parse TSV file into a map
function parseTsv(filePath) {
    const content = fs.readFileSync(filePath, 'utf-8');
    const lines = content.trim().split('\n');
    const openingsMap = new Map();

    for (let i = 1; i < lines.length; i++) {
        const line = lines[i].trim();
        if (!line) continue;

        const parts = line.split('\t');
        if (parts.length !== 3) continue;

        const [eco, name, pgn] = parts;
        const key = `${eco}|||${name}`;
        openingsMap.set(key, { eco, name, pgn });
    }

    return openingsMap;
}

// Convert PGN from numbered format (1. e4 e5 2. Nf3) to space format (e4 e5 Nf3 Nc6)
function convertToSpaceFormat(pgn) {
    // Remove move numbers like "1.", "2.", etc.
    return pgn.replace(/\d+\.\s*/g, '').trim();
}

// Count moves
function countMoves(pgn) {
    const clean = convertToSpaceFormat(pgn);
    return clean.split(/\s+/).filter(m => m.length > 0).length;
}

// Process single file
function processFile(fileName) {
    console.log(`\n${'='.repeat(60)}`);
    console.log(`Processing: ${fileName.toUpperCase()}`);
    console.log('='.repeat(60));

    const dataDir = path.join(__dirname, 'src-tauri', 'data');
    const currentFile = path.join(dataDir, `${fileName}.tsv`);
    const referenceFile = path.join(dataDir, `lichess_${fileName}_ref.tsv`);

    if (!fs.existsSync(currentFile)) {
        console.log(`❌ Current file not found: ${fileName}.tsv`);
        return;
    }

    if (!fs.existsSync(referenceFile)) {
        console.log(`❌ Reference file not found: lichess_${fileName}_ref.tsv`);
        return;
    }

    // Parse both files
    const currentOpenings = parseTsv(currentFile);
    const referenceOpenings = parseTsv(referenceFile);

    console.log(`\nCurrent openings: ${currentOpenings.size}`);
    console.log(`Reference openings: ${referenceOpenings.size}`);

    // Statistics
    let extended = 0;
    let replaced = 0;
    let kept = 0;
    let added = 0;

    const finalOpenings = new Map();

    // Process existing openings
    for (const [key, current] of currentOpenings) {
        const currentMoves = countMoves(current.pgn);

        if (referenceOpenings.has(key)) {
            const reference = referenceOpenings.get(key);
            const referenceMoves = countMoves(reference.pgn);

            // If current has < 6 moves, use reference if it has >= 6
            if (currentMoves < 6 && referenceMoves >= 6) {
                finalOpenings.set(key, {
                    eco: reference.eco,
                    name: reference.name,
                    pgn: convertToSpaceFormat(reference.pgn)
                });
                extended++;
                console.log(`  ✓ Extended: ${current.eco} - ${current.name} (${currentMoves} → ${referenceMoves} moves)`);
            }
            // If current has >= 6 but reference has more, update
            else if (currentMoves >= 6 && referenceMoves > currentMoves) {
                finalOpenings.set(key, {
                    eco: reference.eco,
                    name: reference.name,
                    pgn: convertToSpaceFormat(reference.pgn)
                });
                replaced++;
            }
            // Keep current
            else {
                finalOpenings.set(key, current);
                kept++;
            }
        } else {
            // Not in reference, keep only if >= 6 moves
            if (currentMoves >= 6) {
                finalOpenings.set(key, current);
                kept++;
            } else {
                console.log(`  ⚠️  Removed (< 6 moves, no reference): ${current.eco} - ${current.name} (${currentMoves} moves)`);
            }
        }
    }

    // Add missing openings from reference
    for (const [key, reference] of referenceOpenings) {
        if (!currentOpenings.has(key)) {
            const referenceMoves = countMoves(reference.pgn);
            if (referenceMoves >= 6) {
                finalOpenings.set(key, {
                    eco: reference.eco,
                    name: reference.name,
                    pgn: convertToSpaceFormat(reference.pgn)
                });
                added++;
                console.log(`  + Added: ${reference.eco} - ${reference.name} (${referenceMoves} moves)`);
            }
        }
    }

    // Sort by ECO code, then by name
    const sorted = Array.from(finalOpenings.values()).sort((a, b) => {
        if (a.eco !== b.eco) return a.eco.localeCompare(b.eco);
        return a.name.localeCompare(b.name);
    });

    // Write back
    const output = ['eco\tname\tpgn'];
    for (const opening of sorted) {
        output.push(`${opening.eco}\t${opening.name}\t${opening.pgn}`);
    }

    // Create backup
    const backupFile = path.join(dataDir, `${fileName}.tsv.backup`);
    fs.copyFileSync(currentFile, backupFile);

    fs.writeFileSync(currentFile, output.join('\n') + '\n', 'utf-8');

    console.log(`\n📊 Summary for ${fileName}.tsv:`);
    console.log(`  Extended (< 6 → >= 6): ${extended}`);
    console.log(`  Replaced (with longer): ${replaced}`);
    console.log(`  Kept unchanged: ${kept}`);
    console.log(`  Added from reference: ${added}`);
    console.log(`  Final total: ${sorted.length}`);
    console.log(`  ✅ Saved (backup: ${fileName}.tsv.backup)`);

    return { extended, replaced, kept, added, total: sorted.length };
}

// Main
console.log('Chess Opening Database Fixer');
console.log('Using Lichess Reference Data\n');

const files = ['a', 'b', 'c', 'd', 'e'];
const globalStats = {
    extended: 0,
    replaced: 0,
    kept: 0,
    added: 0,
    total: 0
};

for (const file of files) {
    const stats = processFile(file);
    if (stats) {
        globalStats.extended += stats.extended;
        globalStats.replaced += stats.replaced;
        globalStats.kept += stats.kept;
        globalStats.added += stats.added;
        globalStats.total += stats.total;
    }
}

console.log(`\n${'='.repeat(60)}`);
console.log('GLOBAL SUMMARY');
console.log('='.repeat(60));
console.log(`Total Extended: ${globalStats.extended}`);
console.log(`Total Replaced: ${globalStats.replaced}`);
console.log(`Total Kept: ${globalStats.kept}`);
console.log(`Total Added: ${globalStats.added}`);
console.log(`Total Openings: ${globalStats.total}`);
console.log('\n✅ All files processed! Run verify_openings.js to verify.');
