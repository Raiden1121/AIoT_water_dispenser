"""Prepare offline fonts, SDG/LCD images, focused screenshots, and transparent brand PNGs.

Generates all presentation assets under ``docs/presentation/assets/`` for both
HTML5 and PPTX WaterDrop AIoT decks.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")

# Slush Design System palette (from frontend/src/index.css)
CARBON = "#000000"
PAPER_WHITE = "#ffffff"
SKY_WASH = "#dceeff"
ELECTRIC_BLUE = "#4da2ff"


def build_periodic_wave_path(
    *, start_x: int, periods: int, period: int, peak_y: int, trough_y: int
) -> str:
    """Replicate buildPeriodicWavePath() from ribbon-graphic.jsx."""
    handle = round(period * 0.18125)
    half = period // 2
    segments = [f"M{start_x} {trough_y}"]
    for i in range(periods):
        x0 = start_x + i * period
        mid_x = x0 + half
        end_x = x0 + period
        segments.append(
            f"C{x0 + handle} {trough_y} {mid_x - handle} {peak_y} {mid_x} {peak_y}"
        )
        segments.append(
            f"C{mid_x + handle} {peak_y} {end_x - handle} {trough_y} {end_x} {trough_y}"
        )
    return " ".join(segments)


def copy_assets(mappings: list[tuple[Path, Path]]) -> list[Path]:
    """Copy source files into target asset subdirectories."""
    written: list[Path] = []
    for src, dst in mappings:
        if not src.exists():
            raise FileNotFoundError(f"Missing source asset: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        written.append(dst)
    return written


def crop_screenshot(
    src: Path, dst: Path, box: tuple[int, int, int, int]
) -> Path:
    """Crop a screenshot cleanly without slicing text or chart axes."""
    if not src.exists():
        raise FileNotFoundError(f"Missing screenshot: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        cropped = img.crop(box)
        cropped.save(dst, format="PNG", optimize=True)
    return dst


def render_svg_to_transparent_png(
    svg_markup: str, out_path: Path, width: int, height: int
) -> Path:
    """Render inline SVG via headless Chrome with true RGBA transparency."""
    if not CHROME_EXE.exists():
        raise FileNotFoundError(f"Chrome executable not found at {CHROME_EXE}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_doc = (
        "<!doctype html>"
        "<html><head><meta charset='utf-8'>"
        "<style>"
        "html,body{margin:0;padding:0;width:100%;height:100%;overflow:hidden;background:transparent;}"
        "svg{display:block;width:100%;height:100%;}"
        "</style></head>"
        f"<body>{svg_markup}</body></html>"
    )

    with tempfile.TemporaryDirectory(dir=str(out_path.parent)) as tmp_dir:
        tmp_path = Path(tmp_dir)
        html_file = tmp_path / "render.html"
        user_data_dir = tmp_path / "chrome-profile"
        html_file.write_text(html_doc, encoding="utf-8")

        cmd = [
            str(CHROME_EXE),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            f"--user-data-dir={user_data_dir}",
            "--default-background-color=00000000",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--window-size={width},{height}",
            f"--screenshot={out_path}",
            html_file.as_uri(),
        ]
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=45, check=False
        )
        if result.returncode != 0 or not out_path.exists():
            raise RuntimeError(
                f"Chrome SVG render failed for {out_path.name} "
                f"(rc={result.returncode}): {result.stderr.strip()}"
            )

    # Verify exact dimensions, RGBA mode, and alpha transparency
    with Image.open(out_path) as img:
        rgba = img.convert("RGBA")
        if rgba.size != (width, height):
            rgba = rgba.crop((0, 0, width, height))
        extrema = rgba.getextrema()
        alpha_min, alpha_max = extrema[3]
        if alpha_min != 0 or alpha_max == 0:
            raise RuntimeError(
                f"Alpha verification failed for {out_path.name}: "
                f"alpha extrema=({alpha_min}, {alpha_max})"
            )
        rgba.save(out_path, format="PNG", optimize=True)

    return out_path


def build_brand_svgs() -> list[tuple[Path, str, int, int]]:
    """Build exact SVG markup matching ribbon-graphic.jsx and water-drop-logo.jsx."""
    hero_ribbon_path = build_periodic_wave_path(
        start_x=-800, periods=5, period=800, peak_y=104, trough_y=220
    )
    hero_highlight_path = build_periodic_wave_path(
        start_x=-800, periods=5, period=800, peak_y=90, trough_y=206
    )
    band_ribbon_path = build_periodic_wave_path(
        start_x=-800, periods=5, period=800, peak_y=52, trough_y=132
    )
    band_highlight_path = build_periodic_wave_path(
        start_x=-800, periods=5, period=800, peak_y=42, trough_y=122
    )

    ribbon_hero_svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" width="2400" height="470" viewBox="0 45 1200 235" fill="none">
      <path d="{hero_ribbon_path}" stroke="{CARBON}" stroke-width="74" stroke-linecap="round" />
      <path d="{hero_ribbon_path}" stroke="{ELECTRIC_BLUE}" stroke-width="68" stroke-linecap="round" />
      <path d="{hero_highlight_path}" stroke="{SKY_WASH}" stroke-width="12" stroke-linecap="round" />
    </svg>
    """.strip()

    ribbon_band_svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" width="2400" height="330" viewBox="0 10 1200 165" fill="none">
      <path d="{band_ribbon_path}" stroke="{CARBON}" stroke-width="54" stroke-linecap="round" />
      <path d="{band_ribbon_path}" stroke="{ELECTRIC_BLUE}" stroke-width="48" stroke-linecap="round" />
      <path d="{band_highlight_path}" stroke="{SKY_WASH}" stroke-width="10" stroke-linecap="round" stroke-dasharray="36 22" />
    </svg>
    """.strip()

    waterdrop_logo_svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512" fill="none">
      <circle cx="256" cy="256" r="248" fill="{PAPER_WHITE}" stroke="{CARBON}" stroke-width="12" />
      <svg x="51.2" y="51.2" width="409.6" height="409.6" viewBox="0 0 64 64" fill="none">
        <path
          d="M32 7C27 15 16 27 14 38C12.5 47.5 20 55 32 55C44 55 51.5 47.5 50 38C48 27 37 15 32 7Z"
          fill="{SKY_WASH}"
          stroke="{CARBON}"
          stroke-width="3"
          stroke-linejoin="round"
        />
        <path
          d="M21 38H25.5L28 33.5L30.5 41L33 28.5L36 43.5L39 35.5L41 38H44.5"
          stroke="{ELECTRIC_BLUE}"
          stroke-width="3"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
        <path
          d="M21 38H24.5M41.5 38H44.5"
          stroke="{CARBON}"
          stroke-width="3"
          stroke-linecap="round"
        />
        <path
          d="M41 24V30M38 27H44"
          stroke="{CARBON}"
          stroke-width="2.6"
          stroke-linecap="round"
        />
      </svg>
    </svg>
    """.strip()

    brand_dir = ASSETS_DIR / "brand"
    return [
        (brand_dir / "ribbon-hero.png", ribbon_hero_svg, 2400, 470),
        (brand_dir / "ribbon-band.png", ribbon_band_svg, 2400, 330),
        (brand_dir / "waterdrop-logo.png", waterdrop_logo_svg, 512, 512),
    ]


