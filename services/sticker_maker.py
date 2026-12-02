import io
import os
import textwrap
from PIL import Image, ImageDraw, ImageFont, ImageOps
from services.bg_remover import remove_background

STICKER_SIZE = 512
MAX_STICKER_BYTES = 500 * 1024  # Telegram limiti 512 KB, xavfsiz chegara 500 KB

TEXT_COLORS = {
    "white": ((255, 255, 255, 255), (15, 15, 15, 255)),
    "yellow": ((255, 225, 35, 255), (20, 15, 0, 255)),
    "red": ((255, 65, 75, 255), (20, 0, 0, 255)),
    "green": ((60, 230, 115, 255), (10, 35, 15, 255)),
    "blue": ((55, 170, 255, 255), (10, 20, 45, 255)),
    "black": ((20, 20, 25, 255), (255, 255, 255, 255)),
}


def get_sticker_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_paths = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    for path in font_paths:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _has_transparent_background(img: Image.Image) -> bool:
    """Rasm allaqachon shaffof fonga ega ekanligini tekshirish."""
    if img.mode not in ("RGBA", "LA") and not (img.mode == "P" and "transparency" in img.info):
        return False

    rgba = img.convert("RGBA")
    alpha = rgba.getchannel("A")
    w, h = rgba.size
    if w == 0 or h == 0:
        return False

    # Chekka va umumiy piksellarda shaffoflik borligini tekshirish
    small = alpha.resize((min(64, w), min(64, h)), Image.Resampling.NEAREST)
    pixels = list(small.getdata())
    transparent_count = sum(1 for a in pixels if a < 200)
    return (transparent_count / len(pixels)) >= 0.05


def _crop_to_subject(rgba: Image.Image, padding: int = 4) -> Image.Image:
    """Shaffof bo'sh chetlarni qirqib, faqat asosiy obyektni qoldiradi."""
    alpha = rgba.getchannel("A")
    mask = alpha.point(lambda p: 255 if p > 15 else 0)
    bbox = mask.getbbox()
    if not bbox:
        return rgba

    left = max(0, bbox[0] - padding)
    top = max(0, bbox[1] - padding)
    right = min(rgba.width, bbox[2] + padding)
    bottom = min(rgba.height, bbox[3] + padding)
    return rgba.crop((left, top, right, bottom))


def extract_subject_png(image_bytes: bytes) -> bytes:
    """
    Rasmni o'qiydi, EXIF yo'nalishini to'g'rilaydi, orqa fonini olib tashlaydi
    (yoki shaffof bo'lsa saqlaydi) va 512px o'lchamga moslab PNG qaytaradi.
    """
    with Image.open(io.BytesIO(image_bytes)) as raw_img:
        img = ImageOps.exif_transpose(raw_img)

        if _has_transparent_background(img):
            rgba = img.convert("RGBA")
        else:
            rgb_buf = io.BytesIO()
            img.convert("RGB").save(rgb_buf, format="PNG")
            clean_bytes = remove_background(rgb_buf.getvalue())
            with Image.open(io.BytesIO(clean_bytes)) as clean_img:
                rgba = clean_img.convert("RGBA")

            # Agar GrabCut deyarli hamma pikselni o'chirib yuborsa, asl rasmga qaytish
            alpha = rgba.getchannel("A")
            small = alpha.resize((64, 64), Image.Resampling.NEAREST)
            opaque = sum(1 for a in small.getdata() if a > 20)
            if opaque < (64 * 64 * 0.01):
                rgba = img.convert("RGBA")

    cropped = _crop_to_subject(rgba, padding=4)
    cropped.thumbnail((STICKER_SIZE, STICKER_SIZE), Image.Resampling.LANCZOS)

    out_buf = io.BytesIO()
    cropped.save(out_buf, format="PNG")
    return out_buf.getvalue()


