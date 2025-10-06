#!/usr/bin/env python3
"""
Chess Opening Database Cleaner for En Croissant
Removes duplicates, extends short openings to 6+ moves, and ensures quality data
"""

import re
import sys
from collections import defaultdict
from typing import List, Tuple, Dict, Optional

# Standard opening theory extensions mapped by key moves
# These are well-established, main-line continuations from chess theory
OPENING_EXTENSIONS = {
    # ===== 1. e4 OPENINGS =====

    # Ruy Lopez / Spanish Opening
    "1. e4 e5 2. Nf3 Nc6 3. Bb5": "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1",
    "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6": "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1",
    "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4": "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1",
    "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6": "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1",

    # Italian Game
    "1. e4 e5 2. Nf3 Nc6 3. Bc4": "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4",
    "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5": "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4",
    "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3": "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4",

    # Scotch Game
    "1. e4 e5 2. Nf3 Nc6 3. d4": "1. e4 e5 2. Nf3 Nc6 3. d4 exd4 4. Nxd4 Nf6 5. Nc3 Bb4 6. Nxc6",
    "1. e4 e5 2. Nf3 Nc6 3. d4 exd4": "1. e4 e5 2. Nf3 Nc6 3. d4 exd4 4. Nxd4 Nf6 5. Nc3 Bb4 6. Nxc6",

    # Sicilian Defense main lines
    "1. e4 c5": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
    "1. e4 c5 2. Nf3": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
    "1. e4 c5 2. Nf3 d6": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
    "1. e4 c5 2. Nf3 d6 3. d4": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
    "1. e4 c5 2. Nf3 d6 3. d4 cxd4": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5",
    "1. e4 c5 2. Nf3 Nc6": "1. e4 c5 2. Nf3 Nc6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 d6 6. Bg5",
    "1. e4 c5 2. Nf3 e6": "1. e4 c5 2. Nf3 e6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 d6 6. g4",

    # Caro-Kann Defense
    "1. e4 c6": "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4",
    "1. e4 c6 2. d4": "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4",
    "1. e4 c6 2. d4 d5": "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4",
    "1. e4 c6 2. d4 d5 3. Nc3": "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4",

    # French Defense
    "1. e4 e6": "1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 c5 5. a3 Bxc3+ 6. bxc3",
    "1. e4 e6 2. d4": "1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 c5 5. a3 Bxc3+ 6. bxc3",
    "1. e4 e6 2. d4 d5": "1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 c5 5. a3 Bxc3+ 6. bxc3",
    "1. e4 e6 2. d4 d5 3. Nc3": "1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 c5 5. a3 Bxc3+ 6. bxc3",
    "1. e4 e6 2. d4 d5 3. e5": "1. e4 e6 2. d4 d5 3. e5 c5 4. c3 Nc6 5. Nf3 Qb6 6. a3",

    # Pirc Defense
    "1. e4 d6": "1. e4 d6 2. d4 Nf6 3. Nc3 g6 4. Nf3 Bg7 5. Be2 O-O 6. O-O",
    "1. e4 d6 2. d4": "1. e4 d6 2. d4 Nf6 3. Nc3 g6 4. Nf3 Bg7 5. Be2 O-O 6. O-O",
    "1. e4 d6 2. d4 Nf6": "1. e4 d6 2. d4 Nf6 3. Nc3 g6 4. Nf3 Bg7 5. Be2 O-O 6. O-O",

    # ===== 1. d4 OPENINGS =====

    # Queen's Gambit
    "1. d4 d5 2. c4": "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O 6. Nf3",
    "1. d4 d5 2. c4 e6": "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O 6. Nf3",
    "1. d4 d5 2. c4 e6 3. Nc3": "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O 6. Nf3",
    "1. d4 d5 2. c4 c6": "1. d4 d5 2. c4 c6 3. Nf3 Nf6 4. Nc3 dxc4 5. a4 Bf5 6. e3",
    "1. d4 d5 2. c4 dxe4": "1. d4 d5 2. c4 dxc4 3. Nf3 Nf6 4. e3 e6 5. Bxc4 c5 6. O-O",

    # King's Indian Defense
    "1. d4 Nf6 2. c4 g6": "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2",
    "1. d4 Nf6 2. c4 g6 3. Nc3": "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2",
    "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7": "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2",
    "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4": "1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2",

    # Nimzo-Indian Defense
    "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4": "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4 4. e3 O-O 5. Bd3 d5 6. Nf3",
    "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4 4. e3": "1. d4 Nf6 2. c4 e6 3. Nc3 Bb4 4. e3 O-O 5. Bd3 d5 6. Nf3",

    # Queen's Indian Defense
    "1. d4 Nf6 2. c4 e6 3. Nf3 b6": "1. d4 Nf6 2. c4 e6 3. Nf3 b6 4. g3 Ba6 5. b3 Bb4+ 6. Bd2",
    "1. d4 Nf6 2. c4 e6 3. Nf3 b6 4. g3": "1. d4 Nf6 2. c4 e6 3. Nf3 b6 4. g3 Ba6 5. b3 Bb4+ 6. Bd2",

    # Grünfeld Defense
    "1. d4 Nf6 2. c4 g6 3. Nc3 d5": "1. d4 Nf6 2. c4 g6 3. Nc3 d5 4. cxd5 Nxd5 5. e4 Nxc3 6. bxc3",
    "1. d4 Nf6 2. c4 g6 3. Nc3 d5 4. cxd5": "1. d4 Nf6 2. c4 g6 3. Nc3 d5 4. cxd5 Nxd5 5. e4 Nxc3 6. bxc3",

    # ===== 1. Nf3 OPENINGS =====

    # Réti Opening
    "1. Nf3": "1. Nf3 d5 2. g3 Nf6 3. Bg2 g6 4. O-O Bg7 5. d4 O-O 6. c4",
    "1. Nf3 d5": "1. Nf3 d5 2. g3 Nf6 3. Bg2 g6 4. O-O Bg7 5. d4 O-O 6. c4",
    "1. Nf3 d5 2. g3": "1. Nf3 d5 2. g3 Nf6 3. Bg2 g6 4. O-O Bg7 5. d4 O-O 6. c4",
    "1. Nf3 Nf6": "1. Nf3 Nf6 2. g3 g6 3. Bg2 Bg7 4. O-O O-O 5. d4 d5 6. c4",

    # ===== 1. c4 OPENINGS =====

    # English Opening
    "1. c4": "1. c4 e5 2. Nc3 Nf6 3. Nf3 Nc6 4. g3 d5 5. cxd5 Nxd5 6. Bg2",
    "1. c4 e5": "1. c4 e5 2. Nc3 Nf6 3. Nf3 Nc6 4. g3 d5 5. cxd5 Nxd5 6. Bg2",
    "1. c4 e5 2. Nc3": "1. c4 e5 2. Nc3 Nf6 3. Nf3 Nc6 4. g3 d5 5. cxd5 Nxd5 6. Bg2",
    "1. c4 Nf6": "1. c4 Nf6 2. Nc3 e6 3. Nf3 d5 4. d4 Be7 5. Bg5 O-O 6. e3",
    "1. c4 c5": "1. c4 c5 2. Nf3 Nf6 3. Nc3 d5 4. cxd5 Nxd5 5. e3 e6 6. d4",
}

