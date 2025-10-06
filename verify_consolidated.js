import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Count moves
function countMoves(pgn) {
    return pgn.split(/\s+/).filter(m => m.length > 0).length;
}

// Verify consolidated files
function verifyConsolidated() {
    console.log('Consolidated Opening Database Verification');
    console.log('==========================================\n');

    const dataDir = path.join(__dirname, 'src-tauri', 'data');
    const files = [
        { name: 'openings_flank.tsv', desc: 'Flank & Semi-Open (A-B)' },
        { name: 'openings_open.tsv', desc: 'Open Games (C)' },
        { name: 'openings_closed.tsv', desc: 'Closed & Indian (D-E)' }
    ];

    let totalOpenings = 0;
    let totalLessThan6 = 0;
    let total6OrMore = 0;

    for (const file of files) {
        const filePath = path.join(dataDir, file.name);

        if (!fs.existsSync(filePath)) {
            console.log(`❌ File not found: ${file.name}\n`);
            continue;
        }

        const content = fs.readFileSync(filePath, 'utf-8');
        const lines = content.trim().split('\n');

        let lessThan6 = 0;
        let exactly6 = 0;
        let moreThan6 = 0;
        const shortOpenings = [];

        for (let i = 1; i < lines.length; i++) {
            const line = lines[i].trim();
            if (!line) continue;

            const parts = line.split('\t');
            if (parts.length !== 3) continue;

            const [eco, name, pgn] = parts;
            const moveCount = countMoves(pgn);

            if (moveCount < 6) {
                lessThan6++;
                if (shortOpenings.length < 5) {
                    shortOpenings.push({ eco, name, moveCount });
                }
            } else if (moveCount === 6) {
                exactly6++;
            } else {
                moreThan6++;
            }
        }

        const total = lines.length - 1;
        totalOpenings += total;
        totalLessThan6 += lessThan6;
        total6OrMore += (exactly6 + moreThan6);

        console.log(`📂 ${file.name}`);
        console.log(`   ${file.desc}`);
        console.log(`   Total: ${total}`);
        console.log(`   < 6 moves: ${lessThan6}`);
        console.log(`   = 6 moves: ${exactly6}`);
        console.log(`   > 6 moves: ${moreThan6}`);

        if (shortOpenings.length > 0) {
            console.log(`   Sample short openings:`);
            shortOpenings.forEach(o => {
                console.log(`     • ${o.eco} - ${o.name} (${o.moveCount} moves)`);
            });
        }

        console.log();
    }

    // Verify FRC
    const frcPath = path.join(dataDir, 'openings_frc.tsv');
    if (fs.existsSync(frcPath)) {
        const content = fs.readFileSync(frcPath, 'utf-8');
        const lines = content.trim().split('\n');
        console.log(`📂 openings_frc.tsv`);
        console.log(`   Fischer Random Chess`);
        console.log(`   Total: ${lines.length - 1} positions\n`);
    }

    console.log('==========================================');
    console.log('SUMMARY');
    console.log('==========================================');
    console.log(`Total openings: ${totalOpenings}`);
    console.log(`With 6+ moves: ${total6OrMore} (${((total6OrMore/totalOpenings)*100).toFixed(1)}%)`);
    console.log(`With < 6 moves: ${totalLessThan6} (${((totalLessThan6/totalOpenings)*100).toFixed(1)}%)`);

    if (totalLessThan6 === 0) {
        console.log('\n✅ All openings have 6+ moves!');
    } else {
        console.log('\n⚠️  Some openings have < 6 moves (kept as authentic variations)');
    }
}

verifyConsolidated();
