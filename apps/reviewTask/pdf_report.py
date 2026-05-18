from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont


class _ProfessionalPdfBuilder:
    PAGE_WIDTH = 1240
    PAGE_HEIGHT = 1754
    MARGIN_X = 70
    MARGIN_TOP = 70
    MARGIN_BOTTOM = 72

    COLOR_BG = (255, 255, 255)
    COLOR_PRIMARY = (11, 60, 93)
    COLOR_PRIMARY_DARK = (8, 38, 58)
    COLOR_TEXT = (17, 24, 39)
    COLOR_MUTED = (107, 114, 128)
    COLOR_BORDER = (229, 231, 235)
    COLOR_PANEL = (243, 244, 246)

    def __init__(self, payload: dict):
        self.payload = payload
        self.pages: list[Image.Image] = []
        self.draw: ImageDraw.ImageDraw | None = None
        self.current_page: Image.Image | None = None
        self.y = self.MARGIN_TOP
        self._font_cache: dict[tuple[int, bool], ImageFont.ImageFont] = {}

        self.font_h1 = self._load_font(42, bold=True)
        self.font_h2 = self._load_font(26, bold=True)
        self.font_h3 = self._load_font(20, bold=True)
        self.font_body = self._load_font(17, bold=False)
        self.font_body_bold = self._load_font(17, bold=True)
        self.font_caption = self._load_font(13, bold=False)

    def build(self) -> bytes:
        self._new_page(cover=True)
        self._draw_summary_cards()

        self._add_section("Informacion del proyecto", self.payload.get("project_meta", []))
        self._add_section("Indicadores de productividad", self.payload.get("kpi_lines", []))
        self._add_section("Estado de revision por tarea", self.payload.get("review_lines", []))
        self._add_section("Historial de revisiones", self.payload.get("history_lines", []))
        self._add_section("Evidencias y archivos", self.payload.get("evidence_lines", []))
        self._add_section("Linea de tiempo de cambios", self.payload.get("timeline_lines", []))

        self._draw_footers()

        buffer = BytesIO()
        first_page = self.pages[0]
        other_pages = self.pages[1:]
        first_page.save(
            buffer,
            format="PDF",
            save_all=True,
            append_images=other_pages,
            resolution=150.0,
        )
        return buffer.getvalue()

    def _load_font(self, size: int, bold: bool) -> ImageFont.ImageFont:
        cache_key = (size, bold)
        if cache_key in self._font_cache:
            return self._font_cache[cache_key]

        font_candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]

        for path in font_candidates:
            if Path(path).exists():
                font = ImageFont.truetype(path, size=size)
                self._font_cache[cache_key] = font
                return font

        fallback_font = ImageFont.load_default()
        self._font_cache[cache_key] = fallback_font
        return fallback_font

    def _new_page(self, cover: bool = False) -> None:
        self.current_page = Image.new("RGB", (self.PAGE_WIDTH, self.PAGE_HEIGHT), self.COLOR_BG)
        self.pages.append(self.current_page)
        self.draw = ImageDraw.Draw(self.current_page)
        self.y = self.MARGIN_TOP

        if cover:
            self._draw_cover_header()
        else:
            self._draw_page_header()

    def _draw_cover_header(self) -> None:
        assert self.draw is not None

        self.draw.rectangle((0, 0, self.PAGE_WIDTH, 230), fill=self.COLOR_PRIMARY)
        self.draw.rectangle((0, 230, self.PAGE_WIDTH, 236), fill=self.COLOR_PRIMARY_DARK)

        project_name = self.payload.get("project_name", "Proyecto")
        project_code = self.payload.get("project_code", "Sin codigo")
        generated_at = self.payload.get("generated_at", "")
        approval_status = self.payload.get("approval_status", "Pendiente")

        self.draw.text(
            (self.MARGIN_X, 44),
            "Informe profesional de evaluacion",
            fill=(255, 255, 255),
            font=self.font_h3,
        )
        self.draw.text(
            (self.MARGIN_X, 86),
            project_name,
            fill=(255, 255, 255),
            font=self.font_h1,
        )
        self.draw.text(
            (self.MARGIN_X, 146),
            f"Codigo: {project_code}  |  Generado: {generated_at}",
            fill=(219, 234, 254),
            font=self.font_body,
        )

        badge_w = 300
        badge_h = 44
        badge_x = self.PAGE_WIDTH - self.MARGIN_X - badge_w
        badge_y = 150
        self.draw.rounded_rectangle(
            (badge_x, badge_y, badge_x + badge_w, badge_y + badge_h),
            radius=16,
            fill=(255, 255, 255),
        )
        self.draw.text(
            (badge_x + 16, badge_y + 10),
            f"Estado: {approval_status}",
            fill=self.COLOR_PRIMARY,
            font=self.font_body_bold,
        )

        self.y = 276

    def _draw_page_header(self) -> None:
        assert self.draw is not None

        project_name = self.payload.get("project_name", "Proyecto")
        generated_at = self.payload.get("generated_at", "")

        self.draw.rectangle((0, 0, self.PAGE_WIDTH, 58), fill=self.COLOR_PRIMARY)
        self.draw.text((self.MARGIN_X, 18), project_name, fill=(255, 255, 255), font=self.font_caption)
        right_text = f"Generado: {generated_at}"
        text_w = self._text_width(self.draw, right_text, self.font_caption)
        self.draw.text(
            (self.PAGE_WIDTH - self.MARGIN_X - text_w, 18),
            right_text,
            fill=(219, 234, 254),
            font=self.font_caption,
        )
        self.y = 84

    def _draw_summary_cards(self) -> None:
        assert self.draw is not None

        cards = self.payload.get("summary_cards", [])
        if not cards:
            return

        visible_cards = cards[:4]
        gap = 18
        total_gap = gap * (len(visible_cards) - 1)
        card_width = int((self.PAGE_WIDTH - (self.MARGIN_X * 2) - total_gap) / len(visible_cards))
        card_height = 130

        x = self.MARGIN_X
        for card in visible_cards:
            color = self._hex_to_rgb(card.get("color", "#0B3C5D"))
            label = card.get("label", "")
            value = str(card.get("value", "0"))

            self.draw.rounded_rectangle(
                (x, self.y, x + card_width, self.y + card_height),
                radius=18,
                fill=(255, 255, 255),
                outline=self.COLOR_BORDER,
                width=2,
            )
            self.draw.rectangle((x, self.y, x + card_width, self.y + 10), fill=color)

            self.draw.text((x + 16, self.y + 26), label, fill=self.COLOR_MUTED, font=self.font_body)
            self.draw.text((x + 16, self.y + 66), value, fill=self.COLOR_TEXT, font=self.font_h2)
            x += card_width + gap

        self.y += card_height + 28

    def _add_section(self, title: str, lines: Iterable[str]) -> None:
        safe_lines = [line.strip() for line in lines if str(line).strip()]
        if not safe_lines:
            safe_lines = ["Sin informacion registrada."]

        self._ensure_space(56)
        assert self.draw is not None

        self.draw.rounded_rectangle(
            (self.MARGIN_X, self.y, self.PAGE_WIDTH - self.MARGIN_X, self.y + 40),
            radius=14,
            fill=self.COLOR_PANEL,
            outline=self.COLOR_BORDER,
            width=1,
        )
        self.draw.text((self.MARGIN_X + 16, self.y + 10), title, fill=self.COLOR_TEXT, font=self.font_h3)
        self.y += 52

        for line in safe_lines:
            self._draw_bullet_line(line)

        self.y += 10

    def _draw_bullet_line(self, text: str) -> None:
        assert self.draw is not None

        max_width = self.PAGE_WIDTH - (self.MARGIN_X * 2) - 36
        wrapped_lines = self._wrap_text(text, self.font_body, max_width)
        line_height = self._line_height(self.font_body)
        block_height = (line_height * len(wrapped_lines)) + 10
        self._ensure_space(block_height + 2)

        bullet_center_y = self.y + 12
        self.draw.ellipse(
            (self.MARGIN_X + 4, bullet_center_y - 4, self.MARGIN_X + 12, bullet_center_y + 4),
            fill=self.COLOR_PRIMARY,
        )

        text_x = self.MARGIN_X + 22
        for wrapped in wrapped_lines:
            self.draw.text((text_x, self.y), wrapped, fill=self.COLOR_TEXT, font=self.font_body)
            self.y += line_height
        self.y += 4

    def _ensure_space(self, required_height: int) -> None:
        if self.y + required_height <= self.PAGE_HEIGHT - self.MARGIN_BOTTOM:
            return
        self._new_page(cover=False)

    def _draw_footers(self) -> None:
        total_pages = len(self.pages)
        footer_text = self.payload.get("footer_note", "Documento generado automaticamente")

        for index, page in enumerate(self.pages, start=1):
            footer_draw = ImageDraw.Draw(page)
            footer_draw.line(
                (self.MARGIN_X, self.PAGE_HEIGHT - 52, self.PAGE_WIDTH - self.MARGIN_X, self.PAGE_HEIGHT - 52),
                fill=self.COLOR_BORDER,
                width=1,
            )
            footer_draw.text(
                (self.MARGIN_X, self.PAGE_HEIGHT - 40),
                footer_text,
                fill=self.COLOR_MUTED,
                font=self.font_caption,
            )

            page_label = f"Pagina {index} de {total_pages}"
            label_width = self._text_width(footer_draw, page_label, self.font_caption)
            footer_draw.text(
                (self.PAGE_WIDTH - self.MARGIN_X - label_width, self.PAGE_HEIGHT - 40),
                page_label,
                fill=self.COLOR_MUTED,
                font=self.font_caption,
            )

    def _line_height(self, font: ImageFont.ImageFont) -> int:
        bbox = font.getbbox("Ag")
        return (bbox[3] - bbox[1]) + 5

    def _wrap_text(self, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
        clean_text = (text or "").replace("\n", " ").strip()
        if not clean_text:
            return [""]

        words = clean_text.split()
        lines: list[str] = []
        current = ""

        for word in words:
            candidate = word if not current else f"{current} {word}"
            if self._text_width(self.draw, candidate, font) <= max_width:
                current = candidate
                continue

            if current:
                lines.append(current)
                current = ""

            if self._text_width(self.draw, word, font) <= max_width:
                current = word
                continue

            chunk = ""
            for char in word:
                test = f"{chunk}{char}"
                if self._text_width(self.draw, test, font) <= max_width:
                    chunk = test
                else:
                    if chunk:
                        lines.append(chunk)
                    chunk = char
            current = chunk

        if current:
            lines.append(current)

        return lines

    @staticmethod
    def _text_width(
        draw: ImageDraw.ImageDraw | None,
        text: str,
        font: ImageFont.ImageFont,
    ) -> int:
        if draw is None:
            return len(text) * 8
        bbox = draw.textbbox((0, 0), text, font=font)
        return bbox[2] - bbox[0]

    @staticmethod
    def _hex_to_rgb(value: str) -> tuple[int, int, int]:
        clean = value.lstrip("#")
        if len(clean) != 6:
            return 11, 60, 93
        return tuple(int(clean[index:index + 2], 16) for index in (0, 2, 4))


def build_project_review_pdf(payload: dict) -> bytes:
    builder = _ProfessionalPdfBuilder(payload)
    return builder.build()
