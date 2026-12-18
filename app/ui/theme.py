"""Единая тема по спецификации Figma; размеры задаются в координатах Tk."""

import tkinter as tk
from tkinter import font, ttk

COLORS = {
    "background": "#F4F6F4",
    "surface": "#FFFFFF",
    "text": "#203331",
    "secondary": "#697773",
    "primary": "#2F6C61",
    "border": "#DCE3DF",
    # Дополнительные оттенки подобраны по виду макета.
    "selected": "#E7F0ED",
    "hover": "#285D54",
    "error": "#A33E42",
    "error_background": "#FCEDEE",
    "disabled": "#9AB8B0",
}
SPACE = 12
PADDING = 36
SIDEBAR_WIDTH = 238


def apply_theme(root: tk.Tk) -> dict[str, font.Font]:
    """Сохранить масштаб Tk/Retina и подобрать установленные шрифты без загрузок."""
    families = set(font.families(root))
    interface = (
        "Inter"
        if "Inter" in families
        else "Helvetica Neue"
        if "Helvetica Neue" in families
        else "Arial"
    )
    mono = (
        "JetBrains Mono"
        if "JetBrains Mono" in families
        else font.nametofont("TkFixedFont").actual("family")
    )
    fonts = {
        "body": font.Font(root, family=interface, size=-13),
        "small": font.Font(root, family=interface, size=-12),
        "heading": font.Font(root, family=interface, size=-28, weight="bold"),
        "section": font.Font(root, family=interface, size=-17, weight="bold"),
        "card_title": font.Font(root, family=interface, size=-15, weight="bold"),
        "brand": font.Font(root, family=interface, size=-22, weight="bold"),
        "mono": font.Font(root, family=mono, size=-14),
        "login_heading": font.Font(root, family=interface, size=-24, weight="bold"),
        "kicker": font.Font(root, family=interface, size=-11, weight="bold"),
    }
    root.configure(background=COLORS["background"])
    font.nametofont("TkDefaultFont").configure(family=interface, size=-13)
    for widget in ("Text", "Listbox", "Menu"):
        root.option_add(f"*{widget}.font", fonts["body"])
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        ".",
        font=fonts["body"],
        background=COLORS["background"],
        foreground=COLORS["text"],
        insertontime=600,
        insertofftime=300,
    )
    style.configure("TFrame", background=COLORS["background"])
    style.configure("CardBody.TFrame", background=COLORS["surface"])
    style.configure(
        "Card.TFrame",
        background=COLORS["surface"],
        borderwidth=1,
        relief="solid",
        bordercolor=COLORS["border"],
    )
    for name in ("TLabel", "Heading.TLabel", "Muted.TLabel", "Section.TLabel"):
        style.configure(name, background=COLORS["background"])
    style.configure("Heading.TLabel", font=fonts["heading"])
    style.configure("Section.TLabel", font=fonts["section"])
    style.configure("Muted.TLabel", foreground=COLORS["secondary"], font=fonts["small"])
    style.configure("Card.TLabel", background=COLORS["surface"])
    style.configure(
        "Login.TEntry",
        padding=0,
        borderwidth=0,
        relief="flat",
        fieldbackground=COLORS["surface"],
        foreground=COLORS["text"],
        insertcolor=COLORS["primary"],
        insertwidth=2,
    )
    style.layout(
        "Login.TEntry",
        [
            (
                "Entry.padding",
                {
                    "sticky": "nswe",
                    "children": [("Entry.textarea", {"sticky": "nswe"})],
                },
            )
        ],
    )
    style.configure(
        "LoginPlaceholder.TLabel",
        background=COLORS["surface"],
        foreground=COLORS["secondary"],
    )
    style.configure(
        "LoginError.TLabel",
        background=COLORS["surface"],
        foreground=COLORS["error"],
        font=fonts["small"],
    )
    style.configure(
        "LoginLink.TButton",
        background=COLORS["surface"],
        foreground=COLORS["primary"],
        borderwidth=0,
        padding=0,
        relief="flat",
        focusthickness=0,
    )
    style.map(
        "LoginLink.TButton",
        background=[("active", COLORS["surface"]), ("pressed", COLORS["surface"])],
    )
    style.configure(
        "LoginPrimary.TButton",
        background=COLORS["primary"],
        foreground="white",
        borderwidth=0,
        padding=(8, 6),
        relief="flat",
        focusthickness=1,
    )
    style.map(
        "LoginPrimary.TButton",
        background=[
            ("disabled", COLORS["primary"]),
            ("active", COLORS["primary"]),
            ("pressed", COLORS["primary"]),
        ],
        foreground=[("disabled", "white")],
    )
    style.configure(
        "LoginHeading.TLabel", background=COLORS["surface"], font=fonts["heading"]
    )
    style.configure(
        "Kicker.TLabel",
        background=COLORS["surface"],
        foreground=COLORS["primary"],
        font=fonts["small"],
    )
    style.configure(
        "LoginHint.TLabel",
        background=COLORS["surface"],
        foreground=COLORS["secondary"],
        font=fonts["small"],
    )
    style.configure(
        "CardTitle.TLabel", background=COLORS["surface"], font=fonts["section"]
    )
    style.configure(
        "TButton",
        padding=(16, 10),
        background=COLORS["surface"],
        bordercolor=COLORS["border"],
        focusthickness=2,
        focuscolor=COLORS["primary"],
    )
    style.map(
        "TButton",
        background=[("active", COLORS["selected"])],
        foreground=[("disabled", COLORS["secondary"])],
    )
    style.configure("Primary.TButton", background=COLORS["primary"], foreground="white")
    style.configure(
        "Nav.TButton",
        background=COLORS["text"],
        foreground="white",
        anchor="w",
        padding=(12, 12),
        borderwidth=0,
        focuscolor="white",
    )
    style.map(
        "Nav.TButton",
        background=[("active", COLORS["hover"])],
        foreground=[("!disabled", "white")],
    )
    style.configure(
        "ActiveNav.TButton",
        background=COLORS["selected"],
        foreground=COLORS["text"],
        anchor="w",
        padding=(12, 12),
        borderwidth=0,
        focuscolor=COLORS["primary"],
    )
    style.map(
        "ActiveNav.TButton",
        background=[("active", COLORS["selected"])],
        foreground=[("!disabled", COLORS["text"])],
    )
    style.map(
        "Primary.TButton",
        background=[("disabled", COLORS["disabled"]), ("active", COLORS["hover"])],
        foreground=[("disabled", "white"), ("!disabled", "white")],
    )
    for name in ("TEntry", "TCombobox"):
        style.configure(
            name,
            padding=(10, 9),
            fieldbackground=COLORS["surface"],
            bordercolor=COLORS["border"],
            lightcolor=COLORS["border"],
            darkcolor=COLORS["border"],
        )
        style.map(
            name,
            bordercolor=[("invalid", COLORS["error"]), ("focus", COLORS["primary"])],
            fieldbackground=[
                ("readonly", COLORS["surface"]),
                ("disabled", COLORS["background"]),
            ],
        )
    style.configure(
        "Treeview",
        background=COLORS["surface"],
        fieldbackground=COLORS["surface"],
        rowheight=44,
        bordercolor=COLORS["border"],
        borderwidth=1,
    )
    style.configure(
        "Treeview.Heading",
        background=COLORS["selected"],
        foreground=COLORS["secondary"],
        font=fonts["small"],
        padding=(10, 12),
    )
    style.map(
        "Treeview",
        background=[("selected", COLORS["selected"])],
        foreground=[("selected", COLORS["text"])],
    )
    style.configure("TNotebook", borderwidth=0)
    style.configure("TNotebook.Tab", padding=(20, 10), background=COLORS["surface"])
    style.map("TNotebook.Tab", background=[("selected", COLORS["selected"])])
    style.configure("LoginHeading.TLabel", font=fonts["login_heading"])
    style.configure("CardTitle.TLabel", font=fonts["card_title"])
    style.configure("Kicker.TLabel", font=fonts["kicker"])
    style.configure(
        "PageKicker.TLabel", font=fonts["kicker"], foreground=COLORS["primary"]
    )
    style.configure(
        "SearchPlaceholder.TLabel",
        background=COLORS["surface"],
        foreground=COLORS["secondary"],
        font=fonts["body"],
    )
    style.configure("Card.TLabel", foreground=COLORS["secondary"], font=fonts["small"])
    style.configure(
        "CardBodyText.TLabel",
        background=COLORS["surface"],
        foreground=COLORS["text"],
        font=fonts["body"],
    )
    style.configure(
        "Treeview", rowheight=48, font=fonts["body"], relief="flat", borderwidth=0
    )
    style.configure(
        "Treeview.Heading",
        relief="flat",
        borderwidth=0,
        font=fonts["small"],
        padding=(10, 12),
    )
    style.map("Treeview.Heading", background=[("active", COLORS["selected"])])
    style.configure(
        "TScrollbar",
        gripcount=0,
        borderwidth=0,
        arrowsize=11,
        troughcolor=COLORS["background"],
        background=COLORS["border"],
        relief="flat",
    )
    style.configure("TCheckbutton", background=COLORS["surface"])
    style.configure(
        "Format.TRadiobutton", background=COLORS["surface"], padding=(12, 8)
    )
    style.map(
        "Format.TRadiobutton",
        background=[("selected", COLORS["selected"])],
        foreground=[("selected", COLORS["primary"])],
    )
    _rounded_controls(root, style)
    for name in ("Card.TButton", "Card.Primary.TButton"):
        style.configure(name, background=COLORS["surface"])
        style.map(
            name,
            background=[
                ("!disabled", COLORS["surface"]),
                ("disabled", COLORS["surface"]),
            ],
        )
    style.configure(
        "Login.TEntry", background=COLORS["surface"], fieldbackground=COLORS["surface"]
    )
    style.layout("Link.TButton", [("Button.label", {"sticky": "nsew"})])
    style.configure(
        "Link.TButton",
        background=COLORS["surface"],
        foreground=COLORS["primary"],
        padding=(0, 4),
        font=fonts["small"],
    )
    style.map(
        "Link.TButton",
        background=[("active", COLORS["surface"])],
        foreground=[("active", COLORS["hover"])],
    )
    style.layout("TNotebook", [])
    style.configure("TNotebook", borderwidth=0, tabmargins=(0, 0, 0, 12))
    style.layout(
        "TNotebook.Tab",
        [
            (
                "Format.rounded",
                {
                    "sticky": "nsew",
                    "children": [
                        (
                            "Notebook.padding",
                            {
                                "sticky": "nsew",
                                "children": [("Notebook.label", {"sticky": "nsew"})],
                            },
                        )
                    ],
                },
            )
        ],
    )
    style.configure(
        "TNotebook.Tab",
        padding=(20, 6),
        font=fonts["small"],
        background=COLORS["background"],
    )
    style.layout("LoginPrimary.TButton", style.layout("Primary.TButton"))
    style.configure("LoginPrimary.TButton", padding=(8, 6), font=fonts["body"])
    style.layout("LoginLink.TButton", [("Button.label", {"sticky": "nsew"})])
    style.configure("LoginLink.TButton", padding=0, font=fonts["small"])
    style.map("Login.TEntry", fieldbackground=[("!disabled", COLORS["surface"])])
    style.layout(
        "Calendar.Day.TButton",
        [
            (
                "Button.padding",
                {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]},
            )
        ],
    )
    for name in ("Calendar.Day.TButton", "Calendar.Today.TButton"):
        style.configure(
            name,
            background=COLORS["surface"],
            foreground=COLORS["text"],
            width=3,
            padding=(0, 9),
            anchor="center",
            font=fonts["body"],
        )
        style.map(
            name,
            background=[("active", COLORS["selected"]), ("!active", COLORS["surface"])],
            foreground=[("disabled", COLORS["disabled"])],
        )
    style.configure(
        "Calendar.Today.TButton", foreground=COLORS["primary"], font=fonts["kicker"]
    )
    style.layout("Calendar.Today.TButton", style.layout("Calendar.Day.TButton"))
    style.layout("Calendar.Selected.TButton", style.layout("Primary.TButton"))
    style.configure(
        "Calendar.Selected.TButton",
        background=COLORS["surface"],
        foreground="white",
        width=3,
        padding=(0, 1),
    )
    style.map(
        "Calendar.Selected.TButton", background=[("!disabled", COLORS["surface"])]
    )
    style.layout("Calendar.Nav.TButton", style.layout("TButton"))
    style.configure(
        "Calendar.Nav.TButton",
        width=2,
        padding=(0, 3),
        background=COLORS["surface"],
        foreground=COLORS["primary"],
    )
    style.map(
        "Calendar.Nav.TButton",
        background=[("!disabled", COLORS["surface"])],
        foreground=[("disabled", COLORS["disabled"]), ("!disabled", COLORS["primary"])],
    )
    style.configure(
        "Calendar.Trigger.TButton",
        width=4,
        padding=(4, 5),
        background=COLORS["surface"],
        foreground=COLORS["primary"],
    )
    style.map("Calendar.Trigger.TButton", background=[("!disabled", COLORS["surface"])])
    style.configure(
        "Calendar.Weekday.TLabel",
        background=COLORS["surface"],
        foreground=COLORS["secondary"],
        font=fonts["small"],
    )
    return fonts