def main() -> None:
    """Execute full asset preparation and print an inventory summary."""
    fonts_src = REPO_ROOT / "frontend" / "node_modules" / "@fontsource"
    sdgs_src = REPO_ROOT / "frontend" / "src" / "assets" / "sdgs"
    lcd_src = REPO_ROOT / "raspberry_pi" / "recognition" / "assets"
    shots_src = REPO_ROOT / "docs" / "screenshots"

    copy_mappings = [
        # Fonts
        (
            fonts_src / "bowlby-one" / "files" / "bowlby-one-latin-400-normal.woff2",
            ASSETS_DIR / "fonts" / "bowlby-one-latin-400-normal.woff2",
        ),
        (
            fonts_src / "inter" / "files" / "inter-latin-500-normal.woff2",
            ASSETS_DIR / "fonts" / "inter-latin-500-normal.woff2",
        ),
        (
            fonts_src / "inter" / "files" / "inter-latin-700-normal.woff2",
            ASSETS_DIR / "fonts" / "inter-latin-700-normal.woff2",
        ),
        (
            fonts_src / "inter" / "files" / "inter-latin-800-normal.woff2",
            ASSETS_DIR / "fonts" / "inter-latin-800-normal.woff2",
        ),
        # SDGs
        (sdgs_src / "sdg-03-health.png", ASSETS_DIR / "sdgs" / "sdg-03-health.png"),
        (
            sdgs_src / "sdg-06-clean-water.png",
            ASSETS_DIR / "sdgs" / "sdg-06-clean-water.png",
        ),
        (
            sdgs_src / "sdg-12-responsible-consumption.png",
            ASSETS_DIR / "sdgs" / "sdg-12-responsible-consumption.png",
        ),
        (sdgs_src / "sdg-wheel.png", ASSETS_DIR / "sdgs" / "sdg-wheel.png"),
        # LCD 240x320 assets
        (
            lcd_src / "standby_240x320.png",
            ASSETS_DIR / "lcd" / "standby_240x320.png",
        ),
        (
            lcd_src / "standby_qr_240x320.png",
            ASSETS_DIR / "lcd" / "standby_qr_240x320.png",
        ),
        (lcd_src / "flow_240x320.png", ASSETS_DIR / "lcd" / "flow_240x320.png"),
        (
            lcd_src / "flow_complete_240x320.png",
            ASSETS_DIR / "lcd" / "flow_complete_240x320.png",
        ),
        # Clean full screenshots
        (
            shots_src / "login.png",
            ASSETS_DIR / "screenshots" / "login-clean.png",
        ),
        (
            shots_src / "status.png",
            ASSETS_DIR / "screenshots" / "status-clean.png",
        ),
    ]

    outputs = copy_assets(copy_mappings)

    # Focused screenshot crops (measured pixel boundaries, zero text/axis slicing)
    outputs.append(
        crop_screenshot(
            shots_src / "dashboard.png",
            ASSETS_DIR / "screenshots" / "dashboard-focus.png",
            (0, 0, 1440, 916),
        )
    )
    outputs.append(
        crop_screenshot(
            shots_src / "ai-advisor.png",
            ASSETS_DIR / "screenshots" / "ai-advisor-focus.png",
            (0, 120, 1440, 1556),
        )
    )

    # High-DPI transparent brand PNGs via headless Chrome
    for out_path, svg_markup, width, height in build_brand_svgs():
        outputs.append(render_svg_to_transparent_png(svg_markup, out_path, width, height))

    print("Prepared presentation assets:")
    for path in sorted(outputs):
        rel = path.relative_to(REPO_ROOT).as_posix()
        size_bytes = path.stat().st_size
        if path.suffix.lower() == ".png":
            with Image.open(path) as img:
                print(
                    f"  {rel}: {img.size[0]}x{img.size[1]} mode={img.mode} {size_bytes} bytes"
                )
        else:
            print(f"  {rel}: {size_bytes} bytes")


if __name__ == "__main__":
    main()
