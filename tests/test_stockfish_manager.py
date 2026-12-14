import concurrent.futures
import chess
import pytest

from chess_ai import ChessAI
from stockfish_manager import (
    StockfishManager,
    get_shared_stockfish_manager,
    shutdown_shared_stockfish_manager,
)


def _stockfish_available() -> bool:
    mgr = StockfishManager()
    return mgr._find_executable() is not None


class TestStockfishManagerLifecycle:
    def test_unavailable_executable_falls_back_to_minimax(self):
        manager = StockfishManager(executable_path="missing_stockfish_12345.exe")
        assert manager.start() is False
        assert manager.is_running() is False

        ai = ChessAI(difficulty=6, engine_manager=manager)
        board = chess.Board("4k3/8/2n5/8/3Q4/8/8/4K3 b - - 0 1")
        move = ai.get_best_move(board, time_limit=0.5)
        assert move == chess.Move.from_uci("c6d4")
        manager.stop()

    @pytest.mark.skipif(not _stockfish_available(), reason="Stockfish binary not present")
    def test_engine_initialization_and_shutdown(self):
        manager = StockfishManager()
        try:
            assert manager.is_running() is False
            assert manager.start() is True
            assert manager.is_running() is True
            # Idempotent start
            assert manager.start() is True
            assert manager.is_running() is True
        finally:
            manager.stop()
        assert manager.is_running() is False

    @pytest.mark.skipif(not _stockfish_available(), reason="Stockfish binary not present")
    def test_persistent_process_reuse_across_consecutive_moves(self):
        manager = StockfishManager()
        try:
            assert manager.start() is True
            first_engine = manager._engine
            first_pid = manager._engine.transport.get_pid()

            board = chess.Board()
            for elo in (1600, 2200, None):
                move = manager.get_best_move(board, time_limit=0.1, elo=elo)
                assert move in board.legal_moves
                assert manager._engine is first_engine
                assert manager._engine.transport.get_pid() == first_pid
                board.push(move)
        finally:
            manager.stop()
        assert manager.is_running() is False

    @pytest.mark.skipif(not _stockfish_available(), reason="Stockfish binary not present")
    def test_engine_restart_spawns_new_process(self):
        manager = StockfishManager()
        try:
            assert manager.start() is True
            old_pid = manager._engine.transport.get_pid()

            assert manager.restart() is True
            assert manager.is_running() is True
            new_pid = manager._engine.transport.get_pid()
            assert new_pid != old_pid

            board = chess.Board()
            move = manager.get_best_move(board, time_limit=0.1, elo=None)
            assert move in board.legal_moves
        finally:
            manager.stop()

    @pytest.mark.skipif(not _stockfish_available(), reason="Stockfish binary not present")
    def test_unexpected_engine_termination_recovers_cleanly(self):
        manager = StockfishManager()
        try:
            assert manager.start() is True
            # Simulate unexpected crash/kill of underlying process
            manager._engine.transport.kill()
            # Give transport a moment to record exit code
            import time
            deadline = time.perf_counter() + 2.0
            while manager.is_running() and time.perf_counter() < deadline:
                time.sleep(0.02)

            assert manager.is_running() is False

            # Next move request should transparently restart the engine and succeed
            board = chess.Board()
            move = manager.get_best_move(board, time_limit=0.1, elo=1600)
            assert move in board.legal_moves
            assert manager.is_running() is True
        finally:
            manager.stop()

    @pytest.mark.skipif(not _stockfish_available(), reason="Stockfish binary not present")
    def test_concurrent_requests_serialize_safely(self):
        manager = StockfishManager()
        board1 = chess.Board()
        board2 = chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1")
        try:
            assert manager.start() is True
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(manager.get_best_move, board1, 0.05, 1600)
                f2 = pool.submit(manager.get_best_move, board2, 0.05, None)
                m1 = f1.result(timeout=5.0)
                m2 = f2.result(timeout=5.0)
            assert m1 in board1.legal_moves
            assert m2 in board2.legal_moves
        finally:
            manager.stop()

    @pytest.mark.skipif(not _stockfish_available(), reason="Stockfish binary not present")
    def test_shared_manager_shutdown_cleanup(self):
        mgr = get_shared_stockfish_manager()
        assert mgr.start() is True
        assert mgr.is_running() is True
        shutdown_shared_stockfish_manager()
        assert mgr.is_running() is False
