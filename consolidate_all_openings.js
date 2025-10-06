import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Parse TSV file
function parseTsv(filePath) {
    const content = fs.readFileSync(filePath, 'utf-8');
    const lines = content.trim().split('\n');
    const openings = [];

    for (let i = 1; i < lines.length; i++) {
        const line = lines[i].trim();
        if (!line) continue;

        const parts = line.split('\t');
        if (parts.length !== 3) continue;

        const [eco, name, pgn] = parts;
        // Convert numbered PGN to space-separated if needed
        const cleanPgn = pgn.replace(/\d+\.\s*/g, '').trim();
        openings.push({ eco, name, pgn: cleanPgn });
    }

    return openings;
}

// Count moves
function countMoves(pgn) {
    return pgn.split(/\s+/).filter(m => m.length > 0).length;
}

// Consolidate ALL opening files
function consolidateOpenings() {
    console.log('Chess Opening Database Consolidation');
    console.log('Consolidating ALL opening files into 3 main files');
    console.log('====================================\n');

    const dataDir = path.join(__dirname, 'src-tauri', 'data');
    const sourceFiles = [
        'a.tsv', 'b.tsv', 'c.tsv', 'd.tsv', 'e.tsv',
        'lichess_a_ref.tsv', 'lichess_b_ref.tsv', 'lichess_c_ref.tsv',
        'lichess_d_ref.tsv', 'lichess_e_ref.tsv'
    ];

    // Collect all openings (use Map to deduplicate and keep best version)
    const openingsMap = new Map();

    for (const file of sourceFiles) {
        const filePath = path.join(dataDir, file);
        if (!fs.existsSync(filePath)) {
            console.log(`⚠️  File not found: ${file}`);
            continue;
        }

        const openings = parseTsv(filePath);
        let added = 0;
        let updated = 0;

        for (const opening of openings) {
            const key = `${opening.eco}|||${opening.name}`;

            // If opening doesn't exist, add it
            if (!openingsMap.has(key)) {
                openingsMap.set(key, opening);
                added++;
            } else {
                // If it exists, keep the one with more moves
                const existing = openingsMap.get(key);
                const existingMoves = countMoves(existing.pgn);
                const currentMoves = countMoves(opening.pgn);

                if (currentMoves > existingMoves) {
                    openingsMap.set(key, opening);
                    updated++;
                }
            }
        }

        console.log(`✓ ${file}: ${openings.length} entries (${added} new, ${updated} updated)`);
    }

    const allOpenings = Array.from(openingsMap.values());
    console.log(`\n📊 Total unique openings: ${allOpenings.length}`);

    // Sort all openings by ECO code and name
    allOpenings.sort((a, b) => {
        if (a.eco !== b.eco) return a.eco.localeCompare(b.eco);
        return a.name.localeCompare(b.name);
    });

    // Split into 3 groups based on ECO code
    const group1 = allOpenings.filter(o => o.eco[0] === 'A' || o.eco[0] === 'B');
    const group2 = allOpenings.filter(o => o.eco[0] === 'C');
    const group3 = allOpenings.filter(o => o.eco[0] === 'D' || o.eco[0] === 'E');

    // Also process FRC file separately
    const frcPath = path.join(dataDir, 'frc.tsv');
    let frcOpenings = [];
    if (fs.existsSync(frcPath)) {
        const frcContent = fs.readFileSync(frcPath, 'utf-8');
        const frcLines = frcContent.trim().split('\n');
        for (let i = 1; i < frcLines.length; i++) {
            const line = frcLines[i].trim();
            if (!line) continue;
            const parts = line.split('\t');
            if (parts.length >= 2) {
                frcOpenings.push({ name: parts[0], fen: parts[1] });
            }
        }
    }

    console.log('\n📊 Distribution:');
    console.log(`  Flank & Semi-Open (A-B):  ${group1.length} openings`);
    console.log(`  Open Games (C):           ${group2.length} openings`);
    console.log(`  Closed & Indian (D-E):    ${group3.length} openings`);
    console.log(`  Fischer Random Chess:     ${frcOpenings.length} positions`);

    // Create backup of original files
    console.log('\n📦 Creating backups...');
    const allSourceFiles = [
        'a.tsv', 'b.tsv', 'c.tsv', 'd.tsv', 'e.tsv', 'frc.tsv',
        'lichess_a_ref.tsv', 'lichess_b_ref.tsv', 'lichess_c_ref.tsv',
        'lichess_d_ref.tsv', 'lichess_e_ref.tsv'
    ];

    for (const file of allSourceFiles) {
        const filePath = path.join(dataDir, file);
        const backupPath = path.join(dataDir, `old_${file}`);
        if (fs.existsSync(filePath)) {
            fs.copyFileSync(filePath, backupPath);
            console.log(`  ✓ ${file} → old_${file}`);
        }
    }

    // Write new consolidated files
    console.log('\n📝 Writing consolidated files...');

    // Group 1: Flank & Semi-Open
    let output = ['eco\tname\tpgn'];
    for (const opening of group1) {
        output.push(`${opening.eco}\t${opening.name}\t${opening.pgn}`);
    }
    fs.writeFileSync(path.join(dataDir, 'openings_flank.tsv'), output.join('\n') + '\n', 'utf-8');
    console.log(`  ✅ openings_flank.tsv: ${group1.length} openings (A-B codes)`);

    // Group 2: Open Games
    output = ['eco\tname\tpgn'];
    for (const opening of group2) {
        output.push(`${opening.eco}\t${opening.name}\t${opening.pgn}`);
    }
    fs.writeFileSync(path.join(dataDir, 'openings_open.tsv'), output.join('\n') + '\n', 'utf-8');
    console.log(`  ✅ openings_open.tsv: ${group2.length} openings (C codes)`);

    // Group 3: Closed & Indian
    output = ['eco\tname\tpgn'];
    for (const opening of group3) {
        output.push(`${opening.eco}\t${opening.name}\t${opening.pgn}`);
    }
    fs.writeFileSync(path.join(dataDir, 'openings_closed.tsv'), output.join('\n') + '\n', 'utf-8');
    console.log(`  ✅ openings_closed.tsv: ${group3.length} openings (D-E codes)`);

    // FRC
    if (frcOpenings.length > 0) {
        output = ['name\tfen'];
        for (const frc of frcOpenings) {
            output.push(`${frc.name}\t${frc.fen}`);
        }
        fs.writeFileSync(path.join(dataDir, 'openings_frc.tsv'), output.join('\n') + '\n', 'utf-8');
        console.log(`  ✅ openings_frc.tsv: ${frcOpenings.length} positions (Fischer Random)`);
    }

    console.log('\n' + '='.repeat(60));
    console.log('✅ CONSOLIDATION COMPLETE!');
    console.log('='.repeat(60));
    console.log('\n📁 New consolidated files:');
    console.log(`  • openings_flank.tsv   → ${group1.length} openings`);
    console.log(`  • openings_open.tsv    → ${group2.length} openings`);
    console.log(`  • openings_closed.tsv  → ${group3.length} openings`);
    console.log(`  • openings_frc.tsv     → ${frcOpenings.length} positions`);
    console.log(`\n📦 Old files backed up with "old_" prefix`);
    console.log(`\n⚠️  NEXT STEP: Update src-tauri/src/opening.rs to use new files!`);
}

consolidateOpenings();
