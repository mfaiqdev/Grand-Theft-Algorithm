"""
hires.py - Drawing the 1280 x 720 game on a larger, sharper picture.

Every position in the game is written for a 1280 x 720 picture ("game
pixels").  When that picture is enlarged to fill a 1920 x 1080 screen, every
letter and every edge goes soft: there are simply not enough pixels in it.
This module lets the same drawing code paint on a picture that really is
SCALE times larger, so nothing has to be enlarged afterwards.

    Layer      a surface that is measured in game pixels but whose real
               picture is SCALE times larger.  blit(), fill() and the
               pygame.draw functions are given game pixels and paint at the
               real size.  The window, the board's floor and its other layers
               are Layers.
    Picture    an ordinary game-size surface that also carries a sharp,
               full-size version of itself (.hi).  Text, sprites and rounded
               boxes are Pictures (see picture() below).  On a Layer the sharp
               version is painted; anywhere else the ordinary one.
    anything else
               a plain surface blitted on a Layer is enlarged on the spot.
               It looks as soft as before, but it is in the right place: code
               that knows nothing about this module still works.

With SCALE = 1 (the tests, and "Sharp picture" switched off in Settings) a
Layer is an ordinary surface, picture() returns an ordinary surface and
pygame.draw is not touched: the game runs exactly as it did before.

set_scale() must be called before anything is drawn (gui/window.py does it).
"""

import math

import pygame

SCALE = 1.0                 # real pixels for one game pixel
SMOOTH_LIMIT = 200000       # plain surfaces larger than this (game pixels) are enlarged the fast, blocky way
_Base = pygame.Surface
_forget = []                # functions that empty a cache of pictures (called when the scale changes)
_originals = {}             # the pygame functions that are wrapped while SCALE is not 1


def forgets(function):
    """Register a function that empties a picture cache; set_scale() calls it."""
    _forget.append(function)
    return function


def set_scale(scale):
    """Choose how many real pixels one game pixel gets.  Every remembered picture is thrown away."""
    global SCALE
    SCALE = float(scale)
    _wrap_pygame() if SCALE != 1.0 else _unwrap_pygame()
    for function in _forget:
        function()


def game_point(position):
    """A point on the real picture (a mouse position) in game pixels."""
    return (int(position[0] / SCALE), int(position[1] / SCALE))


_pointer = None             # where the mouse was last reported, in game pixels


def note_pointer(position):
    """The App tells every mouse position it hears of (already in game pixels)."""
    global _pointer
    _pointer = (int(position[0]), int(position[1]))


def pointer():
    """Where the mouse is, in game pixels.  Events are trusted over pygame.mouse:
    in the sharp window the events are in picture pixels and pygame.mouse is not."""
    if _pointer is not None:
        return _pointer
    return game_point(pygame.mouse.get_pos())


# -- sizes ---------------------------------------------------------------------------
def _up(value, scale):
    return int(math.floor(value * scale + 0.5))


def _point(point, scale):
    return (point[0] * scale, point[1] * scale)


def _box(rect, scale):
    """A rectangle in real pixels.  Its edges are rounded, not its size, so two
    rectangles that touch in game pixels still touch on the real picture."""
    try:
        x, y, width, height = rect
    except (TypeError, ValueError):
        (x, y), (width, height) = rect
    left, top = _up(x, scale), _up(y, scale)
    return pygame.Rect(left, top, _up(x + width, scale) - left, _up(y + height, scale) - top)


def _thick(width, scale):
    return max(1, _up(width, scale)) if width > 0 else width


def _exact_copy(target, source):
    """Copy every pixel of 'source' (its transparency too) onto a new, empty 'target'."""
    if source.get_flags() & pygame.SRCALPHA:
        _Base.blit(target, source, (0, 0), None, pygame.BLEND_RGBA_ADD)     # empty + pixel = that pixel
    else:
        _Base.blit(target, source, (0, 0))
    return target


