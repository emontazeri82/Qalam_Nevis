import nh3
import re
import unicodedata
from html.parser import HTMLParser

COLOR_PATTERN = re.compile(
    r"^(?:#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?|rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\))$"
)
from html import escape 
from urllib.parse import urlsplit

def sanitize_article_html(body: str) -> str:
    parser = ColorHTMLParser()
    parser.feed(body)
    parser.close()
    processed_html = parser.get_html()

    return nh3.clean(
        processed_html,
        tags={
            "p", "div", "br",
            "h2", "h3",
            "strong", "b",
            "em", "i",
            "u", "s", "strike",
            "ul", "ol", "li",
            "blockquote",
            "a", "span",
        },
        attributes={
            "a": {"href", "title", "target", "rel"},
            "p": {"dir"},
            "div": {"dir"},
            "h2": {"dir"},
            "h3": {"dir"},
            "blockquote": {"dir"},
            "li": {"dir"},
            "span": {"dir", "data-text-color"},
        },
        url_schemes={"http", "https", "mailto"},
        link_rel=None,
    )
def is_safe_color(value: str) -> bool:
    value = value.strip()

    if not COLOR_PATTERN.fullmatch(value):
        return False
    elif value.startswith("#"):
        return True
    numbers = re.findall(r"\d+", value)
    return all(0 <= int(number) <= 255 for number in numbers) 

def extract_text_color(style: str) -> str | None:
    declarations = style.split(";")   
    for declaration in declarations:
        property_name, separator, property_value = declaration.partition(":")
        property_name = property_name.strip().lower()
        if property_name == "color" and is_safe_color(property_value.strip()):
            return property_value.strip()
    return None
class ColorHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.result: list[str] = []

    
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        color = None
        existing_color = None
        font_color = None
        opens_new_tab = False

        safe_attrs: list[str] = []
        allowed_attrs = {
            "a": {"href", "title", "target", "rel"},
            "p": {"dir"},
            "div": {"dir"},
            "h2": {"dir"},
            "h3": {"dir"},
            "blockquote": {"dir"},
            "li": {"dir"},
            "span": {"dir", "data-text-color"},
        }

        for name, value in attrs:
            if value is None:
                continue

            if tag == "font" and name == "color":
                if is_safe_color(value):
                    font_color = value.strip()
                continue

            if name == "style":
                color = extract_text_color(value)
                continue

            if name not in allowed_attrs.get(tag, set()):
                continue

            if name == "dir":
                if value.strip().lower() not in {"rtl", "ltr", "auto"}:
                    continue

            if name == "href":
                try:
                    parsed_url = urlsplit(value.strip())
                    scheme = parsed_url.scheme.lower()
                except ValueError:
                    continue

                if scheme not in {"http", "https", "mailto"}:
                    continue

                if scheme in {"http", "https"} and not parsed_url.hostname:
                    continue

            if name == "target":
                if value.strip().lower() not in {"_self", "_blank"}:
                    continue

                if value.strip().lower() == "_blank":
                    opens_new_tab = True

            if name == "rel":
                rel_values = value.lower().split()
                if not rel_values or not all(
                    item in {"noopener", "noreferrer"}
                    for item in rel_values
                ):
                    continue

            if name == "data-text-color":
                if is_safe_color(value):
                    existing_color = value.strip()
                continue

            escaped_value = escape(value, quote=True)
            safe_attrs.append(f'{name}="{escaped_value}"')

        if tag == "font":
            tag = "span"
            if font_color is not None:
                safe_attrs.append(
                    f'data-text-color="{escape(font_color, quote=True)}"'
                )

        elif tag == "span":
            final_color = color if color is not None else existing_color

            if final_color is not None:
                safe_attrs.append(
                    f'data-text-color="{escape(final_color, quote=True)}"'
                )

        if tag == "a" and opens_new_tab:
            safe_attrs = [
                attr for attr in safe_attrs
                if not attr.startswith('rel="')
            ]
            safe_attrs.append('rel="noopener noreferrer"')

        attributes_string = " ".join(safe_attrs)

        if attributes_string:
            self.result.append(f"<{tag} {attributes_string}>")
        else:
            self.result.append(f"<{tag}>")



    def handle_endtag(self, tag: str) -> None:
        if tag == "font":
            tag = "span"
        self.result.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        self.result.append(escape(data))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def get_html(self) -> str:
        return "".join(self.result)
    
class TextHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        
        self.parts.append(data)
    def get_text(self) -> str:
        return "".join(self.parts)
def extract_plain_text(body: str) -> str:
    parser = TextHTMLParser()
    parser.feed(body)
    parser.close()
    return parser.get_text()

def has_meaningful_content(body: str) -> bool:
    sanitize_body: str = sanitize_article_html(body)
    plain_text: str = extract_plain_text(sanitize_body)
    return any(
        not character.isspace()
        and not unicodedata.category(character).startswith("C")
        for character in plain_text
    )