"""The fixed list of roles the core knows. Each backend maps its system's names onto these."""

from enum import StrEnum


class Role(StrEnum):
    WINDOW = "window"
    WEB = "web"  # web content: kept whole, never pruned by position
    GROUP = "group"
    LIST = "list"
    ROW = "row"
    CELL = "cell"
    BUTTON = "button"
    CHECKBOX = "checkbox"
    RADIO = "radio"
    TAB = "tab"
    POPUP = "popup"
    DISCLOSURE = "disclosure"
    MENU = "menu"  # an open menu: a pop-up's, a context menu's
    MENU_ITEM = "menu_item"
    LINK = "link"
    HEADING = "heading"
    TEXT = "text"
    FIELD = "field"  # a secure one carries the "secure" state
    SLIDER = "slider"
    IMAGE = "image"
    OTHER = "other"
