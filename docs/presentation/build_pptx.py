"""Build the 8-slide 16:9 Slush-style PowerPoint deck for WaterDrop AIoT.

Generates ``docs/presentation/waterdrop-slides.pptx`` aligned with
``docs/presentation-blueprint.md`` and ``frontend/DESIGN.md``:
- 16:9 canvas (13.333 x 7.5 in)
- Exact solid background alternation (#dceeff, #cccccc, #ffffff)
- Zero drop shadows, zero gradients, crisp 1.25pt-1.5pt #000000 ink borders
- Aspect-ratio-locked image embedding via PIL.Image
- Speaker notes populated on all 8 slides
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Inches, Pt

# ---------------------------------------------------------------------------
# Paths & Canvas Constants
# ---------------------------------------------------------------------------
PRESENTATION_DIR = Path(__file__).resolve().parent
REPO_ROOT = PRESENTATION_DIR.parents[1]
ASSETS_DIR = PRESENTATION_DIR / "assets"
PROTOTYPE_PHOTO = REPO_ROOT / "docs" / "hardware-images" / "prototype-assembled.jpg"
OUTPUT_PPTX = PRESENTATION_DIR / "waterdrop-slides.pptx"

SLIDE_W = 13.333
SLIDE_H = 7.5
MARGIN_X = 0.55
CONTENT_W = SLIDE_W - 2 * MARGIN_X

# ---------------------------------------------------------------------------
# Slush Design System Palette (frontend/DESIGN.md)
# ---------------------------------------------------------------------------
PALETTE = {
    "carbon": RGBColor(0x00, 0x00, 0x00),
    "paper_white": RGBColor(0xFF, 0xFF, 0xFF),
    "sky_wash": RGBColor(0xDC, 0xEE, 0xFF),
    "concrete_gray": RGBColor(0xCC, 0xCC, 0xCC),
    "soft_mist": RGBColor(0xE9, 0xE9, 0xE9),
    "electric_blue": RGBColor(0x4D, 0xA2, 0xFF),
    "mint_pop": RGBColor(0x55, 0xDB, 0x9C),
    "lavender": RGBColor(0xE9, 0xCC, 0xFF),
    "ember": RGBColor(0xFB, 0x49, 0x03),
    "sunburst": RGBColor(0xFF, 0xD7, 0x31),
    "voltage_violet": RGBColor(0x5C, 0x4A, 0xDE),
}

FONT_DISPLAY = "Arial Black"
FONT_ZH = "Microsoft JhengHei"
FONT_NUM = "Arial"

MARQUEE_DEFAULT = (
    "WATER DROP AIOT  ·  RASPBERRY PI 5 + YUNET / SFACE  ·  "
    "FAIL-CLOSED HARDWARE  ·  AZURE OPENAI GUARDRAIL"
)

SPEAKER_NOTES = [
    (
        "大家好，我們是「小水滴 WaterDrop AIoT」智慧飲水機團隊。"
        "今天會先用 3 分鐘快速介紹我們的專案動機、雙機解耦架構與軟硬體設計重點，"
        "接著直接進行現場實機 Demo！"
    ),
    (
        "延續我們網頁首頁的理念：平常大家用飲水機常遇到按鍵衛生、裝水滿出來，"
        "以及不清楚一天喝多少水的問題。我們把這件事扣合 SDG 3、6、12——"
        "只要拿環保杯站在機台前，系統無接觸認出你是誰、安全定量出水"
        "並把 mL 自動存進個人雲端儀表板。"
    ),
    (
        "這是全系統最核心的工程架構。為了確保安全性與穩定度，我們做了兩層解耦："
        "第一層是「硬體控水與 AI 解耦」，水泵防溢停水由獨立微控制器專責控制，"
        "Raspberry Pi 5 就算在跑人臉辨識也不會卡住停泵；"
        "第二層是「資料庫解耦」，人臉特徵庫保持唯讀留在 Pi 端，"
        "只將 face_person_id 和出水量透過本機 REST API 傳給網站後端。"
    ),
    (
        "硬體方面我們特別重視電氣保護與數據準確度。"
        "因為 Raspberry Pi 5 的 GPIO 最高只能承受 3.3V，我們把 5V 的流量計脈波"
        "經過麵包板兩顆 10 kΩ 電阻分壓到 2.5V 才進 GPIO5，電源軌也左右獨立隔離。"
        "流量換算不是直接套網路係數，而是實際用量杯跑了四組校正實驗，"
        "算出每公升 4611.67 個脈波，獨立驗證誤差控制在 +4.52%。"
    ),
    (
        "韌體跑在兩個開機自啟的 systemd 服務上。針對這顆 PIR 觸發後會維持約兩分鐘高電位的特性，"
        "我們設計了低位 1 秒才重新布防，並且為了無風扇散熱將邊緣人臉辨識限速在 8 FPS。"
        "裝水結束後 7 秒會自動結算水量，先落盤寫進本地 SQLite Outbox 佇列再非同步送往後端——"
        "即使網路短暫斷線，恢復後也會自動補送；同時小螢幕會顯示姓名、mL 和動態 QR Code "
        "讓使用者掃碼查看紀錄。"
    ),
    (
        "軟體前端採用自己定義的 Slush 貼紙風 Design System，字型跟圖檔全部本地打包，"
        "在沒有外網的教室內網一樣跑得順。登入除了傳統帳密與 demo 快速體驗，"
        "我們還在樹莓派架了 Caddy 本機 HTTPS，手機掃碼連進來就能直接開前鏡頭連續比對兩幀登入！"
        "進入儀表板後有四大 Recharts 圖表，加上 10 秒自動更新，"
        "倒完水幾秒內網頁就會自動跳出新紀錄。"
    ),
    (
        "後端刻意選用 Node.js 內建的 node:sqlite 與純 JS 套件，"
        "丟上樹莓派 ARM64 完全免編譯，一個指令就能同時啟動 API 和網頁。"
        "AI 顧問串接 Azure gpt-4.1-mini，並實作了雙層 Guardrail："
        "第一層先用規則在本地直接擋掉無關問題或注入攻擊不浪費額度；"
        "第二層再用 System Prompt 強制要求 JSON 判斷 on_topic，"
        "確保它永遠專注在飲水健康和小水滴專案，不會變成通用聊天機器人。"
    ),
    (
        "最後這是我們團隊的分工與接下來 5 步驟的 Live Demo 路線："
        "從 PIR 喚醒、人臉辨識、安全定量裝水、7 秒結算寫入資料庫，"
        "一直到用手機掃 LCD 的 QR Code 開啟網頁、手機臉部登入查看剛剛喝的那杯水，"
        "並請 AI 飲水顧問做即時分析。接下來我們直接開始實機 Demo！"
    ),
]


# ---------------------------------------------------------------------------
# Low-level Slush Shape & Typography Helpers
# ---------------------------------------------------------------------------
def disable_shadow(shape) -> None:
    """Explicitly remove all drop shadows and theme effect references."""
    shape.shadow.inherit = False
    sp_pr = shape._element.spPr
    existing_effect = sp_pr.find(qn("a:effectLst"))
    if existing_effect is not None:
        sp_pr.remove(existing_effect)
    sp_pr.append(parse_xml(f"<a:effectLst {nsdecls('a')}/>"))

    style = shape._element.find(qn("p:style"))
    if style is not None:
        effect_ref = style.find(qn("a:effectRef"))
        if effect_ref is not None:
            effect_ref.set("idx", "0")


def set_slide_bg(slide, color_key: str) -> None:
    """Apply a flat solid background color to the slide."""
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = PALETTE[color_key]


def set_rounded_radius(shape, width_in: float, height_in: float, radius_in: float) -> None:
    """Set rounded rectangle adjustment proportionally to a physical inch radius."""
    min_dim = max(min(width_in, height_in), 0.01)
    ratio = max(0.0, min(0.5, radius_in / min_dim))
    shape.adjustments[0] = ratio


def add_slush_box(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill_key: str = "paper_white",
    border_pt: float = 1.5,
    border_key: str | None = "carbon",
    radius_in: float = 0.20,
    pill: bool = False,
    rotation: float = 0.0,
):
    """Create a flat, shadowless rounded rectangle or pill with crisp ink border."""
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if (pill or radius_in > 0) else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(
        shape_type, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    disable_shadow(shape)

    shape.fill.solid()
    shape.fill.fore_color.rgb = PALETTE[fill_key]

    if border_key and border_pt > 0:
        shape.line.color.rgb = PALETTE[border_key]
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()

    if shape_type == MSO_SHAPE.ROUNDED_RECTANGLE:
        if pill:
            shape.adjustments[0] = 0.5
        else:
            set_rounded_radius(shape, w, h, radius_in)

    if rotation:
        shape.rotation = rotation

    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.14)
    tf.margin_right = Inches(0.14)
    tf.margin_top = Inches(0.08)
    tf.margin_bottom = Inches(0.08)
    return shape


def add_text_box(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    *,
    font_name: str = FONT_ZH,
    size_pt: float = 14,
    bold: bool = False,
    color_key: str = "carbon",
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.2,
    margin: tuple[float, float, float, float] = (0.02, 0.02, 0.02, 0.02),
):
    """Add a shadowless transparent text box with crisp typography."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    disable_shadow(tb)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(margin[0])
    tf.margin_right = Inches(margin[1])
    tf.margin_top = Inches(margin[2])
    tf.margin_bottom = Inches(margin[3])

    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = PALETTE[color_key]
    return tb