def _fit_text_layout(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    max_height: int,
) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, str, int, int]:
    """Matnni stiker kengligi va balandligiga mos shrift hamda qatorlarga bo'lish."""
    normalized = " ".join(text.strip().split())
    best_result = None

    for font_size in range(60, 22, -2):
        font = get_sticker_font(font_size)
        stroke_w = max(3, font_size // 10)
        spacing = max(4, font_size // 8)

        # Taxminiy qator sig'imi bo'yicha textwrap va aniq piksel tekshiruvi
        avg_char_w = max(1, font_size * 0.55)
        wrap_chars = max(8, int(max_width / avg_char_w))

        wrapped = textwrap.fill(normalized, width=wrap_chars, break_long_words=True)
        lines = wrapped.splitlines()

        # Agar qator kengligi oshib ketsa, qator kengligini toraytirish
        while wrap_chars > 6:
            bbox = draw.multiline_textbbox(
                (0, 0), wrapped, font=font, stroke_width=stroke_w, spacing=spacing, align="center"
            )
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            if tw <= max_width:
                break
            wrap_chars -= 2
            wrapped = textwrap.fill(normalized, width=wrap_chars, break_long_words=True)
            lines = wrapped.splitlines()

        bbox = draw.multiline_textbbox(
            (0, 0), wrapped, font=font, stroke_width=stroke_w, spacing=spacing, align="center"
        )
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]

        if tw <= max_width and th <= max_height and len(lines) <= 3:
            return font, wrapped, stroke_w, spacing

        best_result = (font, wrapped, stroke_w, spacing)

    return best_result  # eng kichik shrift varianti


def _render_sticker_canvas(
    subject_png_bytes: bytes,
    text: str | None = None,
    text_color: str = "white",
    text_position: str = "bottom",
) -> Image.Image:
    """
    Orqa foni tozalangan rasm va ixtiyoriy matndan 512x512 RGBA stiker kanvasini chizadi.
    """
    with Image.open(io.BytesIO(subject_png_bytes)) as src:
        subject = src.convert("RGBA")

    canvas = Image.new("RGBA", (STICKER_SIZE, STICKER_SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    clean_text = (text or "").strip()

    if not clean_text:
        margin = 12
        max_box = STICKER_SIZE - 2 * margin
        subject.thumbnail((max_box, max_box), Image.Resampling.LANCZOS)
        x = (STICKER_SIZE - subject.width) // 2
        y = (STICKER_SIZE - subject.height) // 2
        canvas.paste(subject, (x, y), subject)
    else:
        pad_x = 20
        pad_y = 14
        max_text_w = STICKER_SIZE - 2 * pad_x
        max_text_h = 165

        font, wrapped, stroke_w, spacing = _fit_text_layout(
            draw, clean_text, max_text_w, max_text_h
        )
        text_bbox = draw.multiline_textbbox(
            (STICKER_SIZE // 2, 0),
            wrapped,
            font=font,
            stroke_width=stroke_w,
            spacing=spacing,
            anchor="ma",
            align="center",
        )
        text_h = text_bbox[3] - text_bbox[1]

        # Obyekt uchun ajratilgan maydon (matn yuzni yopib qo'ymasligi uchun)
        gap = 12
        avail_h = max(240, STICKER_SIZE - text_h - pad_y * 2 - gap)
        avail_w = STICKER_SIZE - 24
        subject.thumbnail((avail_w, avail_h), Image.Resampling.LANCZOS)

        subj_x = (STICKER_SIZE - subject.width) // 2
        if text_position == "top":
            text_y = pad_y
            subj_area_top = text_y + text_h + gap
            subj_y = subj_area_top + max(0, (STICKER_SIZE - pad_y - subj_area_top - subject.height) // 2)
        else:
            text_y = STICKER_SIZE - pad_y - text_h
            subj_area_bottom = text_y - gap
            subj_y = pad_y + max(0, (subj_area_bottom - pad_y - subject.height) // 2)

        canvas.paste(subject, (subj_x, subj_y), subject)

        draw_y = text_y - text_bbox[1]
        fill_rgba, stroke_rgba = TEXT_COLORS.get(text_color, TEXT_COLORS["white"])
        # Matn aniqroq ko'rinishi uchun yengil soya + qalin kontur
        draw.multiline_text(
            (STICKER_SIZE // 2, draw_y + 3),
            wrapped,
            font=font,
            fill=(0, 0, 0, 140),
            stroke_width=stroke_w + 1,
            stroke_fill=(0, 0, 0, 140),
            anchor="ma",
            align="center",
            spacing=spacing,
        )
        draw.multiline_text(
            (STICKER_SIZE // 2, draw_y),
            wrapped,
            font=font,
            fill=fill_rgba,
            stroke_width=stroke_w,
            stroke_fill=stroke_rgba,
            anchor="ma",
            align="center",
            spacing=spacing,
        )

    return canvas


def _encode_webp(canvas: Image.Image) -> bytes:
    for quality in (92, 85, 75, 65, 50):
        out_buf = io.BytesIO()
        canvas.save(out_buf, format="WEBP", lossless=False, quality=quality, method=6)
        data = out_buf.getvalue()
        if len(data) <= MAX_STICKER_BYTES:
            return data
    return data


def _encode_png(canvas: Image.Image) -> bytes:
    out_buf = io.BytesIO()
    canvas.save(out_buf, format="PNG", optimize=True)
    return out_buf.getvalue()


def create_sticker_outputs(
    subject_png_bytes: bytes,
    text: str | None = None,
    text_color: str = "white",
    text_position: str = "bottom",
) -> tuple[bytes, bytes]:
    """
    Telegram stikeri uchun tayyor WEBP va yuklab olish uchun shaffof PNG baytlarini qaytaradi.
    """
    canvas = _render_sticker_canvas(subject_png_bytes, text, text_color, text_position)
    return _encode_webp(canvas), _encode_png(canvas)


def create_sticker_webp(
    subject_png_bytes: bytes,
    text: str | None = None,
    text_color: str = "white",
    text_position: str = "bottom",
) -> bytes:
    """
    Orqa foni tozalangan rasmga ixtiyoriy matn qo'shib,
    Telegram talablariga mos (512x512, <=512KB) shaffof WEBP stiker yasaydi.
    """
    canvas = _render_sticker_canvas(subject_png_bytes, text, text_color, text_position)
    return _encode_webp(canvas)
