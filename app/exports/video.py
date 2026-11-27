import hashlib
import random
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from app.exports.ymm4 import (
    caption_segments,
    script_segments_with_expressions,
    wav_duration_seconds,
)


@dataclass(frozen=True)
class VisualCue:
    image_path: Path | None
    key_terms: tuple[str, ...]
    attribution: dict[str, str] | None = None
    video_path: Path | None = None
    video_credit: str | None = None


@dataclass(frozen=True)
class ProductionCue:
    visual_direction: str = ""
    animation: str = ""
    chapter_title: str = ""
    chapter_eye_catch: str = ""


FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\meiryo.ttc"),
    Path(r"C:\Windows\Fonts\YuGothM.ttc"),
    Path(r"C:\Windows\Fonts\msgothic.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
)
FONT_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
CUSTOM_FONT_PATHS = {
    "short": FONT_ASSET_DIR / "MPLUSRounded1c-Black.ttf",
    "body": FONT_ASSET_DIR / "NotoSansJP-Bold.ttf",
    "chapter": FONT_ASSET_DIR / "NotoSerifJP-Bold.ttf",
}
SERIF_FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\YuMincho.ttc"),
    Path(r"C:\Windows\Fonts\yumin.ttf"),
    Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"),
    *FONT_CANDIDATES,
)
BGM_PATH = Path(__file__).resolve().parents[1] / "assets" / "FutureJuice.mp3"
BGM_DOWNLOAD_URL = "https://fai-music.com/api/download/018/FutureJuice.mp3"
BGM_SHA256 = "048b8fb0a8a0584a759a63d8823ce27e3a326b8f9bb258cafd1b0f92a26f8ce0"
BGM_LOOP_DURATION_SECONDS = 104.220708
BGM_VOLUME = 0.12
BGM_FADE_IN_SECONDS = 2.0
BGM_FADE_OUT_SECONDS = 3.0


def _resolve_bgm_path() -> Path:
    if BGM_PATH.is_file():
        return BGM_PATH

    cache_dir = Path(tempfile.gettempdir()) / "ai-media-studio"
    cache_path = cache_dir / "FutureJuice.mp3"
    cache_dir.mkdir(parents=True, exist_ok=True)
    if cache_path.is_file():
        digest = hashlib.sha256(cache_path.read_bytes()).hexdigest()
        if digest == BGM_SHA256:
            return cache_path

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix="FutureJuice-",
            suffix=".mp3",
            dir=cache_dir,
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            with urllib.request.urlopen(BGM_DOWNLOAD_URL, timeout=60) as response:
                shutil.copyfileobj(response, temporary_file)

        digest = hashlib.sha256(temporary_path.read_bytes()).hexdigest()
        if digest != BGM_SHA256:
            raise RuntimeError(
                f"公式BGMのSHA-256が一致しません: expected {BGM_SHA256}, got {digest}"
            )
        temporary_path.replace(cache_path)
        return cache_path
    except (OSError, urllib.error.URLError) as exc:
        raise RuntimeError(
            "BGMが見つからず、公式配布元からも取得できませんでした"
        ) from exc
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def _build_bgm_volume_filter(duration: float) -> str:
    loop_phase = f"mod(t\\,{BGM_LOOP_DURATION_SECONDS:.6f})"
    fade_in = f"min(1\\,{loop_phase}/{BGM_FADE_IN_SECONDS:.3f})"
    fade_out = (
        f"min(1\\,({BGM_LOOP_DURATION_SECONDS:.6f}-{loop_phase})"
        f"/{BGM_FADE_OUT_SECONDS:.3f})"
    )
    ending_fade = (
        f"min(1\\,max(0\\,({duration:.6f}-t)/{BGM_FADE_OUT_SECONDS:.3f}))"
    )
    return (
        f"volume='{BGM_VOLUME:.2f}*min({fade_in}\\,"
        f"min({fade_out}\\,{ending_fade}))':eval=frame"
    )


def _build_bgm_audio_filters(
    audio_input: int,
    bgm_input: int,
    duration: float,
) -> str:
    return (
        f"[{bgm_input}:a:0]asetpts=PTS-STARTPTS,"
        f"{_build_bgm_volume_filter(duration)},"
        f"atrim=duration={duration:.6f}[bgm];"
        f"[{audio_input}:a:0][bgm]"
        "amix=inputs=2:duration=first:dropout_transition=0:normalize=0[audio_out]"
    )


def _font(size: int, style: str = "body") -> ImageFont.FreeTypeFont:
    custom_path = CUSTOM_FONT_PATHS.get(style)
    if custom_path is not None and custom_path.is_file():
        return ImageFont.truetype(str(custom_path), size)
    candidates = SERIF_FONT_CANDIDATES if style == "chapter" else FONT_CANDIDATES
    for path in candidates:
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    raise ValueError("日本語フォントが見つかりません。Windowsの日本語フォントまたはLinuxのNoto CJKをインストールしてください")


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for character in text:
        candidate = current + character
        if current and font.getlength(candidate) > width:
            lines.append(current)
            current = character
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _caption_lines(
    text: str,
    font: ImageFont.FreeTypeFont,
    width: int,
    color: tuple[int, int, int, int] = (255, 255, 255, 255),
) -> list[list[tuple[str, tuple[int, int, int, int]]]]:
    characters: list[tuple[str, tuple[int, int, int, int]]] = []
    highlighted = False
    index = 0
    while index < len(text):
        if text.startswith("**", index):
            highlighted = not highlighted
            index += 2
            continue
        characters.append(
            (
                text[index],
                (255, 224, 92, 255) if highlighted else color,
            )
        )
        index += 1

    lines: list[list[tuple[str, tuple[int, int, int, int]]]] = []
    line: list[tuple[str, tuple[int, int, int, int]]] = []
    line_width = 0.0
    for character, fill in characters:
        character_width = font.getlength(character)
        if line and line_width + character_width > width:
            lines.append(line)
            line = []
            line_width = 0.0
        if line and line[-1][1] == fill:
            line[-1] = (line[-1][0] + character, fill)
        else:
            line.append((character, fill))
        line_width += character_width
    if line:
        lines.append(line)
    return lines


def _short_caption_segments(segment: str) -> list[str]:
    remaining = segment.replace("**", "").strip()
    captions: list[str] = []
    while len(remaining) > 12:
        split_at = max(
            remaining.rfind(mark, 0, 13)
            for mark in ("。", "！", "？", "!", "?", "、", " ")
        )
        if split_at < 5:
            split_at = 12
        caption = remaining[:split_at].strip()
        if caption:
            captions.append(caption)
        remaining = remaining[split_at:].strip()
    if remaining:
        captions.append(remaining)
    return captions


