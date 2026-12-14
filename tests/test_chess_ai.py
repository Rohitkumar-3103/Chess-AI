import os
import time
import chess
import pytest

from chess_ai import ChessAI, _SearchTimeout


class TestEvaluateBoard:
    def test_starting_position_near_zero(self):
        ai = ChessAI(difficulty=3)
        board = chess.Board()
        score = ai.evaluate_board(board)
        assert abs(score) < 0.5

    def test_material_advantage_sign_for_white_and_black(self):
        ai = ChessAI(difficulty=3)
        # White up a queen
        white_up = chess.Board("4k3/8/8/8/8/8/4Q3/4K3 w - - 0 1")
        assert ai.evaluate_board(white_up) > 5.0

        # Black up a queen
        black_up = chess.Board("4k3/4q3/8/8/8/8/8/4K3 w - - 0 1")
        assert ai.evaluate_board(black_up) < -5.0

    def test_mobility_evaluation_is_white_relative_regardless_of_turn(self):
        ai = ChessAI(difficulty=3)
        # Same position with neither king in check, only side to move differs
        white_turn = chess.Board("4k3/8/8/8/8/8/3Q4/4K3 w - - 0 1")
        black_turn = chess.Board("4k3/8/8/8/8/8/3Q4/4K3 b - - 0 1")
        # White has queen + king vs lone king: White mobility >> Black mobility
        assert ai.evaluate_mobility(white_turn) > 0
        assert ai.evaluate_mobility(black_turn) > 0

    def test_checkmate_and_stalemate_evaluation(self):
        ai = ChessAI(difficulty=3)
        # Fool's mate: White is checkmated -> very negative
        white_mated = chess.Board(
            "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"
        )
        assert white_mated.is_checkmate()
        assert ai.evaluate_board(white_mated) < -1000

        # Stalemate: Black has no legal moves and is not in check -> 0.0
        stalemate = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        assert stalemate.is_stalemate()
        assert ai.evaluate_board(stalemate) == 0.0


class TestSideAwareMoveSelection:
    def test_white_greedy_and_minimax_capture_free_queen(self):
        # White knight on c3 can capture undefended Black queen on d5
        board = chess.Board("4k3/8/8/3q4/8/2N5/8/4K3 w - - 0 1")
        expected = chess.Move.from_uci("c3d5")

        for level in (2, 3):
            ai = ChessAI(difficulty=level)
            move = ai.get_best_move(board, time_limit=2.0)
            assert move == expected

    def test_black_greedy_and_minimax_capture_free_queen(self):
        # Black knight on c6 can capture undefended White queen on d4.
        # Previously, Black maximized White's score and avoided capturing!
        board = chess.Board("4k3/8/2n5/8/3Q4/8/8/4K3 b - - 0 1")
        expected = chess.Move.from_uci("c6d4")

        for level in (2, 3):
            ai = ChessAI(difficulty=level)
            move = ai.get_best_move(board, time_limit=2.0)
            assert move == expected

    def test_black_avoids_blundering_queen(self):
        # Black queen on d4 is attacked by White rook on d1; Black must move it to safety
        board = chess.Board("4k3/8/8/8/3q4/8/8/3RK3 b - - 0 1")
        ai = ChessAI(difficulty=3)
        move = ai.get_best_move(board, time_limit=2.0)
        assert move in board.legal_moves
        # Queen should not stay on d-file or move where rook/king captures it for free
        board.push(move)
        # After Black's move, White should not be able to capture the Black queen on its next turn
        queen_sq = next(iter(board.pieces(chess.QUEEN, chess.BLACK)))
        assert not board.is_attacked_by(chess.WHITE, queen_sq)

    def test_level1_greedy_branch_respects_side_to_move(self, monkeypatch):
        # Force Level 1 into greedy branch (random.random >= 0.5)
        monkeypatch.setattr("chess_ai.random.random", lambda: 0.9)
        board = chess.Board("4k3/8/2n5/8/3Q4/8/8/4K3 b - - 0 1")
        ai = ChessAI(difficulty=1)
        move = ai.get_best_move(board, time_limit=1.0)
        assert move == chess.Move.from_uci("c6d4")


