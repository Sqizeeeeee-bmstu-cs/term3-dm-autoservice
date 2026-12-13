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
PADDING = 32
SIDEBAR_WIDTH = 240


def apply_theme(root: tk.Tk) -> dict[str, font.Font]:
    """Сохранить масштаб Tk/Retina и подобрать установленные шрифты без загрузок."""
    families = set(font.families(root))
    interface = (
        "Inter"
        if "Inter" in families
        else font.nametofont("TkDefaultFont").actual("family")
    )
    mono = (
        "JetBrains Mono"
        if "JetBrains Mono" in families
        else font.nametofont("TkFixedFont").actual("family")
    )
    fonts = {
        "body": font.Font(root, family=interface, size=-14),
        "small": font.Font(root, family=interface, size=-12),
        "heading": font.Font(root, family=interface, size=-28, weight="bold"),
        "section": font.Font(root, family=interface, size=-17, weight="bold"),
        "brand": font.Font(root, family=interface, size=-22, weight="bold"),
        "mono": font.Font(root, family=mono, size=-14),
    }
    root.configure(background=COLORS["background"])
    root.option_add("*Font", fonts["body"])
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        ".",
        font=fonts["body"],
        background=COLORS["background"],
        foreground=COLORS["text"],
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
    return fonts
