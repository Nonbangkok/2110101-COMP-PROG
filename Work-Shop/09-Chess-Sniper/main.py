"""
Chess with a Sniper
===================
A turn-based tactics game built with Python and Pygame.
Player controls a single White King on an 8x8 chessboard against an enemy army of Black pieces.
White King can move 1 square (avoiding attacked squares) or use a sniper rifle to eliminate any Black piece.
Black moves pieces according to chess rules, hunting the King.
"""

import math
import random
import sys
import pygame

# ==============================================================================
# CONFIGURATION & BALANCE SETTINGS (ตั้งค่าที่ปรับบาลานซ์ได้)
# ==============================================================================
MAX_AMMO = 2                 # ความจุกระสุนสูงสุด
START_AMMO = 2               # กระสุนเริ่มต้น
AI_DELAY = 0.4               # ดีเลย์ก่อนฝั่งดำเดิน (วินาที)
SHOT_EFFECT_DURATION = 0.25  # ระยะเวลาเอฟเฟกต์ยิงสไนเปอร์ (วินาที)

# ตำแหน่งเริ่มต้นของคิงขาว (แถว 7, คอลัมน์ 4 = e1)
WHITE_KING_START = (7, 4)

# หมากเริ่มต้นของฝั่งดำ: (ชนิดหมาก, แถว, คอลัมน์)
# P = Pawn (เบี้ย), N = Knight (ม้า), B = Bishop (บิชอป), R = Rook (เรือ)
DEFAULT_ENEMY_PIECES = [
    ('R', 0, 0),
    ('N', 0, 1),
    ('B', 0, 2),
    ('N', 0, 6),
    ('P', 1, 1),
    ('P', 1, 2),
    ('P', 1, 5),
    ('P', 1, 6),
]

# หน้าจอและกระดาน
SQUARE_SIZE = 75
BOARD_OFFSET_X = 35
BOARD_OFFSET_Y = 40
BOARD_PIXELS = SQUARE_SIZE * 8
WINDOW_WIDTH = 900
WINDOW_HEIGHT = 680
FPS = 60

# ชุดสี (Colors)
COLOR_BG = (22, 24, 29)
COLOR_PANEL = (28, 32, 40)
COLOR_PANEL_BORDER = (45, 52, 65)

# สีกระดาน (Chessboard)
COLOR_LIGHT_SQ = (238, 238, 210)
COLOR_DARK_SQ = (118, 150, 86)
COLOR_BORDER_TEXT = (150, 160, 175)

# สีไฮไลต์ (Highlights)
COLOR_MOVE_VALID = (50, 205, 50, 170)        # สีเขียวช่องที่เดินได้
COLOR_MOVE_VALID_BORDER = (34, 139, 34)
COLOR_CAPTURE_VALID = (220, 50, 50, 180)     # สีแดงช่องที่กินได้
COLOR_LAST_MOVE = (255, 235, 59, 110)        # สีเหลืองไฮไลต์ตาเดินล่าสุด
COLOR_KING_SELECT = (255, 215, 0)            # ขอบทองคิงที่เลือก

# สี UI
COLOR_WHITE_TEAM = (245, 245, 240)
COLOR_BLACK_TEAM = (240, 70, 70)
COLOR_TEXT_LIGHT = (235, 240, 245)
COLOR_TEXT_MUTED = (140, 150, 165)
COLOR_ACCENT = (255, 193, 7)
COLOR_ALERT = (244, 67, 54)