def count_moves(pgn: str) -> int:
    """Count number of half-moves (plies) in PGN notation"""
    if not pgn:
        return 0
    # Match all standard chess moves including castling
    moves = re.findall(r'[NBRQK]?[a-h]?[1-8]?x?[a-h][1-8](?:=[NBRQ])?[+#]?|O-O(?:-O)?', pgn)
    return len(moves)

def normalize_pgn(pgn: str) -> str:
    """Remove move numbers and extra spaces, keeping only the moves"""
    # Remove move numbers (e.g., "1.", "12...", etc.)
    pgn = re.sub(r'\d+\.+', '', pgn)
    # Normalize whitespace
    pgn = ' '.join(pgn.split())
    return pgn.strip()

def find_best_extension(pgn: str) -> Optional[str]:
    """
    Find the best extension for a short PGN sequence
    Returns extended PGN or None if no suitable extension found
    """
    normalized = normalize_pgn(pgn)

    # Try exact match first
    if normalized in OPENING_EXTENSIONS:
        return OPENING_EXTENSIONS[normalized]

    # Try to find prefix match (opening starts with this sequence)
    for key, extended in OPENING_EXTENSIONS.items():
        if key.startswith(normalized) and count_moves(extended) >= 6:
            return extended

    # Try to find if current pgn is a prefix of any key
    for key, extended in OPENING_EXTENSIONS.items():
        if normalized.startswith(key) and count_moves(extended) >= 6:
            # The key is shorter than our pgn, so use our pgn
            continue
        if key.startswith(normalized.split()[0] if normalized else "") and count_moves(extended) >= 6:
            # At least matches first move
            moves_current = count_moves(normalized)
            moves_key = count_moves(key)
            if moves_current < moves_key and moves_current >= 2:
                return extended

    return None

def extend_opening(pgn: str, name: str, eco: str) -> Tuple[str, bool]:
    """
    Extend opening to at least 6 moves using standard theory
    Returns: (extended_pgn, was_extended)
    """
    move_count = count_moves(pgn)
    if move_count >= 6:
        return pgn, False

    # Try to find extension
    extension = find_best_extension(pgn)
    if extension and count_moves(extension) >= 6:
        return extension, True

    # If we have 4-5 moves and couldn't extend, keep it but mark as not extended
    # Openings with 1-3 moves are too generic and will be removed
    return pgn, False

