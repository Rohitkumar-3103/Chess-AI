import chess
import pygame

from chess_ai import ChessAI
from const import TOTAL_HEIGHT, TOTAL_WIDTH
from game import Game
from stockfish_manager import StockfishManager


class TestEngineAnalysisAndSearch:
    def test_quiescence_avoids_horizon_blunder_on_capture(self):
        ai = ChessAI(difficulty=3)
        # White Queen on d4 captures pawn on d5, which is defended by Black Queen on d8.
        # At depth=1, without quiescence, Qxd5 looks like +1 pawn; with quiescence, Black recaptures Qd8xd5!
        board = chess.Board("3qk3/8/8/3p4/3Q4/8/8/4K3 w - - 0 1")
        move = ai.get_best_move(board, time_limit=1.0)
        assert move != chess.Move.from_uci("d4d5")

    def test_transposition_table_populates_and_returns_consistent_score(self):
        ai = ChessAI(difficulty=3)
        board = chess.Board()
        score1 = ai.minimax(board, 2, -float("inf"), float("inf"), True)
        assert len(ai._tt) > 0
        score2 = ai.minimax(board, 2, -float("inf"), float("inf"), True)
        assert score1 == score2

    def test_analyze_position_minimax_fallback(self):
        mgr = StockfishManager(executable_path="nonexistent_sf.exe")
        ai = ChessAI(difficulty=3, engine_manager=mgr)
        # White up a rook
        board = chess.Board("4k3/8/8/8/8/8/4R3/4K3 w - - 0 1")
        res = ai.analyze_position(board, time_limit=0.2)
        assert res["source"] == "minimax"
        assert res["score_cp"] > 300.0
        assert res["best_move"] in board.legal_moves

    def test_analyze_position_with_stockfish_if_available(self):
        mgr = StockfishManager()
        if mgr._find_executable() is None:
            return
        try:
            ai = ChessAI(difficulty=6, engine_manager=mgr)
            # Mate in 1 for White: Qf3xf7#
            board = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 0 1")
            res = ai.analyze_position(board, time_limit=0.15)
            assert res["source"] == "stockfish"
            assert res["mate"] == 1
            assert res["best_move"] == chess.Move.from_uci("f3f7")
        finally:
            mgr.stop()


class TestEvalBarAndHintUI:
    def test_eval_bar_and_hint_arrow_render_cleanly(self):
        pygame.init()
        screen = pygame.Surface((TOTAL_WIDTH, TOTAL_HEIGHT))
        game = Game()

        # Numeric centipawn evaluation
        game.eval_cp = 185.0
        game.eval_mate = None
        game.hint_move = chess.Move.from_uci("e2e4")

        game.show_bg(screen)
        game.show_pieces(screen)
        game.show_hint(screen)
        game.show_eval_bar(screen)
        game.show_status_bar(screen)

        # Mate evaluation rendering
        game.eval_mate = -2
        game.show_eval_bar(screen)

    def test_pvp_auto_flips_between_white_and_black_and_manual_flip(self):
        from move import Move
        from square import Square

        pygame.init()
        screen = pygame.Surface((TOTAL_WIDTH, TOTAL_HEIGHT))
        game = Game()
        game.ai_mode = False  # Player vs Player
        assert game.flipped is False

        # White moves e2-e4 -> Black's turn -> board flips to Black at bottom
        p_e2 = game.board.squares[6][4].piece
        game.board.calc_moves(p_e2, 6, 4, bool=True)
        game.save_undo_state()
        game.board.move(p_e2, Move(Square(6, 4), Square(4, 4)), testing=True)
        game.next_turn()
        assert game.next_player == "black"
        assert game.flipped is True
        assert game.board_row(game.display_row(6)) == 6
        assert game.board_col(game.display_col(4)) == 4

        # Render flipped board & hint cleanly
        game.hint_move = chess.Move.from_uci("e7e5")
        game.show_bg(screen)
        game.show_pieces(screen)
        game.show_hint(screen)

        # Undo -> back to White's turn -> board flips back to White at bottom
        assert game.undo_move() is True
        assert game.next_player == "white"
        assert game.flipped is False

        # Manual flip toggle
        game.flip_board()
        assert game.flipped is True
        game.flip_board()
        assert game.flipped is False

    def test_dragger_save_initial_respects_flipped_board(self):
        from const import SQSIZE
        from dragger import Dragger

        dragger = Dragger()
        # Top-left display square (0, 0) corresponds to board (7, 7) when flipped
        dragger.save_initial((SQSIZE // 2, SQSIZE // 2), flipped=True)
        assert dragger.initial_row == 7
        assert dragger.initial_col == 7

        dragger.save_initial((SQSIZE // 2, SQSIZE // 2), flipped=False)
        assert dragger.initial_row == 0
        assert dragger.initial_col == 0
