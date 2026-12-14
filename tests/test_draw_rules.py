import chess
import pygame

from const import HEIGHT, TOTAL_HEIGHT, WIDTH
from game import Game
from move import Move
from piece import Bishop, King, Knight, Pawn, Queen, Rook
from square import Square


def _make_move(game, r1, c1, r2, c2):
    piece = game.board.squares[r1][c1].piece
    assert piece is not None
    game.board.calc_moves(piece, r1, c1, bool=True)
    mv = Move(Square(r1, c1), Square(r2, c2))
    assert game.board.valid_move(piece, mv)
    game.save_undo_state()
    game.board.move(piece, mv, testing=True)
    game.next_turn()


def _clear_to_empty(game):
    for r in range(8):
        for c in range(8):
            game.board.squares[r][c].piece = None
    game.board.last_move = None
    game.board.halfmove_clock = 0
    game.position_history.clear()
    game.position_counts.clear()
    game.undo_stack.clear()
    game.next_player = "white"
    game.game_over = False
    game.draw = False
    game.draw_reason = None
    game.checkmate = False
    game.stalemate = False


class TestRepetitionRules:
    def test_threefold_repetition_is_claimable_not_automatic(self):
        pygame.init()
        game = Game()
        # Initial position is count 1.
        # Repeat Nf3-Ng1 / Nf6-Ng8 cycle twice to reach initial position 3 times.
        cycle = [
            (7, 6, 5, 5),  # Nf3
            (0, 6, 2, 5),  # Nf6
            (5, 5, 7, 6),  # Ng1
            (2, 5, 0, 6),  # Ng8 -> count 2
            (7, 6, 5, 5),  # Nf3
            (0, 6, 2, 5),  # Nf6
            (5, 5, 7, 6),  # Ng1
            (2, 5, 0, 6),  # Ng8 -> count 3
        ]
        for mv in cycle:
            _make_move(game, *mv)

        assert game.game_over is False
        assert game.can_claim_threefold is True
        assert game.can_claim_draw() is True

        # Player claims draw
        assert game.claim_draw() is True
        assert game.game_over is True
        assert game.draw is True
        assert game.draw_reason == "threefold_repetition"

    def test_fivefold_repetition_triggers_automatic_draw(self):
        pygame.init()
        game = Game()
        one_cycle = [
            (7, 6, 5, 5),  # Nf3
            (0, 6, 2, 5),  # Nf6
            (5, 5, 7, 6),  # Ng1
            (2, 5, 0, 6),  # Ng8
        ]
        for _ in range(4):
            for mv in one_cycle:
                _make_move(game, *mv)

        assert game.game_over is True
        assert game.draw is True
        assert game.draw_reason == "fivefold_repetition"


class TestFiftyAndSeventyFiveMoveRules:
    def test_fifty_move_claim_and_seventyfive_move_automatic_draw(self):
        pygame.init()
        game = Game()
        _clear_to_empty(game)
        # K+R vs K+R (not insufficient material)
        game.board.squares[7][4].piece = King("white")
        game.board.squares[7][0].piece = Rook("white")
        game.board.squares[0][4].piece = King("black")
        game.board.squares[0][0].piece = Rook("black")
        game._record_current_position()

        # Simulate 99 halfmoves, then 1 quiet move to reach 100
        game.board.halfmove_clock = 99
        _make_move(game, 7, 0, 6, 0)  # Ra2
        assert game.board.halfmove_clock == 100
        assert game.game_over is False
        assert game.can_claim_fifty_moves is True
        assert game.can_claim_draw() is True

        # Verify claiming draw works
        assert game.claim_draw() is True
        assert game.game_over is True
        assert game.draw_reason == "fifty_moves"

        # Now test automatic 75-move rule (150 halfmoves)
        game.reset()
        _clear_to_empty(game)
        game.board.squares[7][4].piece = King("white")
        game.board.squares[7][0].piece = Rook("white")
        game.board.squares[0][4].piece = King("black")
        game.board.squares[0][0].piece = Rook("black")
        game._record_current_position()

        game.board.halfmove_clock = 149
        _make_move(game, 7, 0, 6, 0)
        assert game.board.halfmove_clock == 150
        assert game.game_over is True
        assert game.draw is True
        assert game.draw_reason == "seventyfive_moves"

    def test_halfmove_clock_resets_after_pawn_move_and_capture(self):
        pygame.init()
        game = Game()
        game.board.halfmove_clock = 40
        _make_move(game, 6, 4, 4, 4)  # e2-e4
        assert game.board.halfmove_clock == 0

        # Non-pawn, non-capture increments
        _make_move(game, 0, 6, 2, 5)  # Ng8-f6
        assert game.board.halfmove_clock == 1

        # Capture resets to 0: place enemy knight on f3? Easier: move Bf1->c4, ... or direct capture setup
        _clear_to_empty(game)
        game.board.squares[7][4].piece = King("white")
        game.board.squares[0][4].piece = King("black")
        game.board.squares[7][0].piece = Rook("white")
        game.board.squares[5][0].piece = Knight("black")
        game._record_current_position()
        game.board.halfmove_clock = 35
        _make_move(game, 7, 0, 5, 0)  # Rxa3
        assert game.board.halfmove_clock == 0