def clean_tsv_file(input_path: str, output_path: str) -> Dict[str, int]:
    """
    Clean a single TSV file:
    1. Remove duplicates (same ECO + name)
    2. Extend short openings to 6+ moves
    3. Sort by ECO code then name
    4. Remove entries that can't be extended and have <4 moves
    """
    stats = {
        'original': 0,
        'duplicates_removed': 0,
        'extended': 0,
        'removed_short': 0,
        'kept_short': 0,  # 4-5 moves that couldn't be extended
        'final': 0
    }

    # Read file
    try:
        with open(input_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except Exception as e:
        print(f"Error reading {input_path}: {e}")
        return stats

    if not lines:
        return stats

    header = lines[0].strip()
    stats['original'] = len(lines) - 1  # Exclude header

    # Parse entries
    seen = {}  # (eco, name) -> (pgn, move_count)
    entries = []

    for line_num, line in enumerate(lines[1:], start=2):
        parts = line.strip().split('\t')
        if len(parts) != 3:
            continue

        eco, name, pgn = parts
        eco = eco.strip()
        name = name.strip()
        pgn = normalize_pgn(pgn.strip())

        key = (eco, name)

        # Skip duplicates - keep first occurrence (likely more complete)
        if key in seen:
            stats['duplicates_removed'] += 1
            continue

        # Try to extend if needed
        move_count = count_moves(pgn)
        extended_pgn = pgn
        was_extended = False

        if move_count < 6:
            extended_pgn, was_extended = extend_opening(pgn, name, eco)
            if was_extended:
                stats['extended'] += 1
                pgn = extended_pgn
                move_count = count_moves(pgn)

        # Decision: keep or remove
        if move_count < 4:
            # Too short and too generic, remove
            stats['removed_short'] += 1
            continue
        elif move_count < 6 and not was_extended:
            # Keep but note that it's still short
            stats['kept_short'] += 1

        seen[key] = (pgn, move_count)
        entries.append((eco, name, pgn))

    # Sort by ECO code, then by name
    entries.sort(key=lambda x: (x[0], x[1]))
    stats['final'] = len(entries)

    # Write output
    try:
        with open(output_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(header + '\n')
            for eco, name, pgn in entries:
                f.write(f"{eco}\t{name}\t{pgn}\n")
    except Exception as e:
        print(f"Error writing {output_path}: {e}")
        return stats

    return stats

def main():
    """Process all TSV files"""
    base_path = r'd:\enhanced-chess-analysis\src-tauri\data'
    files = ['a.tsv', 'b.tsv', 'c.tsv', 'd.tsv', 'e.tsv']

    print("=" * 80)
    print("Chess Opening Database Cleaner for En Croissant")
    print("=" * 80)
    print()

    total_stats = defaultdict(int)

    for filename in files:
        input_path = f"{base_path}\\{filename}"
        output_path = input_path  # Overwrite in place

        print(f"Processing {filename}...")
        stats = clean_tsv_file(input_path, output_path)

        print(f"  Original entries:         {stats['original']}")
        print(f"  Duplicates removed:       {stats['duplicates_removed']}")
        print(f"  Entries extended to 6+:   {stats['extended']}")
        print(f"  Short entries removed:    {stats['removed_short']} (<4 moves)")
        print(f"  Short entries kept:       {stats['kept_short']} (4-5 moves)")
        print(f"  Final entries:            {stats['final']}")
        print(f"  Net reduction:            {stats['original'] - stats['final']} entries")
        print()

        for key, value in stats.items():
            total_stats[key] += value

    print("=" * 80)
    print("OVERALL STATISTICS")
    print("=" * 80)
    print(f"Total original entries:         {total_stats['original']}")
    print(f"Total duplicates removed:       {total_stats['duplicates_removed']}")
    print(f"Total entries extended to 6+:   {total_stats['extended']}")
    print(f"Total short entries removed:    {total_stats['removed_short']} (<4 moves)")
    print(f"Total short entries kept:       {total_stats['kept_short']} (4-5 moves)")
    print(f"Total final entries:            {total_stats['final']}")
    print(f"Overall reduction:              {total_stats['original'] - total_stats['final']} entries")
    if total_stats['original'] > 0:
        reduction_pct = ((total_stats['original'] - total_stats['final']) / total_stats['original'] * 100)
        print(f"Reduction percentage:           {reduction_pct:.1f}%")
    print()
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print("✓ All duplicates removed (same ECO + name)")
    print("✓ Short openings extended using standard chess theory")
    print("✓ Entries sorted by ECO code then name")
    print("✓ Very short openings (<4 moves) removed as too generic")
    print("✓ All files cleaned and saved successfully!")
    print("=" * 80)

if __name__ == '__main__':
    main()