# -- the two kinds of surface -----------------------------------------------------------
class Layer(_Base):
    """A surface measured in game pixels; its real picture is SCALE times larger."""

    def __init__(self, size, flags=0):
        scale = SCALE
        _Base.__init__(self, (max(1, _up(size[0], scale)), max(1, _up(size[1], scale))), flags)
        self.scale = scale
        self.game_size = (int(size[0]), int(size[1]))

    @classmethod
    def around(cls, real, scale, game_size=None):
        """A Layer that holds the picture 'real' (already drawn 'scale' times larger)."""
        layer = cls.__new__(cls)
        _Base.__init__(layer, real.get_size(), real.get_flags() & pygame.SRCALPHA)
        _exact_copy(layer, real)
        layer.scale = scale
        if game_size is not None:
            layer.game_size = (int(game_size[0]), int(game_size[1]))
        return layer

    @property
    def k(self):
        return self.__dict__.get("scale", SCALE)        # copies made by Pygame itself have no 'scale' yet

    # sizes are answered in game pixels
    def get_size(self):
        size = self.__dict__.get("game_size")
        if size is None:
            width, height = _Base.get_size(self)
            size = (int(round(width / self.k)), int(round(height / self.k)))
        return size

    def get_width(self):
        return self.get_size()[0]

    def get_height(self):
        return self.get_size()[1]

    def get_rect(self, **place):
        rect = pygame.Rect((0, 0), self.get_size())
        for name, value in place.items():
            setattr(rect, name, value)
        return rect

    # painting takes game pixels
    def blit(self, source, dest, area=None, special_flags=0):
        if self.k == 1.0:
            return _Base.blit(self, source, dest, area, special_flags)
        return _paint(self, self.k, source, dest, area, special_flags)

    def fill(self, color, rect=None, special_flags=0):
        if rect is None or self.k == 1.0:
            return _Base.fill(self, color, rect, special_flags)
        _Base.fill(self, color, _box(rect, self.k), special_flags)
        return pygame.Rect(rect)

    def get_at(self, position):
        return _Base.get_at(self, (_up(position[0], self.k), _up(position[1], self.k)))

    def set_at(self, position, color):
        if self.k == 1.0:
            return _Base.set_at(self, position, color)
        return _Base.fill(self, color, _box((position[0], position[1], 1, 1), self.k))

    def set_clip(self, rect):
        return _Base.set_clip(self, None if rect is None else _box(rect, self.k))

    def get_clip(self):
        clip = _Base.get_clip(self)
        k = self.k
        return pygame.Rect(round(clip.x / k), round(clip.y / k), round(clip.width / k), round(clip.height / k))

    def copy(self):
        twin = _Base.copy(self)
        twin.scale = self.k
        twin.game_size = self.get_size()
        return twin

    def subsurface(self, *rect):
        rect = pygame.Rect(*rect)
        part = _Base.subsurface(self, _box(rect, self.k))
        part.scale = self.k
        part.game_size = rect.size
        return part

    def convert(self, *_format):
        return self

    def convert_alpha(self, *_format):
        return self


class Picture(_Base):
    """A game-size picture that also carries a sharp version, .hi, drawn .hi_scale times larger."""

    @classmethod
    def of(cls, low, high, scale=None):
        picture = cls(low.get_size(), low.get_flags() & pygame.SRCALPHA, low.get_bitsize())
        _exact_copy(picture, low)
        picture.hi = high
        picture.hi_scale = SCALE if scale is None else scale
        return picture

    def _twin(self, low, high):
        low.hi = high
        low.hi_scale = self.hi_scale
        return low

    @property
    def sharp(self):
        return self.__dict__.get("hi")                  # None for a copy Pygame made by itself

    def copy(self):
        twin = _Base.copy(self)
        return twin if self.sharp is None else self._twin(twin, self.hi.copy())

    def subsurface(self, *rect):
        rect = pygame.Rect(*rect)
        part = _Base.subsurface(self, rect)
        if self.sharp is None:
            return part
        inside = _box(rect, self.hi_scale).clip(self.hi.get_rect())
        return self._twin(part, self.hi.subsurface(inside))

    def convert(self, *_format):
        return self

    def convert_alpha(self, *_format):
        return self

    def fill(self, color, rect=None, special_flags=0):
        if self.sharp is not None:
            self.hi.fill(color, None if rect is None else _box(rect, self.hi_scale), special_flags)
        return _Base.fill(self, color, rect, special_flags)

    def set_alpha(self, *alpha):
        if self.sharp is not None:
            self.hi.set_alpha(*alpha)
        return _Base.set_alpha(self, *alpha)

    def blit(self, source, dest, area=None, special_flags=0):
        if self.sharp is not None:
            _paint(self.hi, self.hi_scale, source, dest, area, special_flags)
        return _Base.blit(self, _low(source), dest, area, special_flags)