class TestInsufficientMaterial:
    def _check_position(self, pieces):
        pygame.init()
        game = Game()
        _clear_to_empty(game)
        for r, c, piece in pieces:
            game.board.squares[r][c].piece = piece
        game._record_current_position()
        game.update_game_state()
        py_board = game.to_chess_board()
        assert game.board.is_insufficient_material() == py_board.is_insufficient_material()
        return game

    def test_king_vs_king(self):
        game = self._check_position([(7, 4, King("white")), (0, 4, King("black"))])
        assert game.board.is_insufficient_material() is True
        assert game.game_over is True
        assert game.draw_reason == "insufficient_material"

    def test_king_and_bishop_vs_king(self):
        game = self._check_position([
            (7, 4, King("white")),
            (7, 2, Bishop("white")),
            (0, 4, King("black")),
        ])
        assert game.board.is_insufficient_material() is True
        assert game.game_over is True
        assert game.draw_reason == "insufficient_material"

    def test_king_and_knight_vs_king(self):
        game = self._check_position([
            (7, 4, King("white")),
            (7, 1, Knight("white")),
            (0, 4, King("black")),
        ])
        assert game.board.is_insufficient_material() is True
        assert game.game_over is True
        assert game.draw_reason == "insufficient_material"

    def test_same_color_vs_opposite_color_bishops_and_rook(self):
        # Same-color bishops: insufficient
        same_col = self._check_position([
            (7, 4, King("white")),
            (7, 2, Bishop("white")),  # (7+2)%2 == 1
            (0, 4, King("black")),
            (0, 5, Bishop("black")),  # (0+5)%2 == 1
        ])
        assert same_col.board.is_insufficient_material() is True

        # Opposite-color bishops: sufficient
        opp_col = self._check_position([
            (7, 4, King("white")),
            (7, 2, Bishop("white")),  # 1
            (0, 4, King("black")),
            (0, 2, Bishop("black")),  # 0
        ])
        assert opp_col.board.is_insufficient_material() is False
        assert opp_col.game_over is False

        # King + Rook vs King: sufficient
        rook_end = self._check_position([
            (7, 4, King("white")),
            (7, 0, Rook("white")),
            (0, 4, King("black")),
        ])
        assert rook_end.board.is_insufficient_material() is False
        assert rook_end.game_over is False


class TestPrecedenceUndoRestartAndUI:
    def test_checkmate_takes_precedence_over_draw_conditions(self):
        pygame.init()
        game = Game()
        _clear_to_empty(game)
        # Back-rank mate: White Queen on e8? Better: White Rook on a8, White King on g6, Black King on h8
        game.board.squares[2][6].piece = King("white")
        game.board.squares[0][0].piece = Rook("white")
        game.board.squares[0][7].piece = King("black")
        game.board.squares[1][6].piece = Pawn("black")
        game.board.squares[1][7].piece = Pawn("black")
        game.next_player = "black"
        # Even at 150 halfmoves (75-move threshold), checkmate must win
        game.board.halfmove_clock = 150
        game._record_current_position()
        game.update_game_state()

        assert game.checkmate is True
        assert game.draw is False
        assert game.draw_reason is None
        assert game.game_over is True

    def test_undo_preserves_position_history_and_clears_draw_claim(self):
        pygame.init()
        game = Game()
        cycle = [
            (7, 6, 5, 5),
            (0, 6, 2, 5),
            (5, 5, 7, 6),
            (2, 5, 0, 6),
            (7, 6, 5, 5),
            (0, 6, 2, 5),
            (5, 5, 7, 6),
            (2, 5, 0, 6),
        ]
        for mv in cycle:
            _make_move(game, *mv)

        assert game.can_claim_threefold is True
        assert len(game.position_history) == 9

        # Undo last move -> count drops back to 2, claim no longer eligible
        assert game.undo_move() is True
        assert len(game.position_history) == 8
        assert game.can_claim_threefold is False
        assert game.game_over is False

    def test_restart_clears_all_draw_state_and_history(self):
        pygame.init()
        game = Game()
        _make_move(game, 7, 6, 5, 5)
        game.board.halfmove_clock = 120
        game.can_claim_fifty_moves = True
        game.claim_draw()
        assert game.game_over is True

        game.reset()
        assert game.game_over is False
        assert game.draw is False
        assert game.draw_reason is None
        assert game.can_claim_threefold is False
        assert game.can_claim_fifty_moves is False
        assert game.board.halfmove_clock == 0
        assert len(game.position_history) == 1

    def test_claim_draw_ui_button_and_modal_render_across_modes(self):
        pygame.init()
        screen = pygame.Surface((WIDTH, TOTAL_HEIGHT))
        for mode_cfg in [
            {"mode": "Human vs AI", "difficulty": 3, "color": "White", "time_control": "Untimed"},
            {"mode": "AI vs AI", "difficulty": 2, "color": "White", "time_control": "Untimed"},
            {"mode": "Pass & Play", "difficulty": 3, "color": "White", "time_control": "Untimed"},
        ]:
            game = Game()
            game.setup(mode_cfg)
            game.board.halfmove_clock = 100
            game.update_game_state()
            assert game.can_claim_draw() is True

            game.show_status_bar(screen)
            assert game.claim_draw_rect is not None

            action = game.handle_button_click(game.claim_draw_rect.center)
            assert action == "claim_draw"
            assert game.claim_draw() is True
            game.show_game_over_banner(screen)
            assert game.game_over is True
