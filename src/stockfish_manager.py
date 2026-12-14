import atexit
import os
import shutil
import threading
from typing import Optional

import chess
import chess.engine
from paths import get_resource_path

_UNSET = object()


class StockfishManager:
    """Thread-safe lifecycle manager for a persistent Stockfish UCI engine process."""

    def __init__(self, executable_path: Optional[str] = None):
        self.executable_path = executable_path
        self._engine: Optional[chess.engine.SimpleEngine] = None
        self._lock = threading.RLock()
        self._configured_elo = _UNSET

    def _find_executable(self) -> Optional[str]:
        """Locate the Stockfish executable on disk or in PATH."""
        if self.executable_path:
            if os.path.isfile(self.executable_path):
                return self.executable_path
            resolved = shutil.which(self.executable_path)
            return resolved if resolved and os.path.isfile(resolved) else None

        possible_paths = [
            get_resource_path(os.path.join("src", "stockfish.exe")),
            os.path.join(os.path.dirname(__file__), "stockfish.exe"),
            os.path.abspath("src/stockfish.exe"),
            "stockfish.exe",
            "stockfish",
        ]
        for path in possible_paths:
            if os.path.isfile(path):
                return path
        return None

    def is_running(self) -> bool:
        """Return True if the Stockfish UCI process is currently alive."""
        with self._lock:
            if self._engine is None:
                return False
            transport = getattr(self._engine, "transport", None)
            if transport is None:
                return False
            get_returncode = getattr(transport, "get_returncode", None)
            if callable(get_returncode):
                return get_returncode() is None
            return True

    def start(self) -> bool:
        """Start the persistent Stockfish process if not already running."""
        with self._lock:
            if self.is_running():
                return True

            # Clean up any stale handle from an unexpected termination
            if self._engine is not None:
                self._force_cleanup_unlocked()

            sf_path = self._find_executable()
            if not sf_path:
                return False

            try:
                self._engine = chess.engine.SimpleEngine.popen_uci(sf_path)
                self._configured_elo = _UNSET
                return True
            except Exception as e:
                print(f"Stockfish startup error: {e}")
                self._engine = None
                self._configured_elo = _UNSET
                return False

    def stop(self, timeout: float = 2.0) -> None:
        """Cleanly shut down the Stockfish process without blocking indefinitely."""
        with self._lock:
            if self._engine is None:
                self._configured_elo = _UNSET
                return

            engine = self._engine
            self._engine = None
            self._configured_elo = _UNSET

            quit_done = threading.Event()

            def _quit_engine():
                try:
                    engine.quit()
                except Exception:
                    pass
                finally:
                    quit_done.set()

            thread = threading.Thread(target=_quit_engine, daemon=True)
            thread.start()
            if not quit_done.wait(timeout=timeout):
                try:
                    engine.close()
                except Exception:
                    pass
                transport = getattr(engine, "transport", None)
                if transport is not None:
                    try:
                        transport.kill()
                    except Exception:
                        pass

    def restart(self) -> bool:
        """Stop and restart the Stockfish process."""
        with self._lock:
            self.stop()
            return self.start()

    def _force_cleanup_unlocked(self) -> None:
        """Release a dead or broken engine reference without raising."""
        engine = self._engine
        self._engine = None
        self._configured_elo = _UNSET
        if engine is not None:
            try:
                engine.close()
            except Exception:
                pass

    def get_best_move(
        self,
        board: chess.Board,
        time_limit: float = 0.5,
        elo: Optional[int] = None,
    ) -> Optional[chess.Move]:
        """Query the persistent Stockfish engine with optional UCI_Elo limit."""
        with self._lock:
            if not self.is_running():
                if not self.start():
                    return None

            try:
                if elo != self._configured_elo:
                    if elo is not None:
                        target_elo = max(1320, min(3190, elo))
                        self._engine.configure(
                            {"UCI_LimitStrength": True, "UCI_Elo": target_elo}
                        )
                    elif self._configured_elo is not _UNSET:
                        self._engine.configure({"UCI_LimitStrength": False})
                    self._configured_elo = elo

                result = self._engine.play(
                    board, chess.engine.Limit(time=min(time_limit, 0.3))
                )
                return result.move
            except Exception as e:
                print(f"Stockfish engine error: {e}")
                self._force_cleanup_unlocked()
                return None

    def analyze_position(
        self,
        board: chess.Board,
        time_limit: float = 0.15,
    ) -> Optional[dict]:
        """Analyze a position at full strength and return White-relative score + PV."""
        with self._lock:
            if not self.is_running():
                if not self.start():
                    return None

            try:
                if self._configured_elo is not None and self._configured_elo is not _UNSET:
                    self._engine.configure({"UCI_LimitStrength": False})
                    self._configured_elo = None

                info = self._engine.analyse(
                    board, chess.engine.Limit(time=max(0.02, time_limit))
                )
                score = info["score"].white()
                mate = score.mate() if score.is_mate() else None
                if mate is not None:
                    score_cp = 100000.0 if mate > 0 else -100000.0
                else:
                    score_cp = float(score.score(mate_score=100000))
                pv = list(info.get("pv") or [])
                return {
                    "score_cp": score_cp,
                    "mate": mate,
                    "best_move": pv[0] if pv else None,
                    "pv": pv,
                    "source": "stockfish",
                }
            except Exception as e:
                print(f"Stockfish analysis error: {e}")
                self._force_cleanup_unlocked()
                return None


_shared_manager_lock = threading.Lock()
_shared_manager: Optional[StockfishManager] = None


def get_shared_stockfish_manager() -> StockfishManager:
    """Return the process-wide shared StockfishManager instance."""
    global _shared_manager
    with _shared_manager_lock:
        if _shared_manager is None:
            _shared_manager = StockfishManager()
        return _shared_manager


def shutdown_shared_stockfish_manager() -> None:
    """Stop the shared StockfishManager if it has been created."""
    global _shared_manager
    with _shared_manager_lock:
        if _shared_manager is not None:
            _shared_manager.stop()


atexit.register(shutdown_shared_stockfish_manager)
