
from dataclasses import dataclass

@dataclass
class ImageRect:
    x: int
    y: int
    w: int
    h: int
    name: str = ""
    rows: int = 1
    cols: int = 1
    locked: bool = False

    def normalized(self) -> "ImageRect":
        x1 = self.x
        y1 = self.y
        x2 = self.x + self.w
        y2 = self.y + self.h
        left = min(x1, x2)
        top = min(y1, y2)
        right = max(x1, x2)
        bottom = max(y1, y2)
        return ImageRect(left, top, right - left, bottom - top, name=self.name, rows=self.rows, cols=self.cols, locked=self.locked)
