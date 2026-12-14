import pygame

from const import*

class Dragger:

    def __init__(self):
        self.piece = None
        self.dragging = False
        self.mouseX = 0
        self.mouseY = 0
        self.initial_row = 0
        self.initial_col = 0

    # blit method

    def update_blit(self, surface):

        # texture
        self.piece.set_texture(size = 128)
        texture = self.piece.texture

        # img
        img = pygame.image.load(texture)

        # rect
        img_center = (self.mouseX, self.mouseY)
        self.piece.texture_rect = img.get_rect(center = img_center)

        # blit
        surface.blit(img, self.piece.texture_rect)     

    # other methods
    
    def update_mouse(self, pos):
        self.mouseX, self.mouseY = pos   # (xcor, ycor)

    def save_initial(self, pos, flipped=False):
        row = pos[1] // SQSIZE
        col = pos[0] // SQSIZE
        self.initial_row = 7 - row if flipped else row
        self.initial_col = 7 - col if flipped else col

    def drag_piece(self, piece):
        self.piece = piece
        self.dragging = True

    def undrag_piece(self):
        self.piece = None
        self.dragging = False
