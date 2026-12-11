"""Panel principal de EvaDestroyer para Windows."""

from __future__ import annotations

import tkinter as tk
from math import cos, pi, sin
from time import monotonic

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps, ImageTk


BACKGROUND = "#050505"
FOREGROUND = "#F7F7F7"
RAIL = "#101010"
BORDER = "#3A3A3A"
WARNING = "#FFA598"
LOW_BALANCE = 20
VIOLET = tuple(map(ImageColor.getrgb, ("#6244FF", "#7B23F5", "#9E32F2", "#8E28DE", "#783AF0", "#6C50F8")))
WARM = tuple(map(ImageColor.getrgb, ("#FF4E68", "#FF7252", "#FF996C", "#E84166")))
DESIGN_WIDTH, DESIGN_HEIGHT = 702, 484
PAGE_WIDTH = 622
ART_SCALE = 2


def rounded_panel(size, radius, top, bottom, outline=None) -> Image.Image:
    width, height = size
    x, y = width - 1, height - 1
    panel = Image.new("RGBA", size)
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, x, y), radius, fill=255)
    gradient = ImageOps.colorize(Image.linear_gradient("L"), top, bottom).resize(size)
    panel.paste(gradient, mask=mask)
    if outline:
        ImageDraw.Draw(panel).rounded_rectangle((0, 0, x, y), radius, outline=outline, width=ART_SCALE)
    return panel


def icon(name: str, size: int) -> Image.Image:
    art = Image.new("RGBA", (72, 72))
    draw = ImageDraw.Draw(art)

    def line(points, width=1.65):
        draw.line([(x * 3, y * 3) for x, y in points], fill=FOREGROUND, width=round(width * 3), joint="curve")

    if name == "layers":
        line([(2, 7), (12, 2), (22, 7), (12, 13), (2, 7)])
        line([(2, 12), (12, 18), (22, 12)])
        line([(2, 17), (12, 23), (22, 17)])
    elif name == "bolt":
        draw.polygon([(42, 2), (10, 40), (33, 41), (28, 70), (62, 28), (39, 28)], fill=FOREGROUND)
    elif name == "settings":
        gear = []
        for index in range(48):
            angle = index * pi / 24
            radius = (9, 9, 11, 11, 11, 9)[index % 6]
            gear.append((12 + radius * cos(angle), 12 + radius * sin(angle)))
        line([*gear, gear[0]], 1.5)
        draw.ellipse((27, 27, 45, 45), outline=FOREGROUND, width=5)
    elif name == "home":
        for x, y in ((10, 10), (40, 10), (10, 40), (40, 40)):
            draw.rounded_rectangle((x, y, x + 20, y + 20), 4, outline=FOREGROUND, width=5)
    elif name == "keyboard":
        draw.rounded_rectangle((4, 12, 68, 61), 7, outline=FOREGROUND, width=5)
        for row in (25, 36):
            for x in range(16, 60, 10):
                draw.rounded_rectangle((x, row, x + 4, row + 4), 1, fill=FOREGROUND)
        line([(7, 16), (17, 16)], 1.35)
    elif name == "select":
        for y in (14, 34, 54):
            draw.ellipse((3, y, 16, y + 13), fill=FOREGROUND)
            line([(8, (y + 6) / 3), (22, (y + 6) / 3)], 1.65)
    elif name == "write":
        draw.rounded_rectangle((7, 6, 65, 64), 8, outline=FOREGROUND, width=5)
        for row, end in ((8, 17), (12, 17), (16, 13)):
            line([(7, row), (end, row)], 1.35)
    return art.resize((size, size), Image.Resampling.LANCZOS)