def _draw_gradient_caption(
    image: Image.Image,
    text: str,
    font: ImageFont.FreeTypeFont,
    center_x: int,
    top: int,
    bottom: int,
    max_width: int,
    max_lines: int = 2,
) -> None:
    lines = _wrap_text(text.replace("**", ""), font, max_width)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    caption = "\n".join(lines)
    spacing = max(3, round(font.size * 0.08))
    draw = ImageDraw.Draw(image)
    bounds = draw.multiline_textbbox(
        (0, 0), caption, font=font, spacing=spacing, align="center"
    )
    text_width = bounds[2] - bounds[0]
    text_height = bounds[3] - bounds[1]
    x = center_x - text_width // 2 - bounds[0]
    y = top + (bottom - top - text_height) // 2 - bounds[1]
    position = (x, y)

    draw.multiline_text(
        position,
        caption,
        font=font,
        fill=(255, 255, 230),
        spacing=spacing,
        align="center",
        stroke_width=max(5, round(font.size * 0.12)),
        stroke_fill=(255, 255, 230),
    )
    draw.multiline_text(
        position,
        caption,
        font=font,
        fill=(0, 0, 0),
        spacing=spacing,
        align="center",
        stroke_width=max(3, round(font.size * 0.085)),
        stroke_fill=(0, 0, 0),
    )

    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).multiline_text(
        position,
        caption,
        font=font,
        fill=255,
        spacing=spacing,
        align="center",
    )
    gradient = Image.new("RGB", image.size)
    gradient_draw = ImageDraw.Draw(gradient)
    for row in range(max(1, round(y)), min(image.height, round(y + text_height))):
        ratio = (row - y) / max(text_height - 1, 1)
        color = tuple(
            round(first + (last - first) * ratio)
            for first, last in zip((255, 240, 0), (255, 119, 0))
        )
        gradient_draw.line((0, row, image.width, row), fill=color)
    image.paste(gradient, mask=mask)


