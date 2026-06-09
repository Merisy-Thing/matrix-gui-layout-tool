
import json
import os
import wx
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple
from canvas import ImageCanvas
from models import ImageRect
from drop_target import ImageFileDropTarget
import i18n

class MainFrame(wx.Frame):
    def __init__(self):

        i18n.init_language()

        super().__init__(None, title="Matrix GUI Layout - 2026.4.25", size=(1024, 768))

        self.CreateStatusBar()

        self.SetStatusText(i18n._("status.no_image"))

        self._splitter = wx.SplitterWindow(self, style=wx.SP_LIVE_UPDATE)

        self._splitter.SetMinimumPaneSize(80)

        self._splitter.Bind(wx.EVT_SPLITTER_SASH_POS_CHANGED, self._on_sash_pos_changed)

        self._log_ctrl = wx.TextCtrl(
            self._splitter,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2 | wx.BORDER_SIMPLE,
        )

        self._log_ctrl.Bind(wx.EVT_CONTEXT_MENU, self._on_log_context_menu)

        self._canvas = ImageCanvas(self._splitter, self, self._append_log, self.SetStatusText)

        self._canvas._on_rects_changed = self._on_rects_changed

        self._splitter.SplitHorizontally(self._canvas, self._log_ctrl, sashPosition=-180)

        self._show_log = True

        self._log_ratio = 320.0 / 800.0

        self._crosshair_color_menu_ids: Dict[int, wx.Colour] = {}
        self._rect_color_menu_ids: Dict[int, wx.Colour] = {}
        self._selected_rect_color_menu_ids: Dict[int, wx.Colour] = {}

        self._image_path: Optional[str] = None

        self._save_rects_path: Optional[str] = None

        self._has_unsaved_changes: bool = False

        self._build_menu()

        self._build_toolbar()

        self._build_accelerators()

        self.Bind(wx.EVT_CLOSE, self._on_close)

        self.Bind(wx.EVT_SIZE, self._on_frame_size)

        self.SetDropTarget(ImageFileDropTarget(self))

        self.Centre()

    def _append_log(self, text: str) -> None:

        self._log_ctrl.AppendText(text.rstrip() + "\n")

    def _on_rects_changed(self) -> None:

        self._has_unsaved_changes = True

    def _build_color_menu(self, color_options: list, default_color: wx.Colour, handler: callable, menu_ids: dict) -> wx.Menu:
        menu = wx.Menu()
        menu_ids.clear()
        for color_key, color in color_options:
            label = i18n._(color_key)
            item = menu.AppendRadioItem(wx.ID_ANY, label)
            menu_ids[item.GetId()] = color
            if color == default_color:
                item.Check(True)
            self.Bind(wx.EVT_MENU, handler, item)
        return menu

    def _build_menu(self) -> None:

        menu_bar = wx.MenuBar()

        file_menu = wx.Menu()

        new_image_item = file_menu.Append(wx.ID_ANY, i18n._("menu.file.new_image"))
        self._id_new_image = new_image_item.GetId()

        open_item = file_menu.Append(wx.ID_OPEN, i18n._("menu.file.open"))

        import_clip_item = file_menu.Append(wx.ID_ANY, i18n._("menu.file.import_clipboard"))
        self._id_import_clip = import_clip_item.GetId()

        save_img_item = file_menu.Append(wx.ID_ANY, i18n._("menu.file.save_img"))
        self._id_save_image = save_img_item.GetId()

        file_menu.AppendSeparator()

        load_rects_item = file_menu.Append(wx.ID_ANY, i18n._("menu.file.load_rects"))
        self._id_load_rects = load_rects_item.GetId()

        save_rects_item = file_menu.Append(wx.ID_ANY, i18n._("menu.file.save_rects"))
        self._id_save_rects = save_rects_item.GetId()

        file_menu.AppendSeparator()

        export_item = file_menu.Append(wx.ID_ANY, i18n._("menu.file.export_region"))
        self._id_export_rects = export_item.GetId()

        import_region_item = file_menu.Append(wx.ID_ANY, i18n._("menu.file.import_region"))
        self._id_import_region_data = import_region_item.GetId()
        file_menu.AppendSeparator()

        export_imgs_item = file_menu.Append(wx.ID_ANY, i18n._("menu.file.export_images"))

        file_menu.AppendSeparator()

        exit_item = file_menu.Append(wx.ID_EXIT, i18n._("menu.file.exit"))

        menu_bar.Append(file_menu, i18n._("menu.file"))

        view_menu = wx.Menu()

        self._show_log_item = view_menu.AppendCheckItem(wx.ID_ANY, i18n._("menu.view.toggle_log"))
        self._show_log_item.Check(True)

        view_menu.AppendSeparator()

        actual_item = view_menu.Append(wx.ID_ANY, i18n._("menu.view.actual"))

        color_options = [
            ("color.yellow", wx.Colour(255, 255, 0)),
            ("color.red", wx.Colour(255, 0, 0)),
            ("color.green", wx.Colour(0, 255, 0)),
            ("color.blue", wx.Colour(0, 160, 255)),
            ("color.white", wx.Colour(255, 255, 255)),
            ("color.black", wx.Colour(0, 0, 0)),
            ("color.cyan", wx.Colour(0, 255, 255)),
            ("color.magenta", wx.Colour(255, 0, 255)),
        ]
        selected_color_options = [
            ("color.orange", wx.Colour(255, 120, 0)),
            ("color.red", wx.Colour(255, 0, 0)),
            ("color.green", wx.Colour(0, 255, 0)),
            ("color.yellow", wx.Colour(255, 255, 0)),
            ("color.white", wx.Colour(255, 255, 255)),
            ("color.black", wx.Colour(0, 0, 0)),
            ("color.cyan", wx.Colour(0, 255, 255)),
            ("color.magenta", wx.Colour(255, 0, 255)),
        ]

        crosshair_menu = self._build_color_menu(color_options, wx.Colour(255, 255, 0), self._on_crosshair_color, self._crosshair_color_menu_ids)

        view_menu.AppendSeparator()

        view_menu.AppendSubMenu(crosshair_menu, i18n._("menu.view.crosshair_color"))

        rect_color_menu = self._build_color_menu(color_options, wx.Colour(0, 160, 255), self._on_rect_color, self._rect_color_menu_ids)

        selected_rect_color_menu = self._build_color_menu(selected_color_options, wx.Colour(255, 120, 0), self._on_selected_rect_color, self._selected_rect_color_menu_ids)

        view_menu.AppendSubMenu(rect_color_menu, i18n._("menu.view.rect_color"))

        view_menu.AppendSubMenu(selected_rect_color_menu, i18n._("menu.view.selected_rect_color"))

        menu_bar.Append(view_menu, i18n._("menu.view"))

        edit_menu = wx.Menu()

        undo_item = edit_menu.Append(wx.ID_UNDO, i18n._("menu.edit.undo"))

        redo_item = edit_menu.Append(wx.ID_REDO, i18n._("menu.edit.redo"))

        edit_menu.AppendSeparator()

        resize_img_item = edit_menu.Append(wx.ID_ANY, i18n._("menu.edit.resize_img"))
        self._id_resize_image = resize_img_item.GetId()

        edit_menu.AppendSeparator()

        copy_item = edit_menu.Append(wx.ID_COPY, i18n._("menu.edit.copy"))

        paste_item = edit_menu.Append(wx.ID_PASTE, i18n._("menu.edit.paste"))

        edit_menu.AppendSeparator()

        clear_rects_item = edit_menu.Append(wx.ID_ANY, i18n._("menu.edit.clear_rects"))

        del_rect_item = edit_menu.Append(wx.ID_ANY, i18n._("menu.edit.del_rect"))

        edit_menu.AppendSeparator()

        multi_menu = wx.Menu()

        align_left_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.align_left"))
        self._id_align_left = align_left_item.GetId()

        align_right_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.align_right"))
        self._id_align_right = align_right_item.GetId()

        align_top_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.align_top"))
        self._id_align_top = align_top_item.GetId()

        align_bottom_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.align_bottom"))
        self._id_align_bottom = align_bottom_item.GetId()

        multi_menu.AppendSeparator()

        align_hcenter_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.align_hcenter"))
        self._id_align_hcenter = align_hcenter_item.GetId()

        align_vcenter_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.align_vcenter"))
        self._id_align_vcenter = align_vcenter_item.GetId()

        multi_menu.AppendSeparator()

        equal_w_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.equal_w"))
        self._id_equal_w = equal_w_item.GetId()

        equal_h_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.equal_h"))
        self._id_equal_h = equal_h_item.GetId()

        multi_menu.AppendSeparator()

        equal_hspacing_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.equal_hspacing"))
        self._id_equal_hspacing = equal_hspacing_item.GetId()

        equal_vspacing_item = multi_menu.Append(wx.ID_ANY, i18n._("menu.multi.equal_vspacing"))
        self._id_equal_vspacing = equal_vspacing_item.GetId()

        edit_menu.AppendSubMenu(multi_menu, i18n._("menu.multi"))

        menu_bar.Append(edit_menu, i18n._("menu.edit"))

        language_menu = wx.Menu()
        self._language_menu_items = {}
        for lang_code, lang_name in i18n.SUPPORTED_LANGUAGES.items():
            item = language_menu.AppendRadioItem(wx.ID_ANY, lang_name)
            self._language_menu_items[lang_code] = item
            if lang_code == i18n.get_current_language():
                item.Check(True)
            self.Bind(wx.EVT_MENU, lambda e, code=lang_code: self._on_language_change(code), item)
        menu_bar.Append(language_menu, i18n._("menu.language"))

        help_menu = wx.Menu()

        help_item = help_menu.Append(wx.ID_ANY, i18n._("menu.help.usage"))
        self._id_show_help = help_item.GetId()

        menu_bar.Append(help_menu, i18n._("menu.help"))

        self.SetMenuBar(menu_bar)

        self.Bind(wx.EVT_MENU, self._on_new_image, new_image_item)
        self.Bind(wx.EVT_MENU, self._on_open, open_item)
        self.Bind(wx.EVT_MENU, self._on_import_clipboard_image, import_clip_item)
        self.Bind(wx.EVT_MENU, self._on_save_modified_image, save_img_item)
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_save_modified_image, save_img_item)
        self.Bind(wx.EVT_MENU, self._on_load_rects_json, load_rects_item)
        self.Bind(wx.EVT_MENU, self._on_save_rects_json_menu, save_rects_item)
        self.Bind(wx.EVT_MENU, self._on_export_rect_params, export_item)
        self.Bind(wx.EVT_MENU, self._on_import_region_data, import_region_item)
        self.Bind(wx.EVT_MENU, self._on_export_rect_images, export_imgs_item)
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_export_rect_images, export_imgs_item)
        self.Bind(wx.EVT_MENU, self._on_exit, exit_item)
        self.Bind(wx.EVT_MENU, self._on_toggle_log, self._show_log_item)
        self.Bind(wx.EVT_MENU, self._on_undo, undo_item)
        self.Bind(wx.EVT_MENU, self._on_redo, redo_item)
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_undo, undo_item)
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_redo, redo_item)
        self.Bind(wx.EVT_MENU, self._on_resize_image, resize_img_item)
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_resize_image, resize_img_item)
        self.Bind(wx.EVT_MENU, self._on_copy_rect, copy_item)
        self.Bind(wx.EVT_MENU, self._on_paste_rect, paste_item)
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_copy, copy_item)
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_paste, paste_item)
        self.Bind(wx.EVT_MENU, self._on_clear_rects, clear_rects_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.actual_size(), actual_item)
        self.Bind(wx.EVT_MENU, self._on_delete_selected_rect, del_rect_item)

        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.align_selected_rects("left"), align_left_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.align_selected_rects("right"), align_right_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.align_selected_rects("top"), align_top_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.align_selected_rects("bottom"), align_bottom_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.align_selected_rects("hcenter"), align_hcenter_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.align_selected_rects("vcenter"), align_vcenter_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.equalize_selected_size("equal_w"), equal_w_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.equalize_selected_size("equal_h"), equal_h_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.equalize_selected_spacing("horizontal"), equal_hspacing_item)
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_equal_spacing_ops, equal_hspacing_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.equalize_selected_spacing("vertical"), equal_vspacing_item)
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_equal_spacing_ops, equal_vspacing_item)
        self.Bind(wx.EVT_MENU, self._on_show_help, help_item)

        for item in [
            align_left_item,
            align_right_item,
            align_top_item,
            align_bottom_item,
            align_hcenter_item,
            align_vcenter_item,
            equal_w_item,
            equal_h_item,
        ]:
            self.Bind(wx.EVT_UPDATE_UI, self._on_update_multi_select_ops, item)

    def _on_language_change(self, lang_code: str) -> None:
        if i18n.set_language(lang_code):
            self._rebuild_menu()
            self._canvas.update_context_menu_texts()
            wx.MessageBox(i18n._("message.language_changed"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)

    def _rebuild_menu(self) -> None:
        old_menu_bar = self.GetMenuBar()
        self._build_menu()
        if old_menu_bar:
            self.SetMenuBar(None)
            old_menu_bar.Destroy()

    def _build_toolbar(self) -> None:

        size = wx.Size(24, 24)

        toolbar = self.CreateToolBar(style=wx.TB_FLAT | wx.TB_HORIZONTAL | wx.TB_NODIVIDER)

        def art_bitmap(primary: str, fallback: str) -> wx.Bitmap:

            aid = getattr(wx, primary, None)
            if aid is not None:

                bmp = wx.ArtProvider.GetBitmap(aid, wx.ART_TOOLBAR, size)
                if bmp.IsOk():
                    return bmp

            fid = getattr(wx, fallback, None)
            if fid is not None:

                bmp = wx.ArtProvider.GetBitmap(fid, wx.ART_TOOLBAR, size)
                if bmp.IsOk():
                    return bmp

            return wx.ArtProvider.GetBitmap(wx.ART_MISSING_IMAGE, wx.ART_TOOLBAR, size)

        def icon_bitmap(filename: str, fallback_primary: str = "ART_MISSING_IMAGE") -> wx.Bitmap:

            base_dir = os.path.dirname(os.path.abspath(__file__))

            path = os.path.join(base_dir, "icon", filename)

            if os.path.exists(path):

                img = wx.Image(path)
                if img.IsOk():

                    w, h = int(size.GetWidth()), int(size.GetHeight())

                    if img.GetWidth() != w or img.GetHeight() != h:
                        img = img.Scale(w, h, quality=wx.IMAGE_QUALITY_HIGH)

                    bmp = wx.Bitmap(img)
                    if bmp.IsOk():
                        return bmp

            return wx.ArtProvider.GetBitmap(getattr(wx, fallback_primary, wx.ART_MISSING_IMAGE), wx.ART_TOOLBAR, size)

        toolbar.AddTool(self._id_new_image, i18n._("toolbar.new_image", "新建"), art_bitmap("ART_NEW", "ART_FILE_OPEN"), shortHelp=i18n._("toolbar.new_image_help", "新建图像"))
        toolbar.AddTool(wx.ID_OPEN, i18n._("toolbar.open", "打开"), art_bitmap("ART_FILE_OPEN", "ART_FOLDER_OPEN"), shortHelp=i18n._("toolbar.open_file", "打开文件"))
        toolbar.AddTool(self._id_import_clip, i18n._("toolbar.clipboard", "剪切板"), art_bitmap("ART_PASTE", "ART_COPY"), shortHelp=i18n._("menu.file.import_clipboard"))
        toolbar.AddSeparator()
        toolbar.AddTool(self._id_load_rects, i18n._("toolbar.load", "加载"), art_bitmap("ART_NORMAL_FILE", "ART_FOLDER_OPEN"), shortHelp=i18n._("menu.file.load_rects"))
        toolbar.AddTool(self._id_save_rects, i18n._("toolbar.save", "保存"), art_bitmap("ART_FILE_SAVE", "ART_FILE_SAVE_AS"), shortHelp=i18n._("menu.file.save_rects"))
        toolbar.AddTool(self._id_export_rects, i18n._("toolbar.export", "导出"), art_bitmap("ART_REPORT_VIEW", "ART_LIST_VIEW"), shortHelp=i18n._("toolbar.export_params", "输出矩形参数"))
        toolbar.AddSeparator()

        align_left_tool = toolbar.AddTool(wx.ID_ANY, i18n._("menu.multi.align_left"), icon_bitmap("alignment-left.png"), shortHelp=i18n._("menu.multi.align_left"))
        align_right_tool = toolbar.AddTool(wx.ID_ANY, i18n._("menu.multi.align_right"), icon_bitmap("alignment-right.png"), shortHelp=i18n._("menu.multi.align_right"))
        align_top_tool = toolbar.AddTool(wx.ID_ANY, i18n._("menu.multi.align_top"), icon_bitmap("alignment-top.png"), shortHelp=i18n._("menu.multi.align_top"))
        align_bottom_tool = toolbar.AddTool(wx.ID_ANY, i18n._("menu.multi.align_bottom"), icon_bitmap("alignment-bottom.png"), shortHelp=i18n._("menu.multi.align_bottom"))
        toolbar.AddSeparator()
        align_hcenter_tool = toolbar.AddTool(wx.ID_ANY, i18n._("toolbar.hcenter", "横向居中"), icon_bitmap("alignment-center.png"), shortHelp=i18n._("menu.multi.align_hcenter"))
        align_vcenter_tool = toolbar.AddTool(wx.ID_ANY, i18n._("toolbar.vcenter", "竖向居中"), icon_bitmap("alignment-middle.png"), shortHelp=i18n._("menu.multi.align_vcenter"))
        toolbar.AddSeparator()
        equal_w_tool = toolbar.AddTool(wx.ID_ANY, i18n._("menu.multi.equal_w"), icon_bitmap("resize-replicate-horizontal.png"), shortHelp=i18n._("menu.multi.equal_w"))
        equal_h_tool = toolbar.AddTool(wx.ID_ANY, i18n._("menu.multi.equal_h"), icon_bitmap("resize-replicate-vertical.png"), shortHelp=i18n._("menu.multi.equal_h"))
        toolbar.AddSeparator()
        equal_hspacing_tool = toolbar.AddTool(wx.ID_ANY, i18n._("toolbar.equal_hspacing", "横向等间距"), icon_bitmap("equal_hspacing.png"), shortHelp=i18n._("menu.multi.equal_hspacing"))
        equal_vspacing_tool = toolbar.AddTool(wx.ID_ANY, i18n._("toolbar.equal_vspacing", "竖向等间距"), icon_bitmap("equal_vspacing.png"), shortHelp=i18n._("menu.multi.equal_vspacing"))

        toolbar.Realize()

        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.align_selected_rects("left"), id=align_left_tool.GetId())
        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.align_selected_rects("right"), id=align_right_tool.GetId())
        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.align_selected_rects("top"), id=align_top_tool.GetId())
        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.align_selected_rects("bottom"), id=align_bottom_tool.GetId())
        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.align_selected_rects("hcenter"), id=align_hcenter_tool.GetId())
        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.align_selected_rects("vcenter"), id=align_vcenter_tool.GetId())
        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.equalize_selected_size("equal_w"), id=equal_w_tool.GetId())
        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.equalize_selected_size("equal_h"), id=equal_h_tool.GetId())
        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.equalize_selected_spacing("horizontal"), id=equal_hspacing_tool.GetId())
        self.Bind(wx.EVT_TOOL, lambda _e: self._canvas.equalize_selected_spacing("vertical"), id=equal_vspacing_tool.GetId())

        self.Bind(wx.EVT_UPDATE_UI, self._on_update_multi_select_ops, id=align_left_tool.GetId())
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_multi_select_ops, id=align_right_tool.GetId())
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_multi_select_ops, id=align_top_tool.GetId())
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_multi_select_ops, id=align_bottom_tool.GetId())
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_multi_select_ops, id=align_hcenter_tool.GetId())
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_multi_select_ops, id=align_vcenter_tool.GetId())
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_multi_select_ops, id=equal_w_tool.GetId())
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_multi_select_ops, id=equal_h_tool.GetId())
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_equal_spacing_ops, id=equal_hspacing_tool.GetId())
        self.Bind(wx.EVT_UPDATE_UI, self._on_update_equal_spacing_ops, id=equal_vspacing_tool.GetId())

    def _on_update_multi_select_ops(self, event: wx.UpdateUIEvent) -> None:

        event.Enable(self._canvas.selected_count() >= 2)

    def _on_update_equal_spacing_ops(self, event: wx.UpdateUIEvent) -> None:

        event.Enable(self._canvas.selected_count() >= 3)

    def _set_color(self, color_dict: Dict[int, wx.Colour], event: wx.CommandEvent, set_color_func: Callable[[wx.Colour], None], status_text: str) -> None:
        """
        通用的颜色设置方法

        Args:
            color_dict: 菜单ID到颜色的映射
            event: 命令事件
            set_color_func: 设置颜色的函数
            status_text: 状态栏文本
        """

        color = color_dict.get(event.GetId())
        if color is None:
            return

        set_color_func(color)

        self.SetStatusText(status_text)

    def _on_crosshair_color(self, event: wx.CommandEvent) -> None:
        self._set_color(self._crosshair_color_menu_ids, event, self._canvas.set_crosshair_color, i18n._("status.crosshair_color_set", "已设置辅助线颜色"))

    def _on_rect_color(self, event: wx.CommandEvent) -> None:
        self._set_color(self._rect_color_menu_ids, event, self._canvas.set_rect_color, i18n._("status.rect_color_set", "已设置矩形颜色"))

    def _on_selected_rect_color(self, event: wx.CommandEvent) -> None:
        self._set_color(self._selected_rect_color_menu_ids, event, self._canvas.set_selected_rect_color, i18n._("status.selected_rect_color_set", "已设置选中矩形颜色"))

    def _build_accelerators(self) -> None:

        id_fit = wx.NewIdRef()
        id_actual = wx.NewIdRef()
        id_toggle_log = wx.NewIdRef()
        id_delete = wx.NewIdRef()
        id_save_rects = wx.NewIdRef()

        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.fit_to_window(), id=id_fit)
        self.Bind(wx.EVT_MENU, lambda _e: self._canvas.actual_size(), id=id_actual)
        self.Bind(wx.EVT_MENU, lambda _e: self._toggle_log_checked(), id=id_toggle_log)
        self.Bind(wx.EVT_MENU, self._on_delete_selected_rect, id=id_delete)
        self.Bind(wx.EVT_MENU, self._on_save_rects_json, id=id_save_rects)

        accelerators = [
            (wx.ACCEL_CTRL, ord("0"), int(id_fit)),
            (wx.ACCEL_CTRL, ord("1"), int(id_actual)),
            (wx.ACCEL_CTRL, ord("Z"), wx.ID_UNDO),
            (wx.ACCEL_CTRL, ord("Y"), wx.ID_REDO),
            (wx.ACCEL_CTRL, ord("S"), int(id_save_rects)),
            (wx.ACCEL_CTRL, ord("L"), int(id_toggle_log)),
            (wx.ACCEL_NORMAL, wx.WXK_DELETE, int(id_delete)),
            (wx.ACCEL_NORMAL, wx.WXK_F1, int(getattr(self, "_id_show_help", wx.ID_ANY))),
        ]

        self.SetAcceleratorTable(wx.AcceleratorTable(accelerators))

        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)

    def _on_show_help(self, event: wx.CommandEvent) -> None:
        self._append_log(i18n._("help.content"))

    def _on_undo(self, event: wx.CommandEvent) -> None:

        if self._canvas.undo():

            self._append_log(i18n._("log.undo", "撤销"))

    def _on_redo(self, event: wx.CommandEvent) -> None:

        if self._canvas.redo():

            self._append_log(i18n._("log.redo", "重做"))

    def _on_update_undo(self, event: wx.UpdateUIEvent) -> None:

        event.Enable(self._canvas.can_undo())

    def _on_update_redo(self, event: wx.UpdateUIEvent) -> None:

        event.Enable(self._canvas.can_redo())

    def _on_copy_rect(self, event: wx.CommandEvent) -> None:

        if not self._canvas.has_selected_rect():
            return

        rects = self._canvas.get_rects()

        selected_idx = self._canvas._selected_index

        if selected_idx < 0 or selected_idx >= len(rects):
            return

        rect_data = {
            "x": rects[selected_idx].x,
            "y": rects[selected_idx].y,
            "w": rects[selected_idx].w,
            "h": rects[selected_idx].h,
            "name": rects[selected_idx].name,
            "rows": rects[selected_idx].rows,
            "cols": rects[selected_idx].cols,
            "locked": rects[selected_idx].locked
        }

        if wx.TheClipboard.Open():
            try:

                wx.TheClipboard.SetData(wx.TextDataObject(json.dumps(rect_data)))

                wx.TheClipboard.Flush()

                self._append_log(i18n.tr("log.rect_copied", index=selected_idx + 1))
            finally:

                wx.TheClipboard.Close()

    def _on_paste_rect(self, event: wx.CommandEvent) -> None:

        if not self._canvas.has_image():
            wx.MessageBox(i18n._("message.no_image"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)
            return

        if not wx.TheClipboard.Open():
            return

        try:

            data = wx.TextDataObject()

            if wx.TheClipboard.GetData(data):

                text = data.GetText()
                try:

                    rect_data = json.loads(text)

                    if all(key in rect_data for key in ["x", "y", "w", "h"]):

                        new_rect = ImageRect(
                            rect_data["x"] + 10,
                            rect_data["y"] + 10,
                            rect_data["w"],
                            rect_data["h"],
                            name=rect_data.get("name", ""),
                            rows=rect_data.get("rows", 1),
                            cols=rect_data.get("cols", 1),
                            locked=False
                        )

                        new_rect = self._canvas._clamp_rect_to_image(new_rect)

                        self._canvas._rects.append(new_rect)

                        self._canvas._selected_index = len(self._canvas._rects) - 1

                        self._canvas._selected_indices = {self._canvas._selected_index}

                        self._canvas._push_history()

                        self._canvas._update_status()

                        self._canvas.Refresh()

                        self._append_log(i18n.tr("log.rect_pasted", w=new_rect.w, h=new_rect.h))
                except json.JSONDecodeError:

                    pass
        finally:

            wx.TheClipboard.Close()

    def _on_update_copy(self, event: wx.UpdateUIEvent) -> None:

        event.Enable(self._canvas.has_selected_rect())

    def _on_update_paste(self, event: wx.UpdateUIEvent) -> None:

        if not self._canvas.has_image():
            event.Enable(False)
            return

        if wx.TheClipboard.Open():
            try:

                data = wx.TextDataObject()

                has_data = wx.TheClipboard.GetData(data)
                if has_data:
                    try:

                        text = data.GetText()

                        rect_data = json.loads(text)

                        has_rect = all(key in rect_data for key in ["x", "y", "w", "h"])

                        event.Enable(has_rect)
                    except json.JSONDecodeError:

                        event.Enable(False)
                else:

                    event.Enable(False)
            finally:

                wx.TheClipboard.Close()
        else:

            event.Enable(False)

    def _on_new_image(self, event: wx.CommandEvent) -> None:

        if not self._confirm_overwrite_current_image(i18n._("action.create_new_image")):
            return

        dlg = wx.Dialog(self, title=i18n._("dialog.new_image.title", "新建图像"))
        sizer = wx.BoxSizer(wx.VERTICAL)

        grid_sizer = wx.FlexGridSizer(2, 2, 5, 5)
        grid_sizer.Add(wx.StaticText(dlg, label=i18n._("dialog.resize.width", "宽度:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 5)
        width_ctrl = wx.SpinCtrl(dlg, min=1, max=4096, initial=320)
        width_ctrl.SetMinSize((100, -1))
        grid_sizer.Add(width_ctrl, 0, wx.ALL, 5)

        grid_sizer.Add(wx.StaticText(dlg, label=i18n._("dialog.resize.height", "高度:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 5)
        height_ctrl = wx.SpinCtrl(dlg, min=1, max=4096, initial=240)
        height_ctrl.SetMinSize((100, -1))
        grid_sizer.Add(height_ctrl, 0, wx.ALL, 5)

        sizer.Add(grid_sizer, 0, wx.EXPAND | wx.ALL, 10)

        btn_sizer = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)
        sizer.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 5)

        dlg.SetSizerAndFit(sizer)
        dlg.Centre()

        try:
            if dlg.ShowModal() == wx.ID_OK:
                width = width_ctrl.GetValue()
                height = height_ctrl.GetValue()

                image = self._create_white_background_image(width, height)
                if image is None:
                    wx.MessageBox(i18n._("error.create_image_failed"), i18n._("error.title"), wx.OK | wx.ICON_ERROR, parent=self)
                    return

                self._canvas.load_wx_image(image, source=i18n._("source.new"))

                self._image_path = None

                self._has_unsaved_changes = False

                self._save_rects_path = None

                self._append_log(i18n.tr("log.image_created", width=width, height=height))
        finally:
            dlg.Destroy()

    def _on_open(self, event: wx.CommandEvent) -> None:

        if self._has_unsaved_changes:

            msg = i18n._("confirm.save_changes")

            ret = wx.MessageBox(msg, i18n._("dialog.confirm", "确认"), wx.YES_NO | wx.CANCEL | wx.YES_DEFAULT | wx.ICON_QUESTION, parent=self)

            if ret == wx.YES:

                save_event = wx.CommandEvent(wx.EVT_MENU.typeId, self._id_save_rects)
                self._on_save_rects_json(save_event)

                if self._has_unsaved_changes:
                    return
            elif ret == wx.CANCEL:

                return

        wildcard = (
            "All supported files (*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.tif;*.tiff;*.json)|"
            "*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.tif;*.tiff;*.json|"
            "Image files (*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.tif;*.tiff)|"
            "*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.tif;*.tiff|"
            "JSON files (*.json)|*.json|"
            "All files (*.*)|*.*"
        )

        with wx.FileDialog(
            self,
            message=i18n._("dialog.select_file", "选择文件"),
            wildcard=wildcard,
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        ) as dlg:

            if dlg.ShowModal() != wx.ID_OK:
                return

            path = dlg.GetPath()

        try:

            ext = os.path.splitext(path)[1].lower()

            if ext in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff"):

                self._canvas.load_image(path)

                self._image_path = path

                self._has_unsaved_changes = False

                self._save_rects_path = None
            elif ext == ".json":

                try:

                    success, rect_count = self._load_rects_from_json(path)
                    if success:

                        self._save_rects_path = path

                        self._has_unsaved_changes = False

                        self._append_log(i18n.tr("log.rects_loaded", count=rect_count))
                except Exception as e:

                    wx.MessageBox(str(e), i18n._("error.open_failed"), wx.OK | wx.ICON_ERROR)
                    return
            else:

                wx.MessageBox(i18n._("message.unsupported_format"), i18n._("error.open_failed"), wx.OK | wx.ICON_ERROR)
                return
        except Exception as e:

            wx.MessageBox(str(e), i18n._("error.open_failed"), wx.OK | wx.ICON_ERROR)

    def _on_update_save_modified_image(self, event: wx.UpdateUIEvent) -> None:

        event.Enable(self._canvas.has_image())

    def _on_save_modified_image(self, event: wx.CommandEvent) -> None:

        if not self._canvas.has_image():
            wx.MessageBox(i18n._("message.no_image_open"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)
            return

        default_dir = ""
        default_file = "edited.png"
        if self._image_path:

            default_dir = os.path.dirname(self._image_path)

            base = os.path.basename(self._image_path)

            name, ext = os.path.splitext(base)
            ext = ext or ".png"

            default_file = f"{name}_edited{ext}"

        wildcard = (
            "PNG (*.png)|*.png|"
            "JPEG (*.jpg;*.jpeg)|*.jpg;*.jpeg|"
            "BMP (*.bmp)|*.bmp|"
            "TIFF (*.tif;*.tiff)|*.tif;*.tiff|"
            "All files (*.*)|*.*"
        )

        with wx.FileDialog(
            self,
            message=i18n._("dialog.save_modified_image"),
            defaultDir=default_dir,
            defaultFile=default_file,
            wildcard=wildcard,
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:

            if dlg.ShowModal() != wx.ID_OK:
                return

            path = dlg.GetPath()

        if not os.path.splitext(path)[1]:
            path = path + ".png"

        if not self._canvas.save_current_image(path):

            wx.MessageBox(i18n._("error.save_failed"), i18n._("error.title"), wx.OK | wx.ICON_ERROR)
            return

        self._append_log(i18n.tr("log.image_saved", path=path))

    def _on_update_resize_image(self, event: wx.UpdateUIEvent) -> None:

        event.Enable(self._canvas.has_image())

    def _on_resize_image(self, event: wx.CommandEvent) -> None:

        if not self._canvas.has_image():
            wx.MessageBox(i18n._("message.no_image_open"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)
            return

        old_w = int(self._canvas._img_w)
        old_h = int(self._canvas._img_h)

        dlg = wx.Dialog(self, title=i18n._("dialog.resize.title"), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        try:

            panel = wx.Panel(dlg)

            mode_box = wx.RadioBox(panel, label=i18n._("dialog.resize.basis", "调整依据"), choices=[i18n._("dialog.resize.percent", "百分比"), i18n._("dialog.resize.pixels", "像素")], majorDimension=1, style=wx.RA_SPECIFY_ROWS)

            keep_chk = wx.CheckBox(panel, label=i18n._("dialog.resize.keep_ratio"))
            keep_chk.SetValue(True)

            w_label = wx.StaticText(panel, label=i18n._("dialog.resize.horizontal", "水平："))
            h_label = wx.StaticText(panel, label=i18n._("dialog.resize.vertical", "垂直："))

            w_spin = wx.SpinCtrl(panel, min=1, max=1000, initial=100)
            h_spin = wx.SpinCtrl(panel, min=1, max=1000, initial=100)

            info_current = wx.StaticText(panel, label=i18n.tr("dialog.resize.current", w=old_w, h=old_h))
            info_result = wx.StaticText(panel, label=i18n._("dialog.resize.result", "结果："))

            grid = wx.FlexGridSizer(rows=2, cols=2, vgap=8, hgap=8)
            grid.Add(w_label, 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(w_spin, 0, wx.EXPAND)
            grid.Add(h_label, 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(h_spin, 0, wx.EXPAND)
            grid.AddGrowableCol(1, 1)

            btn_sizer = wx.StdDialogButtonSizer()
            ok_btn = wx.Button(panel, wx.ID_OK)
            cancel_btn = wx.Button(panel, wx.ID_CANCEL)
            btn_sizer.AddButton(ok_btn)
            btn_sizer.AddButton(cancel_btn)
            btn_sizer.Realize()

            sizer = wx.BoxSizer(wx.VERTICAL)
            sizer.Add(mode_box, 0, wx.EXPAND | wx.ALL, 10)
            sizer.Add(keep_chk, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
            sizer.Add(grid, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
            sizer.Add(info_current, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 2)
            sizer.Add(info_result, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
            sizer.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 10)
            panel.SetSizer(sizer)
            sizer.Fit(dlg)
            dlg.SetMinSize(dlg.GetSize())

            last_mode = int(mode_box.GetSelection())

            def _clamp_int(v: int, lo: int, hi: int) -> int:
                return max(lo, min(int(v), int(hi)))

            def _get_target_size(mode_sel: int) -> Tuple[float, float]:
                if mode_sel == 0:
                    wp = float(w_spin.GetValue())
                    hp = float(h_spin.GetValue())
                    tw = float(old_w) * wp / 100.0
                    if keep_chk.GetValue() and old_w > 0:
                        th = float(old_h) * tw / float(old_w)
                    else:
                        th = float(old_h) * hp / 100.0
                    return tw, th

                tw = float(w_spin.GetValue())
                if keep_chk.GetValue() and old_w > 0:
                    th = float(old_h) * tw / float(old_w)
                else:
                    th = float(h_spin.GetValue())
                return tw, th

            def _apply_mode_with_target(mode_sel: int, target_w: float, target_h: float) -> None:
                if mode_sel == 0:
                    w_spin.SetRange(1, 1000)
                    h_spin.SetRange(1, 1000)
                    wp = int(round(target_w * 100.0 / float(old_w))) if old_w > 0 else 100
                    hp = int(round(target_h * 100.0 / float(old_h))) if old_h > 0 else 100
                    w_spin.SetValue(_clamp_int(wp, 1, 1000))
                    h_spin.SetValue(_clamp_int(hp, 1, 1000))
                else:
                    w_max = max(1, old_w * 20)
                    h_max = max(1, old_h * 20)
                    w_spin.SetRange(1, w_max)
                    h_spin.SetRange(1, h_max)
                    w_spin.SetValue(_clamp_int(int(round(target_w)), 1, w_max))
                    h_spin.SetValue(_clamp_int(int(round(target_h)), 1, h_max))

                sync_aspect()

            def sync_aspect() -> None:
                if not keep_chk.GetValue():
                    h_spin.Enable(True)
                    return
                h_spin.Enable(False)
                wv = int(w_spin.GetValue())
                if mode_box.GetSelection() == 0:
                    h_spin.SetValue(wv)
                else:
                    new_h = int(round(old_h * float(wv) / float(old_w))) if old_w > 0 else int(h_spin.GetValue())
                    h_spin.SetValue(max(1, new_h))

            def update_info() -> None:
                if mode_box.GetSelection() == 0:
                    wp = int(w_spin.GetValue())
                    hp = int(h_spin.GetValue())
                    nw = max(1, int(round(old_w * float(wp) / 100.0)))
                    nh = max(1, int(round(old_h * float(hp) / 100.0)))
                else:
                    nw = max(1, int(w_spin.GetValue()))
                    nh = max(1, int(h_spin.GetValue()))

                info_result.SetLabel(i18n.tr("dialog.resize.result_format", w=nw, h=nh))
                info_result.Wrap(-1)
                panel.Layout()

            def on_mode_change(_e: wx.CommandEvent) -> None:
                nonlocal last_mode
                new_mode = int(mode_box.GetSelection())

                tw, th = _get_target_size(last_mode)

                _apply_mode_with_target(new_mode, tw, th)
                last_mode = new_mode

                update_info()

            mode_box.Bind(wx.EVT_RADIOBOX, on_mode_change)
            keep_chk.Bind(wx.EVT_CHECKBOX, lambda _e: (sync_aspect(), update_info()))
            w_spin.Bind(wx.EVT_SPINCTRL, lambda _e: (sync_aspect(), update_info()))
            w_spin.Bind(wx.EVT_TEXT, lambda _e: (sync_aspect(), update_info()))
            h_spin.Bind(wx.EVT_SPINCTRL, lambda _e: update_info())
            h_spin.Bind(wx.EVT_TEXT, lambda _e: update_info())

            sync_aspect()

            update_info()

            if dlg.ShowModal() != wx.ID_OK:
                return

            mode = mode_box.GetSelection()
            wv = int(w_spin.GetValue())
            hv = int(h_spin.GetValue())

            if keep_chk.GetValue():
                if mode == 0:
                    hv = wv
                else:
                    hv = int(round(old_h * float(wv) / float(old_w))) if old_w > 0 else hv

            if mode == 0:
                new_w = max(1, int(round(old_w * float(wv) / 100.0)))
                new_h = max(1, int(round(old_h * float(hv) / 100.0)))
            else:
                new_w = max(1, wv)
                new_h = max(1, hv)

            self._canvas.resize_image(new_w, new_h)
        finally:

            dlg.Destroy()

    def _confirm_overwrite_current_image(self, action_text: str) -> bool:

        if not self._canvas.has_image():
            return True

        if self._has_unsaved_changes:

            msg = i18n.tr("confirm.unsaved_changes", action=action_text)

            ret = wx.MessageBox(msg, i18n._("dialog.confirm"), wx.YES_NO | wx.CANCEL | wx.YES_DEFAULT | wx.ICON_QUESTION, parent=self)

            if ret == wx.YES:

                save_event = wx.CommandEvent(wx.EVT_MENU.typeId, self._id_save_rects)
                self._on_save_rects_json(save_event)

                if self._has_unsaved_changes:
                    return False
            elif ret == wx.CANCEL:

                return False

        else:

            msg = i18n.tr("confirm.overwrite_image", action=action_text)
            ret = wx.MessageBox(msg, i18n._("dialog.confirm"), wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, parent=self)
            if ret != wx.YES:
                return False
        return True

    def _create_white_background_image(self, width: int, height: int) -> Optional[wx.Image]:
        """
        创建指定大小的白底图像

        Args:
            width: 图像宽度
            height: 图像高度

        Returns:
            创建的图像对象，如果创建失败则返回None
        """
        try:

            image = wx.Image(width, height)
            image.InitAlpha()

            for y in range(height):
                for x in range(width):
                    image.SetRGB(x, y, 255, 255, 255)
                    image.SetAlpha(x, y, 255)
            return image
        except Exception:
            return None

    def _load_rects_from_json(self, path: str, is_drop: bool = False) -> Tuple[bool, int]:
        """
        从JSON文件加载矩形数据

        Args:
            path: JSON文件路径
            is_drop: 是否是通过拖放方式加载

        Returns:
            Tuple[bool, int]: (是否成功, 矩形数量)
        """
        import json
        from typing import Any

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        items: Any = data
        image_path = None
        image_width = None
        image_height = None

        if isinstance(data, dict):

            items = data.get("rects", [])

            image_path = data.get("image_path")

            image_width = data.get("image_width")
            image_height = data.get("image_height")

        absolute_image_path = image_path
        if image_path and not os.path.isabs(image_path):
            try:
                json_dir = os.path.dirname(path)
                absolute_image_path = os.path.join(json_dir, image_path)
                absolute_image_path = os.path.abspath(absolute_image_path)
            except Exception:

                absolute_image_path = image_path

        if absolute_image_path and os.path.exists(absolute_image_path):
            try:

                self._canvas.load_image(absolute_image_path)

                self._image_path = absolute_image_path

                self._append_log(i18n.tr("log.image_loaded", name=os.path.basename(absolute_image_path)))
            except Exception as e:

                wx.MessageBox(i18n.tr("error.load_image_failed", error=str(e)), i18n._("app.title"), wx.OK | wx.ICON_WARNING)

                if image_width and image_height:
                    image = self._create_white_background_image(image_width, image_height)
                    if image:
                        self._canvas.load_wx_image(image, source=i18n._("source.new"))
                        self._image_path = None
                        self._append_log(i18n.tr("log.image_created", width=image_width, height=image_height))
                    else:
                        wx.MessageBox(i18n._("error.create_image_failed"), i18n._("error.title"), wx.OK | wx.ICON_ERROR)
                        return False, 0
        elif image_width and image_height:

            image = self._create_white_background_image(image_width, image_height)
            if image:
                self._canvas.load_wx_image(image, source=i18n._("source.new"))
                self._image_path = None
                self._append_log(i18n.tr("log.image_created", width=image_width, height=image_height))
            else:
                wx.MessageBox(i18n._("error.create_image_failed"), i18n._("error.title"), wx.OK | wx.ICON_ERROR)
                return False, 0
        else:

            wx.MessageBox(i18n._("message.no_image_info"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)
            return False, 0

        rects: List[ImageRect] = []
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue

                x = int(round(float(item.get("x", 0))))
                y = int(round(float(item.get("y", 0))))
                w = int(round(float(item.get("w", 0))))
                h = int(round(float(item.get("h", 0))))

                name = str(item.get("name", "") or "")

                rows = int(item.get("rows", 1))
                cols = int(item.get("cols", 1))
                locked = bool(item.get("locked", False))

                rects.append(ImageRect(x, y, w, h, name=name, rows=rows, cols=cols, locked=locked).normalized())

        clamped_rects = []
        for rect in rects:
            clamped_rect = self._canvas._clamp_rect_to_image(rect)
            clamped_rects.append(clamped_rect)

        self._canvas.set_rects(clamped_rects)

        return True, len(rects)

    def _on_drop_files(self, filenames):

        image_extensions = {'.png', '.jpg', '.jpeg', '.bmp', '.gif', '.tif', '.tiff'}

        for file_path in filenames:

            ext = os.path.splitext(file_path)[1].lower()

            if ext in image_extensions:

                if self._confirm_overwrite_current_image(i18n._("action.open_dropped_image")):
                    try:

                        self._canvas.load_image(file_path)

                        self._image_path = file_path

                        self._has_unsaved_changes = False

                        self._save_rects_path = None

                        self._append_log(i18n.tr("log.dropped_image_opened", name=os.path.basename(file_path)))
                    except Exception as e:

                        wx.MessageBox(str(e), i18n._("error.open_failed"), wx.OK | wx.ICON_ERROR)

                break
            elif ext == '.json':
                try:

                    success, rect_count = self._load_rects_from_json(file_path, is_drop=True)
                    if success:

                        self._save_rects_path = file_path

                        self._has_unsaved_changes = False

                        self._append_log(i18n.tr("log.dropped_rects_loaded", name=os.path.basename(file_path), count=rect_count))
                except Exception as e:

                    wx.MessageBox(str(e), i18n._("error.load_failed"), wx.OK | wx.ICON_ERROR)

                break

    def _get_wx_image_from_clipboard(self) -> Optional[wx.Image]:

        if not wx.TheClipboard.Open():
            return None
        try:

            try_formats = [getattr(wx, "DF_DIB", None), getattr(wx, "DF_BITMAP", None)]

            for fmt in try_formats:
                if fmt is None:
                    continue

                if wx.TheClipboard.IsSupported(wx.DataFormat(fmt)):

                    data = wx.BitmapDataObject()

                    if wx.TheClipboard.GetData(data):

                        bmp = data.GetBitmap()

                        if bmp.IsOk():

                            img = bmp.ConvertToImage()

                            if img.IsOk():
                                return img

            if hasattr(wx, "ImageDataObject"):

                img_data = wx.ImageDataObject()

                if wx.TheClipboard.GetData(img_data):

                    if hasattr(img_data, "GetImage"):

                        img = img_data.GetImage()

                        if img is not None and img.IsOk():
                            return img
        finally:

            wx.TheClipboard.Close()
        return None

    def _on_import_clipboard_image(self, event: wx.CommandEvent) -> None:

        if not self._confirm_overwrite_current_image(i18n._("action.import_from_clipboard")):
            return

        image = self._get_wx_image_from_clipboard()

        if image is None or not image.IsOk():
            wx.MessageBox(i18n._("message.clipboard_no_image"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)
            return

        try:

            self._canvas.load_wx_image(image, source=i18n._("source.clipboard"))

            self._image_path = None

            self._has_unsaved_changes = False

            self._save_rects_path = None
        except Exception as e:

            wx.MessageBox(str(e), i18n._("error.import_failed"), wx.OK | wx.ICON_ERROR)

    def _on_save_rects_json_menu(self, event: wx.CommandEvent) -> None:
        self._on_save_rects_json(event, force_dialog=True)

    def _on_save_rects_json(self, event: wx.CommandEvent, force_dialog: bool = False) -> None:

        wildcard = "JSON files (*.json)|*.json|All files (*.*)|*.*"

        if self._save_rects_path is None or force_dialog:

            with wx.FileDialog(
                self,
                message=i18n._("dialog.save_rects"),
                wildcard=wildcard,
                style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
            ) as dlg:

                if dlg.ShowModal() != wx.ID_OK:
                    return

                path = dlg.GetPath()
        else:

            path = self._save_rects_path

        rects = self._canvas.get_rects()

        relative_image_path = ""
        if self._image_path:
            try:
                json_dir = os.path.dirname(path)
                relative_image_path = os.path.relpath(self._image_path, json_dir)
            except Exception:

                relative_image_path = self._image_path

        payload: Dict[str, Any] = {
            "version": 1,
            "image_path": relative_image_path,
            "image_width": self._canvas._img_w,
            "image_height": self._canvas._img_h,
            "rects": [{"x": r.x, "y": r.y, "w": r.w, "h": r.h, "name": r.name, "rows": r.rows, "cols": r.cols, "locked": r.locked} for r in rects],
        }

        try:

            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)

            self._save_rects_path = path

            self._has_unsaved_changes = False

            self._append_log(i18n.tr("log.rects_saved", path=path, count=len(rects)))
        except Exception as e:

            wx.MessageBox(str(e), i18n._("error.save_failed"), wx.OK | wx.ICON_ERROR)

    def _on_load_rects_json(self, event: wx.CommandEvent) -> None:

        wildcard = "JSON files (*.json)|*.json|All files (*.*)|*.*"

        with wx.FileDialog(
            self,
            message=i18n._("dialog.load_rects"),
            wildcard=wildcard,
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        ) as dlg:

            if dlg.ShowModal() != wx.ID_OK:
                return

            path = dlg.GetPath()

        try:

            success, rect_count = self._load_rects_from_json(path)
            if success:

                self._save_rects_path = path

                self._has_unsaved_changes = False

                self._append_log(i18n.tr("log.rects_loaded_path", path=path, count=rect_count))
        except Exception as e:

            wx.MessageBox(str(e), i18n._("error.load_failed"), wx.OK | wx.ICON_ERROR)

    def _generate_region_data(self) -> str:

        rects = self._canvas.get_rects()

        if not rects:
            return i18n._("message.no_rects_export")

        name_list = []
        lines = []

        for idx, r in enumerate(rects):
            name = (r.name or "").strip() or f"RECT_{idx + 1}"
            name_list.append(name.upper())

            lines.append(f"    ({name}, {r.x}, {r.y}, {r.w}, {r.h}),")
        lines.append(");")

        name_list = ", ".join(name_list)
        region_data = []
        region_data.append("// enum RegionID { .. }")
        region_data.append("// const REGIONID_COUNT: usize")
        region_data.append("// (RegionID, x, y, width, height)")
        region_data.append(f"// Regions: {name_list}")
        region_data.append("matrix_gui::free_form_region!(")
        region_data.append("    RegionId,")
        region_data.extend(lines)

        return "\n".join(region_data)

    def _on_export_rect_params(self, event: wx.CommandEvent) -> None:
        region_data = self._generate_region_data()
        if region_data == i18n._("message.no_rects_export"):
            self._append_log(region_data)
            return

        self._append_log("--------")
        self._append_log(region_data)

    def _on_copy_region_data(self, event: wx.CommandEvent) -> None:
        region_data = self._generate_region_data()
        if region_data == i18n._("message.no_rects_export"):
            self._append_log(region_data)
            return

        if wx.TheClipboard.Open():
            wx.TheClipboard.SetData(wx.TextDataObject(region_data))
            wx.TheClipboard.Close()
            self._append_log(i18n._("message.region_copied"))
        else:
            self._append_log(i18n._("message.clipboard_error"))

    def _on_import_region_data(self, event: wx.CommandEvent) -> None:
        if not self._canvas.has_image():
            wx.MessageBox(i18n._("message.no_image_info"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)
            return

        dlg = wx.TextEntryDialog(
            self,
            i18n._("dialog.import_region.label"),
            i18n._("menu.file.import_region"),
            style=wx.TE_MULTILINE | wx.RESIZE_BORDER | wx.OK | wx.CANCEL
        )
        dlg.SetSize((600, 400))

        if dlg.ShowModal() == wx.ID_OK:
            input_text = dlg.GetValue()
            rects: List[ImageRect] = []

            if "free_form_region!" in input_text:

                try:

                    macro_start = input_text.find("(")
                    macro_end = input_text.rfind(")")
                    if macro_start != -1 and macro_end != -1:
                        macro_content = input_text[macro_start + 1:macro_end]

                        import re
                        pattern = r'\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)'
                        matches = re.findall(pattern, macro_content)

                        for match in matches:
                            if len(match) == 5:
                                name, x, y, w, h = match
                                rects.append(ImageRect(int(x), int(y), int(w), int(h), name=name).normalized())
                except Exception as e:
                    self._append_log(i18n.tr("log.parse_region_failed", error=str(e)))
            else:
                wx.MessageBox(i18n._("message.correct_format"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)
                return

            if rects:
                self._canvas.set_rects(rects)
                self._append_log(i18n.tr("log.region_imported", count=len(rects)))
            else:
                wx.MessageBox(i18n._("message.no_valid_region"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)

        dlg.Destroy()

    def _on_export_rect_images(self, event: wx.CommandEvent) -> None:

        if not self._canvas.has_image():
            wx.MessageBox(i18n._("message.no_image_open"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)
            return

        rects = self._canvas.get_rects()

        if not rects:
            wx.MessageBox(i18n._("message.no_rects"), i18n._("app.title"), wx.OK | wx.ICON_INFORMATION)
            return

        with wx.DirDialog(self, message=i18n._("dialog.select_save_dir"), style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST) as dlg:

            if dlg.ShowModal() != wx.ID_OK:
                return

            dir_path = dlg.GetPath()

        ok_count, fail_count = self._canvas.export_rect_images_to_dir(dir_path)

        self._append_log(i18n.tr("log.batch_export", path=dir_path, ok=ok_count, fail=fail_count))

        wx.MessageBox(
            i18n.tr("log.export_result", ok=ok_count, fail=fail_count, path=dir_path),
            i18n._("dialog.complete"),
            wx.OK | wx.ICON_INFORMATION,
            parent=self,
        )

    def _on_update_export_rect_images(self, event: wx.UpdateUIEvent) -> None:

        event.Enable(self._canvas.has_image() and len(self._canvas.get_rects()) > 0)

    def _toggle_log_checked(self) -> None:

        self._show_log_item.Check(not self._show_log_item.IsChecked())

        evt = wx.CommandEvent(wx.EVT_MENU.typeId, self._show_log_item.GetId())

        self._on_toggle_log(evt)

    def _on_toggle_log(self, event: wx.CommandEvent) -> None:

        checked = self._show_log_item.IsChecked()

        if checked and not self._show_log:

            self._splitter.SplitHorizontally(self._canvas, self._log_ctrl, sashPosition=-180)

            self._show_log = True

        elif not checked and self._show_log:

            if self._splitter.IsSplit():

                self._splitter.Unsplit(self._log_ctrl)

            self._show_log = False

    def _on_clear_rects(self, event: wx.CommandEvent) -> None:

        before = len(self._canvas.get_rects())

        self._canvas._confirm_clear_rects()

        after = len(self._canvas.get_rects())

        if before > 0 and after == 0:

            self._append_log(i18n._("log.rects_cleared_short"))

    def _on_delete_selected_rect(self, event: wx.CommandEvent) -> None:

        self._canvas._confirm_delete_selected_rect()

    def _on_log_context_menu(self, event: wx.ContextMenuEvent) -> None:

        menu = wx.Menu()

        copy_item = menu.Append(wx.ID_ANY, i18n._("context.copy_log"))

        clear_item = menu.Append(wx.ID_ANY, i18n._("context.clear_log"))

        has_text = bool(self._log_ctrl.GetValue())

        copy_item.Enable(has_text)
        clear_item.Enable(has_text)

        self.Bind(wx.EVT_MENU, lambda _e: self._copy_log(), copy_item)
        self.Bind(wx.EVT_MENU, lambda _e: self._clear_log(), clear_item)

        pos = event.GetPosition()

        if pos == wx.DefaultPosition or (pos.x == -1 and pos.y == -1):

            pos = wx.Point(10, 10)
        else:

            pos = self._log_ctrl.ScreenToClient(pos)

        self._log_ctrl.PopupMenu(menu, pos)

        menu.Destroy()

    def _copy_log(self) -> None:

        text = self._log_ctrl.GetStringSelection()

        if not text:
            text = self._log_ctrl.GetValue()

        if not text:
            return

        if wx.TheClipboard.Open():
            try:

                wx.TheClipboard.SetData(wx.TextDataObject(text))

                wx.TheClipboard.Flush()
            finally:

                wx.TheClipboard.Close()

        self.SetStatusText(i18n._("message.log_copied"))

    def _clear_log(self) -> None:

        self._log_ctrl.ChangeValue("")

        self.SetStatusText(i18n._("message.log_cleared"))

    def _on_char_hook(self, event: wx.KeyEvent) -> None:

        if event.GetKeyCode() == wx.WXK_ESCAPE:

            self._canvas.cancel_current_action()
            return

        key = event.GetKeyCode()

        if key in (wx.WXK_LEFT, wx.WXK_RIGHT, wx.WXK_UP, wx.WXK_DOWN):

            focus = wx.Window.FindFocus()

            if focus is self._log_ctrl:

                event.Skip()
                return

            if event.ShiftDown():

                dw = 0
                dh = 0

                if key == wx.WXK_LEFT:
                    dw = -1
                elif key == wx.WXK_RIGHT:
                    dw = 1
                elif key == wx.WXK_UP:
                    dh = -1
                elif key == wx.WXK_DOWN:
                    dh = 1

                if self._canvas.resize_selected_rect(dw, dh):
                    return

            dx = 0
            dy = 0

            if key == wx.WXK_LEFT:
                dx = -1
            elif key == wx.WXK_RIGHT:
                dx = 1
            elif key == wx.WXK_UP:
                dy = -1
            elif key == wx.WXK_DOWN:
                dy = 1

            if self._canvas.nudge_selected_rect(dx, dy):
                return

        event.Skip()

    def _on_exit(self, event: wx.CommandEvent) -> None:

        if self._confirm_exit_if_needed():

            self.Close()

    def _on_frame_size(self, event: wx.SizeEvent) -> None:

        if self._show_log and self._splitter.IsSplit():

            height = self.GetSize().height

            log_height = int(height * self._log_ratio)

            self._splitter.SetSashPosition(height - log_height)

        event.Skip()

    def _on_sash_pos_changed(self, event: wx.SplitterEvent) -> None:

        height = self.GetSize().height

        sash_pos = event.GetSashPosition()

        log_height = height - sash_pos

        self._log_ratio = log_height / height if height > 0 else self._log_ratio

        event.Skip()

    def _on_close(self, event: wx.CloseEvent) -> None:

        if not self._confirm_exit_if_needed():

            if event.CanVeto():

                event.Veto()
            return

        event.Skip()

    def _confirm_exit_if_needed(self) -> bool:

        if not self._has_unsaved_changes:
            return True

        msg = i18n._("confirm.exit")

        ret = wx.MessageBox(msg, i18n._("dialog.confirm"), wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, parent=self)

        return ret == wx.YES