def dashboard_art(skull: Image.Image) -> Image.Image:
    art = Image.new("RGBA", (PAGE_WIDTH * ART_SCALE, DESIGN_HEIGHT * ART_SCALE), BACKGROUND)
    for (x, y, width, height), radius, top, bottom in (
        ((29, 51, 578, 131), 13, "#0B0B0B", "#080808"),
        ((29, 302, 578, 99), 13, "#0C0C0C", "#080808"),
    ):
        panel = rounded_panel((width * ART_SCALE, height * ART_SCALE), radius * ART_SCALE, top, bottom, BORDER)
        art.alpha_composite(panel, (x * ART_SCALE, y * ART_SCALE))

    mask = ImageOps.grayscale(skull)
    bounds = mask.point(lambda value: 255 if value > 35 else 0).getbbox()
    mask = mask.crop(bounds).resize((112 * ART_SCALE, 107 * ART_SCALE), Image.Resampling.LANCZOS)
    watermark = ImageOps.colorize(Image.linear_gradient("L"), "#2D2D2D", "#101010").resize(mask.size)
    art.paste(watermark, (int(524 * ART_SCALE - mask.width / 2), 61 * ART_SCALE), mask)

    for name, x, y, size in (("layers", 57, 63, 23), ("select", 57, 316, 23), ("write", 57, 365, 23)):
        art.alpha_composite(icon(name, size * ART_SCALE), (x * ART_SCALE, y * ART_SCALE))
    draw = ImageDraw.Draw(art)
    draw.line((169 * ART_SCALE, 279 * ART_SCALE, 606 * ART_SCALE, 279 * ART_SCALE), fill="#DEDEDE", width=2)
    draw.line((42 * ART_SCALE, 351 * ART_SCALE, 594 * ART_SCALE, 351 * ART_SCALE), fill="#303030", width=2)
    return art