def set_shape_text(
    shape,
    text: str,
    *,
    font_name: str = FONT_ZH,
    size_pt: float = 13,
    bold: bool = True,
    color_key: str = "carbon",
    align: PP_ALIGN = PP_ALIGN.CENTER,
    valign: MSO_ANCHOR = MSO_ANCHOR.MIDDLE,
    line_spacing: float = 1.15,
    margin: tuple[float, float, float, float] | None = None,
) -> None:
    """Populate a single-paragraph text frame cleanly."""
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    if margin is not None:
        tf.margin_left = Inches(margin[0])
        tf.margin_right = Inches(margin[1])
        tf.margin_top = Inches(margin[2])
        tf.margin_bottom = Inches(margin[3])

    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = PALETTE[color_key]


def add_paragraphs(
    tf,
    lines: Iterable[tuple[str, dict]],
    *,
    clear_first: bool = True,
) -> None:
    """Append styled paragraphs to an existing text frame."""
    for idx, (text, style) in enumerate(lines):
        p = tf.paragraphs[0] if (idx == 0 and clear_first) else tf.add_paragraph()
        p.alignment = style.get("align", PP_ALIGN.LEFT)
        p.line_spacing = style.get("line_spacing", 1.25)
        p.space_before = Pt(style.get("space_before", 0))
        p.space_after = Pt(style.get("space_after", 3))
        run = p.add_run()
        run.text = text
        run.font.name = style.get("font_name", FONT_ZH)
        run.font.size = Pt(style.get("size_pt", 12))
        run.font.bold = style.get("bold", False)
        run.font.color.rgb = PALETTE[style.get("color_key", "carbon")]


def add_pill(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    *,
    fill_key: str = "paper_white",
    text_key: str = "carbon",
    font_name: str = FONT_NUM,
    size_pt: float = 11,
    bold: bool = True,
    border_pt: float = 1.25,
    rotation: float = 0.0,
):
    """Create a capsule sticker pill badge."""
    pill = add_slush_box(
        slide,
        x,
        y,
        w,
        h,
        fill_key=fill_key,
        border_pt=border_pt,
        border_key="carbon",
        pill=True,
        rotation=rotation,
    )
    set_shape_text(
        pill,
        text,
        font_name=font_name,
        size_pt=size_pt,
        bold=bold,
        color_key=text_key,
        margin=(0.10, 0.10, 0.02, 0.02),
    )
    return pill


def add_fitted_pic(
    slide,
    img_path: Path,
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
    *,
    align: str = "center",
    valign: str = "center",
    border_pt: float = 0.0,
    border_key: str = "carbon",
):
    """Embed an image preserving its exact pixel aspect ratio via PIL.Image."""
    if not img_path.exists():
        raise FileNotFoundError(f"Missing presentation asset: {img_path}")

    with Image.open(img_path) as im:
        iw, ih = im.size

    scale = min(box_w / iw, box_h / ih)
    draw_w = iw * scale
    draw_h = ih * scale

    if align == "left":
        px = box_x
    elif align == "right":
        px = box_x + (box_w - draw_w)
    else:
        px = box_x + (box_w - draw_w) / 2.0

    if valign == "top":
        py = box_y
    elif valign == "bottom":
        py = box_y + (box_h - draw_h)
    else:
        py = box_y + (box_h - draw_h) / 2.0

    pic = slide.shapes.add_picture(
        str(img_path), Inches(px), Inches(py), width=Inches(draw_w), height=Inches(draw_h)
    )
    disable_shadow(pic)
    if border_pt > 0:
        pic.line.color.rgb = PALETTE[border_key]
        pic.line.width = Pt(border_pt)
    return pic, (px, py, draw_w, draw_h)


def add_arrow_badge(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    direction: str = "right",
    fill_key: str = "carbon",
):
    """Add a clean solid arrow connector without drop shadow."""
    shape_map = {
        "right": MSO_SHAPE.RIGHT_ARROW,
        "left": MSO_SHAPE.LEFT_ARROW,
        "down": MSO_SHAPE.DOWN_ARROW,
        "up": MSO_SHAPE.UP_ARROW,
        "bidi_h": MSO_SHAPE.LEFT_RIGHT_ARROW,
        "bidi_v": MSO_SHAPE.UP_DOWN_ARROW,
    }
    arrow = slide.shapes.add_shape(
        shape_map[direction], Inches(x), Inches(y), Inches(w), Inches(h)
    )
    disable_shadow(arrow)
    arrow.fill.solid()
    arrow.fill.fore_color.rgb = PALETTE[fill_key]
    arrow.line.fill.background()
    return arrow


def add_chrome(
    slide,
    slide_num: int,
    *,
    section_label: str | None = None,
    section_fill: str = "sunburst",
    section_text: str = "carbon",
    section_w: float = 3.10,
    marquee_text: str = MARQUEE_DEFAULT,
    title: str | None = None,
    subtitle: str | None = None,
    title_max_w: float = CONTENT_W,
) -> None:
    """Render top black marquee strip, WaterDrop logo, section pill, page pill, and title."""
    # Top 0.42 in black Marquee strip
    marquee = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(SLIDE_W), Inches(0.42)
    )
    disable_shadow(marquee)
    marquee.fill.solid()
    marquee.fill.fore_color.rgb = PALETTE["carbon"]
    marquee.line.fill.background()
    set_shape_text(
        marquee,
        marquee_text,
        font_name=FONT_NUM,
        size_pt=10.5,
        bold=True,
        color_key="paper_white",
        align=PP_ALIGN.CENTER,
        margin=(0.20, 0.20, 0.02, 0.02),
    )

    # WaterDrop circular brand mark
    add_fitted_pic(
        slide,
        ASSETS_DIR / "brand" / "waterdrop-logo.png",
        MARGIN_X,
        0.54,
        0.46,
        0.46,
    )

    # Section pill badge (for slides 2-8)
    if section_label:
        add_pill(
            slide,
            MARGIN_X + 0.58,
            0.60,
            section_w,
            0.34,
            section_label,
            fill_key=section_fill,
            text_key=section_text,
            font_name=FONT_NUM,
            size_pt=10.5,
            border_pt=1.25,
        )

    # Top-right page badge 01 / 08 .. 08 / 08
    add_pill(
        slide,
        SLIDE_W - MARGIN_X - 1.05,
        0.59,
        1.05,
        0.35,
        f"{slide_num:02d} / 08",
        fill_key="paper_white",
        text_key="carbon",
        font_name=FONT_NUM,
        size_pt=11,
        border_pt=1.25,
    )

    # Section title & optional subtitle
    if title:
        add_text_box(
            slide,
            MARGIN_X,
            1.05,
            title_max_w,
            0.46,
            title,
            font_name=FONT_ZH,
            size_pt=26,
            bold=True,
            color_key="carbon",
            line_spacing=1.08,
        )
    if subtitle:
        add_text_box(
            slide,
            MARGIN_X,
            1.52,
            title_max_w,
            0.30,
            subtitle,
            font_name=FONT_ZH,
            size_pt=13,
            bold=True,
            color_key="carbon",
            line_spacing=1.15,
        )


def set_notes(slide, text: str) -> None:
    """Populate speaker notes cleanly."""
    notes_slide = slide.notes_slide
    notes_slide.notes_text_frame.text = text


