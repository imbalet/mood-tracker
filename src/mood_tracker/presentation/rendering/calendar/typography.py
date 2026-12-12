"""Text and emoji drawing for the calendar."""

import shutil
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import regex
from PIL import Image, ImageDraw, ImageFont


@dataclass(frozen=True, slots=True)
class TextRun:
    text: str
    emoji: bool
    font_path: Path | None = None


def split_runs(
    text: str,
    emoji_font: ImageFont.FreeTypeFont,
    text_font: ImageFont.FreeTypeFont | None = None,
) -> list[TextRun]:
    """Keep grapheme clusters together and use the colour font when supported."""
    runs: list[TextRun] = []
    for cluster in regex.findall(r"\X", text):
        emoji_presentation = regex.search(r"[\p{Emoji_Presentation}\u20e3]", cluster)
        optional_emoji = "\ufe0f" in cluster
        if optional_emoji and not emoji_presentation and text_font is not None:
            # PicTex rendered text-default symbols such as heart and sun with
            # the text font even when an emoji variation selector was present.
            missing = text_font.getmask("\U0010ffff")
            glyph = text_font.getmask(cluster[0])
            optional_emoji = (glyph.size, bytes(glyph)) == (
                missing.size,
                bytes(missing),
            )
        is_emoji = bool(
            (emoji_presentation or optional_emoji)
            and emoji_font.getmask(cluster).getbbox() is not None
        )
        if runs and runs[-1].emoji == is_emoji:
            runs[-1] = TextRun(runs[-1].text + cluster, is_emoji)
        else:
            runs.append(TextRun(cluster, is_emoji))
    return runs


def _load_emoji_font(path: Path) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(path), 109)
    except OSError as error:
        for size in range(1, 257):
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
        raise error


class CalendarText:
    """Render text using the normal font and the colour emoji fallback."""

    def __init__(
        self, font_path: Path, emoji_path: Path, size: int, weight: int = 400
    ) -> None:
        self.size = size
        self.font = ImageFont.truetype(str(font_path), size)
        try:
            axes = self.font.get_variation_axes()
        except OSError:
            axes = []
        if axes:
            self.font.set_variation_by_axes(
                [
                    max(axis["minimum"] or 0, min(axis["maximum"] or 1000, weight))
                    if axis["name"] == b"Weight"
                    else (axis["default"] or 0)
                    for axis in axes
                ]
            )
        # Noto Color Emoji is a bitmap font with a fixed 109-pixel strike.
        # Scalable custom fonts work at that size too; other bitmap fonts may
        # expose a different fixed strike.
        self.emoji_font = _load_emoji_font(emoji_path)
        self.emoji_size = self.emoji_font.size
        self._runs: dict[str, list[TextRun]] = {}
        self._emoji_tiles: dict[str, Image.Image] = {}
        self._fallback_paths: dict[int, Path | None] = {}
        self._fallback_fonts: dict[Path, ImageFont.FreeTypeFont] = {}
        missing = self.font.getmask("\U0010ffff")
        self._missing_glyph = (missing.size, bytes(missing))
        self._fontconfig = shutil.which("fc-match")

    def draw_centered(
        self, image: Image.Image, text: str, x: int, y: int, color: str
    ) -> None:
        lines = text.split("\n")
        first_y = y - (len(lines) - 1) * self.size // 2
        for index, line in enumerate(lines):
            self._draw_line(
                image, line.rstrip("\r"), x, first_y + index * self.size, color
            )

    def _draw_line(
        self, image: Image.Image, text: str, x: int, y: int, color: str
    ) -> None:
        if text not in self._runs:
            self._runs[text] = self._text_runs(text)
        runs = self._runs[text]
        scale = self.size / self.emoji_size
        widths = [
            (self.emoji_font.getlength(run.text) * scale)
            if run.emoji
            else self._font_for(run).getlength(run.text)
            for run in runs
        ]
        cursor = x - sum(widths) / 2
        for run, width in zip(runs, widths, strict=True):
            if run.emoji:
                self._draw_emoji(image, run.text, round(cursor), y, width)
            else:
                ImageDraw.Draw(image).text(
                    (round(cursor), y),
                    run.text,
                    font=self._font_for(run),
                    fill=color,
                    anchor="lm",
                )
            cursor += width

    def _font_for(self, run: TextRun) -> ImageFont.FreeTypeFont:
        if run.font_path is None:
            return self.font
        return self._fallback_fonts[run.font_path]

    def _text_runs(self, text: str) -> list[TextRun]:
        result: list[TextRun] = []
        for run in split_runs(text, self.emoji_font, self.font):
            if run.emoji:
                result.append(run)
                continue
            for cluster in regex.findall(r"\X", run.text):
                path = self._fallback_for(cluster)
                if result and not result[-1].emoji and result[-1].font_path == path:
                    result[-1] = TextRun(result[-1].text + cluster, False, path)
                else:
                    result.append(TextRun(cluster, False, path))
        return result

    def _fallback_for(self, cluster: str) -> Path | None:
        for char in cluster:
            if char.isspace() or unicodedata.category(char) in {"Cf", "Mn", "Me"}:
                continue
            mask = self.font.getmask(char)
            if (mask.size, bytes(mask)) != self._missing_glyph:
                continue
            codepoint = ord(char)
            if codepoint not in self._fallback_paths:
                self._fallback_paths[codepoint] = self._find_fallback(codepoint)
            return self._fallback_paths[codepoint]
        return None

    def _find_fallback(self, codepoint: int) -> Path | None:
        if self._fontconfig is None:
            return None
        try:
            # The only user-derived argument is a hexadecimal Unicode codepoint.
            result = subprocess.run(  # noqa: S603
                [self._fontconfig, "-f", "%{file}", f":charset={codepoint:x}"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if result.returncode != 0 or not result.stdout:
                return None
            path = Path(result.stdout)
            font = self._fallback_fonts.get(path)
            if font is None:
                font = ImageFont.truetype(str(path), self.size)
            missing = font.getmask("\U0010ffff")
            glyph = font.getmask(chr(codepoint))
            if (glyph.size, bytes(glyph)) == (missing.size, bytes(missing)):
                return None
            self._fallback_fonts[path] = font
            return path
        except OSError, ValueError, subprocess.TimeoutExpired:
            return None

    def _draw_emoji(
        self, image: Image.Image, text: str, x: int, y: int, width: float
    ) -> None:
        if text not in self._emoji_tiles:
            source_width = max(1, round(self.emoji_font.getlength(text)) + 4)
            source_height = round(160 * self.emoji_size / 109)
            tile = Image.new("RGBA", (source_width, source_height))
            ImageDraw.Draw(tile).text(
                (2, source_height // 2),
                text,
                font=self.emoji_font,
                embedded_color=True,
                anchor="lm",
            )
            self._emoji_tiles[text] = tile.resize(
                (
                    max(1, round(width)),
                    max(1, round(source_height * self.size / self.emoji_size)),
                ),
                Image.Resampling.LANCZOS,
            )
        tile = self._emoji_tiles[text]
        image.paste(tile, (x, round(y - tile.height / 2)), tile)