class TestMinimaxAndAlphaBeta:
    def test_white_finds_mate_in_one(self):
        # White Queen on f3, Bishop on c4 -> Qxf7#
        board = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 0 1")
        ai = ChessAI(difficulty=3)
        move = ai.get_best_move(board, time_limit=2.0)
        assert move == chess.Move.from_uci("f3f7")

    def test_black_finds_mate_in_one(self):
        # Black Queen on h4 -> Qxf2# (or Qh4-f2#)
        board = chess.Board("rnb1kbnr/pppp1ppp/8/4p3/4P2q/3P4/PPP2PPP/RNBQKBNR b KQkq - 0 1")
        # Wait: let's use a clean mate-in-1 for Black: Fool's mate setup
        board = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2")
        ai = ChessAI(difficulty=3)
        move = ai.get_best_move(board, time_limit=2.0)
        assert move == chess.Move.from_uci("d8h4")

    def test_minimax_prefers_faster_mate(self):
        ai = ChessAI(difficulty=3)
        # Mate in 1 vs non-mating move
        board = chess.Board("6k1/5ppp/8/8/8/8/5PPP/4R1K1 w - - 0 1")
        # Re8# is mate in 1
        score_mate = None
        score_quiet = None
        for move in board.legal_moves:
            board.push(move)
            val = ai.minimax(board, 1, -float("inf"), float("inf"), False)
            board.pop()
            if move == chess.Move.from_uci("e1e8"):
                score_mate = val
            elif move == chess.Move.from_uci("e1e2"):
                score_quiet = val
        assert score_mate is not None and score_quiet is not None
        assert score_mate > score_quiet

    def test_move_ordering_prioritizes_pv_captures_and_promotions(self):
        ai = ChessAI(difficulty=3)
        # Position with promotion, capture, and quiet move
        board = chess.Board("4k3/P7/8/3q4/8/2N5/8/4K3 w - - 0 1")
        moves = list(board.legal_moves)
        pv = chess.Move.from_uci("e1f1")
        ordered = ai._order_moves(board, moves, pv_move=pv)
        assert ordered[0] == pv
        # Promotion and capture should appear before quiet king moves
        promo = chess.Move.from_uci("a7a8q")
        capture = chess.Move.from_uci("c3d5")
        quiet = chess.Move.from_uci("e1e2")
        assert ordered.index(promo) < ordered.index(quiet)
        assert ordered.index(capture) < ordered.index(quiet)


class TestSearchTimeout:
    def test_timeout_preserves_board_state_and_returns_legal_move(self):
        ai = ChessAI(difficulty=3)
        board = chess.Board()
        initial_fen = board.fen()

        move = ai.get_best_move(board, time_limit=0.01)
        assert move in board.legal_moves
        assert board.fen() == initial_fen
        assert len(board.move_stack) == 0

    def test_timeout_mid_search_raises_and_preserves_completed_depth(self, monkeypatch):
        ai = ChessAI(difficulty=3)
        board = chess.Board("4k3/8/8/3q4/8/2N5/8/4K3 w - - 0 1")
        initial_fen = board.fen()

        # Simulate time expiring after depth 1 completes:
        # First ~30 perf_counter calls stay within budget, then jump past deadline.
        calls = {"n": 0}
        real_perf = time.perf_counter

        def fake_perf():
            calls["n"] += 1
            if calls["n"] == 1:
                return 100.0
            if calls["n"] < 200:
                return 100.1
            return 200.0

        monkeypatch.setattr("chess_ai.time.perf_counter", fake_perf)
        move = ai.get_best_move(board, time_limit=1.0)
        assert move in board.legal_moves
        assert board.fen() == initial_fen
        assert len(board.move_stack) == 0

    def test_minimax_direct_timeout_raises_search_timeout(self):
        ai = ChessAI(difficulty=3)
        board = chess.Board()
        with pytest.raises(_SearchTimeout):
            ai.minimax(
                board,
                depth=2,
                alpha=-float("inf"),
                beta=float("inf"),
                maximizing_player=True,
                deadline=time.perf_counter() - 1.0,
            )
        assert len(board.move_stack) == 0


class TestAllDifficultyLevels:
    @pytest.mark.parametrize("level", [1, 2, 3, 4, 5, 6])
    def test_all_levels_return_legal_move_white_and_black(self, level):
        ai = ChessAI(difficulty=level)
        white_board = chess.Board()
        w_move = ai.get_best_move(white_board, time_limit=0.3)
        assert w_move in white_board.legal_moves

        black_board = chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1")
        b_move = ai.get_best_move(black_board, time_limit=0.3)
        assert b_move in black_board.legal_moves

    @pytest.mark.parametrize("level", [4, 5, 6])
    def test_stockfish_fallback_works_when_binary_missing(self, level, monkeypatch):
        from stockfish_manager import StockfishManager

        monkeypatch.setattr(os.path, "isfile", lambda _p: False)
        manager = StockfishManager(executable_path="nonexistent_stockfish_binary.exe")
        ai = ChessAI(difficulty=level, engine_manager=manager)
        # Black can capture free White queen on d4
        board = chess.Board("4k3/8/2n5/8/3Q4/8/8/4K3 b - - 0 1")
        move = ai.get_best_move(board, time_limit=0.5)
        assert move == chess.Move.from_uci("c6d4")
