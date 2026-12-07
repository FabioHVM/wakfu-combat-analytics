"""In-memory PNG renderer for shareable match summaries."""

from functools import lru_cache
from io import BytesIO
from typing import Mapping, Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps

from config.constants import MAX_PLAYERS_PER_TEAM


CARD_SIZE = (800, 420)
_COLORS = {
    "background": "#07111d",
    "panel": "#0d1a29",
    "panel_light": "#122337",
    "border": "#24364a",
    "text": "#f0e6d2",
    "muted": "#9ba8b5",
    "gold": "#c8aa6e",
    "silver": "#b6c1cc",
    "blue": "#4b91f1",
    "red": "#e85b63",
    "green": "#42c29a",
}


@lru_cache(maxsize=32)
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = ("DejaVuSans-Bold.ttf", "arialbd.ttf") if bold else ("DejaVuSans.ttf", "arial.ttf")
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _truncate(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> str:
    if draw.textlength(text, font=font) <= max_width:
        return text
    shortened = text
    while shortened and draw.textlength(shortened + "…", font=font) > max_width:
        shortened = shortened[:-1]
    return shortened + "…" if shortened else ""


def _format_number(value: object) -> str:
    return f"{int(float(value or 0)):,}".replace(",", ".")


def _draw_neutral_icon(image: Image.Image, x: int, y: int, size: int) -> None:
    draw = ImageDraw.Draw(image)
    draw.ellipse((x, y, x + size - 1, y + size - 1), fill="#1b2a3a", outline="#718096", width=1)
    draw.ellipse((x + size * 0.38, y + size * 0.18, x + size * 0.62, y + size * 0.43), fill="#b6c1cc")
    draw.rounded_rectangle(
        (x + size * 0.25, y + size * 0.48, x + size * 0.75, y + size * 0.83),
        radius=max(2, size // 8),
        fill="#b6c1cc",
    )


def _draw_class_icon(
    image: Image.Image,
    x: int,
    y: int,
    size: int,
    icon_bytes: bytes | None,
) -> None:
    if not icon_bytes:
        _draw_neutral_icon(image, x, y, size)
        return

    with Image.open(BytesIO(icon_bytes)) as source:
        avatar = ImageOps.fit(
            source.convert("RGBA"),
            (size, size),
            method=Image.Resampling.LANCZOS,
        )
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    image.paste(avatar, (x, y), mask)
    ImageDraw.Draw(image).ellipse(
        (x, y, x + size - 1, y + size - 1),
        outline="#718096",
        width=1,
    )


def _draw_team(
    image: Image.Image,
    team: str,
    players: Sequence[Mapping],
    winner: str | None,
    icons: Mapping[str, bytes],
) -> None:
    draw = ImageDraw.Draw(image)
    is_blue = team == "Azul"
    color = _COLORS["blue"] if is_blue else _COLORS["red"]
    x1, x2 = (20, 390) if is_blue else (410, 780)
    draw.rounded_rectangle((x1, 72, x2, 252), radius=12, fill=_COLORS["panel"], outline=_COLORS["border"], width=1)

    score = 1 if winner == team else 0
    result = "VITÓRIA" if winner == team else "DERROTA" if winner in ("Azul", "Vermelho") else "INDEFINIDO"
    draw.text((x1 + 14, 83), f"{team.upper()}  {score}", fill=color, font=_font(17, True))
    result_width = draw.textlength(result, font=_font(9, True))
    draw.rounded_rectangle((x2 - result_width - 28, 83, x2 - 12, 101), radius=6, fill="#192838")
    draw.text((x2 - result_width - 20, 87), result, fill=color, font=_font(9, True))
    draw.line((x1 + 12, 108, x2 - 12, 108), fill=_COLORS["border"], width=1)

    for index, player in enumerate(players[:MAX_PLAYERS_PER_TEAM]):
        y = 116 + index * 21
        name = str(player.get("name") or "Jogador")
        class_name = str(player.get("class_name") or "Desconhecida")
        _draw_class_icon(image, x1 + 13, y, 17, icons.get(class_name))
        font = _font(11, name in (str(player.get("mvp_name") or ""), str(player.get("svp_name") or "")))
        max_name_width = 245
        draw.text(
            (x1 + 38, y + 2),
            _truncate(draw, name, font, max_name_width),
            fill=_COLORS["text"],
            font=font,
        )

        award = "MVP" if player.get("is_mvp") else "SVP" if player.get("is_svp") else ""
        if award:
            award_color = _COLORS["gold"] if award == "MVP" else _COLORS["silver"]
            pill_x = x2 - 48
            draw.rounded_rectangle((pill_x, y + 1, x2 - 12, y + 17), radius=5, fill="#1c2a38")
            draw.text((pill_x + 6, y + 3), award, fill=award_color, font=_font(8, True))


def gerar_card_compartilhavel(
    *,
    modo: str,
    turnos: int,
    equipes: Mapping[str, Sequence[Mapping]],
    vencedor: str | None,
    mvp: Mapping | None,
    svp: Mapping | None,
    score_tt: float,
    destaques: Mapping[str, Mapping],
    icones: Mapping[str, bytes] | None = None,
) -> bytes:
    """Render a compact 800x420 match card as PNG bytes without external I/O."""
    image = Image.new("RGB", CARD_SIZE, _COLORS["background"])
    draw = ImageDraw.Draw(image)

    draw.text((22, 16), "TickTatics.gg", fill=_COLORS["gold"], font=_font(22, True))
    draw.text((23, 45), "COMBAT ANALYTICS", fill=_COLORS["muted"], font=_font(9, True))
    draw.text((778, 20), str(modo or "Partida").upper(), fill=_COLORS["text"], font=_font(13, True), anchor="ra")
    draw.text((778, 43), f"{max(0, int(turnos))} TURNOS", fill=_COLORS["muted"], font=_font(10, True), anchor="ra")
    draw.line((20, 62, 780, 62), fill=_COLORS["border"], width=1)

    icon_map = icones or {}
    _draw_team(image, "Azul", equipes.get("Azul", ()), vencedor, icon_map)
    _draw_team(image, "Vermelho", equipes.get("Vermelho", ()), vencedor, icon_map)

    draw.rounded_rectangle((20, 263, 780, 315), radius=10, fill=_COLORS["panel_light"], outline=_COLORS["border"], width=1)
    mvp_name = str((mvp or {}).get("name") or "—")
    svp_name = str((svp or {}).get("name") or "—")
    draw.text((35, 275), "MVP", fill=_COLORS["gold"], font=_font(10, True))
    draw.text((35, 291), _truncate(draw, mvp_name, _font(12, True), 180), fill=_COLORS["text"], font=_font(12, True))
    draw.text((250, 275), "SVP", fill=_COLORS["silver"], font=_font(10, True))
    draw.text((250, 291), _truncate(draw, svp_name, _font(12, True), 180), fill=_COLORS["text"], font=_font(12, True))
    draw.line((468, 273, 468, 305), fill=_COLORS["border"], width=1)
    draw.text((490, 276), "SCORE TT", fill=_COLORS["muted"], font=_font(9, True))
    score_text = f"{float(score_tt):.1f}".replace(".", ",")
    draw.text((490, 289), f"{score_text} pts", fill=_COLORS["gold"], font=_font(16, True))

    draw.text((22, 326), "DESTAQUES DA PARTIDA", fill=_COLORS["muted"], font=_font(9, True))
    highlight_labels = ("Top Dano", "Top Cura", "Top Mitigação")
    for index, label in enumerate(highlight_labels):
        x1 = 20 + index * 257
        x2 = x1 + 243
        highlight = destaques.get(label) or {}
        name = str(highlight.get("name") or "—")
        value = highlight.get("value", 0)
        draw.rounded_rectangle((x1, 344, x2, 405), radius=9, fill=_COLORS["panel"], outline=_COLORS["border"], width=1)
        draw.text((x1 + 12, 352), label.upper(), fill=_COLORS["muted"], font=_font(9, True))
        detail = f"{name} · {_format_number(value)}"
        draw.text((x1 + 12, 372), _truncate(draw, detail, _font(11, True), 217), fill=_COLORS["text"], font=_font(11, True))

    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()
