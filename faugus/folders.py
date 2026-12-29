# Folders in List mode. A folder is a category holding the games that have it,
# so backups and the other interface modes know about them. Each one is a row in
# the game list, with its games under it while it is open.
from itertools import zip_longest

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gtk, Pango

from faugus.core import load_json_file_or_none
from faugus.language_config import setup_gettext
from faugus.path_manager import GAMES_JSON, OPEN_FOLDERS
from faugus.utils import (
    HiDpiPaintable, add_css_once, animate, cancel_animation, ease_out_cubic, load_json_file, load_red_entry_css,
    make_descendants_untargetable, save_json_file, show_message_dialog, widget_children,
)

_ = setup_gettext('faugus-launcher')

FOLDER_INDENT = 24
FOLDER_ICON_SIZE = 60
FOLDER_GAME_SIZE = 24
FOLDER_GAMES_SHOWN = 4
OPEN_FOLDER_OPACITY = 0.35
GAME_ICON_SIZE = 40
UNFOLD_MS = 320
FOLD_MS = 220
SCROLL_EDGE = 50
SCROLL_SPEED = 600


def between(start, end, progress):
    return start + (end - start) * progress


# Draws a folder part way between closed and open. The list is laid out once, as
# if the folder were open, and only the drawing moves from one frame to the next.
class GameFlowBox(Gtk.FlowBox):
    fold = None

    def do_snapshot(self, snapshot):
        if self.fold is None or not self.draw_fold(snapshot, **self.fold):
            Gtk.FlowBox.do_snapshot(self, snapshot)

    def bounds_of(self, widget):
        return widget.compute_bounds(self)[1]

    def draw_child(self, snapshot, child, offset):
        snapshot.save()
        snapshot.translate(Graphene.Point().init(0, offset))
        self.snapshot_child(child, snapshot)
        snapshot.restore()

    def draw_fold(self, snapshot, row, games, icons, progress):
        games = [child for child in games if child.get_parent() is self and child.get_child_visible()]
        if not games or not row.get_child_visible():
            return False
        row_bounds, last_bounds = self.bounds_of(row), self.bounds_of(games[-1])
        top = row_bounds.get_y() + row_bounds.get_height()
        height = last_bounds.get_y() + last_bounds.get_height() - top

        for child in widget_children(self):
            if child.get_child_visible() and child not in games:
                below = self.bounds_of(child).get_y() >= top
                self.draw_child(snapshot, child, height * (progress - 1) if below else 0)

        snapshot.push_clip(Graphene.Rect().init(0, top, self.get_width(), height * progress))
        snapshot.push_opacity(progress)
        # the first game last, so the others come out from under it
        for child in reversed(games):
            self.draw_child(snapshot, child, (self.bounds_of(child).get_y() - top) * (progress - 1))
        snapshot.pop()
        snapshot.pop()

        for small, image in icons:
            start, end = self.bounds_of(small), self.bounds_of(image)
            snapshot.save()
            snapshot.translate(Graphene.Point().init(
                between(start.get_x(), end.get_x(), progress), between(start.get_y(), end.get_y(), progress)))
            size = between(start.get_width(), end.get_width(), progress)
            small.get_paintable().snapshot(snapshot, size, size)
            snapshot.restore()
        return True