def picture(build):
    """
    Make a picture with build(k), a function that draws it k times larger than
    game size.  At SCALE 1 the result is the ordinary picture, build(1).
    Otherwise it is a Picture: build(1) with build(SCALE) as its sharp version.
    """
    low = build(1.0)
    if SCALE == 1.0:
        return low
    return Picture.of(low, build(SCALE))


def anchor(image, name):
    """Tell a text Picture which side it is anchored on ("midleft", "topright", "center" ...)."""
    if isinstance(image, Picture):
        image.align = 0.0 if "left" in name else (1.0 if "right" in name else 0.5)
    return image


def versions(surface):
    """The surfaces that hold this picture's pixels: itself, and its sharp version if it has one."""
    sharp = surface.sharp if isinstance(surface, Picture) else None
    return [surface] if sharp is None else [surface, sharp]


def both(surface, change):
    """
    Run 'change' (a function that takes a plain surface and returns a new one)
    on a picture and on its sharp version, and return the two as one Picture.
    For changes written with plain Pygame calls: a dye, a mask, a row-by-row warp.
    """
    sharp = surface.sharp if isinstance(surface, Picture) else None
    if sharp is None:
        return change(surface)
    return Picture.of(change(_Base.copy(surface)), change(sharp), surface.hi_scale)


# -- painting on a real picture ---------------------------------------------------------
def _low(source):
    """The game-size version of anything that can be blitted (for a target that is not a Layer)."""
    if isinstance(source, Layer) and source.k != 1.0:
        return _originals.get("smoothscale", pygame.transform.smoothscale)(source, source.get_size())
    return source


def _paint(target, scale, source, dest, area, flags):
    """Blit 'source' on the real picture 'target', which is drawn 'scale' times larger.
    'dest' and 'area' are in game pixels.  Returns the game-pixel rectangle that was covered."""
    x, y = (dest.x, dest.y) if isinstance(dest, pygame.Rect) else (dest[0], dest[1])
    width, height = source.get_size()
    if area is not None:
        area = pygame.Rect(area).clip(pygame.Rect(0, 0, width, height))
        width, height = area.size
    covered = pygame.Rect(int(x), int(y), width, height)
    if width <= 0 or height <= 0:
        return covered
    if isinstance(source, Layer) and source.k == scale:
        _Base.blit(target, source, (_up(x, scale), _up(y, scale)), None if area is None else _box(area, scale), flags)
    elif isinstance(source, Picture) and source.sharp is not None and source.hi_scale == scale:
        sharp = source.hi
        if area is None:
            # The sharp picture takes the place of its game-size twin.  Text drawn at a
            # larger size is not exactly 'scale' times as wide, so the few pixels of
            # difference go to the side the text is not anchored on ('align': 0 keeps
            # the left edge, 1 the right edge, 0.5 the middle).
            align = source.__dict__.get("align", 0.5)
            spot = (_up(x * scale + (width * scale - sharp.get_width()) * align, 1),
                    _up((y + height / 2.0) * scale - sharp.get_height() / 2.0, 1))
            if flags == 0 and source.__dict__.get("solid") is not None:
                _paint_box(target, sharp, spot, source.solid)
            else:
                _Base.blit(target, sharp, spot, None, flags)
        else:
            _Base.blit(target, sharp, (_up(x, scale), _up(y, scale)), _box(area, scale), flags)
    else:
        _Base.blit(target, _enlarged(source, area, scale), (_up(x, scale), _up(y, scale)), None, flags)
    return covered