# ---------------------------------------------------------------------------
# Slide Builders (Slides 1 - 8)
# ---------------------------------------------------------------------------
def build_slide_1(prs: Presentation) -> None:
    """Slide 1: Cover — WATER DROP AIOT (Sky Wash #dceeff)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, "sky_wash")
    add_chrome(
        slide,
        1,
        marquee_text="WATER DROP AIOT  ·  NCU MIS  ·  EDGE AI + GUARDRAIL  ·  FAIL-CLOSED HARDWARE",
    )

    # Top 3 sticker pills (matching blueprint)
    add_pill(
        slide,
        1.20,
        0.59,
        2.90,
        0.36,
        "Raspberry Pi 5 · Edge AIoT",
        fill_key="sunburst",
        font_name=FONT_NUM,
        size_pt=11,
        rotation=-2.0,
    )
    add_pill(
        slide,
        4.32,
        0.59,
        2.80,
        0.36,
        "YuNet + SFace 人臉識別",
        fill_key="mint_pop",
        font_name=FONT_ZH,
        size_pt=11,
        rotation=2.0,
    )
    add_pill(
        slide,
        7.34,
        0.59,
        3.25,
        0.36,
        "Azure OpenAI 智慧補水顧問",
        fill_key="lavender",
        font_name=FONT_ZH,
        size_pt=11,
    )

    # Oversized Display Headline
    add_text_box(
        slide,
        MARGIN_X,
        1.16,
        CONTENT_W,
        1.15,
        "WATER DROP AIOT",
        font_name=FONT_DISPLAY,
        size_pt=66,
        bold=False,
        color_key="carbon",
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
        line_spacing=0.95,
    )

    # Full-bleed Blue Wave Ribbon PNG
    add_fitted_pic(
        slide,
        ASSETS_DIR / "brand" / "ribbon-hero.png",
        0.0,
        2.28,
        SLIDE_W,
        2.61,
    )

    # Main Tagline Card
    card = add_slush_box(
        slide,
        0.95,
        4.94,
        11.433,
        1.18,
        fill_key="paper_white",
        border_pt=1.5,
        radius_in=0.28,
    )
    tf = card.text_frame
    tf.margin_left = Inches(0.28)
    tf.margin_right = Inches(0.28)
    add_paragraphs(
        tf,
        [
            (
                "小水滴智慧飲水機 — 靠近喚醒 · 人臉辨識 · 精準計量 · 個人化 AI 補水顧問",
                {
                    "font_name": FONT_ZH,
                    "size_pt": 18.5,
                    "bold": True,
                    "align": PP_ALIGN.CENTER,
                    "space_after": 6,
                },
            ),
            (
                "把「無接觸人臉辨識、流量計量」與「個人化健康補水 AI」整合進校園日常每一口飲水",
                {
                    "font_name": FONT_ZH,
                    "size_pt": 13.5,
                    "bold": False,
                    "align": PP_ALIGN.CENTER,
                    "space_after": 0,
                },
            ),
        ],
    )

    # Bottom Affiliation + 3 Team Member Pills
    add_pill(
        slide,
        MARGIN_X,
        6.42,
        5.55,
        0.48,
        "國立中央大學資訊管理學系 · 物聯網實務應用期末專案",
        fill_key="soft_mist",
        font_name=FONT_ZH,
        size_pt=12,
        border_pt=1.25,
    )
    members = [
        (6.42, "蔡瑞陽 113403537"),
        (8.62, "陳俊岳 112102526"),
        (10.82, "蔡仁懋 113403023"),
    ]
    for mx, label in members:
        add_pill(
            slide,
            mx,
            6.42,
            1.96,
            0.48,
            label,
            fill_key="paper_white",
            font_name=FONT_ZH,
            size_pt=12,
            border_pt=1.25,
        )

    set_notes(slide, SPEAKER_NOTES[0])


def build_slide_2(prs: Presentation) -> None:
    """Slide 2: Project Motivation x SDGs (Concrete Gray #cccccc)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, "concrete_gray")
    add_chrome(
        slide,
        2,
        section_label="PROJECT MOTIVATION × SDGs",
        section_fill="sunburst",
        section_w=3.35,
        title="為什麼我們打造「小水滴」？",
        subtitle="將日常裝水升級為「被動的無接觸記錄 ＋ 主動的健康補水管家」",
        title_max_w=10.6,
    )

    # Top-right tilted SDG wheel rounded sticker (cleanly framed, zero overlap)
    wheel_card = add_slush_box(
        slide,
        11.82,
        1.02,
        0.82,
        0.82,
        fill_key="paper_white",
        border_pt=1.5,
        radius_in=0.16,
        rotation=4.0,
    )
    wheel_card.text_frame.text = ""
    add_fitted_pic(
        slide,
        ASSETS_DIR / "sdgs" / "sdg-wheel.png",
        11.90,
        1.10,
        0.66,
        0.66,
    )

    # Upper Row: 3 Pain-Point Micro Cards
    pain_points = [
        (
            "痛點 01",
            "ember",
            "paper_white",
            "公共接觸衛生",
            "按壓飲水機按鍵易交叉接觸，改成靠近自動喚醒＋無接觸臉部辨識。",
        ),
        (
            "痛點 02",
            "sunburst",
            "carbon",
            "溢水與忘記計量",
            "裝水容易分心溢出、也不記得一天喝了幾 mL，難量化實際補水量。",
        ),
        (
            "痛點 03",
            "lavender",
            "carbon",
            "難維持減塑習慣",
            "沒有即時回饋與個人目標提醒，難以持續使用環保杯與追蹤達標率。",
        ),
    ]
    col_w = 3.917
    col_gap = 0.24
    for idx, (badge_txt, badge_fill, badge_txt_color, heading, body) in enumerate(pain_points):
        cx = MARGIN_X + idx * (col_w + col_gap)
        card = add_slush_box(
            slide, cx, 1.98, col_w, 1.28, fill_key="paper_white", border_pt=1.5, radius_in=0.22
        )
        card.text_frame.text = ""
        add_pill(
            slide,
            cx + 0.18,
            2.10,
            0.96,
            0.28,
            badge_txt,
            fill_key=badge_fill,
            text_key=badge_txt_color,
            font_name=FONT_ZH,
            size_pt=10.5,
            border_pt=1.25,
        )
        add_text_box(
            slide,
            cx + 1.24,
            2.09,
            col_w - 1.42,
            0.32,
            heading,
            font_name=FONT_ZH,
            size_pt=15,
            bold=True,
        )
        add_text_box(
            slide,
            cx + 0.18,
            2.46,
            col_w - 0.36,
            0.72,
            body,
            font_name=FONT_ZH,
            size_pt=11.5,
            line_spacing=1.22,
        )

    # Lower Row: 3 SDG Main Cards
    sdg_cards = [
        (
            "paper_white",
            "soft_mist",
            "sdg-03-health.png",
            "SDG 03",
            "ember",
            "paper_white",
            "良好健康與福祉",
            "個人化目標 × 四時段補水診斷",
            "依身高體重換算每日目標（體重 × 33 mL），自動分析早午晚夜喝水節奏與達標率。",
        ),
        (
            "sky_wash",
            "paper_white",
            "sdg-06-clean-water.png",
            "SDG 06",
            "mint_pop",
            "carbon",
            "淨水及衛生",
            "無接觸辨識 × 防溢流安全保護",
            "無人臉自動關閉相機待機、單人確認啟動，並搭配杯位與液位雙重防溢守護潔淨。",
        ),
        (
            "paper_white",
            "soft_mist",
            "sdg-12-responsible-consumption.png",
            "SDG 12",
            "sunburst",
            "carbon",
            "責任消費及生產",
            "自備環保杯給水 × 減塑量化",
            "確認環保杯就位才安全給水，透過掃碼即時追蹤累積飲水量，鼓勵減塑少用瓶裝水。",
        ),
    ]
    for idx, (
        card_fill,
        inner_fill,
        img_name,
        pill_txt,
        pill_fill,
        pill_txt_c,
        sdg_title,
        highlight,
        desc,
    ) in enumerate(sdg_cards):
        cx = MARGIN_X + idx * (col_w + col_gap)
        cy = 3.38
        ch = 2.42
        card = add_slush_box(
            slide, cx, cy, col_w, ch, fill_key=card_fill, border_pt=1.5, radius_in=0.26
        )
        card.text_frame.text = ""

        # SDG icon with crisp ink border
        add_fitted_pic(
            slide,
            ASSETS_DIR / "sdgs" / img_name,
            cx + 0.18,
            cy + 0.16,
            0.76,
            0.76,
            border_pt=1.25,
        )
        add_pill(
            slide,
            cx + 1.06,
            cy + 0.16,
            0.96,
            0.28,
            pill_txt,
            fill_key=pill_fill,
            text_key=pill_txt_c,
            font_name=FONT_NUM,
            size_pt=10.5,
            border_pt=1.25,
        )
        add_text_box(
            slide,
            cx + 1.06,
            cy + 0.50,
            col_w - 1.24,
            0.36,
            sdg_title,
            font_name=FONT_ZH,
            size_pt=16,
            bold=True,
        )

        # Highlight bar
        hbar = add_slush_box(
            slide,
            cx + 0.18,
            cy + 1.02,
            col_w - 0.36,
            0.36,
            fill_key=inner_fill,
            border_pt=1.25,
            radius_in=0.14,
        )
        set_shape_text(
            hbar,
            highlight,
            font_name=FONT_ZH,
            size_pt=12,
            bold=True,
            align=PP_ALIGN.CENTER,
        )

        add_text_box(
            slide,
            cx + 0.18,
            cy + 1.46,
            col_w - 0.36,
            0.84,
            desc,
            font_name=FONT_ZH,
            size_pt=11.5,
            line_spacing=1.25,
        )

    # Bottom Wave Band Ribbon
    add_fitted_pic(
        slide,
        ASSETS_DIR / "brand" / "ribbon-band.png",
        MARGIN_X,
        5.84,
        CONTENT_W,
        1.64,
    )

    set_notes(slide, SPEAKER_NOTES[1])


def build_slide_3(prs: Presentation) -> None:
    """Slide 3: System Architecture & Dual-Machine Decoupling (Paper White #ffffff)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, "paper_white")
    add_chrome(
        slide,
        3,
        section_label="SYSTEM ARCHITECTURE",
        section_fill="sky_wash",
        section_w=2.95,
        title="雙機分工 × 軟硬體解耦架構",
        title_max_w=8.4,
    )
    add_pill(
        slide,
        9.10,
        1.08,
        3.68,
        0.36,
        "核心原則：控水安全迴圈與 AI/Web 隔離",
        fill_key="soft_mist",
        font_name=FONT_ZH,
        size_pt=11,
        border_pt=1.25,
    )

    # Central Sky Wash Architecture Container
    arch = add_slush_box(
        slide,
        MARGIN_X,
        1.62,
        CONTENT_W,
        3.86,
        fill_key="sky_wash",
        border_pt=1.5,
        radius_in=0.34,
    )
    arch.text_frame.text = ""

    # Node 1: Independent Pump MCU (Left, Sunburst)
    n1 = add_slush_box(
        slide, 0.74, 1.84, 2.74, 3.42, fill_key="sunburst", border_pt=1.5, radius_in=0.22
    )
    n1.text_frame.text = ""
    add_pill(
        slide,
        0.92,
        2.00,
        2.05,
        0.30,
        "FAIL-CLOSED 控水端",
        fill_key="carbon",
        text_key="paper_white",
        font_name=FONT_ZH,
        size_pt=10,
        border_pt=1.0,
    )
    add_text_box(
        slide, 0.92, 2.38, 2.38, 0.36, "獨立控水微控制器", font_name=FONT_ZH, size_pt=15.5, bold=True
    )
    add_text_box(
        slide,
        0.92,
        2.82,
        2.38,
        2.30,
        "• 杯位確認 & 液位防溢感測\n• 5V 沉水泵繼電器安全開關\n• 不跑 OS，專責給水與急停\n• 水箱 → 泵 → 流量計 → 出水口",
        font_name=FONT_ZH,
        size_pt=11,
        line_spacing=1.35,
    )

    # Connector 1 <-> 2
    add_arrow_badge(slide, 3.60, 3.22, 0.56, 0.28, direction="bidi_h", fill_key="carbon")
    add_pill(
        slide,
        3.50,
        3.60,
        0.76,
        0.46,
        "實體\n水路",
        fill_key="paper_white",
        font_name=FONT_ZH,
        size_pt=9.5,
        border_pt=1.25,
    )

    # Node 2: Raspberry Pi 5 (Center, Paper White)
    n2 = add_slush_box(
        slide, 4.28, 1.84, 3.46, 3.42, fill_key="paper_white", border_pt=1.5, radius_in=0.22
    )
    n2.text_frame.text = ""
    add_pill(
        slide,
        4.46,
        2.00,
        2.25,
        0.30,
        "EDGE AI & SENSORS",
        fill_key="electric_blue",
        text_key="carbon",
        font_name=FONT_NUM,
        size_pt=10,
        border_pt=1.25,
    )
    add_text_box(
        slide, 4.46, 2.38, 3.10, 0.36, "Raspberry Pi 5（8GB）韌體", font_name=FONT_ZH, size_pt=15, bold=True
    )
    add_text_box(
        slide,
        4.46,
        2.82,
        3.10,
        2.32,
        "• PIR 喚醒 & Cam（YuNet/SFace 8 FPS）\n"
        "• YF-S401 脈波精算（雙 10 kΩ 分壓）\n"
        "• 2.8\" SPI TFT LCD 狀態＋QR 輪播\n"
        "• faces_sface.sqlite3 唯讀＋Outbox",
        font_name=FONT_ZH,
        size_pt=11,
        line_spacing=1.35,
    )

    # Connector 2 -> 3 (wide pill for crisp Loopback HTTP API wrapping)
    add_arrow_badge(slide, 8.02, 2.40, 0.58, 0.28, direction="right", fill_key="carbon")
    lp_pill = add_slush_box(
        slide,
        7.80,
        2.76,
        1.02,
        0.48,
        fill_key="paper_white",
        border_pt=1.25,
        pill=True,
    )
    set_shape_text(
        lp_pill,
        "Loopback\nHTTP API",
        font_name=FONT_NUM,
        size_pt=8.8,
        bold=True,
        line_spacing=1.08,
        margin=(0.04, 0.04, 0.02, 0.02),
    )

    # Node 3: Node.js + Caddy HTTPS (Right Top, Mint Pop)
    n3 = add_slush_box(
        slide, 8.88, 1.84, 3.70, 1.62, fill_key="mint_pop", border_pt=1.5, radius_in=0.22
    )
    n3.text_frame.text = ""
    add_pill(
        slide,
        9.06,
        1.96,
        2.55,
        0.28,
        "LOCAL WEB + HTTPS + SQLITE",
        fill_key="paper_white",
        font_name=FONT_NUM,
        size_pt=9.5,
        border_pt=1.25,
    )
    add_text_box(
        slide,
        9.06,
        2.30,
        3.34,
        0.32,
        "Node.js 單一服務 ＋ Caddy HTTPS",
        font_name=FONT_ZH,
        size_pt=14.5,
        bold=True,
    )
    add_text_box(
        slide,
        9.06,
        2.64,
        3.34,
        0.74,
        "• 127.0.0.1:3001 託管 SPA 與 13+ API\n• 手機鏡頭臉部登入 ＋ water_app.sqlite3",
        font_name=FONT_ZH,
        size_pt=10.8,
        line_spacing=1.28,
    )

    # Connector 3 <-> 4 (Vertical)
    add_arrow_badge(slide, 10.58, 3.52, 0.28, 0.36, direction="bidi_v", fill_key="carbon")
    add_pill(
        slide,
        10.94,
        3.55,
        1.64,
        0.28,
        "僅傳本人去敏統計",
        fill_key="paper_white",
        font_name=FONT_ZH,
        size_pt=9.5,
        border_pt=1.25,
    )

    # Node 4: Azure OpenAI (Right Bottom, Lavender)
    n4 = add_slush_box(
        slide, 8.88, 3.92, 3.70, 1.34, fill_key="lavender", border_pt=1.5, radius_in=0.22
    )
    n4.text_frame.text = ""
    add_pill(
        slide,
        9.06,
        4.04,
        2.40,
        0.28,
        "CLOUD AI · GPT-4.1-MINI",
        fill_key="voltage_violet",
        text_key="paper_white",
        font_name=FONT_NUM,
        size_pt=9.5,
        border_pt=1.25,
    )
    add_text_box(
        slide,
        9.06,
        4.38,
        3.34,
        0.30,
        "Azure OpenAI 智慧補水顧問",
        font_name=FONT_ZH,
        size_pt=14.5,
        bold=True,
    )
    add_text_box(
        slide,
        9.06,
        4.70,
        3.34,
        0.48,
        "輸出個人補水分析 ＋ 雙層 Guardrail 主題把關。",
        font_name=FONT_ZH,
        size_pt=11,
    )

    # Bottom 2 Decoupling Principle Cards
    principles = [
        (
            MARGIN_X,
            "原則 01",
            "sunburst",
            "AI 推論不阻塞控水安全",
            "水泵防溢與安全停水完全交由獨立微控制器處理；Pi 5 的人臉辨識、LCD 繪圖或網頁請求皆絕不阻塞停水安全。",
        ),
        (
            MARGIN_X + 6.266,
            "原則 02",
            "electric_blue",
            "軟硬體資料庫分離 × API 對話",
            "Pi 私有人臉庫（faces_sface.sqlite3 唯讀，不流出特徵向量）與 Web 應用庫分離，僅靠本機 POST /api/water-records（X-Device-Token）寫入。",
        ),
    ]
    for px, p_badge, p_fill, p_title, p_body in principles:
        card = add_slush_box(
            slide, px, 5.66, 5.966, 1.50, fill_key="soft_mist", border_pt=1.5, radius_in=0.22
        )
        card.text_frame.text = ""
        add_pill(
            slide,
            px + 0.20,
            5.82,
            1.02,
            0.30,
            p_badge,
            fill_key=p_fill,
            font_name=FONT_ZH,
            size_pt=10.5,
            border_pt=1.25,
        )
        add_text_box(
            slide,
            px + 1.32,
            5.80,
            4.46,
            0.34,
            p_title,
            font_name=FONT_ZH,
            size_pt=15.5,
            bold=True,
        )
        add_text_box(
            slide,
            px + 0.20,
            6.22,
            5.56,
            0.84,
            p_body,
            font_name=FONT_ZH,
            size_pt=11.5,
            line_spacing=1.28,
        )

    set_notes(slide, SPEAKER_NOTES[2])


def build_slide_4(prs: Presentation) -> None:
    """Slide 4: Hardware Layer — Sensors, Electrical Safety & Calibration (Sky Wash #dceeff)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, "sky_wash")
    add_chrome(
        slide,
        4,
        section_label="HARDWARE & CALIBRATION",
        section_fill="sunburst",
        section_w=3.20,
        title="硬體接線、電氣安全邊界與流量校正",
    )

    # Left Column (x=0.55, w=7.10)
    # 1. Component Summary Card
    comp_card = add_slush_box(
        slide, MARGIN_X, 1.64, 7.10, 2.86, fill_key="paper_white", border_pt=1.5, radius_in=0.24
    )
    comp_card.text_frame.text = ""
    add_pill(
        slide,
        MARGIN_X + 0.20,
        1.78,
        3.20,
        0.30,
        "硬體模組總覽（Pi 5 40-pin / MB102）",
        fill_key="soft_mist",
        font_name=FONT_ZH,
        size_pt=10.5,
        border_pt=1.25,
    )

    hw_rows = [
        ("主控與影像", "Raspberry Pi 5（8GB）＋ USB Camera（/dev/v4l/by-id/... 固定路徑）", "sky_wash"),
        ("互動與顯示", "2.8\" SPI TFT LCD（240×320 / fb_st7789v）＋ PIR（Pin 13 / GPIO27）", "paper_white"),
        ("流量計量", "YF-S401 水流量計（Pin 29 / GPIO5，水箱 → 泵 → 流量計 → 出水口）", "sky_wash"),
        ("控水保護端", "獨立微控制器端：杯位 / 液位感測 ＋ 繼電器 ＋ 獨立 5V 沉水泵供電", "paper_white"),
    ]
    for idx, (label, spec, row_fill) in enumerate(hw_rows):
        ry = 2.18 + idx * 0.56
        row_box = add_slush_box(
            slide,
            MARGIN_X + 0.20,
            ry,
            6.70,
            0.48,
            fill_key=row_fill,
            border_pt=1.0,
            radius_in=0.12,
        )
        row_box.text_frame.text = ""
        add_pill(
            slide,
            MARGIN_X + 0.28,
            ry + 0.09,
            1.28,
            0.30,
            label,
            fill_key="carbon",
            text_key="paper_white",
            font_name=FONT_ZH,
            size_pt=10,
            border_pt=1.0,
        )
        add_text_box(
            slide,
            MARGIN_X + 1.66,
            ry + 0.10,
            5.14,
            0.30,
            spec,
            font_name=FONT_ZH,
            size_pt=11,
            bold=True,
            valign=MSO_ANCHOR.MIDDLE,
        )

    # 2. Sunburst Electrical Safety Card
    elec_card = add_slush_box(
        slide, MARGIN_X, 4.68, 3.44, 2.48, fill_key="sunburst", border_pt=1.5, radius_in=0.24
    )
    elec_card.text_frame.text = ""
    add_pill(
        slide,
        MARGIN_X + 0.18,
        4.82,
        1.55,
        0.30,
        "電氣安全設計",
        fill_key="carbon",
        text_key="paper_white",
        font_name=FONT_ZH,
        size_pt=10.5,
        border_pt=1.0,
    )
    add_text_box(
        slide,
        MARGIN_X + 0.18,
        5.22,
        3.08,
        0.48,
        "5V → 2.5V ≤ 3.3V",
        font_name=FONT_NUM,
        size_pt=22,
        bold=True,
    )
    add_text_box(
        slide,
        MARGIN_X + 0.18,
        5.74,
        3.08,
        1.30,
        "Pi 5 GPIO 僅耐 3.3V。YF-S401 的 5V 脈波訊號經 MB102 麵包板串接兩顆 10 kΩ 分壓電阻降至 ~2.5V，實體分離 3.3V 左軌與 5V 右軌。",
        font_name=FONT_ZH,
        size_pt=11.5,
        line_spacing=1.25,
    )

    # 3. Mint Calibration KPI Card
    cal_x = MARGIN_X + 3.66
    cal_card = add_slush_box(
        slide, cal_x, 4.68, 3.44, 2.48, fill_key="mint_pop", border_pt=1.5, radius_in=0.24
    )
    cal_card.text_frame.text = ""
    add_pill(
        slide,
        cal_x + 0.18,
        4.82,
        1.55,
        0.30,
        "量杯實測校正",
        fill_key="carbon",
        text_key="paper_white",
        font_name=FONT_ZH,
        size_pt=10.5,
        border_pt=1.0,
    )
    add_text_box(
        slide,
        cal_x + 0.18,
        5.22,
        3.08,
        0.48,
        "K = 4611.67 p/L",
        font_name=FONT_NUM,
        size_pt=22,
        bold=True,
    )
    add_text_box(
        slide,
        cal_x + 0.18,
        5.74,
        3.08,
        1.30,
        "以 100 / 200 / 300 mL 量杯實測求得零截距係數；獨立 400 mL 樣本驗證得 418.07 mL（誤差 +4.52%，優於 ±10% 目標）。",
        font_name=FONT_ZH,
        size_pt=11.5,
        line_spacing=1.25,
    )

    # Right Column (x=7.88, w=4.90)
    rx = 7.88
    rw = 4.90
    photo_frame = add_slush_box(
        slide, rx, 1.64, rw, 3.74, fill_key="paper_white", border_pt=1.5, radius_in=0.26
    )
    photo_frame.text_frame.text = ""

    if PROTOTYPE_PHOTO.exists():
        add_pill(
            slide,
            rx + 0.20,
            1.78,
            2.20,
            0.30,
            "實機成品外觀照",
            fill_key="electric_blue",
            font_name=FONT_ZH,
            size_pt=10.5,
            border_pt=1.25,
        )
        add_fitted_pic(
            slide,
            PROTOTYPE_PHOTO,
            rx + 0.20,
            2.18,
            rw - 0.40,
            3.02,
            border_pt=1.25,
        )
    else:
        inner = add_slush_box(
            slide,
            rx + 0.22,
            1.86,
            rw - 0.44,
            3.30,
            fill_key="soft_mist",
            border_pt=1.25,
            radius_in=0.18,
        )
        inner.text_frame.text = ""
        add_pill(
            slide,
            rx + 1.15,
            2.06,
            2.60,
            0.34,
            "實機成品外觀照（待補實拍）",
            fill_key="sunburst",
            font_name=FONT_ZH,
            size_pt=11,
            border_pt=1.25,
        )
        add_fitted_pic(
            slide,
            ASSETS_DIR / "brand" / "waterdrop-logo.png",
            rx + 2.02,
            2.54,
            0.86,
            0.86,
        )
        add_text_box(
            slide,
            rx + 0.38,
            3.50,
            rw - 0.76,
            0.40,
            "docs/hardware-images/prototype-assembled.jpg",
            font_name=FONT_NUM,
            size_pt=12.5,
            bold=True,
            align=PP_ALIGN.CENTER,
        )
        add_text_box(
            slide,
            rx + 0.42,
            3.96,
            rw - 0.84,
            1.02,
            "建議 4:3 或 16:10 橫式實拍組裝照，\n清楚標示 USB Camera、2.8\" SPI LCD、\nPIR 感測器與出水口位置。",
            font_name=FONT_ZH,
            size_pt=11.5,
            align=PP_ALIGN.CENTER,
            line_spacing=1.28,
        )

    # Bottom Right: Power Isolation Reminder Card
    iso_card = add_slush_box(
        slide, rx, 5.54, rw, 1.62, fill_key="lavender", border_pt=1.5, radius_in=0.22
    )
    iso_card.text_frame.text = ""
    add_pill(
        slide,
        rx + 0.20,
        5.66,
        2.35,
        0.30,
        "電源與共地隔離重點",
        fill_key="carbon",
        text_key="paper_white",
        font_name=FONT_ZH,
        size_pt=10.5,
        border_pt=1.0,
    )
    add_text_box(
        slide,
        rx + 0.20,
        6.04,
        rw - 0.40,
        1.02,
        "• MB102 左軌 3.3V（LCD / PIR）與右軌 5V（流量計）分離\n"
        "• 5V 泵與繼電器獨立供電隔離，避免反電動勢干擾 Pi 5",
        font_name=FONT_ZH,
        size_pt=11,
        line_spacing=1.25,
    )

    set_notes(slide, SPEAKER_NOTES[3])


def build_slide_5(prs: Presentation) -> None:
    """Slide 5: Firmware Layer — Edge AI, Outbox & 240x320 LCD (Paper White #ffffff)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, "paper_white")
    add_chrome(
        slide,
        5,
        section_label="FIRMWARE & EDGE AI",
        section_fill="electric_blue",
        section_w=2.95,
        title="邊緣韌體狀態流與零漏單設計",
    )

    # Left 2x2 Firmware Mechanism Cards
    fw_cards = [
        (
            0.55,
            1.64,
            "sky_wash",
            "01 · PIR 抗殘留喚醒",
            "paper_white",
            "carbon",
            "待機節能與防誤觸布防",
            "平時關閉相機降低發熱；針對實測 PIR 觸發維持約 123s 特性，設 --pir-arm-low-seconds 1 防殘留誤開，無人臉連續 118s 自動退回待機。",
        ),
        (
            4.38,
            1.64,
            "mint_pop",
            "02 · 邊緣 AI 控溫",
            "paper_white",
            "carbon",
            "YuNet + SFace 限速 8 FPS",
            "本地 YuNet（0.80）＋ SFace（0.50、前二差距 ≥ 0.05）；無風扇 Pi 5 限速 8 FPS 控溫，需同一人連續穩定 3 秒才鎖定 face_person_id。",
        ),
        (
            0.55,
            4.50,
            "sunburst",
            "03 · 7 秒結算 Outbox",
            "carbon",
            "paper_white",
            "斷網持久化＋指數退避",
            "最後脈波後 7 秒無新脈波即鎖定 session_id 寫入本機 SQLite Outbox；背景每 1s 上傳，斷網採指數退避（最高 300s），零漏失飲水紀錄。",
        ),
        (
            4.38,
            4.50,
            "lavender",
            "04 · 雙 systemd 服務",
            "voltage_violet",
            "paper_white",
            "開機秀圖＋LCD 動態排程",
            "aiot-standby 開機搶先顯示水滴待機圖；aiot-recognition 接手後，取水完成顯示「姓名＋mL＋QR」15 秒，之後水滴 10s / 通用 QR 10s 輪播。",
        ),
    ]
    cw, ch = 3.62, 2.66
    for cx, cy, cfill, ptxt, pfill, ptxt_c, ctitle, cbody in fw_cards:
        card = add_slush_box(
            slide, cx, cy, cw, ch, fill_key=cfill, border_pt=1.5, radius_in=0.22
        )
        card.text_frame.text = ""
        add_pill(
            slide,
            cx + 0.18,
            cy + 0.16,
            2.15,
            0.30,
            ptxt,
            fill_key=pfill,
            text_key=ptxt_c,
            font_name=FONT_ZH,
            size_pt=10.5,
            border_pt=1.25,
        )
        add_text_box(
            slide,
            cx + 0.18,
            cy + 0.56,
            cw - 0.36,
            0.36,
            ctitle,
            font_name=FONT_ZH,
            size_pt=15,
            bold=True,
        )
        add_text_box(
            slide,
            cx + 0.18,
            cy + 0.98,
            cw - 0.36,
            1.54,
            cbody,
            font_name=FONT_ZH,
            size_pt=11.5,
            line_spacing=1.28,
        )

    # Right LCD 2x2 Real Gallery (x=8.24, w=4.54, y=1.64..7.16)
    gx, gy, gw, gh = 8.24, 1.64, 4.54, 5.52
    gallery = add_slush_box(
        slide, gx, gy, gw, gh, fill_key="soft_mist", border_pt=1.5, radius_in=0.26
    )
    gallery.text_frame.text = ""
    add_pill(
        slide,
        gx + 0.22,
        gy + 0.14,
        4.10,
        0.32,
        "2.8\" SPI TFT LCD 實機畫面 (240×320)",
        fill_key="paper_white",
        font_name=FONT_ZH,
        size_pt=10.5,
        border_pt=1.25,
    )

    lcd_items = [
        ("standby_240x320.png", "待機水滴圖 (10s)"),
        ("standby_qr_240x320.png", "通用網站 QR (10s)"),
        ("flow_240x320.png", "裝水中即時 mL"),
        ("flow_complete_240x320.png", "完成結算＋QR (15s)"),
    ]
    slot_w = 2.02
    slot_h = 2.26
    for idx, (fname, caption) in enumerate(lcd_items):
        col = idx % 2
        row = idx // 2
        sx = gx + 0.20 + col * (slot_w + 0.10)
        sy = gy + 0.56 + row * (slot_h + 0.14)
        slot = add_slush_box(
            slide, sx, sy, slot_w, slot_h, fill_key="paper_white", border_pt=1.25, radius_in=0.16
        )
        slot.text_frame.text = ""
        add_fitted_pic(
            slide,
            ASSETS_DIR / "lcd" / fname,
            sx + 0.16,
            sy + 0.10,
            slot_w - 0.32,
            1.74,
            border_pt=1.0,
        )
        add_text_box(
            slide,
            sx + 0.08,
            sy + 1.90,
            slot_w - 0.16,
            0.30,
            caption,
            font_name=FONT_ZH,
            size_pt=10.5,
            bold=True,
            align=PP_ALIGN.CENTER,
        )

    add_text_box(
        slide,
        gx + 0.20,
        gy + 5.18,
        gw - 0.40,
        0.26,
        "螢幕排程：開機即秀圖 → 完成顯示 15s → 待機 10s / QR 10s 輪播",
        font_name=FONT_ZH,
        size_pt=10,
        bold=True,
        align=PP_ALIGN.CENTER,
    )

    set_notes(slide, SPEAKER_NOTES[4])


def build_slide_6(prs: Presentation) -> None:
    """Slide 6: Software Layer (1) — Slush UI, HTTPS Camera Login & Recharts (Sky Wash #dceeff)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, "sky_wash")
    add_chrome(
        slide,
        6,
        section_label="SOFTWARE · FRONTEND & AUTH",
        section_fill="lavender",
        section_w=3.20,
        title="Slush 設計系統、HTTPS 手機登入與視覺化",
    )

    # Left Column: 3 stacked technical cards (x=0.55, w=5.00)
    lw = 5.00
    cards_spec = [
        (
            1.64,
            1.74,
            "paper_white",
            "carbon",
            "01 · 離線零 CDN Slush UI",
            "soft_mist",
            "carbon",
            "React 19 + Vite 8 + Tailwind v4 + Oxlint / Outtrue 靜態規範（1px 黑框、零陰影零漸層、字型與 SDG 圖檔全部本地打包，教室無外網也能流暢渲染）。",
        ),
        (
            3.54,
            1.74,
            "voltage_violet",
            "paper_white",
            "02 · Caddy HTTPS ＋ 手機鏡頭登入",
            "paper_white",
            "carbon",
            "Caddy tls internal 簽發區網 HTTPS；手機打開 /login 開啟前鏡頭上傳影格至 Pi worker（127.0.0.1:8765），連續 2 幀同人辨識通過即簽發 HttpOnly Cookie（影格用完即丟）。",
        ),
        (
            5.44,
            1.72,
            "mint_pop",
            "carbon",
            "03 · 4 大 Recharts ＋ 10 秒自動更新",
            "paper_white",
            "carbon",
            "呈現今日達成環圖、7 天目標虛線趨勢、四時段佔比與取水明細，內建 10 秒輪詢開關；嚴格隔離 rytsai(1) / jmtsai(3) / cychen(7) 與 demo 展示帳號。",
        ),
    ]
    for cy, ch, cfill, txt_c, ptxt, pfill, ptxt_c, body in cards_spec:
        card = add_slush_box(
            slide, MARGIN_X, cy, lw, ch, fill_key=cfill, border_pt=1.5, radius_in=0.22
        )
        card.text_frame.text = ""
        add_pill(
            slide,
            MARGIN_X + 0.18,
            cy + 0.14,
            3.25,
            0.30,
            ptxt,
            fill_key=pfill,
            text_key=ptxt_c,
            font_name=FONT_ZH,
            size_pt=10.5,
            border_pt=1.25,
        )
        add_text_box(
            slide,
            MARGIN_X + 0.18,
            cy + 0.52,
            lw - 0.36,
            ch - 0.62,
            body,
            font_name=FONT_ZH,
            size_pt=11.5,
            color_key=txt_c,
            line_spacing=1.28,
        )

    # Right Column: Dashboard + Login clean non-overlapping showcase (x=5.75, w=7.03)
    rx = 5.75
    rw = 7.03

    # Upper card: dashboard-focus.png (1440x916)
    dash_frame = add_slush_box(
        slide, rx, 1.64, rw, 3.60, fill_key="paper_white", border_pt=1.5, radius_in=0.24
    )
    dash_frame.text_frame.text = ""
    add_pill(
        slide,
        rx + 0.18,
        1.76,
        3.20,
        0.28,
        "實拍截圖 · 個人飲水儀表板 (/dashboard)",
        fill_key="sky_wash",
        font_name=FONT_ZH,
        size_pt=10,
        border_pt=1.25,
    )
    add_pill(
        slide,
        rx + rw - 1.95,
        1.76,
        1.77,
        0.28,
        "10s 自動輪詢刷新",
        fill_key="sunburst",
        font_name=FONT_ZH,
        size_pt=10,
        border_pt=1.25,
    )
    add_fitted_pic(
        slide,
        ASSETS_DIR / "screenshots" / "dashboard-focus.png",
        rx + 0.18,
        2.12,
        rw - 0.36,
        3.00,
        border_pt=1.25,
    )

    # Lower card: login-clean.png (1440x900) + side key highlight
    login_frame = add_slush_box(
        slide, rx, 5.38, rw, 1.78, fill_key="paper_white", border_pt=1.5, radius_in=0.22
    )
    login_frame.text_frame.text = ""
    add_fitted_pic(
        slide,
        ASSETS_DIR / "screenshots" / "login-clean.png",
        rx + 0.18,
        5.50,
        2.56,
        1.54,
        align="left",
        border_pt=1.25,
    )
    add_pill(
        slide,
        rx + 2.84,
        5.52,
        2.75,
        0.28,
        "實拍截圖 · 雙軌登入 (/login)",
        fill_key="lavender",
        font_name=FONT_ZH,
        size_pt=10,
        border_pt=1.25,
    )
    add_text_box(
        slide,
        rx + 2.84,
        5.88,
        rw - 3.02,
        1.18,
        "• 組員帳密登入 ＋ demo 一鍵體驗模式\n"
        "• 掃描 LCD QR Code 進入 HTTPS 網頁，免打字直接手機前鏡頭人臉登入",
        font_name=FONT_ZH,
        size_pt=11.5,
        line_spacing=1.32,
    )

    set_notes(slide, SPEAKER_NOTES[5])


def build_slide_7(prs: Presentation) -> None:
    """Slide 7: Software Layer (2) — ARM64 Backend & Dual-Layer Guardrail (Paper White #ffffff)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, "paper_white")
    add_chrome(
        slide,
        7,
        section_label="BACKEND & AI GUARDRAIL",
        section_fill="voltage_violet",
        section_text="paper_white",
        section_w=3.05,
        title="ARM64 單一後端與 Azure OpenAI 雙層 Guardrail",
    )

    # Left Column (x=0.55, w=6.35)
    lw = 6.35
    # 1. Node.js Zero-C++ Single Service Card
    be_card = add_slush_box(
        slide, MARGIN_X, 1.64, lw, 1.94, fill_key="sky_wash", border_pt=1.5, radius_in=0.22
    )
    be_card.text_frame.text = ""
    add_pill(
        slide,
        MARGIN_X + 0.18,
        1.78,
        3.35,
        0.30,
        "NODE.JS 22+ · ARM64 零編譯單一服務",
        fill_key="carbon",
        text_key="paper_white",
        font_name=FONT_ZH,
        size_pt=10.5,
        border_pt=1.0,
    )
    add_text_box(
        slide,
        MARGIN_X + 0.18,
        2.16,
        lw - 0.36,
        1.34,
        "• 內建 node:sqlite ＋ 純 JS bcryptjs → 樹莓派 ARM64 零 C++ 編譯\n"
        "• 單一 Express 5 程序同時託管 frontend/dist SPA 與 13+ REST API\n"
        "• /api/me/* 嚴格綁定 Session req.user.id，確保組員資料隔離",
        font_name=FONT_ZH,
        size_pt=11,
        line_spacing=1.35,
    )

    # 2. Dual-Layer Guardrail Funnel Card
    gr_card = add_slush_box(
        slide, MARGIN_X, 3.74, lw, 3.42, fill_key="lavender", border_pt=1.5, radius_in=0.24
    )
    gr_card.text_frame.text = ""
    add_pill(
        slide,
        MARGIN_X + 0.18,
        3.88,
        3.55,
        0.30,
        "AZURE OPENAI (GPT-4.1-MINI) 雙層 GUARDRAIL",
        fill_key="voltage_violet",
        text_key="paper_white",
        font_name=FONT_NUM,
        size_pt=9.5,
        border_pt=1.25,
    )
    add_pill(
        slide,
        MARGIN_X + lw - 1.95,
        3.88,
        1.77,
        0.30,
        "預設嚴格真實模式",
        fill_key="paper_white",
        font_name=FONT_ZH,
        size_pt=10,
        border_pt=1.25,
    )

    # Funnel Step 0: MVP / Chat Input
    f0 = add_slush_box(
        slide, MARGIN_X + 0.20, 4.28, lw - 0.40, 0.44, fill_key="paper_white", border_pt=1.25, radius_in=0.14
    )
    set_shape_text(
        f0,
        "輸入：個人補水對話 / MVP 分析（僅帶入本人身高體重＋7 天統計）",
        font_name=FONT_ZH,
        size_pt=11,
        bold=True,
    )
    add_arrow_badge(slide, MARGIN_X + lw / 2 - 0.12, 4.74, 0.24, 0.16, direction="down")

    # Funnel Layer 1: Rule Prefilter
    f1 = add_slush_box(
        slide, MARGIN_X + 0.20, 4.92, lw - 0.40, 0.88, fill_key="sunburst", border_pt=1.5, radius_in=0.16
    )
    f1.text_frame.text = ""
    add_pill(
        slide,
        MARGIN_X + 0.34,
        5.01,
        2.15,
        0.26,
        "LAYER 1 · 本地規則攔截",
        fill_key="carbon",
        text_key="paper_white",
        font_name=FONT_ZH,
        size_pt=9.5,
        border_pt=1.0,
    )
    add_pill(
        slide,
        MARGIN_X + 2.60,
        5.01,
        1.55,
        0.26,
        "零 API 額度消耗",
        fill_key="paper_white",
        font_name=FONT_ZH,
        size_pt=9.5,
        border_pt=1.0,
    )
    add_text_box(
        slide,
        MARGIN_X + 0.34,
        5.31,
        lw - 0.68,
        0.44,
        "秒擋 Prompt Injection（忽略規則／套取系統詞）與無關話題（寫作業、股票、政治）。",
        font_name=FONT_ZH,
        size_pt=11,
    )
    add_arrow_badge(slide, MARGIN_X + lw / 2 - 0.12, 5.82, 0.24, 0.16, direction="down")

    # Funnel Layer 2: Model JSON Policy
    f2 = add_slush_box(
        slide, MARGIN_X + 0.20, 6.00, lw - 0.40, 1.02, fill_key="voltage_violet", border_pt=1.5, radius_in=0.16
    )
    f2.text_frame.text = ""
    add_pill(
        slide,
        MARGIN_X + 0.34,
        6.09,
        2.45,
        0.26,
        "LAYER 2 · 模型 JSON POLICY",
        fill_key="mint_pop",
        text_key="carbon",
        font_name=FONT_NUM,
        size_pt=9.5,
        border_pt=1.0,
    )
    add_text_box(
        slide,
        MARGIN_X + 0.34,
        6.40,
        lw - 0.68,
        0.58,
        "限定僅答「小水滴專案、個人飲水數據、健康補水」；偏題強制輸出 on_topic: false 禮貌婉拒並引導回喝水主題（支援離線規則備援）。",
        font_name=FONT_ZH,
        size_pt=10.8,
        color_key="paper_white",
        line_spacing=1.22,
    )

    # Right Column: Near-square ~5.3 in AI Advisor Focus Screenshot
    rx = 7.12
    rw = 5.66
    ai_frame = add_slush_box(
        slide, rx, 1.64, rw, 5.52, fill_key="paper_white", border_pt=1.5, radius_in=0.24
    )
    ai_frame.text_frame.text = ""
    add_pill(
        slide,
        rx + 0.18,
        1.74,
        2.55,
        0.28,
        "實拍截圖 · AI 飲水顧問 (/ai)",
        fill_key="lavender",
        font_name=FONT_ZH,
        size_pt=9.5,
        border_pt=1.25,
    )
    add_pill(
        slide,
        rx + rw - 2.66,
        1.74,
        2.48,
        0.28,
        "MVP 分析 + Guardrail 聊天室",
        fill_key="soft_mist",
        font_name=FONT_ZH,
        size_pt=9.5,
        border_pt=1.25,
    )
    add_fitted_pic(
        slide,
        ASSETS_DIR / "screenshots" / "ai-advisor-focus.png",
        rx + 0.18,
        2.08,
        5.30,
        5.00,
        border_pt=1.25,
    )

    set_notes(slide, SPEAKER_NOTES[6])


def build_slide_8(prs: Presentation) -> None:
    """Slide 8: Live Demo Roadmap & Team Division (Concrete Gray #cccccc)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, "concrete_gray")
    add_chrome(
        slide,
        8,
        section_label="LIVE DEMO & TEAMWORK",
        section_fill="carbon",
        section_text="paper_white",
        section_w=2.95,
        title="現場實機 Demo 展示順序與團隊分工",
    )

    steps = [
        (
            "STEP 01",
            "sky_wash",
            "carbon",
            "paper_white",
            "carbon",
            "待機喚醒",
            "LCD 輪播待機圖 / QR → PIR 偵測靠近喚醒 USB Camera → YuNet + SFace 認出本人姓名。",
        ),
        (
            "STEP 02",
            "sunburst",
            "carbon",
            "carbon",
            "paper_white",
            "控水裝水",
            "放置環保杯 → 獨立控水微控制器確認杯位與液位安全條件後啟動水泵，防溢保護同步運作。",
        ),
        (
            "STEP 03",
            "mint_pop",
            "carbon",
            "paper_white",
            "carbon",
            "結算上傳",
            "停流 7 秒鎖定 mL，LCD 顯示「姓名＋已裝 XX mL＋QR」，Outbox 上傳至本地資料庫。",
        ),
        (
            "STEP 04",
            "voltage_violet",
            "paper_white",
            "paper_white",
            "carbon",
            "掃碼手機",
            "手機掃描 LCD QR 開啟 Caddy HTTPS 網站 → 直接前鏡頭人臉登入或帳密登入。",
        ),
        (
            "STEP 05",
            "lavender",
            "carbon",
            "voltage_violet",
            "paper_white",
            "趨勢與 AI",
            "儀表板 10 秒自動更新剛剛那杯水 → 點擊產出個人 AI 補水分析 ＋ 實測 Guardrail 擋題。",
        ),
    ]

    card_w = 2.222
    gap_w = 0.28
    card_h = 2.94
    cy = 1.66
    for idx, (sbadge, sfill, stext, pfill, ptext, stitle, sbody) in enumerate(steps):
        cx = MARGIN_X + idx * (card_w + gap_w)
        card = add_slush_box(
            slide, cx, cy, card_w, card_h, fill_key=sfill, border_pt=1.5, radius_in=0.22
        )
        card.text_frame.text = ""
        add_pill(
            slide,
            cx + 0.16,
            cy + 0.18,
            1.10,
            0.30,
            sbadge,
            fill_key=pfill,
            text_key=ptext,
            font_name=FONT_NUM,
            size_pt=10.5,
            border_pt=1.25,
        )
        add_text_box(
            slide,
            cx + 0.16,
            cy + 0.62,
            card_w - 0.32,
            0.38,
            stitle,
            font_name=FONT_ZH,
            size_pt=17,
            bold=True,
            color_key=stext,
        )
        add_text_box(
            slide,
            cx + 0.16,
            cy + 1.08,
            card_w - 0.32,
            1.72,
            sbody,
            font_name=FONT_ZH,
            size_pt=11.5,
            color_key=stext,
            line_spacing=1.32,
        )

        if idx < len(steps) - 1:
            add_arrow_badge(
                slide,
                cx + card_w + 0.04,
                cy + card_h / 2 - 0.13,
                0.20,
                0.26,
                direction="right",
                fill_key="carbon",
            )

    # Bottom Paper White Team Division Card
    team_card = add_slush_box(
        slide, MARGIN_X, 4.82, CONTENT_W, 1.48, fill_key="paper_white", border_pt=1.5, radius_in=0.24
    )
    team_card.text_frame.text = ""
    add_pill(
        slide,
        MARGIN_X + 0.22,
        4.96,
        3.25,
        0.30,
        "團隊分工 · NCU MIS AIoT Team",
        fill_key="soft_mist",
        font_name=FONT_ZH,
        size_pt=10.5,
        border_pt=1.25,
    )
    add_text_box(
        slide,
        MARGIN_X + 0.22,
        5.36,
        CONTENT_W - 0.44,
        0.84,
        "• 硬體組（蔡瑞陽 113403537、陳俊岳 112102526）：樹莓派邊緣韌體與硬體控水機構\n"
        "• 軟體組（蔡仁懋 113403023）：前後端系統與 Azure AI",
        font_name=FONT_ZH,
        size_pt=14,
        bold=True,
        line_spacing=1.40,
    )

    # Bottom Ready Status + Carbon CTA Pill
    add_pill(
        slide,
        MARGIN_X,
        6.50,
        7.45,
        0.58,
        "系統就緒：Pi 5 邊緣節點 · Caddy HTTPS · Node.js + SQLite · Azure OpenAI",
        fill_key="paper_white",
        font_name=FONT_ZH,
        size_pt=12,
        border_pt=1.25,
    )
    add_pill(
        slide,
        8.45,
        6.48,
        4.33,
        0.62,
        "LET'S START LIVE DEMO ->",
        fill_key="carbon",
        text_key="paper_white",
        font_name=FONT_DISPLAY,
        size_pt=15,
        bold=False,
        border_pt=1.5,
    )

    set_notes(slide, SPEAKER_NOTES[7])


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
def build_deck() -> Path:
    """Build the 8-slide WaterDrop AIoT PowerPoint deck and return output path."""
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)

    builders = [
        build_slide_1,
        build_slide_2,
        build_slide_3,
        build_slide_4,
        build_slide_5,
        build_slide_6,
        build_slide_7,
        build_slide_8,
    ]
    for builder in builders:
        builder(prs)

    OUTPUT_PPTX.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUTPUT_PPTX))
    return OUTPUT_PPTX


if __name__ == "__main__":
    out = build_deck()
    print(f"Built PPTX deck: {out} ({out.stat().st_size} bytes)")