def _rounded_controls(root, style):
    """Nine-slice images preserve native ttk focus, states and keyboard input."""
    import math

    root._theme_images = []

    def tile(fill, border, radius=7):
        # ttk мостит середину изображения без масштабирования. На macOS плитка
        # 2×2 требовала тысяч операций на кнопку. Углы остаются того же радиуса.
        edge = radius + 1
        width, height = 2 * edge + 128, 2 * edge + 32
        picture = tk.PhotoImage(master=root, width=width, height=height)
        picture.put(border, to=(0, radius, width, height - radius))
        picture.put(fill, to=(1, radius, width - 1, height - radius))
        for y in range(radius):
            dy = radius - y
            outer = radius - math.isqrt(radius**2 - dy**2)
            for row in (y, height - 1 - y):
                picture.put(border, to=(outer, row, width - outer, row + 1))
                if y:
                    inner = radius - math.isqrt((radius - 1) ** 2 - dy**2)
                    picture.put(fill, to=(inner, row, width - inner, row + 1))
        root._theme_images.append(picture)
        return picture

    for name, fill, edge, hover, foreground in (
        ("TButton", "surface", "border", "selected", "text"),
        ("Primary.TButton", "primary", "primary", "hover", "surface"),
        ("Nav.TButton", "text", "text", "hover", "surface"),
        ("ActiveNav.TButton", "selected", "selected", "selected", "text"),
    ):
        normal = tile(COLORS[fill], COLORS[edge])
        active = tile(COLORS[hover], COLORS[hover])
        disabled = tile(
            COLORS["disabled"] if fill == "primary" else COLORS[fill], COLORS[edge]
        )
        focus = tile(
            COLORS[fill], COLORS["primary"] if fill != "primary" else COLORS["text"]
        )
        element = name + ".rounded"
        style.element_create(
            element,
            "image",
            normal,
            ("disabled", disabled),
            ("pressed", active),
            ("active", active),
            ("focus", focus),
            border=8,
            width=18,
            height=18,
            sticky="nsew",
        )
        style.layout(
            name,
            [
                (
                    element,
                    {
                        "sticky": "nsew",
                        "children": [
                            (
                                "Button.padding",
                                {
                                    "sticky": "nsew",
                                    "children": [("Button.label", {"sticky": "nsew"})],
                                },
                            )
                        ],
                    },
                )
            ],
        )
        style.configure(
            name,
            background=COLORS["text"] if "Nav" in name else COLORS["background"],
            foreground=COLORS[foreground],
            font=style.lookup(".", "font"),
            padding=(12, 5),
            borderwidth=0,
            anchor="w" if "Nav" in name else "center",
        )
        backdrop = COLORS["text"] if "Nav" in name else COLORS["background"]
        style.map(name, background=[("!disabled", backdrop), ("disabled", backdrop)])
    style.element_create(
        "Format.rounded",
        "image",
        tile(COLORS["surface"], COLORS["border"], 6),
        ("selected", tile(COLORS["selected"], COLORS["selected"], 6)),
        border=7,
        width=16,
        height=16,
        sticky="nsew",
    )
    style.layout(
        "Format.TRadiobutton",
        [
            (
                "Format.rounded",
                {
                    "sticky": "nsew",
                    "children": [
                        (
                            "Radiobutton.padding",
                            {
                                "sticky": "nsew",
                                "children": [("Radiobutton.label", {"sticky": "nsew"})],
                            },
                        )
                    ],
                },
            )
        ],
    )
    style.configure(
        "Format.TRadiobutton", padding=(16, 2), background=COLORS["surface"]
    )
    arrow = tk.PhotoImage(master=root, width=16, height=10)
    for y in range(4):
        arrow.put(COLORS["secondary"], to=(4 + y, 3 + y, 12 - y, 4 + y))
    root._theme_images.append(arrow)
    style.element_create("Rounded.downarrow", "image", arrow)
    normal = tile(COLORS["surface"], COLORS["border"], 6)
    focus = tile(COLORS["surface"], COLORS["primary"], 6)
    invalid = tile(COLORS["surface"], COLORS["error"], 6)
    readonly = tile(COLORS["background"], COLORS["border"], 6)
    style.element_create(
        "Rounded.field",
        "image",
        normal,
        ("invalid", invalid),
        ("focus", focus),
        ("readonly", readonly),
        border=7,
        width=16,
        height=16,
        sticky="nsew",
    )
    style.layout(
        "TEntry",
        [
            (
                "Rounded.field",
                {
                    "sticky": "nsew",
                    "children": [
                        (
                            "Entry.padding",
                            {
                                "sticky": "nsew",
                                "children": [("Entry.textarea", {"sticky": "nsew"})],
                            },
                        )
                    ],
                },
            )
        ],
    )
    style.layout(
        "TCombobox",
        [
            (
                "Rounded.field",
                {
                    "sticky": "nsew",
                    "children": [
                        ("Rounded.downarrow", {"side": "right", "sticky": "e"}),
                        (
                            "Combobox.padding",
                            {
                                "sticky": "nsew",
                                "children": [("Combobox.textarea", {"sticky": "nsew"})],
                            },
                        ),
                    ],
                },
            )
        ],
    )
    style.configure("TEntry", padding=(10, 6), background=COLORS["surface"])
    style.configure(
        "TCombobox", padding=(10, 6), arrowsize=12, background=COLORS["surface"]
    )
    # Keep ttk's native dragging, paging and wheel bindings, with a quiet pill thumb.
    for direction in ("Vertical", "Horizontal"):
        vertical = direction == "Vertical"
        trough = f"Modern.{direction}.Scrollbar.trough"
        thumb = f"Modern.{direction}.Scrollbar.thumb"
        style.element_create(
            trough,
            "image",
            tile(COLORS["background"], COLORS["background"], 3),
            border=4,
            width=10,
            height=10,
            sticky="nsew",
        )
        style.element_create(
            thumb,
            "image",
            tile("#B6C7C0", "#B6C7C0", 3),
            ("pressed", tile(COLORS["primary"], COLORS["primary"], 3)),
            ("active", tile(COLORS["secondary"], COLORS["secondary"], 3)),
            width=10 if vertical else 28,
            height=28 if vertical else 10,
            border=4,
            sticky="nsew",
        )
        style.layout(
            f"{direction}.TScrollbar",
            [
                (
                    trough,
                    {
                        "sticky": "ns" if vertical else "ew",
                        "children": [
                            (thumb, {"expand": True, "sticky": "nsew"}),
                        ],
                    },
                )
            ],
        )
        style.configure(f"{direction}.TScrollbar", borderwidth=0, arrowsize=10)