def mark_solid(box, band, rim, fill, edge):
    """
    Say that a Picture of a rounded box is, between its top and bottom 'band'
    rows, nothing but 'rim' columns of 'edge' colour round a block of 'fill'
    (sizes in game pixels).  Painting a big card pixel by pixel, each one mixed
    with what is behind it, is the slowest thing on a screen full of cards;
    with this only the two curved bands are mixed and the rest is filled flat.
    """
    if isinstance(box, Picture) and box.sharp is not None:
        k = box.hi_scale
        box.solid = (int(math.ceil(band * k)) + 1, max(0, _up(rim, k)), tuple(fill), tuple(edge))
    return box


def _paint_box(target, sharp, spot, solid):
    band, rim, fill, edge = solid
    width, height = sharp.get_size()
    if height <= 2 * band + 2 or width * height < 30000:
        _Base.blit(target, sharp, spot)
        return
    x, y = spot
    _Base.blit(target, sharp, (x, y), (0, 0, width, band))
    _Base.blit(target, sharp, (x, y + height - band), (0, height - band, width, band))
    middle = pygame.Rect(x, y + band, width, height - 2 * band)
    if rim:
        _Base.fill(target, edge, middle)
        _Base.fill(target, fill, middle.inflate(-2 * rim, 0))
    else:
        _Base.fill(target, fill, middle)


def _enlarged(source, area, scale):
    """A plain surface (or a part of it) made 'scale' times larger: the soft way out."""
    if isinstance(source, Layer) and source.k != 1.0:
        source = _low(source)
    piece = source if area is None else _Base.subsurface(source, area)
    size = (max(1, _up(piece.get_width(), scale)), max(1, _up(piece.get_height(), scale)))
    smooth = _originals.get("smoothscale", pygame.transform.smoothscale)
    blocky = _originals.get("scale", pygame.transform.scale)
    key = piece.get_colorkey()
    if key is not None or piece.get_bitsize() < 24 or piece.get_width() * piece.get_height() > SMOOTH_LIMIT:
        large = blocky(piece, size)
    else:
        large = smooth(piece, size)
    if key is not None:
        large.set_colorkey(key)
    alpha = source.get_alpha()
    if alpha is not None and alpha != 255:
        large.set_alpha(alpha)
    return large


# -- pygame.draw and pygame.transform, taught about Layers and Pictures --------------------
def _targets(surface):
    """[(real surface, its scale)] for a draw call, or None when plain Pygame should handle it."""
    if isinstance(surface, Layer) and surface.k != 1.0:
        return [(surface, surface.k)]
    if isinstance(surface, Picture) and surface.sharp is not None:
        return [(surface, 1.0), (surface.hi, surface.hi_scale)]
    return None


def _draw(name, convert):
    """Wrap pygame.draw.<name>.  'convert(scale, *arguments)' returns the arguments in real pixels."""
    original = getattr(pygame.draw, name)

    def scaled(surface, color, *arguments, **options):
        targets = _targets(surface)
        if targets is None:
            return original(surface, color, *arguments, **options)
        result = None
        for real, scale in targets:
            if scale == 1.0:
                result = original(real, color, *arguments, **options)
            else:
                real_arguments, real_options = convert(scale, list(arguments), dict(options))
                original(real, color, *real_arguments, **real_options)
        return result
    scaled.__doc__ = original.__doc__
    return original, scaled


def _lengths(options, scale, names):
    for name in names:
        if options.get(name, -1) > 0:
            options[name] = max(1, _up(options[name], scale))
    return options


RADII = ("border_radius", "border_top_left_radius", "border_top_right_radius",
         "border_bottom_left_radius", "border_bottom_right_radius")


def _rect_arguments(scale, arguments, options):         # rect, width=0, border_radius=...
    arguments[0] = _box(arguments[0], scale)
    if len(arguments) > 1:
        arguments[1] = _thick(arguments[1], scale)
    for index in range(2, len(arguments)):              # radii given by position
        if arguments[index] > 0:
            arguments[index] = max(1, _up(arguments[index], scale))
    if "width" in options:
        options["width"] = _thick(options["width"], scale)
    return arguments, _lengths(options, scale, RADII)