def _paper_canvas(width: int, height: int, seed: int) -> Image.Image:
    paper = Image.new("RGBA", (width, height), (249, 248, 243, 255))
    draw = ImageDraw.Draw(paper, "RGBA")
    rng = random.Random(seed)
    for _ in range(max(24, width * height // 12000)):
        y = rng.randrange(height)
        shade = rng.randrange(220, 246)
        draw.line(
            (rng.randrange(-width // 2, width), y, rng.randrange(0, width * 2), y),
            fill=(shade, shade, shade - 2, rng.randrange(8, 24)),
            width=rng.choice((1, 1, 2)),
        )
    for _ in range(max(120, width * height // 1300)):
        x, y = rng.randrange(width), rng.randrange(height)
        shade = rng.randrange(205, 239)
        paper.putpixel((x, y), (shade, shade, shade - 3, 255))
    return paper


def _draw_block_breaker_background(
    image: Image.Image, index: int
) -> None:
    width, height = image.size
    draw = ImageDraw.Draw(image, "RGBA")
    top = (9, 15, 42)
    bottom = (28, 37, 83)
    for row in range(height):
        ratio = row / max(height - 1, 1)
        color = tuple(round(a + (b - a) * ratio) for a, b in zip(top, bottom))
        draw.line((0, row, width, row), fill=color)

    rng = random.Random(735 + index)
    columns, rows = 8, 5
    gap = max(5, width // 120)
    brick_width = (width - gap * (columns + 1)) // columns
    brick_height = max(22, round(height * 0.018))
    brick_colors = (
        (255, 91, 112, 220),
        (255, 160, 76, 220),
        (255, 221, 88, 220),
        (76, 218, 187, 220),
        (90, 158, 255, 220),
    )
    for row in range(rows):
        for column in range(columns):
            left = gap + column * (brick_width + gap)
            top_y = round(height * 0.035) + row * (brick_height + gap)
            shade = brick_colors[row]
            draw.rounded_rectangle(
                (left, top_y, left + brick_width, top_y + brick_height),
                radius=5,
                fill=shade,
                outline=(255, 255, 255, 95),
                width=2,
            )

    game_top = round(height * 0.16)
    game_bottom = round(height * 0.96)
    draw.rectangle(
        (round(width * 0.045), game_top, round(width * 0.955), game_bottom),
        outline=(137, 172, 255, 110),
        width=2,
    )
    ball_x = round(width * (0.25 + (index * 0.137) % 0.5))
    ball_y = round(height * (0.22 + (index * 0.071) % 0.21))
    ball_radius = max(8, width // 85)
    draw.ellipse(
        (ball_x - ball_radius, ball_y - ball_radius, ball_x + ball_radius, ball_y + ball_radius),
        fill=(255, 255, 255, 255),
    )
    paddle_y = round(height * 0.91)
    paddle_width = round(width * 0.2)
    paddle_x = round(width * (0.35 + (index * 0.11) % 0.3))
    draw.rounded_rectangle(
        (
            paddle_x - paddle_width // 2,
            paddle_y,
            paddle_x + paddle_width // 2,
            paddle_y + max(12, height // 150),
        ),
        radius=10,
        fill=(110, 211, 255, 255),
    )


def _render_short_card(
    path: Path,
    title: str,
    caption: str,
    index: int,
    count: int,
    width: int,
    height: int,
    visual: VisualCue | None,
    production_cue: ProductionCue | None = None,
) -> None:
    image = Image.new("RGBA", (width, height))
    _draw_block_breaker_background(image, index)
    draw = ImageDraw.Draw(image, "RGBA")
    top_band = (0, round(height * 0.08), width, round(height * 0.30))
    draw.rectangle(top_band, fill=(0, 0, 0, 235))
    caption_font = _font(max(48, round(width * 0.069)), "short")
    _draw_gradient_caption(
        image,
        caption,
        caption_font,
        width // 2,
        top_band[1],
        top_band[3],
        round(width * 0.90),
    )

    paper_width = round(width * 0.90)
    paper_height = round(height * 0.46)
    paper_x = (width - paper_width) // 2
    paper_y = round(height * 0.315)
    draw.rectangle(
        (
            paper_x + 9,
            paper_y + 12,
            paper_x + paper_width + 9,
            paper_y + paper_height + 12,
        ),
        fill=(0, 0, 0, 125),
    )
    paper = _paper_canvas(paper_width, paper_height, index)
    image.alpha_composite(paper, (paper_x, paper_y))
    draw = ImageDraw.Draw(image, "RGBA")
    if production_cue is not None and production_cue.visual_direction:
        direction_font = _font(max(18, round(width * 0.024)))
        direction_lines = _wrap_text(
            production_cue.visual_direction,
            direction_font,
            round(paper_width * 0.82),
        )[:3]
        draw.multiline_text(
            (paper_x + round(paper_width * 0.09), paper_y + round(paper_height * 0.055)),
            "\n".join(direction_lines),
            font=direction_font,
            fill=(45, 50, 60, 255),
            spacing=4,
        )

    if visual is not None and visual.image_path is not None:
        with Image.open(visual.image_path) as source:
            photo = source.convert("RGB")
            photo_box = (
                round(paper_width * 0.08),
                round(paper_height * 0.08),
                round(paper_width * 0.92),
                round(paper_height * 0.68),
            )
            photo = ImageOps.contain(
                photo,
                (photo_box[2] - photo_box[0], photo_box[3] - photo_box[1]),
            )
            photo_x = paper_x + (paper_width - photo.width) // 2
            photo_y = paper_y + photo_box[1] + (photo_box[3] - photo_box[1] - photo.height) // 2
            image.alpha_composite(photo.convert("RGBA"), (photo_x, photo_y))
        draw = ImageDraw.Draw(image, "RGBA")
    else:
        labels = list(visual.key_terms[:3]) if visual and visual.key_terms else ["前提", "変化", "結論"]
        while len(labels) < 3:
            labels.append(("前提", "変化", "結論")[len(labels)])
        centers = [round(width * value) for value in (0.22, 0.50, 0.78)]
        label_y = paper_y + round(paper_height * 0.31)
        box_width = round(width * 0.22)
        box_height = round(height * 0.095)
        label_font = _font(max(22, round(width * 0.034)))
        for item, center in enumerate(centers):
            if item < 2:
                arrow_y = label_y + box_height // 2
                draw.line(
                    (center + box_width // 2, arrow_y, centers[item + 1] - box_width // 2, arrow_y),
                    fill=(37, 99, 235, 255) if item == 0 else (180, 83, 9, 255),
                    width=max(4, width // 120),
                )
                draw.polygon(
                    [
                        (centers[item + 1] - box_width // 2, arrow_y),
                        (centers[item + 1] - box_width // 2 - width // 45, arrow_y - width // 35),
                        (centers[item + 1] - box_width // 2 - width // 45, arrow_y + width // 35),
                    ],
                    fill=(37, 99, 235, 255) if item == 0 else (180, 83, 9, 255),
                )
            left = center - box_width // 2
            color = (30, 64, 175, 255) if item != 1 else (180, 83, 9, 255)
            draw.rectangle(
                (left, label_y, left + box_width, label_y + box_height),
                fill=(255, 255, 255, 245),
                outline=color,
                width=max(3, width // 270),
            )
            label = labels[item][:10]
            label_width = draw.textlength(label, font=label_font)
            draw.text(
                (center - label_width / 2, label_y + (box_height - label_font.size) // 2),
                label,
                font=label_font,
                fill=(20, 20, 20, 255),
            )
        baseline = paper_y + round(paper_height * 0.64)
        draw.line(
            (round(width * 0.22), baseline, round(width * 0.78), baseline),
            fill=(130, 130, 130, 180),
            width=max(2, width // 500),
        )
        for bar, value in enumerate((0.42, 0.71, 0.58, 0.88)):
            left = round(width * 0.32) + bar * round(width * 0.09)
            bar_height = round(paper_height * 0.08 * value)
            draw.rectangle(
                (left, baseline - bar_height, left + round(width * 0.045), baseline),
                fill=(21, 128, 61, 235) if bar == 3 else (59, 130, 246, 210),
            )

    if visual is not None and visual.attribution is not None:
        credit = f"{visual.attribution['title'].removeprefix('File:')} · {visual.attribution['artist']} · {visual.attribution['license_name']}"
        credit_font = _font(max(11, round(width * 0.012)))
        draw.text(
            (paper_x + round(paper_width * 0.04), paper_y + paper_height - credit_font.size - 8),
            credit[:90],
            font=credit_font,
            fill=(50, 50, 50, 255),
        )
    image.convert("RGB").save(path, format="PNG")


def _render_long_card(
    path: Path,
    title: str,
    caption: str,
    index: int,
    count: int,
    width: int,
    height: int,
    visual: VisualCue | None,
    character_path: Path | None,
    production_cue: ProductionCue | None = None,
) -> None:
    image = Image.new("RGBA", (width, height), (10, 17, 47, 255))
    draw = ImageDraw.Draw(image, "RGBA")
    rng = random.Random(194 + index)
    for _ in range(max(60, width * height // 8000)):
        x, y = rng.randrange(width), rng.randrange(height)
        radius = rng.choice((1, 1, 2))
        draw.ellipse(
            (x - radius, y - radius, x + radius, y + radius),
            fill=(205, 220, 255, rng.randrange(55, 180)),
        )

    slide_left, slide_top = round(width * 0.035), round(height * 0.075)
    slide_right, slide_bottom = round(width * 0.755), round(height * 0.755)
    draw.rectangle(
        (slide_left - 5, slide_top - 5, slide_right + 5, slide_bottom + 5),
        fill=(255, 255, 255, 255),
    )
    draw.rectangle(
        (slide_left, slide_top, slide_right, slide_bottom),
        fill=(249, 250, 252, 255),
    )
    slide_title_font = _font(max(28, round(width * 0.032)))
    draw.text(
        (slide_left + round(width * 0.035), slide_top + round(height * 0.04)),
        title[:40],
        font=slide_title_font,
        fill=(20, 30, 56, 255),
    )

    if visual is not None and visual.image_path is not None:
        with Image.open(visual.image_path) as source:
            photo = ImageOps.contain(
                source.convert("RGB"),
                (
                    round((slide_right - slide_left) * 0.88),
                    round((slide_bottom - slide_top) * 0.73),
                ),
            )
            photo_x = slide_left + (slide_right - slide_left - photo.width) // 2
            photo_y = slide_top + round(height * 0.12) + (
                round(height * 0.55) - photo.height
            ) // 2
            image.alpha_composite(photo.convert("RGBA"), (photo_x, photo_y))
    else:
        labels = list(visual.key_terms[:3]) if visual and visual.key_terms else ["問題", "仕組み", "結論"]
        while len(labels) < 3:
            labels.append(("問題", "仕組み", "結論")[len(labels)])
        centers = [round(width * value) for value in (0.18, 0.40, 0.62)]
        box_y = round(height * 0.37)
        box_width, box_height = round(width * 0.19), round(height * 0.14)
        label_font = _font(max(21, round(width * 0.022)))
        for item, center in enumerate(centers):
            left = center - box_width // 2
            outline = (30, 64, 175, 255) if item != 1 else (180, 83, 9, 255)
            draw.rounded_rectangle(
                (left, box_y, left + box_width, box_y + box_height),
                radius=14,
                fill=(255, 255, 255, 255),
                outline=outline,
                width=max(3, width // 400),
            )
            label = labels[item][:12]
            text_width = draw.textlength(label, font=label_font)
            draw.text(
                (center - text_width / 2, box_y + (box_height - label_font.size) // 2),
                label,
                font=label_font,
                fill=(25, 30, 40, 255),
            )
            if item < 2:
                draw.line(
                    (left + box_width, box_y + box_height // 2, centers[item + 1] - box_width // 2, box_y + box_height // 2),
                    fill=(37, 99, 235, 255),
                    width=max(4, width // 300),
                )

    if production_cue is not None and production_cue.visual_direction:
        direction_font = _font(max(18, round(width * 0.016)))
        direction_lines = _wrap_text(
            production_cue.visual_direction,
            direction_font,
            round((slide_right - slide_left) * 0.86),
        )[:3]
        draw.multiline_text(
            (
                slide_left + round(width * 0.035),
                slide_top + round(height * 0.57),
            ),
            "\n".join(direction_lines),
            font=direction_font,
            fill=(45, 50, 60, 255),
            spacing=4,
        )

    if visual is not None and visual.attribution is not None:
        credit_font = _font(max(12, round(width * 0.009)))
        credit = f"{visual.attribution['title'].removeprefix('File:')} · {visual.attribution['artist']} · {visual.attribution['license_name']}"
        draw.text(
            (slide_left + round(width * 0.02), slide_bottom - credit_font.size - 8),
            credit[:120],
            font=credit_font,
            fill=(65, 70, 80, 255),
        )

    badge_left, badge_top = round(width * 0.78), round(height * 0.045)
    badge_right, badge_bottom = round(width * 0.975), round(height * 0.115)
    draw.rectangle(
        (badge_left, badge_top, badge_right, badge_bottom),
        fill=(30, 64, 175, 255),
    )
    badge_font = _font(max(20, round(width * 0.015)), "chapter")
    badge = (
        production_cue.chapter_title[:18]
        if production_cue is not None and production_cue.chapter_title
        else title[:18]
    )
    draw.text(
        (badge_left + round(width * 0.01), badge_top + round(height * 0.012)),
        badge,
        font=badge_font,
        fill=(255, 255, 255, 255),
    )

    band_top = round(height * 0.80)
    draw.rectangle((0, band_top, width, height), fill=(0, 0, 0, 255))
    draw.rectangle((0, band_top, width, band_top + max(4, height // 180)), fill=(37, 99, 235, 255))
    caption_font = _font(max(35, round(width * 0.032)))
    caption_lines = _wrap_text(caption, caption_font, round(width * 0.68))[:2]
    caption_block = "\n".join(caption_lines)
    caption_box = ImageDraw.Draw(image).multiline_textbbox(
        (0, 0), caption_block, font=caption_font, spacing=4, align="center"
    )
    caption_height = caption_box[3] - caption_box[1]
    caption_x = round(width * 0.04)
    caption_y = band_top + round((height * 0.16 - caption_height) / 2)
    draw.multiline_text(
        (caption_x, caption_y),
        caption_block,
        font=caption_font,
        fill=(255, 255, 255, 255),
        spacing=4,
        stroke_width=max(1, width // 1000),
        stroke_fill=(0, 0, 0, 255),
    )

    if character_path is not None and character_path.is_file():
        with Image.open(character_path) as source:
            character = source.convert("RGBA")
            character.thumbnail(
                (round(width * 0.27), round(height * 0.78)),
                Image.Resampling.LANCZOS,
            )
        image.alpha_composite(
            character,
            (width - round(width * 0.015) - character.width, band_top - character.height),
        )

    draw = ImageDraw.Draw(image, "RGBA")
    credit_font = _font(max(12, round(width * 0.009)))
    draw.text(
        (round(width * 0.04), height - round(height * 0.04)),
        "VOICEVOX:ナースロボ＿タイプＴ",
        font=credit_font,
        fill=(225, 233, 255, 255),
    )
    draw.text(
        (round(width * 0.68), height - round(height * 0.04)),
        f"{index + 1:02} / {count:02}",
        font=credit_font,
        fill=(225, 233, 255, 255),
    )
    image.convert("RGB").save(path, format="PNG")


def _render_card(
    path: Path,
    title: str,
    caption: str,
    index: int,
    count: int,
    width: int,
    height: int,
    visual: VisualCue | None = None,
    character_path: Path | None = None,
    video_format: str | None = None,
    production_cue: ProductionCue | None = None,
) -> None:
    if video_format == "short":
        _render_short_card(
            path, title, caption, index, count, width, height, visual, production_cue
        )
        return
    if video_format == "long":
        _render_long_card(
            path,
            title,
            caption,
            index,
            count,
            width,
            height,
            visual,
            character_path,
            production_cue,
        )
        return
    if video_format is not None:
        raise ValueError("動画形式が不正です")

    if visual is not None and visual.image_path is not None:
        with Image.open(visual.image_path) as source:
            photo = source.convert("RGB")
            image = ImageOps.fit(photo, (width, height)).filter(
                ImageFilter.GaussianBlur(radius=max(12, round(width * 0.018)))
            )
            image = Image.alpha_composite(
                image.convert("RGBA"),
                Image.new("RGBA", (width, height), (4, 17, 23, 115)),
            )
            photo_box = (round(width * 0.08), round(height * 0.17), round(width * 0.92), round(height * 0.78))
            foreground = ImageOps.contain(
                photo,
                (photo_box[2] - photo_box[0], photo_box[3] - photo_box[1]),
            )
            photo_x = (width - foreground.width) // 2
            photo_y = photo_box[1] + (photo_box[3] - photo_box[1] - foreground.height) // 2
            image.alpha_composite(foreground.convert("RGBA"), (photo_x, photo_y))
        image = image.convert("RGB")
    else:
        image = Image.new("RGB", (width, height))
        gradient = ImageDraw.Draw(image)
        top = (17, 36, 48)
        bottom = (27, 79, 74)
        for y in range(height):
            ratio = y / max(height - 1, 1)
            color = tuple(round(a + (b - a) * ratio) for a, b in zip(top, bottom))
            gradient.line((0, y, width, y), fill=color)

    draw = ImageDraw.Draw(image, "RGBA")
    margin = round(width * 0.075)
    if visual is None:
        draw.ellipse(
            (round(width * 0.7), -round(height * 0.13), round(width * 1.08), round(height * 0.25)),
            fill=(65, 179, 139, 34),
        )
        draw.ellipse(
            (-round(width * 0.2), round(height * 0.7), round(width * 0.25), round(height * 1.15)),
            fill=(92, 161, 206, 24),
        )

    title_font = _font(max(24, round(width * 0.025)))
    body_font = _font(max(42, round(width * 0.055)))
    small_font = _font(max(16, round(width * 0.012)))

    draw.rounded_rectangle(
        (margin, round(height * 0.065), margin + round(width * 0.018), round(height * 0.105)),
        radius=round(width * 0.009),
        fill=(100, 224, 172, 255),
    )
    draw.text(
        (margin + round(width * 0.035), round(height * 0.062)),
        title[:60],
        font=title_font,
        fill=(229, 243, 240, 255),
    )

    if visual is None:
        center_y = round(height * 0.48)
        diagram_x = width - margin - round(width * 0.19)
        node_radius = max(10, round(width * 0.009))
        node_y = [center_y - round(height * 0.075), center_y, center_y + round(height * 0.075)]
        for first, second in zip(node_y, node_y[1:]):
            draw.line(
                (diagram_x, first + node_radius, diagram_x, second - node_radius),
                fill=(140, 226, 190, 150),
                width=max(3, round(width * 0.004)),
            )
        for position, node_position in enumerate(node_y):
            color = (139, 226, 187, 255) if position == index % 3 else (112, 161, 160, 220)
            draw.ellipse(
                (
                    diagram_x - node_radius,
                    node_position - node_radius,
                    diagram_x + node_radius,
                    node_position + node_radius,
                ),
                fill=color,
            )

    if character_path is not None and character_path.is_file():
        with Image.open(character_path) as character_source:
            character = character_source.convert("RGBA")
            character.thumbnail((round(width * 0.31), round(height * 0.40)), Image.Resampling.LANCZOS)
        image_rgba = image.convert("RGBA")
        character_x = width - margin - character.width
        character_y = height - round(height * 0.15) - character.height
        image_rgba.alpha_composite(character, (character_x, character_y))
        image = image_rgba.convert("RGB")
        draw = ImageDraw.Draw(image, "RGBA")

    caption_width = width - 2 * margin
    if character_path is not None and character_path.is_file():
        caption_width = round(caption_width * 0.68)
    lines = _caption_lines(caption, body_font, caption_width)
    line_height = round(body_font.size * 1.42)
    block_height = len(lines) * line_height
    y = round(height * 0.44) - block_height // 2
    for line in lines:
        offset_x = margin
        for text, fill in line:
            draw.text((offset_x, y), text, font=body_font, fill=fill)
            offset_x += round(body_font.getlength(text))
        y += line_height

    if visual is not None and visual.key_terms:
        terms = visual.key_terms[:4]
        center_term, related_terms = terms[0], terms[1:]
        center_width = round((width - 2 * margin) * 0.56)
        center_height = round(height * 0.075)
        center_x = (width - center_width) // 2
        top = round(height * 0.60)
        branch_y = top + center_height + round(height * 0.015)
        related_top = round(height * 0.72)
        related_height = round(height * 0.08)
        gap = round(width * 0.014)
        available_width = width - 2 * margin
        related_width = min(
            round(available_width * 0.55),
            (available_width - gap * (len(related_terms) - 1)) // len(related_terms),
        )
        total_related_width = related_width * len(related_terms) + gap * (len(related_terms) - 1)
        related_start = (width - total_related_width) // 2
        related_centers = [
            related_start + item * (related_width + gap) + related_width // 2
            for item in range(len(related_terms))
        ]
        draw.text(
            (margin, top - round(height * 0.035)),
            "台本から抽出した中心語・関連語（因果関係は示しません）",
            font=small_font,
            fill=(218, 234, 226, 255),
        )
        draw.line(
            (width // 2, top + center_height, width // 2, branch_y),
            fill=(139, 226, 187, 200),
            width=max(2, round(width * 0.002)),
        )
        if related_centers:
            draw.line(
                (related_centers[0], branch_y, related_centers[-1], branch_y),
                fill=(139, 226, 187, 200),
                width=max(2, round(width * 0.002)),
            )
        label_font = _font(max(14, round(width * 0.012)))
        center_font = _font(max(16, round(width * 0.019)))
        draw.rounded_rectangle(
            (center_x, top, center_x + center_width, top + center_height),
            radius=round(width * 0.012),
            fill=(9, 23, 31, 235),
            outline=(139, 226, 187, 230),
            width=max(2, round(width * 0.0015)),
        )
        center_lines = _wrap_text(center_term, center_font, center_width - round(width * 0.04))
        center_line_height = round(center_font.size * 1.15)
        center_y = top + (center_height - len(center_lines) * center_line_height) // 2
        for center_line in center_lines[:2]:
            draw.text(
                (center_x + round(width * 0.02), center_y),
                center_line,
                font=center_font,
                fill=(255, 255, 255, 255),
            )
            center_y += center_line_height
        for term_index, term in enumerate(related_terms):
            left = related_start + term_index * (related_width + gap)
            center = related_centers[term_index]
            draw.line(
                (center, branch_y, center, related_top),
                fill=(139, 226, 187, 200),
                width=max(2, round(width * 0.002)),
            )
            draw.rounded_rectangle(
                (left, related_top, left + related_width, related_top + related_height),
                radius=round(width * 0.012),
                fill=(9, 23, 31, 220),
                outline=(139, 226, 187, 190),
                width=max(2, round(width * 0.0015)),
            )
            term_lines = _wrap_text(term, label_font, related_width - round(width * 0.025))
            term_line_height = round(label_font.size * 1.2)
            term_y = related_top + (related_height - len(term_lines) * term_line_height) // 2
            for term_line in term_lines[:3]:
                draw.text(
                    (left + round(width * 0.012), term_y),
                    term_line,
                    font=label_font,
                    fill=(232, 247, 239, 255),
                )
                term_y += term_line_height

    footer_top = round(height * 0.82)
    footer_y = height - round(height * 0.055)
    draw.rounded_rectangle(
        (margin, footer_top, width - margin, height - round(height * 0.025)),
        radius=round(width * 0.012),
        fill=(9, 23, 31, 220),
    )
    if visual is not None and visual.attribution is not None:
        attribution = visual.attribution
        credit = (
            f"画像: {attribution['title'].removeprefix('File:')} · "
            f"{attribution['artist']} · {attribution['license_name']} · "
            "動画用にトリミング・背景ぼかし処理"
        )
        credit_y = footer_top + round(height * 0.01)
        max_credit_width = width - 2 * margin - round(width * 0.05)
        for line in _wrap_text(credit, small_font, max_credit_width)[:2]:
            draw.text(
                (margin + round(width * 0.025), credit_y),
                line,
                font=small_font,
                fill=(218, 234, 226, 255),
            )
            credit_y += round(small_font.size * 1.25)
        source_line = f"出典: {attribution['page_url']}"
        for line in _wrap_text(source_line, small_font, max_credit_width)[:2]:
            draw.text(
                (margin + round(width * 0.025), credit_y),
                line,
                font=small_font,
                fill=(218, 234, 226, 255),
            )
            credit_y += round(small_font.size * 1.25)
    draw.text(
        (margin + round(width * 0.025), footer_y - round(height * 0.025)),
        "VOICEVOX:ナースロボ＿タイプＴ",
        font=small_font,
        fill=(198, 219, 211, 255),
    )
    draw.text(
        (width - margin - round(width * 0.13), footer_y - round(height * 0.04)),
        f"{index + 1:02} / {count:02}",
        font=small_font,
        fill=(198, 219, 211, 255),
    )
    image.save(path, format="PNG")


def _timecode_seconds(timecode: str) -> tuple[float, float]:
    match = re.fullmatch(
        r"\s*(\d{1,2}):(\d{2})\s*[-‐–—~〜～]\s*(\d{1,2}):(\d{2})\s*",
        timecode,
    )
    if match is None:
        raise ValueError(f"制作シートのタイムコードを解釈できません: {timecode}")
    start_minutes, start_seconds, end_minutes, end_seconds = map(int, match.groups())
    start = start_minutes * 60 + start_seconds
    end = end_minutes * 60 + end_seconds
    if end <= start:
        raise ValueError(f"制作シートの時間範囲が不正です: {timecode}")
    return float(start), float(end)


def _build_production_captions(
    video_format: str,
    production_data: dict,
    expected_segment_count: int,
    audio_duration: float,
) -> tuple[list[tuple[str, int]], list[ProductionCue], list[float]]:
    entries: list[tuple[dict, ProductionCue]] = []
    if video_format == "short":
        entries.extend(
            (
                beat,
                ProductionCue(
                    visual_direction=beat["visual_direction"],
                    animation=beat["animation"],
                ),
            )
            for beat in production_data["beats"]
        )
    else:
        entries.extend(
            (beat, ProductionCue(chapter_title="導入"))
            for beat in production_data["opening"]
        )
        for chapter in production_data["chapters"]:
            for beat_index, beat in enumerate(chapter["beats"]):
                entries.append(
                    (
                        beat,
                        ProductionCue(
                            visual_direction=beat["slide_direction"],
                            chapter_title=chapter["title"],
                            chapter_eye_catch=(
                                chapter["eye_catch"] if beat_index == 0 else ""
                            ),
                        ),
                    )
                )
        entries.extend(
            (beat, ProductionCue(chapter_title="まとめ"))
            for beat in production_data["ending"]
        )

    caption_items: list[tuple[str, int]] = []
    production_cues: list[ProductionCue] = []
    durations: list[float] = []
    previous_end = 0.0
    segment_index = 0
    for beat, production_cue in entries:
        start, end = _timecode_seconds(beat["timecode"])
        if start > previous_end + 0.25 or start < previous_end - 0.25:
            raise ValueError("制作シートのタイムコードに重複または抜けがあります")
        previous_end = end
        beat_segments = script_segments_with_expressions(beat["narration"])
        if not beat_segments:
            raise ValueError("制作シートにナレーションのないビートがあります")
        first_segment_index = segment_index
        segment_index += len(beat_segments)
        caption = beat["caption"].replace("\r", " ").replace("\n", " ").strip()
        caption_parts = (
            _short_caption_segments(caption)
            if video_format == "short"
            else [caption.strip()]
        )
        total_caption_characters = max(1, sum(len(part) for part in caption_parts))
        beat_duration = end - start
        for part in caption_parts:
            if not part:
                continue
            caption_items.append((part, first_segment_index))
            production_cues.append(production_cue)
            durations.append(
                beat_duration * len(part) / total_caption_characters
            )

    if not caption_items or segment_index != expected_segment_count:
        raise ValueError("制作シートのナレーション区切りが台本と一致しません")
    if previous_end <= 0:
        raise ValueError("制作シートに有効なタイムコードがありません")
    scale = audio_duration / previous_end
    durations = [duration * scale for duration in durations]
    return caption_items, production_cues, durations


def _render_video_overlay(
    path: Path,
    title: str,
    caption: str,
    credit: str,
    width: int,
    height: int,
    character_path: Path | None = None,
    video_format: str = "long",
    production_cue: ProductionCue | None = None,
) -> None:
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image, "RGBA")
    margin = round(width * 0.06)
    if video_format == "short":
        top, bottom = round(height * 0.08), round(height * 0.30)
        draw.rectangle((0, top, width, bottom), fill=(0, 0, 0, 235))
        _draw_gradient_caption(
            image,
            caption,
            _font(max(48, round(width * 0.069)), "short"),
            width // 2,
            top,
            bottom,
            round(width * 0.90),
        )
        if production_cue is not None:
            paper_box = (
                round(width * 0.05),
                round(height * 0.315),
                round(width * 0.95),
                round(height * 0.775),
            )
            draw.rectangle(paper_box, fill=(249, 248, 243, 244))
            direction = production_cue.visual_direction
            if direction:
                direction_font = _font(max(18, round(width * 0.024)))
                lines = _wrap_text(direction, direction_font, round(width * 0.80))[:5]
                draw.multiline_text(
                    (round(width * 0.10), round(height * 0.36)),
                    "\n".join(lines),
                    font=direction_font,
                    fill=(45, 50, 60, 255),
                    spacing=4,
                )
        footer_font = _font(max(12, round(width * 0.012)))
        draw.text(
            (round(width * 0.05), height - round(height * 0.035)),
            credit[:90],
            font=footer_font,
            fill=(255, 255, 255, 255),
            stroke_width=2,
            stroke_fill=(0, 0, 0, 230),
        )
    else:
        badge_font = _font(max(20, round(width * 0.015)), "chapter")
        badge_left, badge_top = round(width * 0.78), round(height * 0.045)
        draw.rectangle(
            (badge_left, badge_top, round(width * 0.975), round(height * 0.115)),
            fill=(30, 64, 175, 235),
        )
        draw.text(
            (badge_left + round(width * 0.01), badge_top + round(height * 0.012)),
            (
                production_cue.chapter_title[:18]
                if production_cue is not None and production_cue.chapter_title
                else title[:18]
            ),
            font=badge_font,
            fill=(255, 255, 255, 255),
        )
        if production_cue is not None and production_cue.visual_direction:
            slide_box = (
                round(width * 0.035),
                round(height * 0.075),
                round(width * 0.755),
                round(height * 0.755),
            )
            draw.rectangle(slide_box, fill=(249, 250, 252, 240))
            direction_font = _font(max(18, round(width * 0.016)))
            lines = _wrap_text(
                production_cue.visual_direction,
                direction_font,
                round(width * 0.64),
            )[:5]
            draw.multiline_text(
                (round(width * 0.07), round(height * 0.12)),
                "\n".join(lines),
                font=direction_font,
                fill=(45, 50, 60, 255),
                spacing=4,
            )
        if character_path is not None and character_path.is_file():
            with Image.open(character_path) as source:
                character = source.convert("RGBA")
                character.thumbnail(
                    (round(width * 0.27), round(height * 0.78)),
                    Image.Resampling.LANCZOS,
                )
            image.alpha_composite(
                character,
                (
                    width - round(width * 0.015) - character.width,
                    round(height * 0.80) - character.height,
                ),
            )

        band_top = round(height * 0.80)
        draw.rectangle((0, band_top, width, height), fill=(0, 0, 0, 225))
        draw.rectangle(
            (0, band_top, width, band_top + max(4, height // 180)),
            fill=(37, 99, 235, 255),
        )
        body_font = _font(max(35, round(width * 0.032)))
        caption_lines = _wrap_text(caption, body_font, round(width * 0.68))[:2]
        caption_block = "\n".join(caption_lines)
        text_y = band_top + round(height * 0.025)
        draw.multiline_text(
            (round(width * 0.04), text_y),
            caption_block,
            font=body_font,
            fill=(255, 255, 255, 255),
            spacing=4,
        )
        footer_font = _font(max(12, round(width * 0.009)))
        draw.text(
            (round(width * 0.04), height - round(height * 0.04)),
            credit[:90],
            font=footer_font,
            fill=(255, 255, 255, 255),
        )
    image.save(path, format="PNG")


def _render_video_with_clips(
    audio_path: Path,
    title: str,
    width: int,
    height: int,
    output_path: Path,
    visual_scenes: dict[int, VisualCue],
    caption_items: list[tuple[str, int]],
    duration: float,
    ffmpeg: str,
    bgm_path: Path,
    expression_by_segment: dict[int, str],
    character_assets: dict[str, Path],
    default_character: Path | None,
    production_durations: list[float] | None = None,
    production_cues: list[ProductionCue] | None = None,
) -> None:
    with tempfile.TemporaryDirectory(prefix="ai-media-video-") as temp_dir:
        work_dir = Path(temp_dir)
        input_args: list[str] = []
        input_count = 0
        video_input_by_segment: dict[int, int] = {}
        captions_by_segment: dict[int, list[int]] = {}
        for caption_index, (_, segment_index) in enumerate(caption_items):
            visual = visual_scenes.get(segment_index)
            if visual is not None and visual.video_path is not None:
                if not visual.video_path.is_file():
                    raise ValueError("選択したPexels動画ファイルが見つかりません")
                if segment_index not in video_input_by_segment:
                    video_input_by_segment[segment_index] = input_count
                    input_args.extend(["-stream_loop", "-1", "-i", str(visual.video_path)])
                    input_count += 1
                    captions_by_segment[segment_index] = []
                captions_by_segment[segment_index].append(caption_index)

        if production_durations is not None:
            if len(production_durations) != len(caption_items):
                raise ValueError("制作シートの時間情報と字幕数が一致しません")
            caption_durations = production_durations
        else:
            caption_durations = []
            elapsed_characters = 0
            total_characters = sum(len(caption) for caption, _ in caption_items)
            current_time = 0.0
            for caption, _ in caption_items:
                elapsed_characters += len(caption)
                end_time = duration * elapsed_characters / total_characters
                caption_durations.append(max(0.001, end_time - current_time))
                current_time = end_time

        overlays: list[tuple[str, int | None, float]] = []
        for caption_index, (caption, segment_index) in enumerate(caption_items):
            caption_duration = caption_durations[caption_index]
            frame_path = work_dir / f"overlay_{caption_index:05}.png"
            visual = visual_scenes.get(segment_index)
            expression = expression_by_segment.get(segment_index, "")
            selected_character = character_assets.get(expression, default_character)
            production_cue = (
                production_cues[caption_index]
                if production_cues is not None
                else None
            )
            if visual is not None and visual.video_path is not None:
                _render_video_overlay(
                    frame_path,
                    title,
                    caption,
                    visual.video_credit or "Video provided by Pexels",
                    width,
                    height,
                    selected_character,
                    video_format="short" if height > width else "long",
                    production_cue=production_cue,
                )
                overlay_input = input_count
                input_args.extend(
                    [
                        "-loop",
                        "1",
                        "-framerate",
                        "30",
                        "-t",
                        f"{caption_duration:.6f}",
                        "-i",
                        str(frame_path),
                    ]
                )
                input_count += 1
                overlays.append((str(frame_path), overlay_input, caption_duration))
            else:
                _render_card(
                    frame_path,
                    title,
                    caption,
                    caption_index,
                    len(caption_items),
                    width,
                    height,
                    visual,
                    selected_character,
                    video_format="short" if height > width else "long",
                    production_cue=production_cue,
                )
                still_input = input_count
                input_args.extend(
                    [
                        "-loop",
                        "1",
                        "-framerate",
                        "30",
                        "-t",
                        f"{caption_duration:.6f}",
                        "-i",
                        str(frame_path),
                    ]
                )
                input_count += 1
                overlays.append((str(frame_path), still_input, caption_duration))

        audio_input = input_count
        input_args.extend(["-i", str(audio_path)])
        bgm_input = audio_input + 1
        input_args.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        filter_parts: list[str] = []
        background_labels: dict[int, list[str]] = {}
        for segment_index, caption_indices in captions_by_segment.items():
            source_input = video_input_by_segment[segment_index]
            labels = [f"clip_{segment_index}_{index}" for index in caption_indices]
            split_filter = (
                f"[{source_input}:v]split={len(labels)}"
                + "".join(f"[{label}]" for label in labels)
            )
            filter_parts.append(split_filter)
            background_labels[segment_index] = labels

        segment_elapsed: dict[int, float] = {}
        branch_index_by_segment: dict[int, int] = {}
        output_labels: list[str] = []
        for caption_index, (caption, segment_index) in enumerate(caption_items):
            caption_duration = caption_durations[caption_index]
            visual = visual_scenes.get(segment_index)
            output_label = f"scene_{caption_index}"
            if visual is not None and visual.video_path is not None:
                offset = segment_elapsed.get(segment_index, 0.0)
                segment_elapsed[segment_index] = offset + caption_duration
                label_index = branch_index_by_segment.get(segment_index, 0)
                branch_index_by_segment[segment_index] = label_index + 1
                source_label = background_labels[segment_index][label_index]
                background_label = f"background_{caption_index}"
                filter_parts.append(
                    f"[{source_label}]trim=start={offset:.6f}:duration={caption_duration:.6f},"
                    f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                    f"crop={width}:{height},fps=30,setsar=1,eq=brightness=-0.16,"
                    f"setpts=PTS-STARTPTS[{background_label}]"
                )
                overlay_input = overlays[caption_index][1]
                filter_parts.append(
                    f"[{background_label}][{overlay_input}:v]overlay=0:0:shortest=1,"
                    f"trim=duration={caption_duration:.6f},setpts=PTS-STARTPTS,"
                    f"format=yuv420p[{output_label}]"
                )
            else:
                still_input = overlays[caption_index][1]
                filter_parts.append(
                    f"[{still_input}:v]fps=30,trim=duration={caption_duration:.6f},"
                    f"setpts=PTS-STARTPTS,format=yuv420p[{output_label}]"
                )
            output_labels.append(f"[{output_label}]")

        filter_parts.append(
            "".join(output_labels)
            + f"concat=n={len(output_labels)}:v=1:a=0[video_out]"
        )
        filter_parts.append(
            _build_bgm_audio_filters(audio_input, bgm_input, duration)
        )
        result = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                *input_args,
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[video_out]",
                "-map",
                "[audio_out]",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-r",
                "30",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(output_path.resolve()),
            ],
            cwd=work_dir,
            capture_output=True,
            text=True,
            timeout=1800,
            check=False,
        )
        if result.returncode != 0:
            detail = result.stderr.strip()[-2000:]
            raise RuntimeError(f"FFmpegで動画を合成できませんでした: {detail}")


def render_video(
    content: str,
    audio_path: Path,
    title: str,
    video_format: str,
    output_path: Path,
    visual_scenes: dict[int, VisualCue] | None = None,
    character_path: Path | None = None,
    character_assets: dict[str, Path] | None = None,
    production_data: dict | None = None,
) -> None:
    if video_format == "long":
        width, height = 1920, 1080
    elif video_format == "short":
        width, height = 1080, 1920
    else:
        raise ValueError("動画形式が不正です")

    segments_with_expressions = script_segments_with_expressions(content)
    segments = [segment for segment, _ in segments_with_expressions]
    duration = wav_duration_seconds(audio_path.read_bytes())
    expression_by_segment = {
        index: expression
        for index, (_, expression) in enumerate(segments_with_expressions)
    }
    production_cues: list[ProductionCue] | None = None
    production_durations: list[float] | None = None
    if production_data is not None:
        caption_items, production_cues, production_durations = (
            _build_production_captions(
                video_format,
                production_data,
                len(segments),
                duration,
            )
        )
    else:
        caption_items = [
            (caption, segment_index)
            for segment_index, segment in enumerate(segments)
            for caption in (
                _short_caption_segments(segment)
                if video_format == "short"
                else caption_segments([segment])
            )
        ]
    if not caption_items:
        raise ValueError("台本に字幕として表示する文章がありません")
    captions = [caption for caption, _ in caption_items]

    if duration < len(captions) / 100:
        raise ValueError("音声が短すぎて字幕の表示時間を割り当てられません")

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("FFmpegが見つかりません。FFmpegをインストールしてPATHに追加してください")
    bgm_path = _resolve_bgm_path()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    available_characters = character_assets or {}
    default_character = (
        available_characters.get("通常")
        or next(iter(available_characters.values()), None)
        or character_path
    )
    if visual_scenes and any(scene.video_path is not None for scene in visual_scenes.values()):
        _render_video_with_clips(
            audio_path,
            title,
            width,
            height,
            output_path,
            visual_scenes,
            caption_items,
            duration,
            ffmpeg,
            bgm_path,
            expression_by_segment,
            available_characters,
            default_character,
            production_durations,
            production_cues,
        )
        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise RuntimeError("FFmpegが動画ファイルを生成しませんでした")
        return
    with tempfile.TemporaryDirectory(prefix="ai-media-video-") as temp_dir:
        work_dir = Path(temp_dir)
        concat_path = work_dir / "scenes.txt"
        total_characters = sum(len(caption) for caption in captions)
        elapsed_characters = 0
        elapsed_time = 0.0
        entries: list[str] = []
        for index, (caption, segment_index) in enumerate(caption_items):
            frame_path = work_dir / f"scene_{index:05}.png"
            expression = expression_by_segment.get(segment_index, "")
            selected_character = available_characters.get(expression, default_character)
            production_cue = (
                production_cues[index] if production_cues is not None else None
            )
            _render_card(
                frame_path,
                title,
                caption,
                index,
                len(captions),
                width,
                height,
                (visual_scenes or {}).get(segment_index),
                selected_character,
                video_format=video_format,
                production_cue=production_cue,
            )
            if production_durations is not None:
                frame_duration = production_durations[index]
            else:
                elapsed_characters += len(caption)
                end_time = duration * elapsed_characters / total_characters
                frame_duration = end_time - elapsed_time
            entries.append(f"file '{frame_path.name}'\nduration {frame_duration:.6f}\n")
            elapsed_time += frame_duration
        entries.append(f"file '{frame_path.name}'\n")
        concat_path.write_text("".join(entries), encoding="utf-8")

        result = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_path),
                "-i",
                str(audio_path),
                "-stream_loop",
                "-1",
                "-i",
                str(bgm_path),
                "-filter_complex",
                _build_bgm_audio_filters(1, 2, duration),
                "-map",
                "0:v:0",
                "-map",
                "[audio_out]",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-r",
                "30",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(output_path.resolve()),
            ],
            cwd=work_dir,
            capture_output=True,
            text=True,
            timeout=1800,
            check=False,
        )
        if result.returncode != 0:
            detail = result.stderr.strip()[-2000:]
            raise RuntimeError(f"FFmpegでMP4を生成できませんでした: {detail}")
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError("FFmpegが動画ファイルを生成しませんでした")
