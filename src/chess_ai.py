import chess
import random
from typing import List, Optional
import time
from color import Color
from theme import Theme
from stockfish_manager import StockfishManager, get_shared_stockfish_manager


_TT_EXACT = 0
_TT_LOWER = 1
_TT_UPPER = 2
_TT_MAX_ENTRIES = 100_000


class _SearchTimeout(Exception):
    """Internal exception raised when iterative deepening exceeds its deadline."""
    pass


class ChessAI:
    def __init__(
        self,
        difficulty: int = 3,
        theme: Optional[Theme] = None,
        engine_manager: Optional[StockfishManager] = None,
    ):
        """
        Initialize the Chess AI with a difficulty level and optional theme.
        
        Args:
            difficulty (int): Level of AI strength (1-6, 6 = Stockfish GM)
            theme (Optional[Theme]): Theme for visualization
            engine_manager (Optional[StockfishManager]): Persistent Stockfish manager
        """
        self.difficulty = max(1, min(6, difficulty))
        self.theme = theme
        self.engine_manager = engine_manager or get_shared_stockfish_manager()
        self.last_nodes_searched = 0
        self.last_search_depth = 0
        self._tt = {}
        self.piece_values = {
            chess.PAWN: 1,
            chess.KNIGHT: 3,
            chess.BISHOP: 3,
            chess.ROOK: 5,
            chess.QUEEN: 9,
            chess.KING: 0  # King value handled separately in evaluation
        }
        
    def set_difficulty(self, level: int):
        """Set the AI difficulty level (1-6)"""
        self.difficulty = max(1, min(6, level))
    
    def set_theme(self, theme: Theme):
        """Set the visual theme for the AI"""
        self.theme = theme
        
    def _get_stockfish_move(self, board: chess.Board, time_limit: float = 0.5, elo: Optional[int] = None) -> Optional[chess.Move]:
        """Query the persistent Stockfish engine with optional UCI_Elo rating limit."""
        return self.engine_manager.get_best_move(board, time_limit=time_limit, elo=elo)

    def close(self) -> None:
        """Stop the associated Stockfish engine manager if running."""
        if self.engine_manager is not None:
            self.engine_manager.stop()
    
    def get_best_move(self, board: chess.Board, time_limit: float = 5.0) -> chess.Move:
        """
        Calculate the best move for the current board position based on selected Elo Level.
        Level 1: Beginner (Elo ~400) - Basic 1-ply + 50% blunders
        Level 2: Casual (Elo ~800) - 1-ply Minimax greedy
        Level 3: Intermediate (Elo ~1200) - 3-ply Minimax with positional evaluation
        Level 4: Advanced (Elo ~1600) - Stockfish @ 1600 ELO (Fallback: 4-ply Minimax)
        Level 5: Master (Elo ~2200) - Stockfish @ 2200 ELO (Fallback: 5-ply Minimax)
        Level 6: Superhuman GM (Elo 3000+) - Stockfish Full Power
        """
        start_time = time.perf_counter()
        deadline = start_time + max(0.0, time_limit)
        self.last_nodes_searched = 0
        self.last_search_depth = 0
        legal_moves = list(board.legal_moves)
        if not legal_moves:
            raise ValueError("No legal moves available")

        # Early exit if only one move
        if len(legal_moves) == 1:
            return legal_moves[0]

        # Level 6: Superhuman GM (Elo 3000+) - Stockfish Full Unrestricted Power
        if self.difficulty == 6:
            sf_move = self._get_stockfish_move(board, time_limit, elo=None)
            if sf_move:
                return sf_move

        # Level 5: Master (Elo 2200) - Stockfish @ 2200 Elo
        elif self.difficulty == 5:
            sf_move = self._get_stockfish_move(board, time_limit, elo=2200)
            if sf_move:
                return sf_move

        # Level 4: Advanced (Elo 1600) - Stockfish @ 1600 Elo
        elif self.difficulty == 4:
            sf_move = self._get_stockfish_move(board, time_limit, elo=1600)
            if sf_move:
                return sf_move

        # Level 1: Beginner (Elo ~400) - 50% intentional blunders/random
        if self.difficulty == 1:
            if random.random() < 0.5:
                return random.choice(legal_moves)
            return self._greedy_best_move(board, legal_moves)

        # Level 2: Casual (Elo ~800) - 1-ply greedy
        if self.difficulty == 2:
            return self._greedy_best_move(board, legal_moves)

        # For Level 3 (Elo ~1200) or Minimax Fallbacks (Levels 4-6 if Stockfish binary missing)
        max_depth = self.difficulty + 1
        maximizing_root = (board.turn == chess.WHITE)
        ordered_moves = self._order_moves(board, legal_moves)
        best_move = ordered_moves[0]

        # Iterative deepening: preserve last fully completed depth on timeout
        for depth in range(1, max_depth + 1):
            if time.perf_counter() >= deadline:
                break

            alpha = -float('inf')
            beta = float('inf')
            current_best = None
            current_value = -float('inf') if maximizing_root else float('inf')
            search_moves = self._order_moves(board, legal_moves, pv_move=best_move)

            try:
                for move in search_moves:
                    if time.perf_counter() >= deadline:
                        raise _SearchTimeout()

                    board.push(move)
                    try:
                        value = self.minimax(
                            board,
                            depth - 1,
                            alpha,
                            beta,
                            not maximizing_root,
                            deadline=deadline,
                        )
                    finally:
                        board.pop()

                    if maximizing_root:
                        if value > current_value or current_best is None:
                            current_value = value
                            current_best = move
                        alpha = max(alpha, current_value)
                    else:
                        if value < current_value or current_best is None:
                            current_value = value
                            current_best = move
                        beta = min(beta, current_value)

                if current_best is not None:
                    best_move = current_best
                    self.last_search_depth = depth
            except _SearchTimeout:
                break

        return best_move

    def _greedy_best_move(self, board: chess.Board, legal_moves: List[chess.Move]) -> chess.Move:
        """Select the best 1-ply move from the side-to-move's perspective."""
        maximizing = (board.turn == chess.WHITE)
        best_move = None
        best_value = -float('inf') if maximizing else float('inf')

        for move in self._order_moves(board, legal_moves):
            board.push(move)
            self.last_nodes_searched += 1
            value = self.evaluate_board(board)
            board.pop()

            if maximizing:
                if value > best_value or best_move is None:
                    best_value = value
                    best_move = move
            else:
                if value < best_value or best_move is None:
                    best_value = value
                    best_move = move

        return best_move or random.choice(legal_moves)

    def _score_move(self, board: chess.Board, move: chess.Move, pv_move: Optional[chess.Move] = None) -> int:
        """Heuristic score for move ordering (higher = searched earlier)."""
        if pv_move is not None and move == pv_move:
            return 1_000_000

        score = 0
        if move.promotion is not None:
            score += 900 + self.piece_values.get(move.promotion, 0) * 10

        if board.is_capture(move):
            attacker = board.piece_at(move.from_square)
            victim = board.piece_at(move.to_square)
            attacker_val = self.piece_values.get(attacker.piece_type, 1) if attacker else 1
            if victim is not None:
                victim_val = self.piece_values.get(victim.piece_type, 1)
            elif board.is_en_passant(move):
                victim_val = self.piece_values[chess.PAWN]
            else:
                victim_val = 1
            score += 100 * victim_val - attacker_val + 500

        if board.gives_check(move):
            score += 200

        return score

    def _order_moves(
        self,
        board: chess.Board,
        moves: List[chess.Move],
        pv_move: Optional[chess.Move] = None,
    ) -> List[chess.Move]:
        """Order moves to improve alpha-beta pruning efficiency."""
        return sorted(moves, key=lambda m: self._score_move(board, m, pv_move), reverse=True)

    def analyze_position(self, board: chess.Board, time_limit: float = 0.15) -> dict:
        """Analyze a position using Stockfish when available, falling back to Minimax."""
        sf_analysis = self.engine_manager.analyze_position(board, time_limit=time_limit)
        if sf_analysis is not None:
            return sf_analysis

        if board.is_checkmate():
            score_cp = -100000.0 if board.turn == chess.WHITE else 100000.0
            return {"score_cp": score_cp, "mate": 0, "best_move": None, "pv": [], "source": "minimax"}

        if board.is_game_over():
            return {"score_cp": 0.0, "mate": None, "best_move": None, "pv": [], "source": "minimax"}

        best_move = self.get_best_move(board, time_limit=min(time_limit, 0.25))
        score_cp = self.evaluate_board(board) * 100.0
        return {
            "score_cp": score_cp,
            "mate": None,
            "best_move": best_move,
            "pv": [best_move] if best_move else [],
            "source": "minimax",
        }

    def quiescence(
        self,
        board: chess.Board,
        alpha: float,
        beta: float,
        maximizing_player: bool,
        deadline: Optional[float] = None,
        q_depth: int = 4,
    ) -> float:
        """Extend search through captures at horizon to avoid tactical blunders."""
        if deadline is not None and time.perf_counter() >= deadline:
            raise _SearchTimeout()

        self.last_nodes_searched += 1

        if board.is_checkmate():
            return -100000.0 if board.turn == chess.WHITE else 100000.0

        if (
            board.is_stalemate()
            or board.is_insufficient_material()
            or board.is_seventyfive_moves()
            or board.is_fivefold_repetition()
        ):
            return 0.0

        stand_pat = self.evaluate_board(board)
        if q_depth <= 0:
            return stand_pat

        captures = self._order_moves(
            board, [m for m in board.legal_moves if board.is_capture(m)]
        )

        if maximizing_player:
            if stand_pat >= beta:
                return beta
            alpha = max(alpha, stand_pat)
            for move in captures:
                board.push(move)
                try:
                    score = self.quiescence(
                        board, alpha, beta, False, deadline=deadline, q_depth=q_depth - 1
                    )
                finally:
                    board.pop()
                if score >= beta:
                    return beta
                alpha = max(alpha, score)
            return alpha
        else:
            if stand_pat <= alpha:
                return alpha
            beta = min(beta, stand_pat)
            for move in captures:
                board.push(move)
                try:
                    score = self.quiescence(
                        board, alpha, beta, True, deadline=deadline, q_depth=q_depth - 1
                    )
                finally:
                    board.pop()
                if score <= alpha:
                    return alpha
                beta = min(beta, score)
            return beta

    def minimax(
        self,
        board: chess.Board,
        depth: int,
        alpha: float,
        beta: float,
        maximizing_player: bool,
        deadline: Optional[float] = None,
    ) -> float:
        """
        Minimax algorithm with alpha-beta pruning, transposition table,
        quiescence search, and optional search deadline.
        """
        if deadline is not None and time.perf_counter() >= deadline:
            raise _SearchTimeout()

        self.last_nodes_searched += 1

        if board.is_checkmate():
            # Prefer faster mates and slower losses
            return (-100000.0 - depth) if board.turn == chess.WHITE else (100000.0 + depth)

        if (
            board.is_stalemate()
            or board.is_insufficient_material()
            or board.is_seventyfive_moves()
            or board.is_fivefold_repetition()
        ):
            return 0.0

        if depth == 0:
            return self.quiescence(
                board, alpha, beta, maximizing_player, deadline=deadline
            )

        orig_alpha = alpha
        orig_beta = beta
        tt_key = board._transposition_key()
        tt_entry = self._tt.get(tt_key)
        tt_move = None
        if tt_entry is not None:
            entry_depth, entry_flag, entry_val, tt_move = tt_entry
            if entry_depth >= depth:
                if entry_flag == _TT_EXACT:
                    return entry_val
                if entry_flag == _TT_LOWER:
                    alpha = max(alpha, entry_val)
                elif entry_flag == _TT_UPPER:
                    beta = min(beta, entry_val)
                if alpha >= beta:
                    return entry_val

        moves = self._order_moves(board, list(board.legal_moves), pv_move=tt_move)
        best_move_local = None

        if maximizing_player:
            max_eval = -float('inf')
            for move in moves:
                board.push(move)
                try:
                    eval_score = self.minimax(
                        board, depth - 1, alpha, beta, False, deadline=deadline
                    )
                finally:
                    board.pop()
                if eval_score > max_eval:
                    max_eval = eval_score
                    best_move_local = move
                alpha = max(alpha, eval_score)
                if beta <= alpha:
                    break
            best_val = max_eval
        else:
            min_eval = float('inf')
            for move in moves:
                board.push(move)
                try:
                    eval_score = self.minimax(
                        board, depth - 1, alpha, beta, True, deadline=deadline
                    )
                finally:
                    board.pop()
                if eval_score < min_eval:
                    min_eval = eval_score
                    best_move_local = move
                beta = min(beta, eval_score)
                if beta <= alpha:
                    break
            best_val = min_eval

        if best_val <= orig_alpha:
            flag = _TT_UPPER
        elif best_val >= orig_beta:
            flag = _TT_LOWER
        else:
            flag = _TT_EXACT
        if len(self._tt) >= _TT_MAX_ENTRIES:
            self._tt.clear()
        self._tt[tt_key] = (depth, flag, best_val, best_move_local)

        return best_val

    def evaluate_board(self, board: chess.Board) -> float:
        """
        Evaluate the current board position.

        Args:
            board: Current board state

        Returns:
            Evaluation score (positive favors white, negative favors black)
        """
        if board.is_checkmate():
            return -100000.0 if board.turn == chess.WHITE else 100000.0

        if (
            board.is_stalemate()
            or board.is_insufficient_material()
            or board.is_seventyfive_moves()
            or board.is_fivefold_repetition()
        ):
            return 0.0
        
        # Material evaluation
        material = 0
        for piece_type in self.piece_values:
            white_pieces = len(board.pieces(piece_type, chess.WHITE))
            black_pieces = len(board.pieces(piece_type, chess.BLACK))
            material += (white_pieces - black_pieces) * self.piece_values[piece_type]
        
        # Piece square tables for positional evaluation
        positional = self.evaluate_positional(board)
        
        # Mobility evaluation
        mobility = self.evaluate_mobility(board)
        
        # King safety evaluation
        king_safety = self.evaluate_king_safety(board)
        
        # Pawn structure evaluation
        pawn_structure = self.evaluate_pawn_structure(board)
        
        # Combine all factors with weights
        total = (
            material * 1.0 + 
            positional * 0.5 + 
            mobility * 0.1 + 
            king_safety * 0.3 + 
            pawn_structure * 0.2
        )
        
        return total
    
    def evaluate_positional(self, board: chess.Board) -> float:
        """Evaluate piece positions using piece-square tables"""
        # Simplified piece-square tables
        pawn_table = [
             0,  0,  0,  0,  0,  0,  0,  0,
             5, 10, 10,-20,-20, 10, 10,  5,
             5, -5,-10,  0,  0,-10, -5,  5,
             0,  0,  0, 20, 20,  0,  0,  0,
             5,  5, 10, 25, 25, 10,  5,  5,
            10, 10, 20, 30, 30, 20, 10, 10,
            50, 50, 50, 50, 50, 50, 50, 50,
             0,  0,  0,  0,  0,  0,  0,  0
        ]
        
        knight_table = [
            -50,-40,-30,-30,-30,-30,-40,-50,
            -40,-20,  0,  5,  5,  0,-20,-40,
            -30,  5, 10, 15, 15, 10,  5,-30,
            -30,  0, 15, 20, 20, 15,  0,-30,
            -30,  5, 15, 20, 20, 15,  5,-30,
            -30,  0, 10, 15, 15, 10,  0,-30,
            -40,-20,  0,  0,  0,  0,-20,-40,
            -50,-40,-30,-30,-30,-30,-40,-50
        ]
        
        bishop_table = [
            -20,-10,-10,-10,-10,-10,-10,-20,
            -10,  5,  0,  0,  0,  0,  5,-10,
            -10, 10, 10, 10, 10, 10, 10,-10,
            -10,  0, 10, 10, 10, 10,  0,-10,
            -10,  5,  5, 10, 10,  5,  5,-10,
            -10,  0,  5, 10, 10,  5,  0,-10,
            -10,  0,  0,  0,  0,  0,  0,-10,
            -20,-10,-10,-10,-10,-10,-10,-20
        ]
        
        rook_table = [
              0,  0,  0,  5,  5,  0,  0,  0,
             -5,  0,  0,  0,  0,  0,  0, -5,
             -5,  0,  0,  0,  0,  0,  0, -5,
             -5,  0,  0,  0,  0,  0,  0, -5,
             -5,  0,  0,  0,  0,  0,  0, -5,
             -5,  0,  0,  0,  0,  0,  0, -5,
              5, 10, 10, 10, 10, 10, 10,  5,
              0,  0,  0,  0,  0,  0,  0,  0
        ]
        
        queen_table = [
            -20,-10,-10, -5, -5,-10,-10,-20,
            -10,  0,  5,  0,  0,  0,  0,-10,
            -10,  5,  5,  5,  5,  5,  0,-10,
              0,  0,  5,  5,  5,  5,  0, -5,
             -5,  0,  5,  5,  5,  5,  0, -5,
            -10,  0,  5,  5,  5,  5,  0,-10,
            -10,  0,  0,  0,  0,  0,  0,-10,
            -20,-10,-10, -5, -5,-10,-10,-20
        ]
        
        king_middle_table = [
             20, 30, 10,  0,  0, 10, 30, 20,
             20, 20,  0,  0,  0,  0, 20, 20,
            -10,-20,-20,-20,-20,-20,-20,-10,
            -20,-30,-30,-40,-40,-30,-30,-20,
            -30,-40,-40,-50,-50,-40,-40,-30,
            -30,-40,-40,-50,-50,-40,-40,-30,
            -30,-40,-40,-50,-50,-40,-40,-30,
            -30,-40,-40,-50,-50,-40,-40,-30
        ]
        
        king_end_table = [
            -50,-30,-30,-30,-30,-30,-30,-50,
            -30,-30,  0,  0,  0,  0,-30,-30,
            -30,-10, 20, 30, 30, 20,-10,-30,
            -30,-10, 30, 40, 40, 30,-10,-30,
            -30,-10, 30, 40, 40, 30,-10,-30,
            -30,-10, 20, 30, 30, 20,-10,-30,
            -30,-20,-10,  0,  0,-10,-20,-30,
            -50,-40,-30,-20,-20,-30,-40,-50
        ]
        
        # Check if it is endgame (both queens are gone, or one side has queen and <= 1 minor/major piece)
        has_white_queen = bool(board.pieces(chess.QUEEN, chess.WHITE))
        has_black_queen = bool(board.pieces(chess.QUEEN, chess.BLACK))
        
        white_minors_majors = len(board.pieces(chess.KNIGHT, chess.WHITE)) + \
                             len(board.pieces(chess.BISHOP, chess.WHITE)) + \
                             len(board.pieces(chess.ROOK, chess.WHITE))
                             
        black_minors_majors = len(board.pieces(chess.KNIGHT, chess.BLACK)) + \
                             len(board.pieces(chess.BISHOP, chess.BLACK)) + \
                             len(board.pieces(chess.ROOK, chess.BLACK))
                             
        is_endgame = False
        if not has_white_queen and not has_black_queen:
            is_endgame = True
        elif has_white_queen and white_minors_majors <= 1 and not has_black_queen:
            is_endgame = True
        elif has_black_queen and black_minors_majors <= 1 and not has_white_queen:
            is_endgame = True
        elif has_white_queen and white_minors_majors <= 1 and has_black_queen and black_minors_majors <= 1:
            is_endgame = True
        
        positional = 0
        
        # Evaluate piece positions using piece-square tables
        for square in chess.SQUARES:
            piece = board.piece_at(square)
            if piece:
                table = None
                if piece.piece_type == chess.PAWN:
                    table = pawn_table
                elif piece.piece_type == chess.KNIGHT:
                    table = knight_table
                elif piece.piece_type == chess.BISHOP:
                    table = bishop_table
                elif piece.piece_type == chess.ROOK:
                    table = rook_table
                elif piece.piece_type == chess.QUEEN:
                    table = queen_table
                elif piece.piece_type == chess.KING:
                    table = king_end_table if is_endgame else king_middle_table
                
                if table:
                    # Flip square for black pieces
                    eval_square = square if piece.color == chess.WHITE else chess.square_mirror(square)
                    value = table[eval_square]
                    positional += value if piece.color == chess.WHITE else -value
        
        return positional / 100.0
    
    def evaluate_mobility(self, board: chess.Board) -> float:
        """Evaluate mobility (number of legal moves: white - black)."""
        if board.is_checkmate():
            return 0.0

        current_moves = board.legal_moves.count()
        if board.is_check():
            other_moves = 0
        else:
            board.push(chess.Move.null())
            other_moves = board.legal_moves.count()
            board.pop()

        if board.turn == chess.WHITE:
            return float(current_moves - other_moves)
        return float(other_moves - current_moves)
    
    def evaluate_king_safety(self, board: chess.Board) -> float:
        """Evaluate king safety based on pawn shield and enemy attacks"""
        white_king = board.king(chess.WHITE)
        black_king = board.king(chess.BLACK)
        
        if white_king is None or black_king is None:
            return 0.0
            
        white_safety = 0
        black_safety = 0
        
        # Simple pawn shield evaluation
        # White king safety
        w_file = chess.square_file(white_king)
        w_rank = chess.square_rank(white_king)
        if w_rank < 7:
            for delta_file in [-1, 0, 1]:
                shield_file = w_file + delta_file
                if 0 <= shield_file < 8:
                    shield_square = chess.square(shield_file, w_rank + 1)
                    piece = board.piece_at(shield_square)
                    if piece and piece.piece_type == chess.PAWN and piece.color == chess.WHITE:
                        white_safety += 10
                        
        # Black king safety
        b_file = chess.square_file(black_king)
        b_rank = chess.square_rank(black_king)
        if b_rank > 0:
            for delta_file in [-1, 0, 1]:
                shield_file = b_file + delta_file
                if 0 <= shield_file < 8:
                    shield_square = chess.square(shield_file, b_rank - 1)
                    piece = board.piece_at(shield_square)
                    if piece and piece.piece_type == chess.PAWN and piece.color == chess.BLACK:
                        black_safety += 10
        
        return (white_safety - black_safety) / 100.0
    
    def evaluate_pawn_structure(self, board: chess.Board) -> float:
        """Evaluate pawn structure (doubled, isolated, passed pawns)"""
        white_pawns = board.pieces(chess.PAWN, chess.WHITE)
        black_pawns = board.pieces(chess.PAWN, chess.BLACK)
        
        white_score = 0
        black_score = 0
        
        # Check for doubled pawns
        white_files = set()
        black_files = set()
        
        for pawn in white_pawns:
            file = chess.square_file(pawn)
            if file in white_files:
                white_score -= 5  # Penalty for doubled pawns
            white_files.add(file)
            
        for pawn in black_pawns:
            file = chess.square_file(pawn)
            if file in black_files:
                black_score -= 5  # Penalty for doubled pawns
            black_files.add(file)
        
        # Check for isolated pawns
        for pawn in white_pawns:
            file = chess.square_file(pawn)
            if (file == 0 or (file - 1) not in white_files) and \
               (file == 7 or (file + 1) not in white_files):
                white_score -= 10  # Penalty for isolated pawn
                
        for pawn in black_pawns:
            file = chess.square_file(pawn)
            if (file == 0 or (file - 1) not in black_files) and \
               (file == 7 or (file + 1) not in black_files):
                black_score -= 10  # Penalty for isolated pawn
        
        return (white_score - black_score) / 100.0