class FoldersMixin:
    def setup_folders(self):
        self.folder_names = []
        self.open_folders = set(load_json_file(OPEN_FOLDERS, []))
        self.moving_folder = None
        self._folder_drag = None
        self._folder_refresh_source = None
        self._folder_icons_source = None
        if self.interface_mode != "List":
            return

        add_css_once("folders", """
            entry.flowbox-entry .folder-count,
            entry.flowbox-entry .folder-arrow { opacity: 0.6; }
            .folder-icon {
                background-color: alpha(currentColor, 0.12);
                border-radius: 10px;
            }
            .folder-arrow { transition: transform 220ms ease-out; }
            .folder-arrow.open { transform: rotate(90deg); }
            .folder-arrow.open:dir(rtl) { transform: rotate(-90deg); }
            entry.flowbox-entry.folder-target .game {
                outline: 2px solid @theme_selected_bg_color;
                outline-offset: -2px;
            }
            .folder-drag {
                background-color: @theme_bg_color;
                border: 1px solid alpha(currentColor, 0.2);
                border-radius: 6px;
                padding: 8px;
            }
            .folder-drag label.folder-drag-action { opacity: 0.7; }
        """, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

        for name, param, handler in (
            ("folder-new", None, lambda _name: self.create_folder()),
            ("folder-new-with-game", None, lambda _name: self.create_folder([self.selected()])),
            ("folder-leave", None, lambda _name: self.move_to_folder([self.selected()], None)),
            ("folder-move", "s", lambda name: self.move_to_folder([self.selected()], name)),
            ("folder-toggle", "s", self.toggle_folder),
            ("folder-rename", "s", self.show_folder_rename),
            ("folder-delete", "s", self.confirm_folder_delete),
        ):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new(param) if param else None)
            # the menu has to be gone before a popover or a dialog can take the focus
            action.connect("activate", lambda _action, value, handler=handler: GLib.idle_add(
                lambda: handler(value.get_string() if value else None) and False))
            self.add_action(action)

        # the empty part of the list
        right_click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        right_click.connect("released", self.on_list_background_right_click)
        self.scroll_box.add_controller(right_click)

        self._flowbox_rows = self.flowbox.observe_children()
        self._flowbox_row_count = 0
        self._flowbox_rows.connect("items-changed", self.on_flowbox_rows_changed)

    # sorting moves the rows as well, only a new or removed one changes the folders
    def on_flowbox_rows_changed(self, rows, *_args):
        if rows.get_n_items() != self._flowbox_row_count:
            self._flowbox_row_count = rows.get_n_items()
            self.queue_folder_refresh()
        elif self._folder_icons_source is None:
            self._folder_icons_source = GLib.idle_add(self.refresh_folder_icons)

    def game_children(self):
        return [child for child in widget_children(self.flowbox) if child.game is not None]

    def folder_children(self):
        return [child for child in widget_children(self.flowbox) if getattr(child, "folder", None) is not None]

    def find_folder_child(self, name):
        return next((child for child in self.folder_children() if child.folder == name), None)

    def game_folder(self, game):
        categories = [game.category] if isinstance(game.category, str) else game.category or []
        return next((name for name in categories if name in self.folder_names), None)

    def selected_folder(self):
        selected = self.flowbox.get_selected_children()
        return getattr(selected[0], "folder", None) if selected else None

    # a game just added or edited stays in sight
    def open_folder_of(self, game):
        if self.interface_mode != "List":
            return
        folder = self.game_folder(game)
        if folder is not None and folder not in self.open_folders:
            self.set_folder_open(folder, True)
        self.refresh_folders()

    # a search or a category filter looks through every folder
    def folders_flattened(self):
        return bool(self.entry_search.get_text()) or (
            self.categories_enabled and bool(self.current_category) and self.current_category != _("All"))

    def folder_row_visible(self, child):
        flat = self.folders_flattened()
        if child.game is None:
            return not flat
        folder = self.game_folder(child.game)
        if not flat:
            return folder is None or folder in self.open_folders or folder == self.moving_folder
        search_text = self.entry_search.get_text().lower()
        in_folder_name = bool(search_text) and folder is not None and search_text in folder.lower()
        return self.game_matches_filter(child.game, "" if in_folder_name else search_text)

    def compare_folders(self, child1, child2):
        flat = self.folders_flattened()

        def key(child):
            folder = child.folder if child.game is None else None if flat else self.game_folder(child.game)
            return (folder is None, (folder or "").lower(), folder or "", child.game is not None)

        key1, key2 = key(child1), key(child2)
        return (key1 > key2) - (key1 < key2)

    def add_folder_row(self, name):
        gap = (FOLDER_ICON_SIZE - FOLDER_GAME_SIZE * 2) // 3
        icons = [Gtk.Image(pixel_size=FOLDER_GAME_SIZE) for _index in range(FOLDER_GAMES_SHOWN)]
        grid = Gtk.Grid(row_spacing=gap, column_spacing=gap, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        for index, image in enumerate(icons):
            image.set_size_request(FOLDER_GAME_SIZE, FOLDER_GAME_SIZE)
            grid.attach(image, index % 2, index // 2, 1, 1)
        empty = Gtk.Image(icon_name="folder-symbolic", pixel_size=32)
        icon = Gtk.Overlay(child=empty, valign=Gtk.Align.CENTER)
        icon.add_overlay(grid)
        icon.set_size_request(FOLDER_ICON_SIZE, FOLDER_ICON_SIZE)
        icon.add_css_class("folder-icon")
        icon.add_css_class("game-label")
        label = Gtk.Label(label=name, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, max_width_chars=1)
        label.add_css_class("game-label")
        count = Gtk.Label()
        arrow = Gtk.Image(icon_name="pan-end-symbolic", pixel_size=16)
        for widget, css_class in ((count, "folder-count"), (arrow, "folder-arrow")):
            widget.add_css_class("game-label")
            widget.add_css_class(css_class)

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        for widget in (icon, label, count, arrow):
            for side in ("top", "bottom", "start", "end"):
                getattr(widget, "set_margin_" + side)(10)
            hbox.append(widget)
        count.set_margin_end(0)
        arrow.set_margin_end(20)

        child = Gtk.FlowBoxChild()
        child.game = None
        child.folder = name
        child.count = count
        child.arrow = arrow
        child.icons = icons
        child.icon_keys = None
        child.grid = grid
        child.empty = empty
        child.gamepad_activate = lambda: self.toggle_folder(child.folder)
        child.add_css_class("flowbox-entry")
        child.set_css_name("entry")
        child.set_size_request(300, -1)
        child.set_child(self.new_list_row_overlay(hbox))
        make_descendants_untargetable(child)
        self.flowbox.append(child)

    def sync_folder_rows(self):
        if self.interface_mode != "List":
            return
        self.folder_names = self._get_current_categories()
        rows = {child.folder: child for child in self.folder_children()}
        for name, child in rows.items():
            if name not in self.folder_names:
                if self.context_menu is not None and self.context_menu.get_parent() is child:
                    self.context_menu.unparent()
                self.flowbox.remove(child)
        for name in self.folder_names:
            if name not in rows:
                self.add_folder_row(name)
        self.refresh_folders()

    def queue_folder_refresh(self):
        if self._folder_refresh_source is None:
            self._folder_refresh_source = GLib.idle_add(self.refresh_folders)

    def refresh_folders(self):
        if self._folder_refresh_source is not None:
            GLib.source_remove(self._folder_refresh_source)
            self._folder_refresh_source = None
        flat = self.folders_flattened()
        counts = {}
        for child in self.game_children():
            folder = self.game_folder(child.game)
            counts[folder] = counts.get(folder, 0) + 1
            child.set_margin_start(FOLDER_INDENT if folder is not None and not flat else 0)
        for child in self.folder_children():
            is_open = child.folder in self.open_folders
            child.count.set_label(str(counts.get(child.folder, 0)))
            (child.arrow.add_css_class if is_open else child.arrow.remove_css_class)("open")
            child.grid.set_opacity(OPEN_FOLDER_OPACITY if is_open or child.folder == self.moving_folder else 1)
            child.update_state([Gtk.AccessibleState.EXPANDED], [int(is_open)])
            child.update_property([Gtk.AccessibleProperty.LABEL], [child.folder])
        self.flowbox.invalidate_sort()
        self.flowbox.invalidate_filter()
        self.refresh_folder_icons()
        return False

    def refresh_folder_icons(self):
        if self._folder_icons_source is not None:
            GLib.source_remove(self._folder_icons_source)
            self._folder_icons_source = None
        for child in self.folder_children():
            games = [game_child.game for game_child in self.games_in_folder(child.folder)[:FOLDER_GAMES_SHOWN]]
            keys = [self.icon_texture_key(game, GAME_ICON_SIZE, GAME_ICON_SIZE) for game in games]
            if keys == child.icon_keys:
                continue
            child.icon_keys = keys
            child.empty.set_opacity(0 if keys else 1)
            for index, (image, key) in enumerate(zip_longest(child.icons, keys)):
                if key is None:
                    image.set_from_paintable(None)
                else:
                    self.icon_textures.load(
                        key, lambda texture, child=child, index=index, key=key: self.set_folder_icon(child, index, key, texture))
        return False

    def set_folder_icon(self, child, index, key, texture):
        # the games may have changed while the picture was loading
        if index < len(child.icon_keys) and child.icon_keys[index] == key:
            child.icons[index].set_from_paintable(HiDpiPaintable(texture, FOLDER_GAME_SIZE, FOLDER_GAME_SIZE))

    def games_in_folder(self, name):
        return sorted((child for child in self.game_children() if self.game_folder(child.game) == name),
                      key=lambda child: child.get_index())

    def set_folder_open(self, name, is_open):
        (self.open_folders.add if is_open else self.open_folders.discard)(name)
        save_json_file(sorted(self.open_folders), OPEN_FOLDERS)

    def toggle_folder(self, name):
        if self.moving_folder != name:
            self.finish_fold()
        is_open = name not in self.open_folders
        self.set_folder_open(name, is_open)
        self.start_fold(name, is_open)
        self.focus_folder(name)

    def start_fold(self, name, is_open):
        flowbox = self.flowbox
        self.moving_folder = name
        self.refresh_folders()
        if flowbox.fold is None:
            row, games = self.find_folder_child(name), self.games_in_folder(name)
            icons = [(small, child.image) for small, child in zip(row.icons, games) if small.get_paintable() is not None]
            for _small, image in icons:
                image.set_opacity(0)
            flowbox.fold = {"row": row, "games": games, "icons": icons, "progress": 0 if is_open else 1}
        start, end = flowbox.fold["progress"], 1 if is_open else 0
        scroll_start, scroll_end = self.scroll_after_fold(is_open)

        def step(progress):
            if progress == 1:
                self.finish_fold()
                return
            flowbox.fold["progress"] = between(start, end, progress)
            if scroll_end != scroll_start:
                self.scroll_box.get_vadjustment().set_value(between(scroll_start, scroll_end, progress))
            flowbox.queue_draw()

        animate(flowbox, "fold_tick_id", step, (UNFOLD_MS if is_open else FOLD_MS) * abs(end - start), ease_out_cubic)

    # closing makes the list shorter: scrolled to its end, it would jump once the games are gone
    def scroll_after_fold(self, is_open):
        adjustment, fold = self.scroll_box.get_vadjustment(), self.flowbox.fold
        value = adjustment.get_value()
        if is_open or not fold["games"]:
            return value, value
        row, last = self.flowbox.bounds_of(fold["row"]), self.flowbox.bounds_of(fold["games"][-1])
        height = last.get_y() + last.get_height() - row.get_y() - row.get_height()
        return value, max(0, min(value, adjustment.get_upper() - height - adjustment.get_page_size()))

    def finish_fold(self):
        fold, self.flowbox.fold = self.flowbox.fold, None
        if fold is None:
            return
        cancel_animation(self.flowbox, "fold_tick_id")
        self.moving_folder = None
        for _small, image in fold["icons"]:
            image.set_opacity(1)
        self.refresh_folders()

    def focus_folder(self, name):
        child = self.find_folder_child(name)
        if child is not None:
            self._focus_flowbox_child(child)

    def on_folder_key(self, keyval):
        selected = self.flowbox.get_selected_children()
        name = getattr(selected[0], "folder", None) if selected else None
        if name is None or not selected[0].is_focus():
            return False
        is_open = name in self.open_folders
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space) or keyval == (Gdk.KEY_Left if is_open else Gdk.KEY_Right):
            self.toggle_folder(name)
        elif keyval == Gdk.KEY_F2:
            self.show_folder_rename(name)
        elif keyval == Gdk.KEY_Delete:
            self.confirm_folder_delete(name)
        else:
            return False
        return True

    def move_to_folder(self, games, name):
        data = load_json_file_or_none(GAMES_JSON)
        if data is None:
            return
        gameids = {game.gameid for game in games}
        for item in data:
            if item.get("gameid") in gameids:
                if name is None:
                    item.pop("category", None)
                else:
                    item["category"] = [name]
        save_json_file(data, GAMES_JSON)
        for game in games:
            game.category = [name] if name is not None else None
        self.refresh_folders()

        child = self.find_flowbox_child_for_game(games[0])
        if name is not None and name not in self.open_folders:
            child = self.find_folder_child(name)
        if child is not None:
            self._focus_flowbox_child(child)

    def folder_name_problem(self, name, current=None):
        if name in (_("None"), _("All"), _("Uncategorized")):
            return _("This name is reserved.")
        if any(name.lower() == other.lower() for other in self.folder_names if other != current):
            return _("There is already a folder with this name.")
        return None

    def create_folder(self, games=()):
        name = base = _("New folder")
        number = 2
        while self.folder_name_problem(name):
            name = f"{base} {number}"
            number += 1
        self.set_folder_open(name, True)
        self._save_categories(sorted([*self.folder_names, name], key=str.lower))
        if games:
            self.move_to_folder(games, name)
        self.show_folder_rename(name)

    def rename_folder(self, old_name, name):
        self._update_games_category(old_name, name)
        if old_name in self.open_folders:
            self.set_folder_open(old_name, False)
            self.set_folder_open(name, True)
        names = [name if other == old_name else other for other in self.folder_names]
        self._save_categories(sorted(names, key=str.lower))
        self.focus_folder(name)

    def delete_folder(self, name):
        self._remove_games_category(name)
        self.set_folder_open(name, False)
        self._save_categories([other for other in self.folder_names if other != name])
        self.select_first_child()

    def confirm_folder_delete(self, name):
        if not any(self.game_folder(game) == name for game in self.games):
            self.delete_folder(name)
            return
        show_message_dialog(
            _("Delete the folder %s?") % name,
            _("Its games go back to the list."),
            title=_("Delete"),
            parent=self,
            confirm_label=_("Delete"),
            cancel_label=_("Cancel"),
            callback=lambda confirmed: confirmed and self.delete_folder(name),
        )

    def show_folder_rename(self, name):
        self.focus_folder(name)
        child = self.find_folder_child(name)
        if child is None:
            return
        load_red_entry_css()
        entry = Gtk.Entry(text=name, width_chars=24)
        entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Folder name")])
        problem = Gtk.Label(xalign=0, visible=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(entry)
        box.append(problem)
        popover = Gtk.Popover(child=box, position=Gtk.PositionType.BOTTOM)
        popover.set_parent(child)
        self.apply_popover_background_mode(popover)
        cancelled = [False]

        def new_name():
            return entry.get_text().strip()

        def on_changed(_entry):
            text = self.folder_name_problem(new_name(), current=name)
            problem.set_label(text or "")
            problem.set_visible(text is not None)
            (entry.add_css_class if text else entry.remove_css_class)("entry")

        def on_activate(_entry):
            if not self.folder_name_problem(new_name(), current=name):
                popover.popdown()

        def on_key_pressed(_controller, keyval, _keycode, _state):
            if keyval == Gdk.KEY_Escape:
                cancelled[0] = True
                popover.popdown()
                return True
            return False

        # clicking elsewhere keeps what was typed, like renaming on a phone
        def on_closed(_popover):
            text = new_name()

            def finish():
                popover.unparent()
                if text and text != name and not cancelled[0] and not self.folder_name_problem(text, current=name):
                    self.rename_folder(name, text)
                return False

            GLib.idle_add(finish)

        entry.connect("changed", on_changed)
        entry.connect("activate", on_activate)
        key_controller = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        key_controller.connect("key-pressed", on_key_pressed)
        entry.add_controller(key_controller)
        popover.connect("closed", on_closed)
        if self.gamepad_navigation:
            self.active_popover = popover
        popover.popup()
        entry.grab_focus()

    def folder_item(self, label, action, name):
        item = Gio.MenuItem.new(label, None)
        item.set_action_and_target_value(action, GLib.Variant.new_string(name))
        return item

    def append_folder_items(self, section, game):
        current = self.game_folder(game)
        others = [name for name in self.folder_names if name != current]
        if others:
            menu = Gio.Menu()
            for name in others:
                menu.append_item(self.folder_item(name, "win.folder-move", name))
            new_section = Gio.Menu()
            new_section.append(_("New folder"), "win.folder-new-with-game")
            menu.append_section(None, new_section)
            section.append_submenu(_("Move to folder"), menu)
        else:
            section.append(_("Move to new folder"), "win.folder-new-with-game")
        if current is not None:
            section.append(_("Remove from folder"), "win.folder-leave")

    def show_folder_menu(self, menu, parent, rect):
        if self.context_menu is not None and self.context_menu.get_parent():
            self.context_menu.popdown()
            self.context_menu.unparent()
        self.context_menu = Gtk.PopoverMenu.new_from_model(menu)
        self.context_menu.set_has_arrow(False)
        self.apply_popover_background_mode(self.context_menu)
        self.context_menu.set_parent(parent)
        self.context_menu.set_pointing_to(rect)
        self.context_menu.popup()

    def on_folder_right_click(self, child):
        self._focus_flowbox_child(child)
        name = child.folder
        menu = Gio.Menu()
        menu.append_item(self.folder_item(_("Close") if name in self.open_folders else _("Open"), "win.folder-toggle", name))
        menu.append_item(self.folder_item(_("Rename"), "win.folder-rename", name))
        menu.append_item(self.folder_item(_("Delete"), "win.folder-delete", name))
        self.show_folder_menu(menu, child, self.pointing_rect(0, 0, child.get_width() or 1))

    def on_list_background_right_click(self, _gesture, _n_press, x, y):
        if self.edit_mode_visible() or self.folders_flattened() or self.flowbox_row_at(self.scroll_box, x, y) is not None:
            return
        menu = Gio.Menu()
        menu.append(_("New folder"), "win.folder-new")
        self.show_folder_menu(menu, self.scroll_box, self.pointing_rect(x, y))

    def flowbox_row_at(self, widget, x, y, ignored=None):
        point = widget.compute_point(self.flowbox, Graphene.Point().init(x, y))[1]
        return next((child for child in widget_children(self.flowbox)
                     if child is not ignored and child.get_child_visible()
                     and child.compute_bounds(self.flowbox)[1].contains_point(point)), None)

    def begin_folder_drag(self, drag, child):
        if self.interface_mode != "List" or self.folders_flattened():
            return
        action = Gtk.Label(xalign=0, visible=False)
        action.add_css_class("folder-drag-action")
        self._folder_drag = {"child": child, "row": None, "drop": None, "dropped": False, "action": action, "y": None, "time": None}
        self._folder_drag["tick"] = self.scroll_box.add_tick_callback(self.scroll_folder_drag)
        # the custom order moves the row itself with the pointer
        if self.current_sort_id == "custom":
            return
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        labels.append(Gtk.Label(label=child.game.title, xalign=0))
        labels.append(action)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.add_css_class("folder-drag")
        icon = Gtk.Image(paintable=self.get_game_artwork(child.game, 32, 32), pixel_size=32)
        box.append(icon)
        box.append(labels)
        Gtk.DragIcon.get_for_drag(drag).set_child(box)
        drag.set_hotspot(-12, -12)
        child.set_opacity(0.4)

    # what dropping here would do: a row to light up, the words for it and the move itself
    def folder_drop_at(self, x, y):
        source = self._folder_drag["child"]
        folder = self.game_folder(source.game)
        # in the custom order the dragged row follows the pointer and covers the others
        custom_order = self.current_sort_id == "custom"
        row = self.flowbox_row_at(self.power_overlay, x, y, ignored=source if custom_order else None)
        if row is source:
            return None, None, None
        target = row.folder if row is not None and row.game is None else self.game_folder(row.game) if row is not None else None
        if target is not None:
            if target == folder:
                return None, None, None
            return self.find_folder_child(target), _("Move to %s") % target, lambda: self.move_to_folder([source.game], target)
        if folder is not None:
            return None, _("Remove from %s") % folder, lambda: self.move_to_folder([source.game], None)
        if row is None or custom_order:
            return None, None, None
        return row, _("New folder with %s") % row.game.title, lambda: self.create_folder([source.game, row.game])

    def update_folder_drag(self, x, y):
        drag = self._folder_drag
        row, text, drag["drop"] = self.folder_drop_at(x, y)
        drag["y"] = self.power_overlay.compute_point(self.scroll_box, Graphene.Point().init(x, y))[1].y
        if row is not drag["row"]:
            if drag["row"] is not None:
                drag["row"].remove_css_class("folder-target")
            if row is not None:
                row.add_css_class("folder-target")
            drag["row"] = row
        drag["action"].set_label(text or "")
        drag["action"].set_visible(text is not None)

    def scroll_folder_drag(self, widget, clock):
        drag = self._folder_drag
        now = clock.get_frame_time()
        elapsed = (now - drag["time"]) / 1000000 if drag["time"] else 0
        drag["time"] = now
        y, height = drag["y"], widget.get_height()
        if y is not None:
            depth = min(0, y - SCROLL_EDGE) + max(0, y - (height - SCROLL_EDGE))
            if depth:
                adjustment = widget.get_vadjustment()
                adjustment.set_value(adjustment.get_value() + max(-1, min(1, depth / SCROLL_EDGE)) * SCROLL_SPEED * elapsed)
        return GLib.SOURCE_CONTINUE

    def finish_folder_drag(self):
        drag, self._folder_drag = self._folder_drag, None
        if drag is None:
            return
        self.scroll_box.remove_tick_callback(drag["tick"])
        drag["child"].set_opacity(1)
        if drag["row"] is not None:
            drag["row"].remove_css_class("folder-target")
        if drag["dropped"] and drag["drop"] is not None:
            GLib.idle_add(lambda: drag["drop"]() and False)