class DashboardButton(tk.Button):
    def __init__(self, parent, label, glyph, command, kind):
        canvas_color = RAIL if kind == "rail" else BACKGROUND
        super().__init__(
            parent, text=label, command=command, background=canvas_color, activebackground=canvas_color,
            borderwidth=0, highlightthickness=0, relief="flat", overrelief="flat", padx=0, pady=0,
            takefocus=True, cursor="hand2",
        )
        self.label = label
        self.glyph = glyph
        self.kind = kind
        self.hovered = False
        self.selected = False
        self.bind("<Enter>", self.on_hover)
        self.bind("<Leave>", self.on_hover)
        self.bind("<FocusIn>", self.update_image)
        self.bind("<FocusOut>", self.update_image)
        self.bind("<Return>", lambda _event: self.invoke())

    def paint(self, width: int, height: int, scale: float) -> None:
        size = (width * ART_SCALE, height * ART_SCALE)
        appearance = {
            "primary": (("#7D23F7", "#5716D5", None), ("#923BFF", "#6720E9", "#C594FF")),
            "secondary": (("#151515", "#0C0C0C", BORDER), ("#21152C", "#141019", "#A96CFF")),
            "rail": ((RAIL, RAIL, None), ("#281740", "#1D122E", "#8451BF")),
        }
        radius = round(13 * scale * ART_SCALE)
        images = []
        for top, bottom, outline in appearance[self.kind]:
            panel = rounded_panel(size, radius, top, bottom, outline)
            center_y = size[1] // 2
            glyph_size = round((19 if self.kind == "rail" else 24) * scale * ART_SCALE)
            glyph = icon(self.glyph, glyph_size)
            if self.kind == "rail":
                panel.alpha_composite(glyph, ((size[0] - glyph_size) // 2, center_y - glyph_size // 2))
            else:
                font = ImageFont.truetype("segoeuib.ttf", round(17 * scale * ART_SCALE))
                gap = round(12 * scale * ART_SCALE)
                text_width = round(font.getlength(self.label))
                x = (size[0] - glyph_size - gap - text_width) // 2
                panel.alpha_composite(glyph, (x, center_y - glyph_size // 2))
                ImageDraw.Draw(panel).text(
                    (x + glyph_size + gap, center_y), self.label, font=font, fill=FOREGROUND, anchor="lm",
                )
            images.append(ImageTk.PhotoImage(panel.resize((width, height), Image.Resampling.LANCZOS), master=self))
        self.normal_image, self.active_image = images
        self.update_image()

    def on_hover(self, event) -> None:
        self.hovered = event.type == tk.EventType.Enter
        self.update_image()

    def update_image(self, _event=None) -> None:
        if hasattr(self, "normal_image"):
            active = self.selected or self.hovered or self.focus_get() is self
            self.configure(image=self.active_image if active else self.normal_image)


class NavigationRail(tk.Canvas):
    def __init__(self, parent, home, recharge, settings, shortcuts):
        super().__init__(parent, background=BACKGROUND, highlightthickness=0, borderwidth=0, takefocus=False)
        self.surface = self.create_image(0, 0, anchor="nw")
        self.buttons = {}
        for route, y, label, glyph, command in (
            ("home", 33, "Panel principal", "home", home),
            ("recharge", 102, "Recargar consultas", "bolt", recharge),
            ("settings", 170, "Configurar atajos", "settings", settings),
            ("shortcuts", 239, "Ver atajos activos", "keyboard", shortcuts),
        ):
            button = DashboardButton(self, label, glyph, command, "rail")
            item = self.create_window(0, 0, anchor="nw", window=button)
            self.buttons[route] = (button, item, y)
        self.bind("<Configure>", self.layout)

    def layout(self, event) -> None:
        if event.width < 10 or event.height < 50:
            return
        scale = event.height / 322
        size = (event.width, event.height)
        panel = rounded_panel(tuple(value * ART_SCALE for value in size), event.width * ART_SCALE // 2, RAIL, RAIL, BORDER)
        self.panel_image = ImageTk.PhotoImage(panel.resize(size, Image.Resampling.LANCZOS), master=self)
        self.itemconfigure(self.surface, image=self.panel_image)
        width, height = round(36 * scale), round(38 * scale)
        for button, item, y in self.buttons.values():
            button.paint(width, height, scale)
            self.coords(item, (event.width - width) // 2, round(y * scale))
            self.itemconfigure(item, width=width, height=height)

    def select(self, route: str) -> None:
        for name, (button, _, _) in self.buttons.items():
            button.selected = name == route
            button.update_image()


class SlidingPages(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, background=BACKGROUND, borderwidth=0)
        self.current: tk.Widget | None = None
        self.outgoing: tk.Widget | None = None
        self.transition: str | None = None

    def show(self, page: tk.Widget, direction: int) -> None:
        self.finish()
        self.outgoing, self.current = self.current, page
        if self.outgoing is None or not self.winfo_viewable():
            self.finish()
            return
        page.place(relx=direction, relwidth=1, relheight=1)
        tk.Misc.tkraise(page)
        self.slide(monotonic(), direction)

    def slide(self, start: float, direction: int) -> None:
        self.transition = None
        progress = (monotonic() - start) / 0.23
        if progress >= 1:
            self.finish()
            return
        eased = progress * progress * (3 - 2 * progress)
        self.outgoing.place_configure(relx=-direction * eased)
        self.current.place_configure(relx=direction * (1 - eased))
        self.transition = self.after(16, self.slide, start, direction)

    def finish(self) -> None:
        if self.transition is not None:
            self.after_cancel(self.transition)
            self.transition = None
        if self.current is not None:
            self.current.place(relx=0, relwidth=1, relheight=1)
        if self.outgoing is not None:
            self.outgoing.destroy()
            self.outgoing = None

    def destroy(self) -> None:
        self.finish()
        super().destroy()


class Dashboard(tk.Canvas):
    def __init__(self, parent, skull, remaining, shortcuts, recharge_uses, recharge, settings):
        super().__init__(parent, background=BACKGROUND, highlightthickness=0, borderwidth=0, takefocus=False)
        self.art = dashboard_art(skull)
        self.shortcuts = shortcuts
        self.active_shortcuts = None
        self.remaining = remaining
        self.animation = None
        self.scale = 0.0
        self.layout_size = (0, 0)
        self.feedback = ("", "#B6B6B6")
        self.art_item = self.create_image(0, 0, anchor="nw")
        self.balance_item = self.create_image(0, 0, anchor="nw")
        self.shortcut_focus = self.create_rectangle(0, 0, 0, 0, outline="", state="hidden")
        self.shortcut_focus_timer = None
        self.controls = []
        for x, y, width, height, label, glyph, command, kind in (
            (29, 200, 291, 47, f"Recargar +{recharge_uses}", "bolt", recharge, "primary"),
            (337, 200, 270, 47, "Configurar atajos", "settings", settings, "secondary"),
        ):
            button = DashboardButton(self, label, glyph, command, kind)
            item = self.create_window(0, 0, anchor="nw", window=button)
            self.controls.append((item, button, x, y, width, height))
        self.bind("<Configure>", self.layout)
        self.bind("<Map>", self.animate)

    def point(self, x, y) -> tuple[int, int]:
        return round(self.left + x * self.scale), round(self.top + y * self.scale)

    def layout(self, event) -> None:
        size = (event.width, event.height)
        if event.width < 160 or event.height < 160 or size == self.layout_size:
            return
        self.layout_size = size
        self.scale = min(event.width / PAGE_WIDTH, event.height / DESIGN_HEIGHT)
        width, height = round(PAGE_WIDTH * self.scale), round(DESIGN_HEIGHT * self.scale)
        self.left = (event.width - width) / 2
        self.top = (event.height - height) / 2
        self.background_art = ImageTk.PhotoImage(self.art.resize((width, height), Image.Resampling.LANCZOS), master=self)
        self.coords(self.art_item, *self.point(0, 0))
        self.itemconfigure(self.art_item, image=self.background_art)
        self.coords(self.shortcut_focus, *self.point(32, 305), *self.point(604, 398))
        self.delete("headings")
        self.label(94, 75, "Consultas disponibles", 17, "headings")
        self.label(29, 278, "Atajos activos", 18, "headings")
        for item, button, x, y, base_width, base_height in self.controls:
            button_width, button_height = round(base_width * self.scale), round(base_height * self.scale)
            button.paint(button_width, button_height, self.scale)
            self.coords(item, *self.point(x, y))
            self.itemconfigure(item, width=button_width, height=button_height)
        self.set_balance(self.remaining)
        self.draw_shortcuts()
        self.draw_feedback()
        self.animate()

    def label(self, x, y, text, size, tag, *, anchor="w", fill=FOREGROUND, weight="bold") -> None:
        self.create_text(
            *self.point(x, y), text=text, anchor=anchor, fill=fill,
            font=("Segoe UI", -round(size * self.scale), weight), tags=(tag,),
        )

    def set_balance(self, remaining: int) -> None:
        self.remaining = remaining
        if not self.scale:
            return
        balance = str(remaining)
        font_size = min(76, 555 / len(balance))
        font = ImageFont.truetype("segoeuib.ttf", max(1, round(font_size * self.scale)))
        left, _, right, _ = font.getbbox(balance)
        _, top, _, bottom = font.getbbox("0123456789")
        self.mask = Image.new("L", (right - left + 2, bottom - top + 4))
        ImageDraw.Draw(self.mask).text((1 - left, 2 - top), balance, font=font, fill=255)
        self.palette = WARM if remaining <= LOW_BALANCE else VIOLET
        self.coords(self.balance_item, *self.point(78, 105))
        self.draw_balance()
        self.delete("balance_notice")
        if remaining <= LOW_BALANCE:
            self.label(452, 162, "Saldo bajo" if remaining else "Saldo agotado", 12, "balance_notice", anchor="e", fill=WARNING)

    def draw_balance(self) -> None:
        width, height = self.mask.size
        colors = self.palette
        phase = (monotonic() / 5.5 % 1) * len(colors)
        pixels = []
        for x in range(width):
            position = phase + x / width * len(colors) * 0.65
            index = int(position)
            blend = position - index
            start, end = colors[index % len(colors)], colors[(index + 1) % len(colors)]
            pixels.append(tuple(round(a + (b - a) * blend) for a, b in zip(start, end)))
        stripe = Image.new("RGB", (width, 1))
        stripe.putdata(pixels)
        image = stripe.resize((width, height), Image.Resampling.NEAREST)
        image.putalpha(self.mask)
        self.gradient = ImageTk.PhotoImage(image, master=self)
        self.itemconfigure(self.balance_item, image=self.gradient)

    def animate(self, _event=None) -> None:
        if self.animation is None and self.scale and self.winfo_viewable():
            self.draw_balance()
            self.animation = self.after(50, self.next_frame)

    def next_frame(self) -> None:
        self.animation = None
        self.animate()

    def set_shortcuts(self, active_shortcuts) -> None:
        self.active_shortcuts = active_shortcuts
        if self.scale:
            self.draw_shortcuts()

    def draw_shortcuts(self) -> None:
        self.delete("shortcuts")
        self.key_images = []
        for y, (mode, (description, _, _)) in zip((327, 376), self.shortcuts.items()):
            self.label(105, y, description, 16, "shortcuts")
            if self.active_shortcuts is None:
                self.label(593, y, "Buscando…", 12, "shortcuts", anchor="e")
                continue
            key = self.active_shortcuts.get(mode)
            if key is None:
                self.label(593, y, "No disponible", 12, "shortcuts", anchor="e", fill="#BBBBBB")
                continue
            x = 593
            for index, (text, width) in enumerate(((key, 25 if len(key) == 1 else 39), ("Shift", 46), ("Ctrl", 39))):
                key_size = (round(width * self.scale), round(26 * self.scale))
                tile = rounded_panel(
                    tuple(value * ART_SCALE for value in key_size), round(8 * self.scale * ART_SCALE),
                    "#2A2A2A", "#161616", "#383838",
                )
                picture = ImageTk.PhotoImage(tile.resize(key_size, Image.Resampling.LANCZOS), master=self)
                self.key_images.append(picture)
                self.create_image(*self.point(x, y), image=picture, anchor="e", tags=("shortcuts",))
                self.label(x - width / 2, y, text, 13, "shortcuts", anchor="center")
                x -= width
                if index < 2:
                    self.label(x - 12, y, "+", 13, "shortcuts", anchor="center")
                    x -= 24

    def emphasize_shortcuts(self) -> None:
        if self.shortcut_focus_timer is not None:
            self.after_cancel(self.shortcut_focus_timer)
        self.tag_raise(self.shortcut_focus)
        self.pulse_shortcuts(monotonic())

    def pulse_shortcuts(self, start: float) -> None:
        self.shortcut_focus_timer = None
        progress = (monotonic() - start) / 0.8
        if progress >= 1:
            self.itemconfigure(self.shortcut_focus, state="hidden")
            return
        strength = sin(pi * progress)
        color = "#%02x%02x%02x" % tuple(round(value * strength + 15) for value in (125, 70, 197))
        self.itemconfigure(self.shortcut_focus, outline=color, state="normal")
        self.shortcut_focus_timer = self.after(16, self.pulse_shortcuts, start)

    def set_feedback(self, message, color) -> None:
        self.feedback = (message, color)
        if self.scale:
            self.draw_feedback()

    def draw_feedback(self) -> None:
        self.delete("feedback")
        message, color = self.feedback
        self.create_text(
            *self.point(29, 422), text=message, anchor="nw", fill=color, width=round(578 * self.scale),
            font=("Segoe UI", -round(11 * self.scale)), tags=("feedback",),
        )

    def destroy(self) -> None:
        for timer in (self.animation, self.shortcut_focus_timer):
            if timer is not None:
                self.after_cancel(timer)
        super().destroy()
