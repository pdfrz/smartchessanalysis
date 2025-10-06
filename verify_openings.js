import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Count moves in PGN notation
function countMoves(pgn) {
    const movesOnly = pgn.replace(/\d+\./g, '').trim();
    const moves = movesOnly.split(/\s+/).filter(m => m.length > 0);
    return moves.length;
}

// Verify a single TSV file
function verifyFile(filePath) {
    const fileName = path.basename(filePath);
    console.log(`\n📂 ${fileName}`);
    console.log('─'.repeat(50));

    const content = fs.readFileSync(filePath, 'utf-8');
    const lines = content.split('\n').filter(l => l.trim());

    let total = lines.length - 1; // Exclude header
    let lessThan6 = 0;
    let exactly6 = 0;
    let moreThan6 = 0;
    const duplicateCheck = new Set();
    let duplicates = 0;

    const shortOpenings = [];

    for (let i = 1; i < lines.length; i++) {
        const line = lines[i].trim();
        if (!line) continue;

        const parts = line.split('\t');
        if (parts.length !== 3) {
            console.log(`  ⚠️  Line ${i}: Invalid format`);
            continue;
        }

        const [eco, name, pgn] = parts;
        const key = `${eco}|||${name}`;

        // Check duplicates
        if (duplicateCheck.has(key)) {
            duplicates++;
            console.log(`  ⚠️  Duplicate: ${eco} - ${name}`);
        } else {
            duplicateCheck.add(key);
        }

        // Count moves
        const moveCount = countMoves(pgn);
        if (moveCount < 6) {
            lessThan6++;
            shortOpenings.push({ eco, name, moveCount, pgn });
        } else if (moveCount === 6) {
            exactly6++;
        } else {
            moreThan6++;
        }
    }

    console.log(`  Total entries: ${total}`);
    console.log(`  Duplicates: ${duplicates}`);
    console.log(`  Moves < 6: ${lessThan6}`);
    console.log(`  Moves = 6: ${exactly6}`);
    console.log(`  Moves > 6: ${moreThan6}`);

    if (shortOpenings.length > 0 && shortOpenings.length <= 10) {
        console.log(`\n  Short openings (${shortOpenings.length}):`);
        shortOpenings.forEach(o => {
            console.log(`    ${o.eco} - ${o.name} (${o.moveCount} moves)`);
            console.log(`      ${o.pgn}`);
        });
    } else if (shortOpenings.length > 10) {
        console.log(`\n  ⚠️  ${shortOpenings.length} openings have < 6 moves (showing first 5):`);
        shortOpenings.slice(0, 5).forEach(o => {
            console.log(`    ${o.eco} - ${o.name} (${o.moveCount} moves)`);
        });
    }

    return {
        total,
        duplicates,
        lessThan6,
        exactly6,
        moreThan6
    };
}

// Main execution
console.log('Chess Opening Database Verification');
console.log('===================================');

const dataDir = path.join(__dirname, 'src-tauri', 'data');
const files = ['a.tsv', 'b.tsv', 'c.tsv', 'd.tsv', 'e.tsv'];

let stats = {
    total: 0,
    duplicates: 0,
    lessThan6: 0,
    exactly6: 0,
    moreThan6: 0
};

for (const file of files) {
    const filePath = path.join(dataDir, file);

    if (!fs.existsSync(filePath)) {
        console.log(`\n❌ File not found: ${file}`);
        continue;
    }

    const fileStats = verifyFile(filePath);
    stats.total += fileStats.total;
    stats.duplicates += fileStats.duplicates;
    stats.lessThan6 += fileStats.lessThan6;
    stats.exactly6 += fileStats.exactly6;
    stats.moreThan6 += fileStats.moreThan6;
}

console.log('\n' + '='.repeat(50));
console.log('SUMMARY');
console.log('='.repeat(50));
console.log(`Total openings: ${stats.total}`);
console.log(`Duplicates: ${stats.duplicates} ${stats.duplicates === 0 ? '✓' : '❌'}`);
console.log(`Openings with < 6 moves: ${stats.lessThan6} ${stats.lessThan6 === 0 ? '✓' : '⚠️'}`);
console.log(`Openings with = 6 moves: ${stats.exactly6}`);
console.log(`Openings with > 6 moves: ${stats.moreThan6}`);

if (stats.duplicates === 0 && stats.lessThan6 === 0) {
    console.log('\n✅ Database is clean and ready!');
} else {
    console.log('\n⚠️  Database needs cleaning. Run clean_openings.js');
}
