import chess
import pygame

from board import Board
from game import Game
from move import Move
from piece import Bishop, King, Knight, Pawn, Queen, Rook
from square import Square


def _empty_board():
    board = Board()
    for r in range(8):
        for c in range(8):
            board.squares[r][c].piece = None
    board.last_move = None
    return board


class TestCustomBoardRules:
    def test_starting_position_legal_move_count_matches_python_chess(self):
        board = Board()
        py_board = chess.Board()

        white_moves = 0
        for r in range(8):
            for c in range(8):
                piece = board.squares[r][c].piece
                if piece and piece.color == "white":
                    board.calc_moves(piece, r, c, bool=True)
                    white_moves += len(piece.moves)

        assert white_moves == py_board.legal_moves.count() == 20

    def test_castling_kingside_and_queenside(self):
        board = _empty_board()
        king = King("white")
        k_rook = Rook("white")
        q_rook = Rook("white")
        b_king = King("black")

        board.squares[7][4].piece = king
        board.squares[7][7].piece = k_rook
        board.squares[7][0].piece = q_rook
        board.squares[0][4].piece = b_king

        board.calc_moves(king, 7, 4, bool=True)
        kingside_castle = Move(Square(7, 4), Square(7, 6))
        queenside_castle = Move(Square(7, 4), Square(7, 2))
        assert board.valid_move(king, kingside_castle)
        assert board.valid_move(king, queenside_castle)

        # Execute kingside castle
        board.move(king, kingside_castle, testing=True)
        assert isinstance(board.squares[7][6].piece, King)
        assert isinstance(board.squares[7][5].piece, Rook)
        assert board.squares[7][4].isempty()
        assert board.squares[7][7].isempty()

    def test_en_passant_capture_and_expiration(self):
        board = _empty_board()
        w_king = King("white")
        b_king = King("black")
        w_pawn = Pawn("white")
        b_pawn = Pawn("black")

        board.squares[7][4].piece = w_king
        board.squares[0][4].piece = b_king
        board.squares[3][4].piece = w_pawn  # e5
        w_pawn.moved = True
        board.squares[1][3].piece = b_pawn  # d7

        # Black double-pushes d7 -> d5
        board.calc_moves(b_pawn, 1, 3, bool=True)
        double_push = Move(Square(1, 3), Square(3, 3))
        assert board.valid_move(b_pawn, double_push)
        board.move(b_pawn, double_push, testing=True)
        assert b_pawn.en_passant is True

        # White pawn on e5 can capture en passant to d6 (row 2, col 3)
        board.calc_moves(w_pawn, 3, 4, bool=True)
        ep_move = Move(Square(3, 4), Square(2, 3))
        assert board.valid_move(w_pawn, ep_move)

        board.move(w_pawn, ep_move, testing=True)
        assert board.squares[2][3].piece is w_pawn
        assert board.squares[3][3].isempty()  # Captured black pawn removed

        # Also verify en passant expires if not taken immediately
        board2 = _empty_board()
        w_king2 = King("white")
        b_king2 = King("black")
        b_pawn2 = Pawn("black")
        board2.squares[7][4].piece = w_king2
        board2.squares[0][4].piece = b_king2
        board2.squares[1][3].piece = b_pawn2
        board2.calc_moves(b_pawn2, 1, 3, bool=True)
        board2.move(b_pawn2, Move(Square(1, 3), Square(3, 3)), testing=True)
        assert b_pawn2.en_passant is True
        board2.calc_moves(w_king2, 7, 4, bool=True)
        board2.move(w_king2, Move(Square(7, 4), Square(7, 5)), testing=True)
        assert b_pawn2.en_passant is False

    def test_pawn_promotion_all_pieces(self):
        for promo_name, expected_cls in [
            ("queen", Queen),
            ("rook", Rook),
            ("bishop", Bishop),
            ("knight", Knight),
        ]:
            board = _empty_board()
            board.squares[7][4].piece = King("white")
            board.squares[0][4].piece = King("black")
            pawn = Pawn("white")
            pawn.moved = True
            board.squares[1][0].piece = pawn  # a7

            board.calc_moves(pawn, 1, 0, bool=True)
            promo_move = Move(Square(1, 0), Square(0, 0))
            promo_move.promo_piece = promo_name
            assert board.valid_move(pawn, promo_move)

            board.move(pawn, promo_move, testing=True)
            promoted = board.squares[0][0].piece
            assert isinstance(promoted, expected_cls)
            assert promoted.color == "white"

    def test_checkmate_and_stalemate_detection(self):
        # Fool's mate on custom Board
        board = Board()
        moves = [
            ((6, 5), (5, 5)),  # f2-f3
            ((1, 4), (3, 4)),  # e7-e5
            ((6, 6), (4, 6)),  # g2-g4
            ((0, 3), (4, 7)),  # Qd8-h4#
        ]
        for (r1, c1), (r2, c2) in moves:
            piece = board.squares[r1][c1].piece
            board.calc_moves(piece, r1, c1, bool=True)
            mv = Move(Square(r1, c1), Square(r2, c2))
            assert board.valid_move(piece, mv)
            board.move(piece, mv, testing=True)

        assert board.is_checkmate("white") is True
        assert board.is_stalemate("white") is False

        # Stalemate position: Black King at a8 (0,0), White Queen at b6 (2,1), White King at c7 (1,2) -> wait:
        # Let's use h8 (0,7), White Queen f7 (1,5), White King g6 (2,6)
        stale = _empty_board()
        stale.squares[0][7].piece = King("black")
        stale.squares[1][5].piece = Queen("white")
        stale.squares[2][6].piece = King("white")
        assert stale.is_stalemate("black") is True
        assert stale.is_checkmate("black") is False


class TestGameModesIntegration:
    def test_game_setup_human_vs_ai_and_ai_vs_ai_to_chess_board(self):
        pygame.init()
        game = Game()

        # Human vs AI
        game.setup({"mode": "Human vs AI", "difficulty": 3, "color": "White", "time_control": "10 min Rapid"})
        game.ai_mode = True
        game.ai_vs_ai_mode = False
        assert game.ai_difficulty == 3
        assert game.ai_player == "black"
        assert game.white_time == 600.0
        py_board = game.to_chess_board()
        assert py_board.fen() == chess.Board().fen()

        # AI vs AI
        game.setup({"mode": "AI vs AI", "difficulty": 2, "color": "Black", "time_control": "5 min Blitz"})
        game.ai_mode = False
        game.ai_vs_ai_mode = True
        assert game.ai_difficulty == 2
        assert game.ai_player == "white"
        assert game.white_time == 300.0
        assert game.to_chess_board().legal_moves.count() == 20