def _circle_arguments(scale, arguments, options):       # center, radius, width=0
    arguments[0] = _point(arguments[0], scale)
    arguments[1] = arguments[1] * scale
    if len(arguments) > 2:
        arguments[2] = _thick(arguments[2], scale)
    if "width" in options:
        options["width"] = _thick(options["width"], scale)
    return arguments, options


def _ellipse_arguments(scale, arguments, options):      # rect, width=0
    arguments[0] = _box(arguments[0], scale)
    if len(arguments) > 1:
        arguments[1] = _thick(arguments[1], scale)
    if "width" in options:
        options["width"] = _thick(options["width"], scale)
    return arguments, options


def _arc_arguments(scale, arguments, options):          # rect, start_angle, stop_angle, width=1
    arguments[0] = _box(arguments[0], scale)
    if len(arguments) > 3:
        arguments[3] = _thick(arguments[3], scale)
    if "width" in options:
        options["width"] = _thick(options["width"], scale)
    return arguments, options


def _line_arguments(scale, arguments, options):         # start, end, width=1
    arguments[0], arguments[1] = _point(arguments[0], scale), _point(arguments[1], scale)
    if len(arguments) > 2:
        arguments[2] = _thick(arguments[2], scale)
    else:
        options["width"] = _thick(options.get("width", 1), scale)
    return arguments, options


def _lines_arguments(scale, arguments, options):        # closed, points, width=1
    arguments[1] = [_point(point, scale) for point in arguments[1]]
    if len(arguments) > 2:
        arguments[2] = _thick(arguments[2], scale)
    else:
        options["width"] = _thick(options.get("width", 1), scale)
    return arguments, options


def _polygon_arguments(scale, arguments, options):      # points, width=0
    arguments[0] = [_point(point, scale) for point in arguments[0]]
    if len(arguments) > 1:
        arguments[1] = _thick(arguments[1], scale)
    if "width" in options:
        options["width"] = _thick(options["width"], scale)
    return arguments, options


DRAWING = {"rect": _rect_arguments, "circle": _circle_arguments, "ellipse": _ellipse_arguments,
           "arc": _arc_arguments, "line": _line_arguments, "lines": _lines_arguments,
           "polygon": _polygon_arguments}


def _transform(name, sized):
    """Wrap pygame.transform.<name> so a Layer gives a Layer and a Picture gives a Picture.
    'sized' is True for the functions whose second argument is a size in game pixels."""
    original = getattr(pygame.transform, name)

    def changed(surface, *arguments, **options):
        def run(real, scale):
            real_arguments = list(arguments)
            if sized and scale != 1.0:
                real_arguments[0] = (max(1, _up(arguments[0][0], scale)), max(1, _up(arguments[0][1], scale)))
            return original(real, *real_arguments)
        if options or (sized and len(arguments) > 1):   # a destination surface was given: plain Pygame
            return original(surface, *arguments, **options)
        if isinstance(surface, Layer) and surface.k != 1.0:
            return Layer.around(run(surface, surface.k), surface.k, arguments[0] if sized else None)
        if isinstance(surface, Picture) and surface.sharp is not None:
            return Picture.of(run(surface, 1.0), run(surface.hi, surface.hi_scale), surface.hi_scale)
        return original(surface, *arguments)
    changed.__doc__ = original.__doc__
    return original, changed


TRANSFORMS = {"smoothscale": True, "scale": True, "rotozoom": False, "rotate": False, "flip": False}


def _wrap_pygame():
    if _originals:
        return
    for name, convert in DRAWING.items():
        _originals[name], wrapped = _draw(name, convert)
        setattr(pygame.draw, name, wrapped)
    for name, sized in TRANSFORMS.items():
        _originals[name], wrapped = _transform(name, sized)
        setattr(pygame.transform, name, wrapped)


def _unwrap_pygame():
    for name in DRAWING:
        if name in _originals:
            setattr(pygame.draw, name, _originals[name])
    for name in TRANSFORMS:
        if name in _originals:
            setattr(pygame.transform, name, _originals[name])
    _originals.clear()