# ==============================================================================
# FONT & TEXT RENDERER (รองรับทั้ง pygame.font, freetype และ fallback ป้องกันแครช)
# ==============================================================================
class SafeFont:
    def __init__(self):
        self._fonts = {}
        self._mode = 'none'
        try:
            import pygame.font
            pygame.font.init()
            _ = pygame.font.Font(None, 20)
            self._mode = 'font'
        except Exception:
            try:
                import pygame._freetype as ft
                ft.init()
                _ = ft.Font(None, 20)
                self._mode = 'freetype'
            except Exception:
                self._mode = 'fallback'

    def get_font(self, size):
        if size not in self._fonts:
            if self._mode == 'font':
                import pygame.font
                self._fonts[size] = pygame.font.SysFont('arial', size, bold=True) or pygame.font.Font(None, size)
            elif self._mode == 'freetype':
                import pygame._freetype as ft
                self._fonts[size] = ft.Font(None, size)
            else:
                self._fonts[size] = None
        return self._fonts[size]

    def render(self, text, size, color):
        font = self.get_font(size)
        if self._mode == 'font' and font:
            return font.render(str(text), True, color)
        elif self._mode == 'freetype' and font:
            surf, _ = font.render(str(text), color, size=size)
            return surf
        else:
            w = max(len(str(text)) * (size // 2), 12)
            s = pygame.Surface((w, size), pygame.SRCALPHA)
            return s


FONT_MANAGER = SafeFont()


# ==============================================================================
# CHESS RULES & MOVE LOGIC
# ==============================================================================
def is_square_attacked_by_black(target_sq, black_pieces):
    """
    ตรวจสอบว่าช่อง target_sq โดนหมากดำตัวใดตัวหนึ่งโจมตีอยู่หรือไม่
    (ใช้สำหรับห้ามคิงขาวเดินเข้าช่องที่โดนกิน)
    """
    tr, tc = target_sq
    for p in black_pieces:
        ptype = p['type']
        pr, pc = p['pos']

        # เบี้ยดำ (Pawn) โจมตีทแยงลงมา (แถว +1, คอลัมน์ ±1)
        if ptype == 'P':
            if tr == pr + 1 and abs(tc - pc) == 1:
                return True

        # ม้าดำ (Knight) โจมตีแบบ L-shape
        elif ptype == 'N':
            if (abs(tr - pr), abs(tc - pc)) in [(1, 2), (2, 1)]:
                return True

        # บิชอป หรือ ควีน (เส้นทแยงมุม)
        if ptype in ('B', 'Q'):
            if abs(tr - pr) == abs(tc - pc) and abs(tr - pr) > 0:
                step_r = 1 if tr > pr else -1
                step_c = 1 if tc > pc else -1
                blocked = False
                curr_r, curr_c = pr + step_r, pc + step_c
                while (curr_r, curr_c) != (tr, tc):
                    if any(other['pos'] == (curr_r, curr_c) for other in black_pieces):
                        blocked = True
                        break
                    curr_r += step_r
                    curr_c += step_c
                if not blocked:
                    return True

        # เรือ หรือ ควีน (เส้นตรง แถว/คอลัมน์)
        if ptype in ('R', 'Q'):
            if tr == pr or tc == pc:
                step_r = 0 if tr == pr else (1 if tr > pr else -1)
                step_c = 0 if tc == pc else (1 if tc > pc else -1)
                blocked = False
                curr_r, curr_c = pr + step_r, pc + step_c
                while (curr_r, curr_c) != (tr, tc):
                    if any(other['pos'] == (curr_r, curr_c) for other in black_pieces):
                        blocked = True
                        break
                    curr_r += step_r
                    curr_c += step_c
                if not blocked:
                    return True

    return False


def get_king_legal_moves(king_pos, black_pieces):
    """
    คำนวณตาเดินที่ถูกกฎของคิงขาว 1 ช่องรอบตัว:
    - ห้ามออกนอกกระดาน
    - ห้ามเดินเข้าช่องที่โดนหมากดำกิน
    - สามารถกินหมากดำที่อยู่ติดกันได้ ถ้าหมากดำตัวนั้นไม่มีตัวอื่นคุ้มกัน
    """
    kr, kc = king_pos
    legal_moves = []

    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            tr, tc = kr + dr, kc + dc
            if 0 <= tr < 8 and 0 <= tc < 8:
                # จำลองการเดิน: ถ้ามีหมากดำที่ช่องเป้าหมาย หมากนั้นจะถูกกินออกไป
                simulated_black = [p for p in black_pieces if p['pos'] != (tr, tc)]
                if not is_square_attacked_by_black((tr, tc), simulated_black):
                    legal_moves.append((tr, tc))

    return legal_moves


def get_black_piece_moves(piece, black_pieces, king_pos):
    """
    คำนวณตาเดินตามกฎหมากรุกสากลของหมากดำ 1 ตัว:
    - เบี้ย: เดินหน้า 1 ช่อง (2 ช่องในตาแรก) กินทแยง
    - ม้า: เดิน L-shape ข้ามหมากอื่นได้
    - บิชอป: เดินทแยงจนสุดหรือชนหมาก
    - เรือ: เดินเส้นตรงจนสุดหรือชนหมาก
    - ควีน: เดินทแยงหรือเส้นตรง
    - ห้ามเดินทับหมากดำด้วยกันเอง
    """
    ptype = piece['type']
    r, c = piece['pos']
    occupied_by_black = {p['pos'] for p in black_pieces}
    moves = []

    if ptype == 'P':
        # เดินหน้า 1 ช่อง (ลงล่าง = r + 1)
        if 0 <= r + 1 < 8 and (r + 1, c) not in occupied_by_black and (r + 1, c) != king_pos:
            moves.append((r + 1, c))
            # เดิน 2 ช่องจากแถวเริ่มต้น (แถว 1)
            if r == 1 and (r + 2, c) not in occupied_by_black and (r + 2, c) != king_pos:
                moves.append((r + 2, c))
        # กินทแยง (สามารถกินคิงขาวได้)
        for dc in (-1, 1):
            tr, tc = r + 1, c + dc
            if 0 <= tr < 8 and 0 <= tc < 8:
                if (tr, tc) == king_pos:
                    moves.append((tr, tc))

    elif ptype == 'N':
        knight_offsets = [
            (-2, -1), (-2, 1), (-1, -2), (-1, 2),
            (1, -2), (1, 2), (2, -1), (2, 1)
        ]
        for dr, dc in knight_offsets:
            tr, tc = r + dr, c + dc
            if 0 <= tr < 8 and 0 <= tc < 8:
                if (tr, tc) not in occupied_by_black:
                    moves.append((tr, tc))

    elif ptype in ('B', 'R', 'Q'):
        directions = []
        if ptype in ('B', 'Q'):
            directions.extend([(-1, -1), (-1, 1), (1, -1), (1, 1)])
        if ptype in ('R', 'Q'):
            directions.extend([(-1, 0), (1, 0), (0, -1), (0, 1)])

        for dr, dc in directions:
            step = 1
            while True:
                tr, tc = r + dr * step, c + dc * step
                if not (0 <= tr < 8 and 0 <= tc < 8):
                    break
                if (tr, tc) in occupied_by_black:
                    break
                moves.append((tr, tc))
                if (tr, tc) == king_pos:
                    break  # เจอคิงแล้วหยุดเรย์
                step += 1

    return moves


# ==============================================================================
# AI LOGIC FOR BLACK PIECES (AI ฝั่งดำ)
# ==============================================================================
def enemy_turn(black_pieces, king_pos):
    """
    AI ฝั่งดำ:
    1. ถ้ามีตัวไหนกินคิงได้ ให้กินทันที (ผู้เล่นแพ้)
    2. ไม่อย่างนั้น เลือกท่าที่ทำให้หมากเข้าใกล้คิงมากที่สุด (วัดด้วยระยะ Chebyshev)
    3. ถ้าเสมอกันให้สุ่ม
    คืนค่า (chosen_piece, from_pos, to_pos)
    """
    all_moves = []
    for piece in black_pieces:
        for to_pos in get_black_piece_moves(piece, black_pieces, king_pos):
            all_moves.append((piece, piece['pos'], to_pos))

    if not all_moves:
        return None

    # กฎข้อ 1: มีตัวไหนกินคิงได้ กินทันที
    capture_moves = [m for m in all_moves if m[2] == king_pos]
    if capture_moves:
        return random.choice(capture_moves)

    # กฎข้อ 2: วัดด้วย Chebyshev distance: max(|r - kr|, |c - kc|)
    kr, kc = king_pos
    min_dist = min(max(abs(m[2][0] - kr), abs(m[2][1] - kc)) for m in all_moves)
    best_moves = [
        m for m in all_moves
        if max(abs(m[2][0] - kr), abs(m[2][1] - kc)) == min_dist
    ]

    # กฎข้อ 3: ถ้าเสมอกันให้สุ่ม
    return random.choice(best_moves)


# ==============================================================================
# DRAWING HELPERS (วาดกระดาน หมาก รูปทรง และ UI)
# ==============================================================================
def board_to_screen(r, c):
    """แปลงพิกัดกระดาน (r, c) เป็นพิกัด pixel กึ่งกลางช่อง"""
    cx = BOARD_OFFSET_X + c * SQUARE_SIZE + SQUARE_SIZE // 2
    cy = BOARD_OFFSET_Y + r * SQUARE_SIZE + SQUARE_SIZE // 2
    return cx, cy


def screen_to_board(mx, my):
    """แปลงพิกัดเมาส์เป็นพิกัดกระดาน (r, c) หรือ None ถ้าอยู่นอกกระดาน"""
    bx = mx - BOARD_OFFSET_X
    by = my - BOARD_OFFSET_Y
    if 0 <= bx < BOARD_PIXELS and 0 <= by < BOARD_PIXELS:
        c = bx // SQUARE_SIZE
        r = by // SQUARE_SIZE
        return int(r), int(c)
    return None


def draw_piece(surface, ptype, color_type, cx, cy, radius=28):
    """
    วาดหมากด้วยรูปทรงเวกเตอร์ + ตัวอักษรย่อ เพื่อความคมชัด ไม่พึ่งไฟล์ภายนอก
    - White: ฐานงาช้าง ขอบดำ/ทอง
    - Black: ฐานออบซิเดียน ขอบแดงเข้ม
    """
    # เงาตกกระทบ
    pygame.draw.circle(surface, (15, 15, 20), (cx + 2, cy + 3), radius)

    # สีฐาน
    if color_type == 'white':
        fill_col = (248, 248, 242)
        border_col = (50, 50, 55)
        fg_col = (30, 30, 35)
        accent_col = (212, 175, 55)
    else:
        fill_col = (32, 34, 40)
        border_col = (190, 45, 45)
        fg_col = (235, 235, 240)
        accent_col = (255, 80, 80)

    # วาดตัวเหรียญ/หมาก
    pygame.draw.circle(surface, fill_col, (cx, cy), radius)
    pygame.draw.circle(surface, border_col, (cx, cy), radius, 2)
    pygame.draw.circle(surface, accent_col, (cx, cy), radius - 3, 1)

    # วาดรูปทรงสัญลักษณ์ของหมาก
    if ptype == 'K':  # คิง (มงกุฎ 3 ยอด + ไม้กางเขน)
        pygame.draw.rect(surface, fg_col, (cx - 13, cy + 3, 26, 5))
        crown = [
            (cx - 13, cy + 3), (cx - 13, cy - 5), (cx - 6, cy),
            (cx, cy - 9), (cx + 6, cy), (cx + 13, cy - 5), (cx + 13, cy + 3)
        ]
        pygame.draw.polygon(surface, fg_col, crown)
        pygame.draw.line(surface, fg_col, (cx, cy - 16), (cx, cy - 9), 2)
        pygame.draw.line(surface, fg_col, (cx - 4, cy - 13), (cx + 4, cy - 13), 2)

    elif ptype == 'R':  # เรือ (หอคอย ป้อมปราการ)
        pygame.draw.rect(surface, fg_col, (cx - 12, cy + 5, 24, 5))
        body = [(cx - 10, cy + 5), (cx - 8, cy - 4), (cx + 8, cy - 4), (cx + 10, cy + 5)]
        pygame.draw.polygon(surface, fg_col, body)
        pygame.draw.rect(surface, fg_col, (cx - 12, cy - 12, 7, 8))
        pygame.draw.rect(surface, fg_col, (cx - 3, cy - 12, 6, 8))
        pygame.draw.rect(surface, fg_col, (cx + 5, cy - 12, 7, 8))

    elif ptype == 'B':  # บิชอป (หมวกสังฆราช + ไม้กางเขน)
        pygame.draw.rect(surface, fg_col, (cx - 11, cy + 5, 22, 5))
        mitre = [(cx - 8, cy + 5), (cx - 7, cy - 8), (cx, cy - 15), (cx + 7, cy - 8), (cx + 8, cy + 5)]
        pygame.draw.polygon(surface, fg_col, mitre)
        pygame.draw.circle(surface, fg_col, (cx, cy - 16), 3)
        pygame.draw.line(surface, fill_col, (cx, cy - 8), (cx, cy + 1), 2)

    elif ptype == 'N':  # ม้า (หัวม้า แผงคอม้า)
        pygame.draw.rect(surface, fg_col, (cx - 11, cy + 5, 22, 5))
        horse = [
            (cx - 11, cy + 5), (cx - 11, cy - 2), (cx - 7, cy - 7),
            (cx - 2, cy - 15), (cx + 4, cy - 15), (cx + 5, cy - 9),
            (cx + 9, cy - 4), (cx + 9, cy + 5)
        ]
        pygame.draw.polygon(surface, fg_col, horse)
        pygame.draw.circle(surface, fill_col, (cx - 4, cy - 6), 2)

    elif ptype == 'P':  # เบี้ย (หัวกลม ฐานผาย)
        pygame.draw.rect(surface, fg_col, (cx - 10, cy + 5, 20, 5))
        body = [(cx - 7, cy + 5), (cx - 4, cy - 2), (cx + 4, cy - 2), (cx + 7, cy + 5)]
        pygame.draw.polygon(surface, fg_col, body)
        pygame.draw.circle(surface, fg_col, (cx, cy - 9), 7)

    elif ptype == 'Q':  # ควีน (มงกุฎ 5 แฉก)
        pygame.draw.rect(surface, fg_col, (cx - 13, cy + 4, 26, 5))
        crown = [
            (cx - 13, cy + 4), (cx - 12, cy - 5), (cx - 6, cy - 1),
            (cx, cy - 8), (cx + 6, cy - 1), (cx + 12, cy - 5), (cx + 13, cy + 4)
        ]
        pygame.draw.polygon(surface, fg_col, crown)

    # ป้ายตัวอักษรย่อ K, Q, R, B, N, P ที่มุมล่างขวาของเหรียญ
    badge_surf = FONT_MANAGER.render(ptype, 13, accent_col)
    surface.blit(badge_surf, (cx + radius - 14, cy + radius - 14))


def draw_crosshair(surface, cx, cy, ammo):
    """วาดเป้าเล็งสไนเปอร์สีแดง เมื่อเมาส์ชี้ที่หมากดำ"""
    color = (255, 45, 45) if ammo > 0 else (180, 80, 80)
    radius = 32

    # วงแหวนเป้าเล็ง
    pygame.draw.circle(surface, color, (cx, cy), radius, 2)
    pygame.draw.circle(surface, color, (cx, cy), 4, 1)

    # เส้น crosshair กากบาท เว้นระยะตรงกลาง
    gap = 8
    arm = 14
    pygame.draw.line(surface, color, (cx - radius - arm, cy), (cx - gap, cy), 2)
    pygame.draw.line(surface, color, (cx + gap, cy), (cx + radius + arm, cy), 2)
    pygame.draw.line(surface, color, (cx, cy - radius - arm), (cx, cy - gap), 2)
    pygame.draw.line(surface, color, (cx, cy + gap), (cx, cy + radius + arm), 2)

    # วงเล็บเหลี่ยมมุม 4 ทิศ (Tactical Corners)
    c_len = 8
    d = radius - 4
    # ซ้ายบน
    pygame.draw.lines(surface, color, False, [(cx - d, cy - d + c_len), (cx - d, cy - d), (cx - d + c_len, cy - d)], 2)
    # ขวาบน
    pygame.draw.lines(surface, color, False, [(cx + d - c_len, cy - d), (cx + d, cy - d), (cx + d, cy - d + c_len)], 2)
    # ซ้ายล่าง
    pygame.draw.lines(surface, color, False, [(cx - d, cy + d - c_len), (cx - d, cy + d), (cx - d + c_len, cy + d)], 2)
    # ขวาล่าง
    pygame.draw.lines(surface, color, False, [(cx + d - c_len, cy + d), (cx + d, cy + d), (cx + d, cy + d - c_len)], 2)

    # ป้ายข้อความบอกสถานะการยิง
    msg = "LOCKED [FIRE]" if ammo > 0 else "NO AMMO [R]"
    text = FONT_MANAGER.render(msg, 12, color)
    surface.blit(text, (cx - text.get_width() // 2, cy + radius + 6))


def get_muzzle_pos(kx, ky, target_x, target_y, barrel_length=46):
    """คำนวณพิกัดปลายกระบอกปืนสไนเปอร์ที่หันไปยังตำแหน่งเป้าหมาย"""
    dx = target_x - kx
    dy = target_y - ky
    dist = math.hypot(dx, dy)
    if dist == 0:
        return kx + barrel_length, ky
    return kx + (dx / dist) * barrel_length, ky + (dy / dist) * barrel_length


def draw_sniper_rifle(surface, kx, ky, target_x, target_y):
    """
    วาดปืนสไนเปอร์บนตัวคิงขาว และหันปากกระบอกปืนตามพิกัดเป้าหมาย (Cursor เมาส์)
    พร้อมชิ้นส่วนพานท้าย ลำกล้องยาว ปลอกลดแสง และกล้องเล็งสไนเปอร์ความละเอียดสูง
    """
    dx = target_x - kx
    dy = target_y - ky
    dist = math.hypot(dx, dy)
    if dist == 0:
        dx, dy = 1, 0
        dist = 1
    ux = dx / dist
    uy = dy / dist
    px = -uy
    py = ux

    def pt(forward, side, off_x=0, off_y=0):
        return (
            kx + ux * forward + px * side + off_x,
            ky + uy * forward + py * side + off_y
        )

    # 1. เงาตกกระทบของตัวปืน (Drop Shadow)
    shadow_off = (2, 3)
    s_stock = [pt(-8, -2.5, *shadow_off), pt(-20, -3.5, *shadow_off), pt(-20, 3.5, *shadow_off), pt(-8, 2.5, *shadow_off)]
    s_body = [pt(-8, -3, *shadow_off), pt(16, -3, *shadow_off), pt(16, 3, *shadow_off), pt(-8, 3, *shadow_off)]
    s_barrel = [pt(16, -1.5, *shadow_off), pt(44, -1.5, *shadow_off), pt(44, 1.5, *shadow_off), pt(16, 1.5, *shadow_off)]
    pygame.draw.polygon(surface, (15, 15, 20), s_stock)
    pygame.draw.polygon(surface, (15, 15, 20), s_body)
    pygame.draw.polygon(surface, (15, 15, 20), s_barrel)

    # 2. พานท้ายปืนสไนเปอร์ (Tactical Stock)
    col_stock = (35, 37, 44)
    stock_pts = [pt(-8, -2.5), pt(-20, -3.5), pt(-20, 3.5), pt(-8, 2.5)]
    pygame.draw.polygon(surface, col_stock, stock_pts)
    pygame.draw.lines(surface, (20, 22, 28), True, stock_pts, 1)

    # 3. โครงปืนและห้องลูกเลื่อน (Receiver & Bolt Mechanism)
    col_receiver = (48, 52, 60)
    rec_pts = [pt(-8, -3), pt(16, -3), pt(16, 3), pt(-8, 3)]
    pygame.draw.polygon(surface, col_receiver, rec_pts)
    # สันสะท้อนแสงบนโครงเหล็ก
    pygame.draw.line(surface, (80, 85, 98), pt(-7, -2), pt(15, -2), 1)

    # 4. ซองกระสุน (Box Magazine)
    mag_pts = [pt(0, -3), pt(6, -3), pt(6, -7), pt(0, -6)]
    pygame.draw.polygon(surface, (26, 28, 34), mag_pts)

    # 5. ลำกล้องยาวความแม่นยำสูง (Match Grade Barrel)
    col_barrel = (26, 28, 33)
    bar_pts = [pt(16, -1.5), pt(40, -1.5), pt(40, 1.5), pt(16, 1.5)]
    pygame.draw.polygon(surface, col_barrel, bar_pts)
    pygame.draw.line(surface, (65, 70, 82), pt(16, -0.5), pt(39, -0.5), 1)

    # 6. ปลอกลดแสงและคอมเพนเซเตอร์ (Muzzle Brake)
    mb_pts = [pt(40, -2.5), pt(46, -2.5), pt(46, 2.5), pt(40, 2.5)]
    pygame.draw.polygon(surface, (38, 40, 48), mb_pts)
    pygame.draw.line(surface, (15, 15, 20), pt(42, -2.5), pt(42, 2.5), 1)
    pygame.draw.line(surface, (15, 15, 20), pt(44, -2.5), pt(44, 2.5), 1)

    # 7. กล้องเล็งสไนเปอร์กำลังขยายสูง (High-Magnification Scope)
    # ขาจับกล้องเล็ง (Scope Mount Rings)
    pygame.draw.line(surface, (25, 27, 32), pt(-2, 3), pt(-2, 5), 2)
    pygame.draw.line(surface, (25, 27, 32), pt(10, 3), pt(10, 5), 2)
    # ลำตัวกล้องเล็งหลัก (Scope Tube)
    col_scope = (30, 33, 40)
    sc_tube = [pt(-5, 5), pt(15, 5), pt(15, 9), pt(-5, 9)]
    pygame.draw.polygon(surface, col_scope, sc_tube)
    # เลนส์หน้ากล้องเล็ง (Objective Lens Bell)
    sc_bell = [pt(13, 4), pt(17, 3.5), pt(17, 10.5), pt(13, 10)]
    pygame.draw.polygon(surface, (20, 22, 28), sc_bell)
    # เลนส์ส่องตา (Ocular Eyepiece)
    sc_eye = [pt(-7, 4), pt(-5, 4.5), pt(-5, 9.5), pt(-7, 10)]
    pygame.draw.polygon(surface, (20, 22, 28), sc_eye)
    # แสงสะท้อนสีฟ้าใสบนหน้าเลนส์ (Anti-Reflective Coating Glint)
    pygame.draw.line(surface, (80, 220, 255), pt(17, 4.5), pt(17, 9.5), 1)

    # 8. ขาทรายคู่แบบพับ (Folded Bipod) ใต้ลำกล้อง
    bipod_pts = [pt(24, -2), pt(34, -4), pt(35, -3), pt(25, -1)]
    pygame.draw.polygon(surface, (35, 38, 44), bipod_pts)

    # 9. จุดหมุนแกนยึดปืนที่กลางคิง (Pivot Pin)
    pygame.draw.circle(surface, (212, 175, 55), (int(kx), int(ky)), 4)
    pygame.draw.circle(surface, (30, 30, 35), (int(kx), int(ky)), 4, 1)

    return (kx + ux * 46, ky + uy * 46)

# ==============================================================================
# GAME STATE MANAGER
# ==============================================================================
class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Chess with a Sniper")
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()

        # สถานะเกม
        self.reset()

    def reset(self):
        self.ammo = START_AMMO
        self.turn_count = 1
        self.state = "PLAYER_TURN"  # PLAYER_TURN, SHOOTING, ENEMY_DELAY, GAME_OVER_WIN, GAME_OVER_LOSE
        self.white_king = WHITE_KING_START
        self.black_pieces = [{'type': t, 'pos': (r, c)} for t, r, c in DEFAULT_ENEMY_PIECES]
        self.selected_king = False
        self.last_enemy_move = None  # (from_pos, to_pos)
        self.timer = 0.0

        # เอฟเฟกต์ภาพ
        self.shot_effect = None       # {'start': (x,y), 'end': (x,y), 'time': float}
        self.particles = []           # [{'x', 'y', 'vx', 'vy', 'life', 'color'}]
        self.shake_offset = (0, 0)
        self.floating_texts = []      # [{'text', 'x', 'y', 'time', 'color'}]

    def add_floating_text(self, text, x, y, color=(255, 255, 255)):
        self.floating_texts.append({'text': text, 'x': x, 'y': y, 'time': 0.8, 'color': color})

    def trigger_shot(self, target_piece):
        """ยิงสไนเปอร์ใส่หมากเป้าหมาย"""
        self.ammo -= 1
        target_pos = target_piece['pos']
        kx, ky = board_to_screen(*self.white_king)
        tx, ty = board_to_screen(*target_pos)

        # ลบหมากศัตรูออกทันที
        self.black_pieces = [p for p in self.black_pieces if p is not target_piece]

        # สร้างเอฟเฟกต์กระสุนและแฟลชโดยเริ่มจากปากกระบอกปืนสไนเปอร์
        muzzle_x, muzzle_y = get_muzzle_pos(kx, ky, tx, ty)
        self.shot_effect = {
            'start': (muzzle_x, muzzle_y),
            'end': (tx, ty),
            'timer': SHOT_EFFECT_DURATION
        }

        # สร้างสะเก็ดระเบิด (Sparks/Particles)
        for _ in range(16):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(80, 260)
            self.particles.append({
                'x': tx,
                'y': ty,
                'vx': math.cos(angle) * speed,
                'vy': math.sin(angle) * speed,
                'life': random.uniform(0.2, 0.45),
                'color': random.choice([(255, 230, 100), (255, 80, 50), (255, 255, 255)])
            })

        self.add_floating_text("TARGET ELIMINATED!", tx - 60, ty - 25, COLOR_ACCENT)
        self.selected_king = False
        self.state = "SHOOTING"
        self.timer = SHOT_EFFECT_DURATION

    def reload_ammo(self):
        """ใช้ 1 ตาเพื่อรีโหลดกระสุน 1 นัด (กด R)"""
        if self.ammo < MAX_AMMO:
            self.ammo += 1
            kx, ky = board_to_screen(*self.white_king)
            self.add_floating_text("+1 AMMO RELOADED", 670, 200, (100, 255, 100))
            self.selected_king = False
            self.state = "ENEMY_DELAY"
            self.timer = AI_DELAY
        else:
            self.add_floating_text("AMMO FULL!", 690, 200, COLOR_ALERT)

    def handle_player_click(self, board_pos):
        r, c = board_pos

        # คลิกหมากดำเพื่อยิงสไนเปอร์
        clicked_enemy = next((p for p in self.black_pieces if p['pos'] == (r, c)), None)
        if clicked_enemy:
            if self.ammo > 0:
                self.trigger_shot(clicked_enemy)
            else:
                self.add_floating_text("NO AMMO! PRESS 'R'", 670, 200, COLOR_ALERT)
            return

        # คลิกคิงขาวเพื่อดูตาเดิน
        if (r, c) == self.white_king:
            self.selected_king = not self.selected_king
            return

        # ถ้าเลือกคิงอยู่ และคลิกช่องที่เดินได้
        if self.selected_king:
            legal_moves = get_king_legal_moves(self.white_king, self.black_pieces)
            if (r, c) in legal_moves:
                # ถ้าช่องนั้นมีหมากดำอยู่ ให้กินหมากนั้น
                self.black_pieces = [p for p in self.black_pieces if p['pos'] != (r, c)]
                self.white_king = (r, c)
                self.selected_king = False

                # ตรวจสอบชนะ
                if not self.black_pieces:
                    self.state = "GAME_OVER_WIN"
                else:
                    self.state = "ENEMY_DELAY"
                    self.timer = AI_DELAY
                return
            else:
                self.selected_king = False

    def update(self, dt):
        # อัปเดตการสั่นของหน้าจอ
        if self.shot_effect and self.shot_effect['timer'] > 0.15:
            self.shake_offset = (random.randint(-4, 4), random.randint(-4, 4))
        else:
            self.shake_offset = (0, 0)

        # อัปเดตสะเก็ดระเบิด (Particles)
        for p in self.particles:
            p['x'] += p['vx'] * dt
            p['y'] += p['vy'] * dt
            p['life'] -= dt
        self.particles = [p for p in self.particles if p['life'] > 0]

        # อัปเดตข้อความลอย (Floating Texts)
        for ft in self.floating_texts:
            ft['y'] -= 20 * dt
            ft['time'] -= dt
        self.floating_texts = [ft for ft in self.floating_texts if ft['time'] > 0]

        # จัดการสถานะยิงสไนเปอร์
        if self.state == "SHOOTING":
            self.timer -= dt
            if self.shot_effect:
                self.shot_effect['timer'] -= dt
            if self.timer <= 0:
                self.shot_effect = None
                if not self.black_pieces:
                    self.state = "GAME_OVER_WIN"
                else:
                    self.state = "ENEMY_DELAY"
                    self.timer = AI_DELAY

        # จัดการดีเลย์ตาเดินของฝั่งดำ
        elif self.state == "ENEMY_DELAY":
            self.timer -= dt
            if self.timer <= 0:
                move = enemy_turn(self.black_pieces, self.white_king)
                if move:
                    piece, from_pos, to_pos = move
                    piece['pos'] = to_pos
                    self.last_enemy_move = (from_pos, to_pos)

                    # ถ้าเบี้ยดำถึงแถวสุดท้าย (แถว 7) ให้เลื่อนขั้นเป็นควีน
                    if piece['type'] == 'P' and to_pos[0] == 7:
                        piece['type'] = 'Q'
                        self.add_floating_text("PROMOTION TO QUEEN!", 660, 280, (255, 100, 100))

                    # ตรวจสอบว่ากินคิงขาวได้หรือไม่
                    if to_pos == self.white_king:
                        self.state = "GAME_OVER_LOSE"
                        return

                self.turn_count += 1
                self.state = "PLAYER_TURN"

    # ==========================================================================
    # DRAWING ROUTINES
    # ==========================================================================
    def draw_board(self, surf):
        # วาดพื้นกระดานสลับสี
        for r in range(8):
            for c in range(8):
                sq_rect = pygame.Rect(
                    BOARD_OFFSET_X + c * SQUARE_SIZE,
                    BOARD_OFFSET_Y + r * SQUARE_SIZE,
                    SQUARE_SIZE, SQUARE_SIZE
                )
                base_color = COLOR_LIGHT_SQ if (r + c) % 2 == 0 else COLOR_DARK_SQ
                pygame.draw.rect(surf, base_color, sq_rect)

        # วาดไฮไลต์ตาเดินล่าสุดของฝั่งดำ
        if self.last_enemy_move:
            from_sq, to_sq = self.last_enemy_move
            highlight_surf = pygame.Surface((SQUARE_SIZE, SQUARE_SIZE), pygame.SRCALPHA)
            highlight_surf.fill(COLOR_LAST_MOVE)
            surf.blit(highlight_surf, (BOARD_OFFSET_X + from_sq[1] * SQUARE_SIZE, BOARD_OFFSET_Y + from_sq[0] * SQUARE_SIZE))
            surf.blit(highlight_surf, (BOARD_OFFSET_X + to_sq[1] * SQUARE_SIZE, BOARD_OFFSET_Y + to_sq[0] * SQUARE_SIZE))

        # วาดเส้นขอบกระดาน
        board_rect = pygame.Rect(BOARD_OFFSET_X, BOARD_OFFSET_Y, BOARD_PIXELS, BOARD_PIXELS)
        pygame.draw.rect(surf, (40, 45, 55), board_rect, 3)

        # วาดตัวอักษรพิกัด a-h และ 1-8
        for i in range(8):
            file_char = chr(ord('a') + i)
            rank_char = str(8 - i)
            # แนวนอน (ไฟล์ a-h)
            fx = BOARD_OFFSET_X + i * SQUARE_SIZE + SQUARE_SIZE // 2 - 4
            t_file = FONT_MANAGER.render(file_char, 14, COLOR_BORDER_TEXT)
            surf.blit(t_file, (fx, BOARD_OFFSET_Y + BOARD_PIXELS + 6))
            # แนวตั้ง (แรงก์ 1-8)
            ry = BOARD_OFFSET_Y + i * SQUARE_SIZE + SQUARE_SIZE // 2 - 7
            t_rank = FONT_MANAGER.render(rank_char, 14, COLOR_BORDER_TEXT)
            surf.blit(t_rank, (BOARD_OFFSET_X - 20, ry))

    def draw_highlights_and_laser(self, surf, mouse_pos):
        mouse_board_pos = screen_to_board(*mouse_pos)

        # 1. ไฮไลต์ช่องที่คิงเดินได้เป็นสีเขียว
        if self.selected_king and self.state == "PLAYER_TURN":
            legal_moves = get_king_legal_moves(self.white_king, self.black_pieces)
            for (mr, mc) in legal_moves:
                cx, cy = board_to_screen(mr, mc)
                has_enemy = any(p['pos'] == (mr, mc) for p in self.black_pieces)
                # วงกลมโปร่งแสง
                glow_surf = pygame.Surface((SQUARE_SIZE, SQUARE_SIZE), pygame.SRCALPHA)
                if has_enemy:
                    pygame.draw.circle(glow_surf, COLOR_CAPTURE_VALID, (SQUARE_SIZE // 2, SQUARE_SIZE // 2), 26)
                    pygame.draw.circle(glow_surf, (255, 40, 40), (SQUARE_SIZE // 2, SQUARE_SIZE // 2), 26, 3)
                else:
                    pygame.draw.circle(glow_surf, COLOR_MOVE_VALID, (SQUARE_SIZE // 2, SQUARE_SIZE // 2), 14)
                surf.blit(glow_surf, (BOARD_OFFSET_X + mc * SQUARE_SIZE, BOARD_OFFSET_Y + mr * SQUARE_SIZE))

        # 2. เส้นเล็งสไนเปอร์สีแดงจากคิงไปยังหมากดำที่เมาส์ชี้
        hovered_enemy = None
        if self.state == "PLAYER_TURN" and mouse_board_pos:
            hovered_enemy = next((p for p in self.black_pieces if p['pos'] == mouse_board_pos), None)

        if hovered_enemy:
            kx, ky = board_to_screen(*self.white_king)
            tx, ty = board_to_screen(*hovered_enemy['pos'])

            # เส้นเล็งเลเซอร์สีแดงออกจากปากกระบอกปืนสไนเปอร์ตรงไปยังเป้าหมาย
            muzzle_x, muzzle_y = get_muzzle_pos(kx, ky, tx, ty)
            laser_surf = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
            pygame.draw.line(laser_surf, (255, 30, 30, 90), (muzzle_x, muzzle_y), (tx, ty), 6)
            pygame.draw.line(laser_surf, (255, 80, 80, 200), (muzzle_x, muzzle_y), (tx, ty), 2)
            pygame.draw.circle(laser_surf, (255, 50, 50, 220), (tx, ty), 4)
            # จุดเลเซอร์ที่ปากกระบอกปืน
            pygame.draw.circle(laser_surf, (255, 60, 60, 240), (int(muzzle_x), int(muzzle_y)), 3)
            surf.blit(laser_surf, (0, 0))
            # วาด Crosshair บนหมากเป้าหมาย
            draw_crosshair(surf, tx, ty, self.ammo)

    def draw_pieces(self, surf, mouse_pos):
        # วาดหมากดำ
        for p in self.black_pieces:
            cx, cy = board_to_screen(*p['pos'])
            draw_piece(surf, p['type'], 'black', cx, cy)

        # วาดคิงขาว (ถ้ายังไม่ถูกกิน)
        if self.state != "GAME_OVER_LOSE" or self.white_king not in [p['pos'] for p in self.black_pieces]:
            kx, ky = board_to_screen(*self.white_king)
            if self.selected_king:
                # วงแหวนสีทองรอบคิง
                pygame.draw.circle(surf, COLOR_KING_SELECT, (kx, ky), 34, 3)
            draw_piece(surf, 'K', 'white', kx, ky)

            # วาดปืนสไนเปอร์ที่หันตาม Cursor เมาส์
            # หากกำลังแสดงเอฟเฟกต์ยิง ให้หันตามแนววิถีกระสุนที่เพิ่งยิง
            aim_x, aim_y = mouse_pos
            if self.shot_effect and self.shot_effect['timer'] > 0:
                aim_x, aim_y = self.shot_effect['end']
            draw_sniper_rifle(surf, kx, ky, aim_x, aim_y)
    def draw_shot_effects(self, surf):
        # วาดเอฟเฟกต์วิถีกระสุน (Tracer Line & Flash)
        if self.shot_effect and self.shot_effect['timer'] > 0:
            sx, sy = self.shot_effect['start']
            ex, ey = self.shot_effect['end']
            t_ratio = self.shot_effect['timer'] / SHOT_EFFECT_DURATION

            fx_surf = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)

            # ลำแสงสไนเปอร์สีเหลือง/ขาวเจิดจ้า
            glow_width = int(8 * t_ratio) + 2
            core_width = max(2, int(3 * t_ratio))
            pygame.draw.line(fx_surf, (255, 230, 100, int(180 * t_ratio)), (sx, sy), (ex, ey), glow_width)
            pygame.draw.line(fx_surf, (255, 255, 255, int(255 * t_ratio)), (sx, sy), (ex, ey), core_width)

            # Muzzle Flash ที่ปากกระบอกคิง
            m_radius = int(22 * t_ratio)
            pygame.draw.circle(fx_surf, (255, 240, 150, int(220 * t_ratio)), (sx, sy), m_radius)

            # Impact Explosion Flash ที่เป้าหมาย
            i_radius = int(36 * (1.0 - t_ratio * 0.5))
            pygame.draw.circle(fx_surf, (255, 90, 40, int(200 * t_ratio)), (ex, ey), i_radius)
            pygame.draw.circle(fx_surf, (255, 255, 200, int(240 * t_ratio)), (ex, ey), max(4, i_radius // 2))

            surf.blit(fx_surf, (0, 0))

        # วาดสะเก็ดไฟ (Particles)
        for p in self.particles:
            pygame.draw.circle(surf, p['color'], (int(p['x']), int(p['y'])), 3)

        # วาดข้อความลอย (Floating Texts)
        for ft in self.floating_texts:
            alpha = min(255, int(ft['time'] * 400))
            tsurf = FONT_MANAGER.render(ft['text'], 14, ft['color'])
            tsurf.set_alpha(alpha)
            surf.blit(tsurf, (ft['x'], ft['y']))

    def draw_ui(self, surf, mouse_pos):
        """วาดแดชบอร์ดด้านขวา (กระสุน, จำนวนเทิร์น, สถานะ และปุ่มคำสั่ง)"""
        panel_x = 650
        panel_y = BOARD_OFFSET_Y
        panel_w = 220
        panel_h = BOARD_PIXELS

        # กรอบแผงควบคุม
        panel_rect = pygame.Rect(panel_x, panel_y, panel_w, panel_h)
        pygame.draw.rect(surf, COLOR_PANEL, panel_rect, border_radius=10)
        pygame.draw.rect(surf, COLOR_PANEL_BORDER, panel_rect, 2, border_radius=10)

        # 1. หัวข้อเกม (Title)
        t1 = FONT_MANAGER.render("CHESS WITH A", 16, COLOR_TEXT_MUTED)
        t2 = FONT_MANAGER.render("SNIPER", 26, COLOR_ACCENT)
        surf.blit(t1, (panel_x + 16, panel_y + 16))
        surf.blit(t2, (panel_x + 16, panel_y + 36))

        # เส้นคั่น
        pygame.draw.line(surf, COLOR_PANEL_BORDER, (panel_x + 16, panel_y + 72), (panel_x + panel_w - 16, panel_y + 72), 1)

        # 2. ป้ายสถานะตาเดิน (Turn Indicator)
        status_y = panel_y + 86
        if self.state in ("PLAYER_TURN", "SHOOTING"):
            badge_col = (46, 125, 50)
            status_text = "YOUR TURN (WHITE)"
        else:
            badge_col = (183, 28, 28)
            status_text = "ENEMY TURN (BLACK)"

        badge_rect = pygame.Rect(panel_x + 16, status_y, panel_w - 32, 34)
        pygame.draw.rect(surf, badge_col, badge_rect, border_radius=6)
        st_surf = FONT_MANAGER.render(status_text, 13, (255, 255, 255))
        surf.blit(st_surf, (badge_rect.centerx - st_surf.get_width() // 2, badge_rect.centery - st_surf.get_height() // 2))

        # ตัวนับเทิร์น
        turn_lbl = FONT_MANAGER.render(f"Turn: {self.turn_count}", 15, COLOR_TEXT_LIGHT)
        surf.blit(turn_lbl, (panel_x + 16, status_y + 44))

        # แจ้งเตือนเมื่อคิงโดนรุก (IN CHECK)
        in_check = is_square_attacked_by_black(self.white_king, self.black_pieces)
        if in_check and self.state != "GAME_OVER_LOSE":
            check_surf = FONT_MANAGER.render("! KING IN CHECK !", 13, COLOR_ALERT)
            surf.blit(check_surf, (panel_x + panel_w - check_surf.get_width() - 16, status_y + 44))

        # เส้นคั่น
        pygame.draw.line(surf, COLOR_PANEL_BORDER, (panel_x + 16, status_y + 74), (panel_x + panel_w - 16, status_y + 74), 1)

        # 3. กระสุนสไนเปอร์ (Ammo HUD)
        ammo_y = status_y + 86
        lbl_ammo = FONT_MANAGER.render("SNIPER AMMO", 14, COLOR_TEXT_MUTED)
        surf.blit(lbl_ammo, (panel_x + 16, ammo_y))

        # วาดรูปลูกกระสุนสไนเปอร์สีทอง
        for i in range(MAX_AMMO):
            bullet_x = panel_x + 22 + i * 36
            bullet_y = ammo_y + 24
            is_loaded = i < self.ammo
            if is_loaded:
                # ตัวปลอกกระสุนทองเหลือง
                pygame.draw.rect(surf, (218, 165, 32), (bullet_x, bullet_y + 8, 16, 26), border_radius=2)
                # หัวกระสุนทองแดง
                pygame.draw.polygon(surf, (205, 100, 50), [
                    (bullet_x, bullet_y + 8),
                    (bullet_x + 8, bullet_y),
                    (bullet_x + 16, bullet_y + 8)
                ])
                # ไฮไลต์สะท้อนแสง
                pygame.draw.line(surf, (255, 240, 150), (bullet_x + 3, bullet_y + 4), (bullet_x + 3, bullet_y + 32), 1)
            else:
                # ปลอกกระสุนเปล่า
                pygame.draw.rect(surf, (60, 65, 75), (bullet_x, bullet_y + 8, 16, 26), 1, border_radius=2)
                pygame.draw.polygon(surf, (60, 65, 75), [
                    (bullet_x, bullet_y + 8),
                    (bullet_x + 8, bullet_y),
                    (bullet_x + 16, bullet_y + 8)
                ], 1)

        ammo_num = FONT_MANAGER.render(f"{self.ammo} / {MAX_AMMO}", 18, COLOR_TEXT_LIGHT)
        surf.blit(ammo_num, (panel_x + 115, ammo_y + 28))

        # ปุ่มรีโหลด (Reload Button)
        reload_rect = pygame.Rect(panel_x + 16, ammo_y + 70, panel_w - 32, 34)
        r_hover = reload_rect.collidepoint(mouse_pos)
        r_col = (50, 60, 80) if not r_hover else (65, 80, 110)
        pygame.draw.rect(surf, r_col, reload_rect, border_radius=6)
        pygame.draw.rect(surf, COLOR_ACCENT if r_hover else COLOR_PANEL_BORDER, reload_rect, 1, border_radius=6)
        r_text = FONT_MANAGER.render("RELOAD [R]", 14, COLOR_ACCENT if r_hover else COLOR_TEXT_LIGHT)
        surf.blit(r_text, (reload_rect.centerx - r_text.get_width() // 2, reload_rect.centery - r_text.get_height() // 2))

        # เส้นคั่น
        pygame.draw.line(surf, COLOR_PANEL_BORDER, (panel_x + 16, ammo_y + 118), (panel_x + panel_w - 16, ammo_y + 118), 1)

        # 4. ข้อมูลจำนวนศัตรูที่เหลือ
        info_y = ammo_y + 130
        enemies_left = len(self.black_pieces)
        e_lbl = FONT_MANAGER.render(f"Enemies Remaining: {enemies_left}", 14, COLOR_TEXT_LIGHT)
        surf.blit(e_lbl, (panel_x + 16, info_y))

        # 5. คู่มือการเล่น (Controls Guide)
        guide_y = info_y + 36
        guide_lines = [
            ("Click King", "Move 1 sq (Green)"),
            ("Click Enemy", "Snipe & Kill"),
            ("Key [R]", "Reload (+1 ammo)"),
            ("Key [Space]", "Restart game"),
        ]
        for key, desc in guide_lines:
            k_surf = FONT_MANAGER.render(f"- {key}:", 12, COLOR_ACCENT)
            d_surf = FONT_MANAGER.render(desc, 12, COLOR_TEXT_MUTED)
            surf.blit(k_surf, (panel_x + 16, guide_y))
            surf.blit(d_surf, (panel_x + 22, guide_y + 14))
            guide_y += 32

    def draw_game_over(self, surf):
        """หน้าจอจบเกมเมื่อชนะหรือแพ้"""
        if self.state not in ("GAME_OVER_WIN", "GAME_OVER_LOSE"):
            return

        overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 185))
        surf.blit(overlay, (0, 0))

        box_w, box_h = 440, 260
        box_x = (WINDOW_WIDTH - box_w) // 2
        box_y = (WINDOW_HEIGHT - box_h) // 2
        box_rect = pygame.Rect(box_x, box_y, box_w, box_h)

        pygame.draw.rect(surf, COLOR_PANEL, box_rect, border_radius=12)
        border_col = (46, 125, 50) if self.state == "GAME_OVER_WIN" else COLOR_ALERT
        pygame.draw.rect(surf, border_col, box_rect, 3, border_radius=12)

        if self.state == "GAME_OVER_WIN":
            title = FONT_MANAGER.render("MISSION ACCOMPLISHED!", 26, (100, 255, 100))
            sub1 = FONT_MANAGER.render("All enemy pieces have been eliminated.", 16, COLOR_TEXT_LIGHT)
        else:
            title = FONT_MANAGER.render("DEFEAT - KING ASSASSINATED", 24, COLOR_ALERT)
            sub1 = FONT_MANAGER.render("The enemy army captured your King.", 16, COLOR_TEXT_LIGHT)

        sub2 = FONT_MANAGER.render(f"Completed in {self.turn_count} turns", 14, COLOR_TEXT_MUTED)
        prompt = FONT_MANAGER.render("Press SPACE to Play Again", 18, COLOR_ACCENT)

        surf.blit(title, (box_rect.centerx - title.get_width() // 2, box_y + 35))
        surf.blit(sub1, (box_rect.centerx - sub1.get_width() // 2, box_y + 85))
        surf.blit(sub2, (box_rect.centerx - sub2.get_width() // 2, box_y + 120))
        surf.blit(prompt, (box_rect.centerx - prompt.get_width() // 2, box_y + 180))

    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0
            mouse_pos = pygame.mouse.get_pos()

            # Handle Events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE:
                        if self.state in ("GAME_OVER_WIN", "GAME_OVER_LOSE"):
                            self.reset()
                    elif event.key == pygame.K_r:
                        if self.state == "PLAYER_TURN":
                            self.reload_ammo()
                    elif event.key == pygame.K_ESCAPE:
                        running = False

                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    # ถ้าคลิกตอนจบเกม ให้เริ่มใหม่
                    if self.state in ("GAME_OVER_WIN", "GAME_OVER_LOSE"):
                        self.reset()
                        continue

                    # เช็คคลิกปุ่ม RELOAD ใน UI
                    reload_btn = pygame.Rect(666, BOARD_OFFSET_Y + 86 + 86 + 70, 188, 34)
                    if reload_btn.collidepoint(event.pos):
                        if self.state == "PLAYER_TURN":
                            self.reload_ammo()
                        continue

                    # เช็คคลิกบนกระดาน
                    board_pos = screen_to_board(*event.pos)
                    if board_pos and self.state == "PLAYER_TURN":
                        self.handle_player_click(board_pos)

            # Update logic
            self.update(dt)

            # Render Scene
            self.screen.fill(COLOR_BG)

            # สร้าง surface สำหรับกระดานเพื่อรองรับ screen shake
            board_surf = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
            self.draw_board(board_surf)
            self.draw_highlights_and_laser(board_surf, mouse_pos)
            self.draw_pieces(board_surf, mouse_pos)
            self.draw_shot_effects(board_surf)

            # นำกระดานมาแสดงผลพร้อมแรงสั่นสะเทือน (Screen shake)
            self.screen.blit(board_surf, self.shake_offset)

            # วาด UI แดชบอร์ด
            self.draw_ui(self.screen, mouse_pos)

            # วาดหน้าจอ Win/Lose
            self.draw_game_over(self.screen)

            pygame.display.flip()

        pygame.quit()
        sys.exit()


# ==============================================================================
# MAIN ENTRY POINT
# ==============================================================================
if __name__ == "__main__":
    game = Game()
    game.run()
