
import os
import zlib
import wx
from typing import Callable, Dict, List, Optional, Tuple
from models import ImageRect
import i18n

class ImageCanvas(wx.Panel):
    def __init__(
        self,
        parent: wx.Window,
        main_frame: wx.Window,
        log: Callable[[str], None],
        status: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(parent, style=wx.BORDER_SIMPLE)
        self._parent = parent
        self._main_frame = main_frame
        self._log = log
        self._status = status or (lambda _text: None)
        self._on_rects_changed: Optional[Callable[[], None]] = None

        self._crosshair_color = wx.Colour(255, 0, 0)
        self._rect_color = wx.Colour(0, 160, 255)
        self._selected_rect_color = wx.Colour(255, 120, 0)
        self._locked_rect_color = wx.Colour(128, 128, 128)
        self._selected_locked_rect_color = wx.Colour(200, 80, 80)

        self._bitmap: Optional[wx.Bitmap] = None
        self._image: Optional[wx.Image] = None
        self._img_w: int = 0
        self._img_h: int = 0

        self._scale: float = 1.0
        self._origin_x: float = 0.0
        self._origin_y: float = 0.0
        self._fit_on_resize: bool = True

        self._rects: List[ImageRect] = []
        self._selected_index: int = -1
        self._selected_indices: set[int] = set()

        self._drag_mode: Optional[str] = None
        self._drag_handle: Optional[str] = None
        self._drag_start_img: Optional[Tuple[int, int]] = None
        self._drag_start_rect: Optional[ImageRect] = None
        self._draft_rect: Optional[ImageRect] = None
        self._last_mouse_img: Optional[Tuple[int, int]] = None
        self._last_mouse_screen: Optional[wx.Point] = None
        self._hover_rect_index: int = -1
        self._hover_handle: Optional[str] = None
        self._pan_active: bool = False
        self._pan_start_screen: Optional[wx.Point] = None
        self._pan_start_origin: Optional[Tuple[float, float]] = None
        self._pan_candidate: bool = False
        self._pan_candidate_idx: int = -1
        self._crop_rect: Optional[Tuple[int, int, int, int]] = None

        self._history: List[Tuple[Optional[wx.Image], List[ImageRect], int]] = []
        self._history_index: int = -1

        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)

        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_SIZE, self._on_size)
        self.Bind(wx.EVT_MOUSEWHEEL, self._on_wheel)
        self.Bind(wx.EVT_LEFT_DOWN, self._on_left_down)
        self.Bind(wx.EVT_LEFT_DCLICK, self._on_left_dclick)
        self.Bind(wx.EVT_LEFT_UP, self._on_left_up)
        self.Bind(wx.EVT_MOTION, self._on_motion)
        self.Bind(wx.EVT_LEAVE_WINDOW, self._on_leave)
        self.Bind(wx.EVT_RIGHT_UP, self._on_right_up)

        self._reset_history()

    def _snapshot_state(self) -> Tuple[Optional[wx.Image], List[ImageRect], int]:

        img = self._image.Copy() if (self._image is not None and self._image.IsOk()) else None

        rects = [ImageRect(r.x, r.y, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked) for r in self._rects]

        return img, rects, self._selected_index

    def _image_signature(self, img: Optional[wx.Image]) -> Tuple[int, int, int, int]:

        if img is None or not img.IsOk():
            return 0, 0, 0, 0

        w = int(img.GetWidth())
        h = int(img.GetHeight())

        data = img.GetData()

        rgb_sig = int(zlib.adler32(data) & 0xFFFFFFFF) if data is not None else 0

        alpha_sig = 0
        if hasattr(img, "HasAlpha") and img.HasAlpha():
            alpha = img.GetAlpha()
            if alpha is not None:
                alpha_sig = int(zlib.adler32(alpha) & 0xFFFFFFFF)

        return w, h, rgb_sig, alpha_sig

    def _state_key(self, state: Tuple[Optional[wx.Image], List[ImageRect], int]) -> Tuple[Tuple[int, int, int, int], Tuple[Tuple[int, int, int, int, str, int, int], ...], int]:

        img, rects, selected = state

        img_key = self._image_signature(img)

        rect_key = tuple((r.x, r.y, r.w, r.h, r.name, r.rows, r.cols) for r in rects)

        return img_key, rect_key, selected

    def _reset_history(self) -> None:

        state = self._snapshot_state()

        self._history = [state]

        self._history_index = 0

        if self._on_rects_changed:
            self._on_rects_changed()

    def _push_history(self) -> None:

        state = self._snapshot_state()

        if 0 <= self._history_index < len(self._history):
            if self._state_key(self._history[self._history_index]) == self._state_key(state):
                return

        if self._history_index < len(self._history) - 1:
            self._history = self._history[: self._history_index + 1]

        self._history.append(state)

        self._history_index = len(self._history) - 1

        if self._on_rects_changed:
            self._on_rects_changed()

    def _restore_state(self, state: Tuple[Optional[wx.Image], List[ImageRect], int]) -> None:

        img, rects, selected = state

        if img is None or not img.IsOk():

            self._image = None
            self._bitmap = None
            self._img_w = 0
            self._img_h = 0
            self._scale = 1.0
            self._origin_x = 0.0
            self._origin_y = 0.0
            self._fit_on_resize = True
        else:

            self._image = img.Copy()
            self._img_w, self._img_h = self._image.GetWidth(), self._image.GetHeight()
            self._bitmap = wx.Bitmap(self._image)
            self._fit_on_resize = True

            self._reset_view_to_fit()

        self._rects = [ImageRect(r.x, r.y, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked).normalized() for r in rects]

        if not (0 <= selected < len(self._rects)):
            selected = -1
        self._selected_index = selected
        self._selected_indices = {selected} if selected >= 0 else set()

        self._draft_rect = None
        self._drag_mode = None
        self._drag_handle = None
        self._drag_start_img = None
        self._drag_start_rect = None

        self._update_status()

        self.Refresh()

    def can_undo(self) -> bool:

        return self._history_index > 0

    def can_redo(self) -> bool:

        return 0 <= self._history_index < len(self._history) - 1

    def undo(self) -> bool:

        if not self.can_undo():
            return False

        self._history_index -= 1

        self._restore_state(self._history[self._history_index])

        if self._on_rects_changed:
            self._on_rects_changed()
        return True

    def redo(self) -> bool:

        if not self.can_redo():
            return False

        self._history_index += 1

        self._restore_state(self._history[self._history_index])

        if self._on_rects_changed:
            self._on_rects_changed()
        return True

    def clear_rects(self) -> None:

        self._rects.clear()

        self._selected_index = -1

        self._selected_indices.clear()

        self._draft_rect = None

        self._push_history()

        self._update_status()

        self.Refresh()

    def load_image(self, path: str) -> None:

        if not os.path.exists(path):
            raise FileNotFoundError(path)

        image = wx.Image(path)

        if not image.IsOk():
            raise ValueError(i18n.tr("error.cannot_load_image", path=path))

        self.load_wx_image(image, source=path)

    def load_wx_image(self, image: wx.Image, source: str = "") -> None:

        if image is None or not image.IsOk():
            raise ValueError(i18n._("error.invalid_image"))

        self._img_w, self._img_h = image.GetWidth(), image.GetHeight()

        self._bitmap = wx.Bitmap(image)

        self._image = image.Copy()

        self._rects.clear()

        self._selected_index = -1

        self._selected_indices.clear()

        self._draft_rect = None

        self._reset_history()

        self._fit_on_resize = True

        self._reset_view_to_fit()

        self.Refresh()

        label = source or i18n._("source.memory")

        self._log(i18n.tr("log.image_loaded_with_size", name=label, w=self._img_w, h=self._img_h))

        self._update_status()

    def has_image(self) -> bool:

        return self._bitmap is not None and self._img_w > 0 and self._img_h > 0

    def _log_pixel_rgb(self, img_x: int, img_y: int, dclick: bool = False) -> None:

        if not self.has_image():
            return

        if self._image is None or not self._image.IsOk():
            return

        if not (0 <= img_x < self._img_w and 0 <= img_y < self._img_h):
            return

        r = int(self._image.GetRed(img_x, img_y))
        g = int(self._image.GetGreen(img_x, img_y))
        b = int(self._image.GetBlue(img_x, img_y))

        value = f"0x{r:02X}{g:02X}{b:02X}"

        if not dclick:
            self._log(i18n.tr("log.pixel_rgb", x=img_x, y=img_y, value=value))

        if dclick and wx.TheClipboard.Open():
            try:
                wx.TheClipboard.SetData(wx.TextDataObject(value))
                wx.TheClipboard.Flush()
                self._log(i18n.tr("log.value_copied", value=value))
            finally:
                wx.TheClipboard.Close()

    def save_current_image(self, path: str) -> bool:

        if not self.has_image():
            return False

        if self._image is None or not self._image.IsOk():
            return False

        ext = os.path.splitext(path)[1].lower()

        img_type = wx.BITMAP_TYPE_PNG
        if ext in (".jpg", ".jpeg"):
            img_type = wx.BITMAP_TYPE_JPEG
        elif ext in (".bmp",):
            img_type = wx.BITMAP_TYPE_BMP
        elif ext in (".gif",):
            img_type = wx.BITMAP_TYPE_GIF
        elif ext in (".tif", ".tiff"):
            img_type = wx.BITMAP_TYPE_TIF

        return bool(self._image.SaveFile(path, img_type))

    def resize_image(self, new_w: int, new_h: int) -> bool:

        if not self.has_image():
            return False

        if self._image is None or not self._image.IsOk():
            return False

        new_w = int(new_w)
        new_h = int(new_h)

        if new_w <= 0 or new_h <= 0:
            return False

        if new_w == self._img_w and new_h == self._img_h:
            return False

        old_w, old_h = self._img_w, self._img_h

        sx = float(new_w) / float(old_w) if old_w > 0 else 1.0
        sy = float(new_h) / float(old_h) if old_h > 0 else 1.0

        new_img = self._image.Scale(new_w, new_h, quality=wx.IMAGE_QUALITY_HIGH)

        if new_img is None or not new_img.IsOk():
            return False

        new_rects: List[ImageRect] = []
        new_selected: set[int] = set()
        new_selected_index = -1
        for idx, r in enumerate(self._rects):

            nr = r.normalized()

            x = int(round(nr.x * sx))
            y = int(round(nr.y * sy))
            w = int(round(nr.w * sx))
            h = int(round(nr.h * sy))

            rr = ImageRect(x, y, w, h, name=nr.name, rows=nr.rows, cols=nr.cols, locked=nr.locked).normalized()

            rx = max(0, min(rr.x, new_w))
            ry = max(0, min(rr.y, new_h))
            rw = max(0, min(rr.w, new_w - rx))
            rh = max(0, min(rr.h, new_h - ry))
            rr = ImageRect(rx, ry, rw, rh, name=rr.name, rows=rr.rows, cols=rr.cols, locked=rr.locked)

            if rr.w <= 0 or rr.h <= 0:
                continue

            out_idx = len(new_rects)
            new_rects.append(rr)

            if idx in self._selected_indices:
                new_selected.add(out_idx)
            if idx == self._selected_index:
                new_selected_index = out_idx

        self._image = new_img
        self._bitmap = wx.Bitmap(self._image)
        self._img_w, self._img_h = self._image.GetWidth(), self._image.GetHeight()
        self._rects = new_rects
        self._selected_indices = new_selected

        self._selected_index = new_selected_index if (0 <= new_selected_index < len(self._rects)) else (max(new_selected) if new_selected else -1)

        self._draft_rect = None
        self._drag_mode = None
        self._drag_handle = None
        self._drag_start_img = None
        self._drag_start_rect = None

        self._fit_on_resize = True
        self._reset_view_to_fit()

        self._push_history()

        self._log(i18n.tr("log.image_resized", old_w=old_w, old_h=old_h, new_w=self._img_w, new_h=self._img_h))

        self._update_status()

        self.Refresh()
        return True

    def crop_image(self, left: int, top: int, right: int, bottom: int) -> bool:

        if not self.has_image():
            return False

        if self._image is None or not self._image.IsOk():
            return False

        left = int(left)
        top = int(top)
        right = int(right)
        bottom = int(bottom)

        left = max(0, min(left, self._img_w - 1))
        top = max(0, min(top, self._img_h - 1))
        right = max(left + 1, min(right, self._img_w))
        bottom = max(top + 1, min(bottom, self._img_h))

        if left == 0 and top == 0 and right == self._img_w and bottom == self._img_h:
            return False

        old_w, old_h = self._img_w, self._img_h

        new_w = right - left
        new_h = bottom - top

        new_img = self._image.GetSubImage(wx.Rect(left, top, new_w, new_h))

        if new_img is None or not new_img.IsOk():
            return False

        new_rects: List[ImageRect] = []
        new_selected: set[int] = set()
        new_selected_index = -1
        for idx, r in enumerate(self._rects):

            nr = r.normalized()

            x1 = nr.x - left
            y1 = nr.y - top
            x2 = nr.x + nr.w - left
            y2 = nr.y + nr.h - top

            nx1 = max(0, min(x1, new_w))
            ny1 = max(0, min(y1, new_h))
            nx2 = max(0, min(x2, new_w))
            ny2 = max(0, min(y2, new_h))

            rr = ImageRect(nx1, ny1, nx2 - nx1, ny2 - ny1, name=nr.name, rows=nr.rows, cols=nr.cols, locked=nr.locked).normalized()

            if rr.w <= 0 or rr.h <= 0:
                continue

            out_idx = len(new_rects)
            new_rects.append(rr)

            if idx in self._selected_indices:
                new_selected.add(out_idx)
            if idx == self._selected_index:
                new_selected_index = out_idx

        self._image = new_img
        self._bitmap = wx.Bitmap(self._image)
        self._img_w, self._img_h = self._image.GetWidth(), self._image.GetHeight()
        self._rects = new_rects
        self._selected_indices = new_selected

        self._selected_index = new_selected_index if (0 <= new_selected_index < len(self._rects)) else (max(new_selected) if new_selected else -1)

        self._draft_rect = None
        self._drag_mode = None
        self._drag_handle = None
        self._drag_start_img = None
        self._drag_start_rect = None

        self._fit_on_resize = True
        self._reset_view_to_fit()

        self._push_history()

        self._log(i18n.tr("log.image_cropped", left=left, top=top, right=right, bottom=bottom, old_w=old_w, old_h=old_h, new_w=self._img_w, new_h=self._img_h))

        self._update_status()

        self.Refresh()
        return True

    def fit_to_window(self) -> None:

        if not self.has_image():
            return

        self._fit_on_resize = True

        self._reset_view_to_fit()

        self._update_status()

        self.Refresh()

    def actual_size(self) -> None:

        if not self.has_image():
            return

        client_w, client_h = self.GetClientSize()

        self._scale = 1.0

        self._origin_x = (client_w - self._img_w) / 2.0
        self._origin_y = (client_h - self._img_h) / 2.0

        self._fit_on_resize = False

        self._update_status()

        self.Refresh()

    def delete_selected_rect(self) -> None:

        if 0 <= self._selected_index < len(self._rects):

            idx = self._selected_index

            r = self._rects.pop(idx).normalized()

            self._selected_index = min(idx, len(self._rects) - 1)

            self._selected_indices = {self._selected_index} if self._selected_index >= 0 else set()

            self._log_rect(i18n._("log.rect_deleted", "删除矩形"), r)

            self._push_history()

            self._update_status()

            self.Refresh()

    def has_selected_rect(self) -> bool:
        return 0 <= self._selected_index < len(self._rects)

    def selected_count(self) -> int:
        return len(self._selected_indices)

    def has_multi_selection(self) -> bool:
        return len(self._selected_indices) >= 2

    def nudge_selected_rect(self, dx: int, dy: int) -> bool:

        if not self.has_image():
            return False

        if not self.has_selected_rect():
            return False

        idx = self._selected_index
        r = self._rects[idx].normalized()

        if r.locked:
            return False

        max_x = max(0, self._img_w - r.w)
        max_y = max(0, self._img_h - r.h)

        nx = max(0, min(r.x + dx, max_x))
        ny = max(0, min(r.y + dy, max_y))

        if nx == r.x and ny == r.y:
            return False

        nr = ImageRect(nx, ny, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked)

        self._rects[idx] = nr

        self._push_history()

        self._log_rect(i18n._("log.rect_moved", "移动矩形"), nr)

        self._update_status()

        self.Refresh()
        return True

    def resize_selected_rect(self, dw: int, dh: int) -> bool:

        if not self.has_image():
            return False

        if not self.has_selected_rect():
            return False

        if self._img_w <= 0 or self._img_h <= 0:
            return False

        idx = self._selected_index
        r = self._rects[idx].normalized()

        if r.locked:
            return False

        x = max(0, min(r.x, self._img_w - 1))
        y = max(0, min(r.y, self._img_h - 1))

        max_w = max(1, self._img_w - x)
        max_h = max(1, self._img_h - y)

        nw = max(1, min(r.w + dw, max_w))
        nh = max(1, min(r.h + dh, max_h))

        if x == r.x and y == r.y and nw == r.w and nh == r.h:
            return False

        nr = ImageRect(x, y, nw, nh, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked)

        self._rects[idx] = nr

        self._push_history()

        self._log_rect(i18n._("log.rect_resized", "调整矩形"), nr)

        self._update_status()

        self.Refresh()
        return True

    def align_selected_rects(self, mode: str) -> bool:

        if not self.has_image():
            return False

        if len(self._selected_indices) < 2:
            return False

        indices = sorted(i for i in self._selected_indices if 0 <= i < len(self._rects))

        if len(indices) < 2:
            return False

        anchor_idx = self._selected_index if self._selected_index in self._selected_indices else indices[0]
        anchor = self._rects[anchor_idx].normalized()
        changed = False

        for idx in indices:
            if idx == anchor_idx:
                continue
            r = self._rects[idx].normalized()

            if r.locked:
                continue
            x = r.x
            y = r.y

            if mode == "left":
                x = anchor.x
            elif mode == "right":
                x = anchor.x + anchor.w - r.w
            elif mode == "top":
                y = anchor.y
            elif mode == "bottom":
                y = anchor.y + anchor.h - r.h
            elif mode == "hcenter":
                cx = anchor.x + anchor.w / 2.0
                x = int(round(cx - r.w / 2.0))
            elif mode == "vcenter":
                cy = anchor.y + anchor.h / 2.0
                y = int(round(cy - r.h / 2.0))
            else:
                return False

            max_x = max(0, self._img_w - r.w)
            max_y = max(0, self._img_h - r.h)
            nx = max(0, min(int(round(x)), max_x))
            ny = max(0, min(int(round(y)), max_y))

            if nx != r.x or ny != r.y:
                self._rects[idx] = ImageRect(nx, ny, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked)
                changed = True

        if not changed:
            return False

        self._push_history()

        self._update_status()

        self.Refresh()
        return True

    def equalize_selected_size(self, mode: str) -> bool:

        if not self.has_image():
            return False

        if len(self._selected_indices) < 2:
            return False

        indices = sorted(i for i in self._selected_indices if 0 <= i < len(self._rects))

        if len(indices) < 2:
            return False

        anchor_idx = self._selected_index if self._selected_index in self._selected_indices else indices[0]
        anchor = self._rects[anchor_idx].normalized()
        changed = False

        for idx in indices:
            if idx == anchor_idx:
                continue
            r = self._rects[idx].normalized()
            x = r.x
            y = r.y
            w = r.w
            h = r.h

            if mode == "equal_w":
                w = max(1, anchor.w)
                w = min(w, max(1, self._img_w))
            elif mode == "equal_h":
                h = max(1, anchor.h)
                h = min(h, max(1, self._img_h))
            else:
                return False

            max_x = max(0, self._img_w - w)
            max_y = max(0, self._img_h - h)
            x = max(0, min(int(round(x)), max_x))
            y = max(0, min(int(round(y)), max_y))

            if x != r.x or y != r.y or w != r.w or h != r.h:
                self._rects[idx] = ImageRect(x, y, w, h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked)
                changed = True

        if not changed:
            return False

        self._push_history()

        self._update_status()

        self.Refresh()
        return True

    def equalize_selected_spacing(self, direction: str) -> bool:

        if not self.has_image():
            return False

        if len(self._selected_indices) < 3:
            return False

        indices = sorted(i for i in self._selected_indices if 0 <= i < len(self._rects))

        if len(indices) < 3:
            return False

        rects = [self._rects[idx].normalized() for idx in indices]
        changed = False

        if direction == "horizontal":

            sorted_rects = sorted(rects, key=lambda r: r.x)

            unlocked_rects = [r for r in sorted_rects if not r.locked]

            if len(unlocked_rects) < 2:
                return False

            spacings = []
            for i in range(len(sorted_rects) - 1):
                spacing = sorted_rects[i+1].x - (sorted_rects[i].x + sorted_rects[i].w)
                spacings.append(max(0, spacing))

            if spacings:
                avg_spacing = sum(spacings) / len(spacings)

                current_x = sorted_rects[0].x
                for i in range(len(sorted_rects)):
                    r = sorted_rects[i]

                    if i > 0:
                        current_x = sorted_rects[i-1].x + sorted_rects[i-1].w + avg_spacing

                    if r.locked:

                        current_x = r.x
                        continue

                    max_x = max(0, self._img_w - r.w)
                    new_x = max(0, min(int(round(current_x)), max_x))

                    if new_x != r.x:

                        original_idx = indices[rects.index(r)]
                        self._rects[original_idx] = ImageRect(new_x, r.y, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked)
                        changed = True

                        sorted_rects[i] = ImageRect(new_x, r.y, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked)
        elif direction == "vertical":

            sorted_rects = sorted(rects, key=lambda r: r.y)

            unlocked_rects = [r for r in sorted_rects if not r.locked]

            if len(unlocked_rects) < 2:
                return False

            spacings = []
            for i in range(len(sorted_rects) - 1):
                spacing = sorted_rects[i+1].y - (sorted_rects[i].y + sorted_rects[i].h)
                spacings.append(max(0, spacing))

            if spacings:
                avg_spacing = sum(spacings) / len(spacings)

                current_y = sorted_rects[0].y
                for i in range(len(sorted_rects)):
                    r = sorted_rects[i]

                    if i > 0:
                        current_y = sorted_rects[i-1].y + sorted_rects[i-1].h + avg_spacing

                    if r.locked:

                        current_y = r.y
                        continue

                    max_y = max(0, self._img_h - r.h)
                    new_y = max(0, min(int(round(current_y)), max_y))

                    if new_y != r.y:

                        original_idx = indices[rects.index(r)]
                        self._rects[original_idx] = ImageRect(r.x, new_y, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked)
                        changed = True

                        sorted_rects[i] = ImageRect(r.x, new_y, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked)
        else:
            return False

        if not changed:
            return False

        self._push_history()

        self._update_status()

        self.Refresh()
        return True

    def get_rects(self) -> List[ImageRect]:
        return [r.normalized() for r in self._rects]

    @staticmethod
    def _safe_filename(name: str) -> str:

        invalid = '<>:"/\\|?*'

        cleaned = "".join("_" if (ch in invalid or ord(ch) < 32) else ch for ch in name)

        cleaned = cleaned.strip().rstrip(". ")

        if not cleaned:
            return ""

        upper = cleaned.upper()

        reserved = {"CON", "PRN", "AUX", "NUL"}
        reserved.update({f"COM{i}" for i in range(1, 10)})
        reserved.update({f"LPT{i}" for i in range(1, 10)})

        if upper in reserved:
            cleaned = f"_{cleaned}"

        return cleaned[:120]

    def export_rect_images_to_dir(self, dir_path: str) -> Tuple[int, int]:

        if not self.has_image():
            return 0, 0

        if not dir_path:
            return 0, 0

        rects = self.get_rects()

        if not rects:
            return 0, 0

        base_img = self._bitmap.ConvertToImage()

        ok_count = 0
        fail_count = 0

        used: set[str] = set()

        for idx, r in enumerate(rects):

            rr = self._clamp_rect_to_image(r)

            if rr.w <= 0 or rr.h <= 0:
                fail_count += 1
                continue

            raw_name = (rr.name or "").strip() or f"RECT_{idx + 1}"
            safe = self._safe_filename(raw_name) or f"RECT_{idx + 1}"
            filename = f"{safe}.png"
            key = filename.lower()

            if key in used:
                n = 2
                while True:
                    filename = f"{safe}_{n}.png"
                    key = filename.lower()
                    if key not in used:
                        break
                    n += 1
            used.add(key)

            out_path = os.path.join(dir_path, filename)
            sub = base_img.GetSubImage(wx.Rect(int(rr.x), int(rr.y), int(rr.w), int(rr.h)))
            if sub is not None and sub.IsOk() and sub.SaveFile(out_path, wx.BITMAP_TYPE_PNG):
                ok_count += 1
            else:
                fail_count += 1

        return ok_count, fail_count

    def set_rects(self, rects: List[ImageRect]) -> None:

        fixed: List[ImageRect] = []
        for r in rects:

            nr = r.normalized()

            if self.has_image():
                nr = self._clamp_rect_to_image(nr)
            fixed.append(nr)

        self._rects = fixed

        self._selected_index = len(self._rects) - 1 if self._rects else -1

        self._selected_indices = {self._selected_index} if self._selected_index >= 0 else set()

        self._draft_rect = None
        self._drag_mode = None
        self._drag_handle = None
        self._drag_start_img = None
        self._drag_start_rect = None

        self._push_history()

        self._update_status()

        self.Refresh()

    def set_crosshair_color(self, color: wx.Colour) -> None:
        self._crosshair_color = color
        self.Refresh()

    def set_rect_color(self, color: wx.Colour) -> None:
        self._rect_color = color
        self.Refresh()

    def set_selected_rect_color(self, color: wx.Colour) -> None:
        self._selected_rect_color = color
        self.Refresh()

    def cancel_current_action(self) -> None:

        if self._drag_mode == "new":
            self._draft_rect = None
            self._drag_mode = None
            self._drag_start_img = None
            self._drag_start_rect = None
            self._drag_handle = None
            self._update_status()
            self.Refresh()
            return

        if self._drag_mode == "crop":
            self._crop_rect = None
            self._drag_mode = None
            self._drag_start_img = None
            self._drag_start_rect = None
            self._drag_handle = None
            self._update_status()
            self.Refresh()
            return

        if self._drag_mode in ("move", "resize") and self._drag_start_rect is not None and 0 <= self._selected_index < len(self._rects):

            self._rects[self._selected_index] = self._drag_start_rect.normalized()

            self._drag_mode = None
            self._drag_start_img = None
            self._drag_start_rect = None
            self._drag_handle = None

            self._update_status()

            self.Refresh()

    def _reset_view_to_fit(self) -> None:

        if not self.has_image():

            self._scale = 1.0
            self._origin_x = 0.0
            self._origin_y = 0.0
            return

        client_w, client_h = self.GetClientSize()

        if client_w <= 0 or client_h <= 0:
            return

        fit_scale = min(client_w / self._img_w, client_h / self._img_h)

        fit_scale = min(1.0, fit_scale)

        self._scale = max(0.05, fit_scale)

        draw_w = self._img_w * self._scale
        draw_h = self._img_h * self._scale

        self._origin_x = (client_w - draw_w) / 2.0
        self._origin_y = (client_h - draw_h) / 2.0

    def _image_to_screen(self, x: float, y: float) -> Tuple[float, float]:
        return self._origin_x + x * self._scale, self._origin_y + y * self._scale

    def _screen_to_image(self, x: float, y: float) -> Tuple[float, float]:
        return (x - self._origin_x) / self._scale, (y - self._origin_y) / self._scale

    def _clamp_image_point(self, x: float, y: float) -> Tuple[float, float]:

        if not self.has_image():
            return x, y

        return max(0.0, min(x, self._img_w)), max(0.0, min(y, self._img_h))

    def _screen_to_image_int(self, pt: wx.Point) -> Tuple[int, int]:

        x, y = self._screen_to_image(pt.x, pt.y)

        x, y = self._clamp_image_point(x, y)

        return int(round(x)), int(round(y))

    def _get_rect_screen(self, rect: ImageRect) -> wx.Rect:

        r = rect.normalized()

        x1, y1 = self._image_to_screen(r.x, r.y)
        x2, y2 = self._image_to_screen(r.x + r.w, r.y + r.h)

        left = int(round(min(x1, x2)))
        top = int(round(min(y1, y2)))
        right = int(round(max(x1, x2)))
        bottom = int(round(max(y1, y2)))

        return wx.Rect(left, top, max(0, right - left), max(0, bottom - top))

    def _get_image_bounds_screen(self) -> wx.Rect:

        if not self.has_image():
            return wx.Rect(0, 0, 0, 0)

        left = int(round(self._origin_x))
        top = int(round(self._origin_y))
        width = int(round(self._img_w * self._scale))
        height = int(round(self._img_h * self._scale))

        return wx.Rect(left, top, max(0, width), max(0, height))

    def _get_handle_rects(self, rect_screen: wx.Rect) -> Dict[str, wx.Rect]:

        s = 12
        half = s // 2

        cx = (rect_screen.Left + rect_screen.Right) // 2
        cy = (rect_screen.Top + rect_screen.Bottom) // 2

        return {
            "nw": wx.Rect(rect_screen.Left - half, rect_screen.Top - half, s, s),
            "n": wx.Rect(cx - half, rect_screen.Top - half, s, s),
            "ne": wx.Rect(rect_screen.Right - half, rect_screen.Top - half, s, s),
            "e": wx.Rect(rect_screen.Right - half, cy - half, s, s),
            "se": wx.Rect(rect_screen.Right - half, rect_screen.Bottom - half, s, s),
            "s": wx.Rect(cx - half, rect_screen.Bottom - half, s, s),
            "sw": wx.Rect(rect_screen.Left - half, rect_screen.Bottom - half, s, s),
            "w": wx.Rect(rect_screen.Left - half, cy - half, s, s),
        }

    def _hit_test(self, pt: wx.Point) -> tuple[int, Optional[str]]:

        if not self.has_image():
            return -1, None

        for idx in range(len(self._rects) - 1, -1, -1):

            rect_screen = self._get_rect_screen(self._rects[idx])

            handle_rects = self._get_handle_rects(rect_screen)

            for handle, hrect in handle_rects.items():
                if hrect.Contains(pt):
                    return idx, handle

            if rect_screen.Contains(pt):
                return idx, "move"

        return -1, None

    def _hit_test_image_border(self, pt: wx.Point) -> Optional[str]:

        if not self.has_image():
            return None

        bounds = self._get_image_bounds_screen()

        if bounds.Width <= 0 or bounds.Height <= 0:
            return None

        tol = 6

        hit = wx.Rect(bounds)
        hit.Inflate(tol, tol)

        if not hit.Contains(pt):
            return None

        d_left = abs(pt.x - bounds.Left)
        d_right = abs(pt.x - bounds.Right)
        d_top = abs(pt.y - bounds.Top)
        d_bottom = abs(pt.y - bounds.Bottom)

        best = min(d_left, d_right, d_top, d_bottom)

        if best > tol:
            return None

        if best == d_left:
            return "w"
        if best == d_right:
            return "e"
        if best == d_top:
            return "n"
        return "s"

    def _set_cursor_for_handle(self, handle: Optional[str]) -> None:

        if handle in ("nw", "se"):
            self.SetCursor(wx.Cursor(wx.CURSOR_SIZENWSE))
        elif handle in ("ne", "sw"):
            self.SetCursor(wx.Cursor(wx.CURSOR_SIZENESW))
        elif handle in ("n", "s"):
            self.SetCursor(wx.Cursor(wx.CURSOR_SIZENS))
        elif handle in ("e", "w"):
            self.SetCursor(wx.Cursor(wx.CURSOR_SIZEWE))
        elif handle == "move":
            self.SetCursor(wx.Cursor(wx.CURSOR_SIZING))
        else:
            self.SetCursor(wx.Cursor(wx.CURSOR_ARROW))

    def _update_status(self) -> None:

        if not self.has_image():
            self._status(i18n._("status.no_image"))
            return

        zoom = int(round(self._scale * 100))

        parts: List[str] = [
            i18n.tr("status.image_size", w=self._img_w, h=self._img_h),
            i18n.tr("status.zoom", percent=zoom)
        ]

        if self._last_mouse_img is not None:
            mx, my = self._last_mouse_img
            parts.append(i18n.tr("status.cursor", x=mx, y=my))

        if 0 <= self._selected_index < len(self._rects):
            r = self._rects[self._selected_index].normalized()
            parts.append(i18n.tr("status.selected_rect", index=self._selected_index + 1, x=r.x, y=r.y, w=r.w, h=r.h))

        self._status(" | ".join(parts))

    def _on_paint(self, event: wx.PaintEvent) -> None:

        dc = wx.BufferedPaintDC(self)

        dc.Clear()

        gc = wx.GraphicsContext.Create(dc)
        if gc is None:
            return

        client_w, client_h = self.GetClientSize()

        bg_color = wx.Colour(245, 245, 245) if not self.has_image() else wx.Colour(75, 75, 75)

        bg_brush = wx.Brush(bg_color)

        dc.SetBrush(bg_brush)
        dc.SetPen(wx.Pen(bg_color))

        dc.DrawRectangle(0, 0, client_w, client_h)

        if not self.has_image():
            dc.SetTextForeground(wx.Colour(80, 80, 80))
            dc.DrawText("使用“文件 -> 打开图片”加载图像", 10, 10)
            return

        gc.PushState()

        gc.Translate(self._origin_x, self._origin_y)

        gc.Scale(self._scale, self._scale)

        if hasattr(gc, "SetInterpolationQuality"):
            if self._scale >= 1.0:

                gc.SetInterpolationQuality(wx.INTERPOLATION_NONE)
            else:

                gc.SetInterpolationQuality(wx.INTERPOLATION_BEST)

        gc.DrawBitmap(self._bitmap, 0, 0, self._img_w, self._img_h)

        gc.PopState()

        pen = wx.Pen(self._rect_color, 1)
        sel_pen = wx.Pen(self._selected_rect_color, 3)
        locked_pen = wx.Pen(self._locked_rect_color, 1)
        sel_locked_pen = wx.Pen(self._selected_locked_rect_color, 3)

        for idx, r in enumerate(self._rects):

            nr = r.normalized()

            rect_screen = self._get_rect_screen(nr)

            if rect_screen.Width <= 0 or rect_screen.Height <= 0:
                continue

            if nr.locked:
                if idx in self._selected_indices:
                    dc.SetPen(sel_locked_pen)
                else:
                    dc.SetPen(locked_pen)
            else:
                if idx in self._selected_indices:
                    dc.SetPen(sel_pen)
                else:
                    dc.SetPen(pen)

            dc.SetBrush(wx.TRANSPARENT_BRUSH)

            dc.DrawRectangle(rect_screen)

            if nr.rows > 1 or nr.cols > 1:

                dc.SetPen(wx.Pen(dc.GetPen().GetColour(), 1, wx.PENSTYLE_SHORT_DASH))

                for i in range(1, nr.rows):
                    y = rect_screen.Top + int(rect_screen.Height * i / nr.rows)
                    dc.DrawLine(rect_screen.Left, y, rect_screen.Right, y)

                for i in range(1, nr.cols):
                    x = rect_screen.Left + int(rect_screen.Width * i / nr.cols)
                    dc.DrawLine(x, rect_screen.Top, x, rect_screen.Bottom)

                if nr.locked:
                    if idx in self._selected_indices:
                        dc.SetPen(sel_locked_pen)
                    else:
                        dc.SetPen(locked_pen)
                else:
                    if idx in self._selected_indices:
                        dc.SetPen(sel_pen)
                    else:
                        dc.SetPen(pen)

        if self._draft_rect is not None:
            dr = self._draft_rect.normalized()
            draft_screen = self._get_rect_screen(dr)

            dc.SetPen(wx.Pen(wx.Colour(80, 80, 80), 1, wx.PENSTYLE_SHORT_DASH))
            dc.SetBrush(wx.TRANSPARENT_BRUSH)
            dc.DrawRectangle(draft_screen)

        if self._draft_rect is not None and self._last_mouse_screen is not None:
            dr = self._draft_rect.normalized()
            w = abs(dr.w)
            h = abs(dr.h)
            text = f"{w},{h}"

            dc.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))

            tw, th = dc.GetTextExtent(text)
            pad = 4

            mx, my = self._last_mouse_screen.x, self._last_mouse_screen.y
            label_x = mx + 15
            label_y = my + 15

            box = wx.Rect(label_x, label_y, tw + pad * 2, th + pad * 2)
            dc.SetPen(wx.Pen(wx.Colour(0, 0, 0), 1))
            dc.SetBrush(wx.Brush(wx.Colour(255, 255, 255, 200)))
            dc.DrawRectangle(box)

            dc.SetTextForeground(wx.Colour(0, 0, 0))
            dc.DrawText(text, label_x + pad, label_y + pad)

        if self._drag_mode == "resize" and 0 <= self._selected_index < len(self._rects) and self._last_mouse_screen is not None:
            r = self._rects[self._selected_index].normalized()
            w = abs(r.w)
            h = abs(r.h)
            text = f"{w},{h}"

            dc.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))

            tw, th = dc.GetTextExtent(text)
            pad = 4

            mx, my = self._last_mouse_screen.x, self._last_mouse_screen.y
            label_x = mx + 15
            label_y = my + 15

            box = wx.Rect(label_x, label_y, tw + pad * 2, th + pad * 2)
            dc.SetPen(wx.Pen(wx.Colour(0, 0, 0), 1))
            dc.SetBrush(wx.Brush(wx.Colour(255, 255, 255, 200)))
            dc.DrawRectangle(box)

            dc.SetTextForeground(wx.Colour(0, 0, 0))
            dc.DrawText(text, label_x + pad, label_y + pad)

        if self._drag_mode == "crop" and self._crop_rect is not None and self._last_mouse_screen is not None:
            l, t, r, b = self._crop_rect
            w = max(1, int(abs(r - l)))
            h = max(1, int(abs(b - t)))
            text = f"{w}x{h}"

            dc.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))

            tw, th = dc.GetTextExtent(text)
            pad = 4

            mx, my = self._last_mouse_screen.x, self._last_mouse_screen.y
            label_x = mx + 15
            label_y = my + 15

            box = wx.Rect(label_x, label_y, tw + pad * 2, th + pad * 2)
            dc.SetPen(wx.Pen(wx.Colour(0, 0, 0), 1))
            dc.SetBrush(wx.Brush(wx.Colour(255, 255, 255, 200)))
            dc.DrawRectangle(box)

            dc.SetTextForeground(wx.Colour(0, 0, 0))
            dc.DrawText(text, label_x + pad, label_y + pad)

        if self._scale > 12.0 and self.has_image():
            image_bounds = self._get_image_bounds_screen()
            if image_bounds.Width > 0 and image_bounds.Height > 0:
                dc.SetPen(wx.Pen(wx.Colour(0, 0, 0), 1, wx.PENSTYLE_DOT))
                dc.SetBrush(wx.TRANSPARENT_BRUSH)
                pixel_size = self._scale
                start_x = image_bounds.Left
                start_y = image_bounds.Top
                visible_left = max(0, int(-self._origin_x / self._scale))
                visible_top = max(0, int(-self._origin_y / self._scale))
                visible_right = min(self._img_w, int((client_w - self._origin_x) / self._scale) + 1)
                visible_bottom = min(self._img_h, int((client_h - self._origin_y) / self._scale) + 1)
                clip_top = max(0, int(round(start_y + visible_top * pixel_size)))
                clip_bottom = min(client_h, int(round(start_y + visible_bottom * pixel_size)))
                clip_left = max(0, int(round(start_x + visible_left * pixel_size)))
                clip_right = min(client_w, int(round(start_x + visible_right * pixel_size)))
                for i in range(visible_left, visible_right + 1):
                    x = int(round(start_x + i * pixel_size))
                    dc.DrawLine(x, clip_top, x, clip_bottom)
                for i in range(visible_top, visible_bottom + 1):
                    y = int(round(start_y + i * pixel_size))
                    dc.DrawLine(clip_left, y, clip_right, y)

        image_bounds = self._get_image_bounds_screen()
        if image_bounds.Width > 0 and image_bounds.Height > 0:
            dc.SetBrush(wx.TRANSPARENT_BRUSH)
            dc.SetPen(wx.Pen(wx.Colour(230, 230, 230), 1))
            dc.DrawRectangle(image_bounds)

        if self._drag_mode == "crop" and self._crop_rect is not None:
            l, t, r, b = self._crop_rect

            x1, y1 = self._image_to_screen(l, t)
            x2, y2 = self._image_to_screen(r, b)

            left = int(round(min(x1, x2)))
            top = int(round(min(y1, y2)))
            right = int(round(max(x1, x2)))
            bottom = int(round(max(y1, y2)))

            dc.SetBrush(wx.TRANSPARENT_BRUSH)
            dc.SetPen(wx.Pen(wx.Colour(255, 255, 0), 1, wx.PENSTYLE_SHORT_DASH))
            dc.DrawRectangle(wx.Rect(left, top, max(0, right - left), max(0, bottom - top)))

        border_handle = None
        if self._drag_mode == "crop" and self._drag_handle in ("n", "s", "e", "w"):
            border_handle = self._drag_handle
        elif self._drag_mode is None and self._hover_rect_index < 0 and self._hover_handle in ("n", "s", "e", "w"):
            border_handle = self._hover_handle

        if border_handle is not None and image_bounds.Width > 0 and image_bounds.Height > 0:
            dc.SetPen(wx.Pen(self._crosshair_color, 2))
            if self._drag_mode == "crop" and self._crop_rect is not None:
                l, t, r, b = self._crop_rect
                if border_handle == "w":

                    x = int(round(self._origin_x + l * self._scale))
                    x = max(image_bounds.Left, min(x, image_bounds.Right))
                    dc.DrawLine(x, image_bounds.Top, x, image_bounds.Bottom)
                elif border_handle == "e":

                    x = int(round(self._origin_x + r * self._scale))
                    x = max(image_bounds.Left, min(x, image_bounds.Right))
                    dc.DrawLine(x, image_bounds.Top, x, image_bounds.Bottom)
                elif border_handle == "n":

                    y = int(round(self._origin_y + t * self._scale))
                    y = max(image_bounds.Top, min(y, image_bounds.Bottom))
                    dc.DrawLine(image_bounds.Left, y, image_bounds.Right, y)
                elif border_handle == "s":

                    y = int(round(self._origin_y + b * self._scale))
                    y = max(image_bounds.Top, min(y, image_bounds.Bottom))
                    dc.DrawLine(image_bounds.Left, y, image_bounds.Right, y)
            else:
                if border_handle == "w":

                    dc.DrawLine(image_bounds.Left, image_bounds.Top, image_bounds.Left, image_bounds.Bottom)
                elif border_handle == "e":

                    dc.DrawLine(image_bounds.Right, image_bounds.Top, image_bounds.Right, image_bounds.Bottom)
                elif border_handle == "n":

                    dc.DrawLine(image_bounds.Left, image_bounds.Top, image_bounds.Right, image_bounds.Top)
                elif border_handle == "s":

                    dc.DrawLine(image_bounds.Left, image_bounds.Bottom, image_bounds.Right, image_bounds.Bottom)

        draw_crosshair = self._last_mouse_img is not None and self._last_mouse_screen is not None
        draw_h = True
        draw_v = True
        if self._pan_active:

            draw_crosshair = False
        if border_handle is not None:

            draw_crosshair = False
        if self._drag_mode == "resize" and self._drag_handle is not None:

            if self._drag_handle in ("e", "w"):
                draw_h = False
            elif self._drag_handle in ("n", "s"):
                draw_v = False
        else:
            if self._drag_mode == "move":

                draw_crosshair = False
            elif self._drag_mode is None and self._hover_handle == "move":

                draw_crosshair = False

        if draw_crosshair:
            image_bounds = self._get_image_bounds_screen()
            if image_bounds.Width > 0 and image_bounds.Height > 0:
                mx, my = self._last_mouse_img

                sx, sy = self._image_to_screen(mx, my)
                x = int(round(sx))
                y = int(round(sy))

                x = max(image_bounds.Left, min(x, image_bounds.Right))
                y = max(image_bounds.Top, min(y, image_bounds.Bottom))

                dc.SetPen(wx.Pen(self._crosshair_color, 1))

                if draw_h:
                    dc.DrawLine(image_bounds.Left, y, image_bounds.Right, y)

                if draw_v:
                    dc.DrawLine(x, image_bounds.Top, x, image_bounds.Bottom)

        label_font = wx.Font(self.GetFont())
        label_font.SetWeight(wx.FONTWEIGHT_BOLD)
        dc.SetFont(label_font)

        for idx, r in enumerate(self._rects):

            rect_screen = self._get_rect_screen(r)

            if rect_screen.Width <= 0 or rect_screen.Height <= 0:
                continue

            label_full = str(idx + 1) if not r.name else f"{idx + 1}:{r.name}"
            label_short = str(idx + 1)
            label = label_full

            tw, th = dc.GetTextExtent(label_full)
            pad = 2

            if tw + pad * 2 > rect_screen.Width or th + pad * 2 > rect_screen.Height:
                label = label_short
                tw, th = dc.GetTextExtent(label_short)

            x = rect_screen.Left + (rect_screen.Width - tw) // 2
            y = rect_screen.Top + (rect_screen.Height - th) // 2

            box = wx.Rect(x - pad, y - pad, tw + pad * 2, th + pad * 2)
            dc.SetPen(wx.Pen(wx.Colour(0, 0, 0)))
            dc.SetBrush(wx.Brush(wx.Colour(0, 0, 0)))
            dc.DrawRectangle(box)

            dc.SetTextForeground(wx.Colour(255, 255, 255))
            dc.DrawText(label, x, y)

        if 0 <= self._selected_index < len(self._rects):

            rect_screen = self._get_rect_screen(self._rects[self._selected_index])

            handle_rects = self._get_handle_rects(rect_screen)

            dc.SetBrush(wx.Brush(wx.Colour(255, 255, 255)))
            dc.SetPen(wx.Pen(wx.Colour(255, 120, 0), 1))

            for hrect in handle_rects.values():
                dc.DrawRectangle(hrect)

    def _on_size(self, event: wx.SizeEvent) -> None:
        event.Skip()
        if self.has_image() and self._fit_on_resize:
            self._reset_view_to_fit()
        self.Refresh()

    def _on_wheel(self, event: wx.MouseEvent) -> None:
        if not self.has_image():
            return

        rotation = event.GetWheelRotation()
        if rotation == 0:
            return

        pt = event.GetPosition()
        mouse_x, mouse_y = pt.x, pt.y
        img_x, img_y = self._screen_to_image(mouse_x, mouse_y)
        img_x, img_y = self._clamp_image_point(img_x, img_y)

        factor = 1.2 if rotation > 0 else 0.8
        new_scale = self._scale * factor
        new_scale = max(0.05, min(new_scale, 25.0))

        self._origin_x = mouse_x - img_x * new_scale
        self._origin_y = mouse_y - img_y * new_scale
        self._scale = new_scale
        self._fit_on_resize = False
        self._last_mouse_img = (int(round(img_x)), int(round(img_y)))
        self._update_status()

        self.Refresh()

    def _on_left_down(self, event: wx.MouseEvent) -> None:
        if not self.has_image():
            return

        self.SetFocus()

        idx, handle = self._hit_test(event.GetPosition())

        self._set_cursor_for_handle(handle)

        if event.ControlDown():

            if self._drag_mode is not None or self.HasCapture():
                return

            self.CaptureMouse()

            self._pan_candidate = True

            self._pan_candidate_idx = idx

            self._pan_active = False

            self._pan_start_screen = event.GetPosition()

            self._pan_start_origin = (self._origin_x, self._origin_y)

            self.SetCursor(wx.Cursor(wx.CURSOR_HAND))
            return

        pt = event.GetPosition()

        if idx < 0 and handle is None:

            crop_handle = self._hit_test_image_border(pt)

            if crop_handle is not None and self._drag_mode is None and not self.HasCapture():

                self.CaptureMouse()

                self._drag_mode = "crop"

                self._drag_handle = crop_handle

                self._crop_rect = (0, 0, self._img_w, self._img_h)

                self._last_mouse_screen = pt

                img_x, img_y = self._screen_to_image_int(pt)

                self._drag_start_img = (img_x, img_y)

                self._last_mouse_img = (img_x, img_y)

                self._set_cursor_for_handle(crop_handle)

                self._update_status()

                self.Refresh()
                return

        if idx >= 0 and idx in self._selected_indices:

            pass

        elif idx >= 0:

            self._selected_index = idx

            self._selected_indices = {idx}

        else:

            self._selected_index = -1
            self._selected_indices = set()

        self.CaptureMouse()

        self._last_mouse_screen = pt

        img_x, img_y = self._screen_to_image_int(pt)

        self._drag_start_img = (img_x, img_y)

        self._last_mouse_img = (img_x, img_y)

        if idx >= 0 and handle is not None:

            if self._rects[idx].locked:

                self._update_status()
                self.Refresh()
                return

            if handle == "move":

                self._drag_mode = "move"

                self._drag_handle = None

                if len(self._selected_indices) > 1:
                    self._drag_start_rects = {}
                    for selected_idx in self._selected_indices:
                        if 0 <= selected_idx < len(self._rects):
                            self._drag_start_rects[selected_idx] = self._rects[selected_idx].normalized()

                    self._drag_start_rect = self._rects[idx].normalized()
                else:

                    self._drag_start_rect = self._rects[idx].normalized()
            else:

                self._drag_mode = "resize"

                self._drag_handle = handle

                self._drag_start_rect = self._rects[idx].normalized()
        else:

            self._drag_mode = "new"

            self._drag_handle = None

            self._drag_start_rect = None

            self._draft_rect = ImageRect(img_x, img_y, 0, 0)

        self._update_status()

        self.Refresh()

    def _on_left_dclick(self, event: wx.MouseEvent) -> None:

        if not self.has_image():
            return

        idx, _handle = self._hit_test(event.GetPosition())

        if idx < 0 or idx >= len(self._rects):

            img_x, img_y = self._screen_to_image_int(event.GetPosition())

            self._log_pixel_rgb(img_x, img_y, True)
            return

        self._selected_index = idx

        self._selected_indices = {idx}

        current = self._rects[idx].name

        dlg = wx.TextEntryDialog(self, "Name:", "Set Rect Name", value=current)
        try:

            if dlg.ShowModal() != wx.ID_OK:
                return

            name = dlg.GetValue().strip()
        finally:

            dlg.Destroy()

        if name != current:

            self._rects[idx].name = name

            self._log(f"SetName: #{idx + 1} Name={name}")

            self._push_history()

        self._update_status()

        self.Refresh()

    def _on_left_up(self, event: wx.MouseEvent) -> None:

        if self.HasCapture():
            self.ReleaseMouse()

        if not self.has_image():
            return

        if self._pan_candidate:

            idx = self._pan_candidate_idx

            panned = self._pan_active

            self._pan_candidate = False
            self._pan_candidate_idx = -1
            self._pan_active = False
            self._pan_start_screen = None
            self._pan_start_origin = None

            if not panned and idx >= 0:

                if idx in self._selected_indices:
                    self._selected_indices.discard(idx)

                    if self._selected_index == idx:
                        self._selected_index = max(self._selected_indices) if self._selected_indices else -1
                else:

                    self._selected_indices.add(idx)
                    self._selected_index = idx

            self._update_status()

            self.Refresh(False)
            return

        if self._drag_mode == "crop" and self._crop_rect is not None:

            l, t, r, b = self._crop_rect

            self._crop_rect = None
            self._drag_mode = None
            self._drag_handle = None
            self._drag_start_img = None
            self._drag_start_rect = None

            self.crop_image(l, t, r, b)
            return

        log_pixel = False
        log_x = 0
        log_y = 0

        changed = False

        if self._drag_mode == "new" and self._draft_rect is not None:

            r = self._draft_rect.normalized()

            if r.w >= 3 and r.h >= 3:

                self._rects.append(r)

                self._selected_index = len(self._rects) - 1

                self._selected_indices = {self._selected_index}

                changed = True
            else:

                if self._selected_index < 0 and self._drag_start_img is not None:

                    sx, sy = self._drag_start_img
                    log_pixel = True
                    log_x = sx
                    log_y = sy

            self._draft_rect = None

        if self._drag_mode in ("move", "resize"):

            if 0 <= self._selected_index < len(self._rects):

                r = self._rects[self._selected_index].normalized()

                self._rects[self._selected_index] = r

                if self._drag_start_rect is not None:

                    start = self._drag_start_rect.normalized()

                    if (r.x, r.y, r.w, r.h, r.name) == (start.x, start.y, start.w, start.h, start.name):

                        self._log_rect(i18n._("log.rect_selected", "选中矩形"), r)
                    else:

                        changed = True
                else:

                    changed = True

        self._drag_mode = None
        self._drag_handle = None
        self._drag_start_img = None
        self._drag_start_rect = None

        if changed:
            self._push_history()

        elif log_pixel:
            self._log_pixel_rgb(log_x, log_y, False)

        self._update_status()

        self.Refresh()

    def _on_motion(self, event: wx.MouseEvent) -> None:

        if not self.has_image():
            return

        pt = event.GetPosition()

        if self._pan_candidate and event.LeftIsDown() and event.ControlDown() and self._pan_start_screen is not None and self._pan_start_origin is not None:

            dx = pt.x - self._pan_start_screen.x
            dy = pt.y - self._pan_start_screen.y

            if not self._pan_active and (abs(dx) + abs(dy) >= 3):
                self._pan_active = True

            if self._pan_active:

                ox, oy = self._pan_start_origin

                self._origin_x = ox + dx
                self._origin_y = oy + dy

                self._fit_on_resize = False

                self._last_mouse_screen = pt

                self._last_mouse_img = self._screen_to_image_int(pt)

                self._update_status()

                self.Refresh(False)
                return

        image_bounds = self._get_image_bounds_screen()

        inside_image = image_bounds.Contains(pt)

        self._last_mouse_screen = pt if (inside_image or self._drag_mode is not None) else None

        img_x, img_y = self._screen_to_image_int(pt)

        handle: Optional[str] = None

        if self._drag_mode is None:

            if inside_image:

                idx, handle = self._hit_test(pt)
            else:

                idx, handle = -1, None

            self._hover_rect_index = idx

            self._hover_handle = handle

            if inside_image and idx < 0 and handle is None:

                handle = self._hit_test_image_border(pt)

                self._hover_handle = handle

            new_mouse = (img_x, img_y) if inside_image else None

            if new_mouse != self._last_mouse_img:

                self._last_mouse_img = new_mouse

                self._update_status()

                self.Refresh(False)
            else:

                self._last_mouse_img = new_mouse

                self._update_status()
        else:

            self._last_mouse_img = (img_x, img_y)

            if self._drag_mode == "resize":
                handle = self._drag_handle
            elif self._drag_mode == "move":
                handle = "move"
            elif self._drag_mode == "crop":
                handle = self._drag_handle

        if not event.LeftIsDown() or self._drag_mode is None:

            if handle is not None:

                self._set_cursor_for_handle(handle)
            else:

                if inside_image:
                    self.SetCursor(wx.Cursor(wx.CURSOR_CROSS))
                else:
                    self.SetCursor(wx.Cursor(wx.CURSOR_ARROW))
            return

        if self._drag_mode == "crop" and self._crop_rect is not None and self._drag_handle is not None:

            l, t, r, b = self._crop_rect

            fx, fy = self._screen_to_image(pt.x, pt.y)

            fx, fy = self._clamp_image_point(fx, fy)

            ix = int(round(fx))
            iy = int(round(fy))

            if self._drag_handle == "w":
                l = max(0, min(ix, r - 1))
            elif self._drag_handle == "e":
                r = max(l + 1, min(ix, self._img_w))
            elif self._drag_handle == "n":
                t = max(0, min(iy, b - 1))
            elif self._drag_handle == "s":
                b = max(t + 1, min(iy, self._img_h))

            self._crop_rect = (l, t, r, b)

            self._last_mouse_img = (ix, iy)

            self._update_status()

            self.Refresh()
            return

        if self._drag_mode == "new" and self._draft_rect is not None and self._drag_start_img is not None:

            sx, sy = self._drag_start_img

            self._draft_rect = ImageRect(sx, sy, img_x - sx, img_y - sy)

            self._update_status()

            self.Refresh()
            return

        if self._drag_mode == "move" and self._drag_start_img is not None and self._drag_start_rect is not None:

            sx, sy = self._drag_start_img

            dx = img_x - sx
            dy = img_y - sy

            if len(self._selected_indices) > 1 and hasattr(self, '_drag_start_rects'):

                for idx, start_rect in self._drag_start_rects.items():
                    if 0 <= idx < len(self._rects):

                        if start_rect.locked:
                            continue

                        nr = ImageRect(
                            start_rect.x + dx,
                            start_rect.y + dy,
                            start_rect.w,
                            start_rect.h,
                            name=start_rect.name,
                            rows=start_rect.rows,
                            cols=start_rect.cols,
                            locked=start_rect.locked
                        )

                        nr = self._clamp_rect_to_image(nr)

                        self._rects[idx] = nr

            elif 0 <= self._selected_index < len(self._rects):

                nr = ImageRect(
                    self._drag_start_rect.x + dx,
                    self._drag_start_rect.y + dy,
                    self._drag_start_rect.w,
                    self._drag_start_rect.h,
                    name=self._drag_start_rect.name,
                    rows=self._drag_start_rect.rows,
                    cols=self._drag_start_rect.cols,
                    locked=self._drag_start_rect.locked
                )

                nr = self._clamp_rect_to_image(nr)

                self._rects[self._selected_index] = nr

            self._update_status()

            self.Refresh()
            return

        if self._drag_mode == "resize" and self._drag_start_rect is not None and self._drag_handle is not None:

            if 0 <= self._selected_index < len(self._rects):

                base = self._drag_start_rect

                left = base.x
                top = base.y
                right = base.x + base.w
                bottom = base.y + base.h

                if self._drag_handle == "nw":
                    left, top = img_x, img_y
                elif self._drag_handle == "n":
                    top = img_y
                elif self._drag_handle == "ne":
                    right, top = img_x, img_y
                elif self._drag_handle == "e":
                    right = img_x
                elif self._drag_handle == "se":
                    right, bottom = img_x, img_y
                elif self._drag_handle == "s":
                    bottom = img_y
                elif self._drag_handle == "sw":
                    left, bottom = img_x, img_y
                elif self._drag_handle == "w":
                    left = img_x

                nr = ImageRect(left, top, right - left, bottom - top, name=base.name, rows=base.rows, cols=base.cols, locked=base.locked).normalized()

                nr = self._clamp_rect_to_image(nr)

                self._rects[self._selected_index] = nr

                self._update_status()

                self.Refresh()

    def _on_leave(self, event: wx.MouseEvent) -> None:

        if self._drag_mode is None:

            self.SetCursor(wx.Cursor(wx.CURSOR_ARROW))

            self._last_mouse_img = None
            self._last_mouse_screen = None

            self._hover_rect_index = -1
            self._hover_handle = None

            self._update_status()

    def _on_right_up(self, event: wx.MouseEvent) -> None:

        menu = wx.Menu()

        copy_region_item = menu.Append(wx.ID_ANY, i18n._("context.copy_region"))

        menu.AppendSeparator()

        rename_item = menu.Append(wx.ID_ANY, i18n._("context.rename"))

        has_selected = 0 <= self._selected_index < len(self._rects)
        if has_selected and self._rects[self._selected_index].locked:
            lock_item = menu.Append(wx.ID_ANY, i18n._("context.unlock"))
        else:
            lock_item = menu.Append(wx.ID_ANY, i18n._("context.lock"))

        rows_cols_item = menu.Append(wx.ID_ANY, i18n._("context.set_rows_cols"))
        menu.AppendSeparator()

        copy_grid_row_item = menu.Append(wx.ID_ANY, i18n._("context.copy_grid_row"))
        copy_grid_col_item = menu.Append(wx.ID_ANY, i18n._("context.copy_grid_col"))

        menu.AppendSeparator()

        actual_item = menu.Append(wx.ID_ANY, i18n._("context.actual_size"))

        menu.AppendSeparator()

        del_item = menu.Append(wx.ID_ANY, i18n._("context.delete_rect"))

        clear_item = menu.Append(wx.ID_ANY, i18n._("context.clear_rects"))

        rename_item.Enable(has_selected)
        lock_item.Enable(has_selected)
        rows_cols_item.Enable(has_selected)
        copy_grid_row_item.Enable(has_selected)
        copy_grid_col_item.Enable(has_selected)
        del_item.Enable(has_selected)
        clear_item.Enable(len(self._rects) > 0)

        self.Bind(wx.EVT_MENU, lambda _e: self._main_frame._on_copy_region_data(_e), copy_region_item)
        self.Bind(wx.EVT_MENU, lambda _e: self.actual_size(), actual_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._rename_selected_rect(), rename_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._toggle_lock_selected_rect(), lock_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._on_set_rows_cols(), rows_cols_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._on_copy_grid_layout(True), copy_grid_row_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._on_copy_grid_layout(False), copy_grid_col_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._confirm_delete_selected_rect(), del_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._confirm_clear_rects(), clear_item)

        self.PopupMenu(menu)

        menu.Destroy()

    def update_context_menu_texts(self) -> None:
        pass

    def _rename_selected_rect(self) -> None:

        if not (0 <= self._selected_index < len(self._rects)):
            return

        current = self._rects[self._selected_index].name

        dlg = wx.TextEntryDialog(self, i18n._("dialog.name.label"), i18n._("dialog.name.title"), value=current)
        try:

            if dlg.ShowModal() != wx.ID_OK:
                return

            name = dlg.GetValue().strip()
        finally:

            dlg.Destroy()

        if name != current:

            self._rects[self._selected_index].name = name

            self._log(i18n.tr("log.rect_name_set", index=self._selected_index + 1, name=name))

            self._push_history()

        self._update_status()

        self.Refresh()

    def _toggle_lock_selected_rect(self) -> None:

        if not (0 <= self._selected_index < len(self._rects)):
            return

        r = self._rects[self._selected_index]

        new_locked = not r.locked

        self._rects[self._selected_index] = ImageRect(r.x, r.y, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=new_locked)

        if new_locked:
            self._log(i18n.tr("log.locked", index=self._selected_index + 1, name=r.name or i18n._("unnamed")))
        else:
            self._log(i18n.tr("log.unlocked", index=self._selected_index + 1, name=r.name or i18n._("unnamed")))

        self._push_history()

        self._update_status()

        self.Refresh()

    def _on_set_rows_cols(self) -> None:

        if not (0 <= self._selected_index < len(self._rects)):
            return

        rect = self._rects[self._selected_index]

        dlg = wx.Dialog(self, title=i18n._("dialog.rows_cols.title"), size=(250, 200))
        dlg.Center()

        main_sizer = wx.BoxSizer(wx.VERTICAL)
        grid_sizer = wx.FlexGridSizer(2, 2, 10, 10)

        row_label = wx.StaticText(dlg, label=i18n._("dialog.rows_cols.rows"))
        row_spin = wx.SpinCtrl(dlg, value=str(rect.rows), min=1, max=100)

        col_label = wx.StaticText(dlg, label=i18n._("dialog.rows_cols.cols"))
        col_spin = wx.SpinCtrl(dlg, value=str(rect.cols), min=1, max=100)

        grid_sizer.Add(row_label, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_sizer.Add(row_spin, 0, wx.EXPAND)
        grid_sizer.Add(col_label, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_sizer.Add(col_spin, 0, wx.EXPAND)

        btn_sizer = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)

        main_sizer.Add(grid_sizer, 1, wx.ALL | wx.EXPAND, 20)
        main_sizer.Add(btn_sizer, 0, wx.ALIGN_RIGHT | wx.BOTTOM | wx.RIGHT, 10)

        dlg.SetSizer(main_sizer)

        if dlg.ShowModal() == wx.ID_OK:
            new_rows = row_spin.GetValue()
            new_cols = col_spin.GetValue()

            if new_rows != rect.rows or new_cols != rect.cols:

                rect.rows = new_rows
                rect.cols = new_cols

                self._log(f"SetRowsCols: #{self._selected_index + 1} Rows={new_rows}, Cols={new_cols}")

                self._push_history()

                self.Refresh()

        dlg.Destroy()

    def _on_copy_grid_layout(self, row_major: bool) -> None:

        if not (0 <= self._selected_index < len(self._rects)):
            return

        r = self._rects[self._selected_index].normalized()

        name = (r.name or "").strip() or f"RECT_{self._selected_index + 1}"

        macro_name = "matrix_gui::grid_layout_row_major!" if row_major else "matrix_gui::grid_layout_column_major!"

        def snake_to_camel(snake_str: str) -> str:
            parts = snake_str.split('_')
            parts = [part.capitalize() for part in parts if part]
            result = ''.join(parts)
            if result:
                result = result[0].upper() + result[1:]
            return result

        cell_ids = []
        idx = 0
        if row_major:

            for row in range(r.rows):
                row_ids = []
                for col in range(r.cols):
                    row_ids.append(f"CELL_{idx}")
                    idx += 1
                cell_ids.append("        " + ", ".join(row_ids) + ",")
        else:

            for col in range(r.cols):
                row_ids = []
                for row in range(r.rows):
                    row_ids.append(f"CELL_{idx}")
                    idx += 1
                cell_ids.append("        " + ", ".join(row_ids) + ",")

        id_list = "[\n" + "\n".join(cell_ids) + "\n    ]"
        name_upper = name.upper()
        name_camel = snake_to_camel(name)

        lines = [
            f"// enum {name_camel}" + " { .. }",
            f"// const {name_upper}_COUNT: usize",
            f"// const {name_upper}_AREA: Rectangle",
            f"// const {name_upper}_GLRM: [Region<{name_camel}>; {name_upper}_COUNT]",
            f"#[rustfmt::skip]",
            f"{macro_name} (",
            f"    {name},",
            f"    ({r.x}, {r.y}, {r.w}, {r.h}),",
            f"    ({r.rows}, {r.cols}, 2),",
            f"    {id_list}",
            ");"
        ]
        text = "\n".join(lines)

        if wx.TheClipboard.Open():
            try:
                wx.TheClipboard.SetData(wx.TextDataObject(text))
                wx.TheClipboard.Flush()
                self._log(i18n.tr("log.grid_layout_copied", mode=i18n._("grid.row_major" if row_major else "grid.column_major")))
            finally:
                wx.TheClipboard.Close()
        else:
            self._log(i18n._("message.clipboard_error"))

        self._log("--------")
        self._log(text)

    def _confirm_delete_selected_rect(self) -> None:

        if not (0 <= self._selected_index < len(self._rects)):
            return

        r = self._rects[self._selected_index].normalized()

        lock_info = i18n._("lock_info") if r.locked else ""
        msg = i18n.tr("confirm.delete_rect", lock_info=lock_info, x=r.x, y=r.y, w=r.w, h=r.h)

        ret = wx.MessageBox(msg, i18n._("dialog.confirm"), wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, parent=self)

        if ret == wx.YES:

            self.delete_selected_rect()

    def _confirm_clear_rects(self) -> None:

        if not self._rects:
            return

        msg = i18n.tr("confirm.clear_rects", count=len(self._rects))

        ret = wx.MessageBox(msg, i18n._("dialog.confirm"), wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, parent=self)

        if ret == wx.YES:

            self.clear_rects()

    def _clamp_rect_to_image(self, rect: ImageRect) -> ImageRect:

        if not self.has_image():
            return rect.normalized()

        r = rect.normalized()

        right = r.x + r.w
        bottom = r.y + r.h

        if right > self._img_w:
            r.x = max(0, self._img_w - r.w)
        r.x = max(0, r.x)

        if bottom > self._img_h:
            r.y = max(0, self._img_h - r.h)
        r.y = max(0, r.y)

        r.w = max(1, min(r.w, self._img_w - r.x))
        r.h = max(1, min(r.h, self._img_h - r.y))

        return ImageRect(r.x, r.y, r.w, r.h, name=r.name, rows=r.rows, cols=r.cols, locked=r.locked)

    def _log_rect(self, prefix: str, rect: ImageRect) -> None:

        if not self.has_image():
            return

        r = rect.normalized()

        x = int(round(r.x))
        y = int(round(r.y))
        w = int(round(r.w))
        h = int(round(r.h))

        self._log(f"{prefix}: X={x} Y={y} | W={w} H={h}")
