#!/usr/bin/env python3
"""Test PGN parsing with the provided game."""

import io
import chess.pgn

# Your exact PGN
pgn_string = """[Event "Live Chess"]
[Site "Chess.com"]
[Date "2025.10.10"]
[Round "-"]
[White "psyhoagromor"]
[Black "capybaras_vacation"]
[Result "0-1"]
[CurrentPosition "8/8/8/8/8/5K2/3kq3/8 w - - 2 67"]
[Timezone "UTC"]
[ECO "B01"]
[ECOUrl "https://www.chess.com/openings/Scandinavian-Defense-Mieses-Kotrc-Main-Line-4.Nf3"]
[UTCDate "2025.10.10"]
[UTCTime "22:41:47"]
[WhiteElo "1494"]
[BlackElo "1506"]
[TimeControl "600"]
[Termination "capybaras_vacation won by resignation"]
[StartTime "22:41:47"]
[EndDate "2025.10.10"]
[EndTime "22:54:22"]
[Link "https://www.chess.com/analysis/game/live/144146213062/analysis"]
[WhiteUrl "https://images.chesscomfiles.com/uploads/v1/user/32250928.d204c664.50x50o.e78a03a5a8e9.jpeg"]
[WhiteCountry "141"]
[WhiteTitle ""]
[BlackUrl "https://images.chesscomfiles.com/uploads/v1/user/476618922.43670a8d.50x50o.37c06fcfdd1b.jpg"]
[BlackCountry "52"]
[BlackTitle ""]

1. e4 d5 2. exd5 Qxd5 3. Nc3 Qa5 4. Nf3 Bf5 5. Bd3 Bxd3 6. cxd3 Nf6 7. O-O e6 8.
Ne4 Nbd7 9. Re1 Be7 10. Qb3 Qb6 11. Qxb6 axb6 12. b3 O-O 13. Bb2 Rfd8 14. Ne5
Nxe5 15. Bxe5 Nd5 16. d4 c6 17. Nc3 Bf6 18. Nxd5 cxd5 19. Bc7 Rdc8 20. Bxb6 Rc2
21. Red1 Raxa2 22. Rxa2 Rxa2 23. b4 Bg5 24. d3 Be7 25. Bc5 Bxc5 26. dxc5 Rb2 27.
Ra1 g6 28. h3 Rxb4 29. d4 Rxd4 30. Ra8+ Kg7 31. Rb8 Rc4 32. Rxb7 Rxc5 33. Kh2
Kf6 34. Kg3 h6 35. f4 d4 36. Kf3 g5 37. Rd7 Rc3+ 38. Ke4 Rc2 39. fxg5+ hxg5 40.
Rxd4 Rxg2 41. Rd3 Kg6 42. Rf3 f5+ 43. Ke5 Re2+ 44. Kd6 Kf6 45. Rf1 Re4 46. Rh1
Rh4 47. Kd7 g4 48. Re1 e5 49. Kd6 e4 50. hxg4 Rxg4 51. Kd5 Kg5 52. Ke5 Rg3 53.
Rf1 Rf3 54. Rg1+ Kh4 55. Rh1+ Kg3 56. Rg1+ Kf2 57. Rg5 e3 58. Rh5 Ke2 59. Rh2+
Rf2 60. Rh3 f4 61. Ke4 f3 62. Rg3 Kd2 63. Rxf3 Rxf3 64. Kxf3 e2 65. Kf2 e1=Q+
66. Kf3 Qe2+ 0-1"""

print("Testing PGN parsing...")
print(f"PGN length: {len(pgn_string)} characters")

pgn_io = io.StringIO(pgn_string)
game = chess.pgn.read_game(pgn_io)

if game is None:
    print("ERROR: Could not parse game!")
else:
    print(f"SUCCESS: Parsed game")
    print(f"Headers: {len(game.headers)} headers")
    print(f"White: {game.headers.get('White')}")
    print(f"Black: {game.headers.get('Black')}")

    # Extract moves
    moves = []
    for node in game.mainline():
        moves.append(node.move)

    print(f"Moves extracted: {len(moves)} moves")

    if moves:
        print(f"First 5 moves: {[m.uci() for m in moves[:5]]}")
        print(f"Last 5 moves: {[m.uci() for m in moves[-5:]]}")
    else:
        print("ERROR: No moves found!")
