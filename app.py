import base64
import hashlib
import html
import io
import zipfile
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

try:
    from PIL import Image, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

st.set_page_config(
    page_title="Dany & Cata",
    page_icon="✨",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Oculta márgenes, barra superior y pie de página de Streamlit para vista pantalla completa
st.markdown(
    """
    <style>
        #MainMenu, header, footer,
        [data-testid="stToolbar"],
        [data-testid="stDecoration"],
        [data-testid="stStatusWidget"] {
            display: none !important;
        }
        .stApp, [data-testid="stAppViewContainer"], .main, .block-container {
            padding: 0 !important;
            margin: 0 !important;
            max-width: 100% !important;
            overflow: hidden !important;
            background-color: #fbf7f2 !important;
        }
        iframe {
            position: fixed !important;
            top: 0 !important;
            left: 0 !important;
            width: 100vw !important;
            height: 100vh !important;
            border: none !important;
            display: block !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def _optimize_image(raw_bytes: bytes, ext: str) -> tuple[str, str]:
    """Optimiza tamaño y corrige orientación de cámara si Pillow está instalado."""
    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    mime = mime_map.get(ext.lower(), "image/jpeg")

    if HAS_PIL:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img = ImageOps.exif_transpose(img)
                if img.mode in ("RGBA", "P"):
                    img = img.convert("RGB")
                img.thumbnail((720, 720), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=84, optimize=True)
                return base64.b64encode(buf.getvalue()).decode("ascii"), "image/jpeg"
        except Exception:
            pass

    return base64.b64encode(raw_bytes).decode("ascii"), mime


def load_side_photos() -> tuple[list[str], str]:
    """Busca imágenes en cualquier subcarpeta o archivo .zip junto a app.py."""
    base_dir = Path(__file__).resolve().parent
    valid_exts = {".jpg", ".jpeg", ".png", ".webp"}
    ignored_dirs = {"venv", ".venv", "__pycache__", ".git", "node_modules"}
    seen_hashes: set[str] = set()
    data_uris: list[str] = []

    def add_photo(raw_bytes: bytes, suffix: str) -> None:
        digest = hashlib.md5(raw_bytes).hexdigest()
        if digest in seen_hashes:
            return
        seen_hashes.add(digest)
        b64, mime = _optimize_image(raw_bytes, suffix)
        data_uris.append(f"data:{mime};base64,{b64}")

    # 1. Leer primero TODOS los ZIP del proyecto.
    #    Así las fotos del archivo comprimido siempre entran al collage,
    #    incluso si también existen imágenes sueltas en alguna subcarpeta.
    zip_paths = sorted(
        (
            path for path in base_dir.rglob("*")
            if path.is_file()
            and path.suffix.lower() == ".zip"
            and not any(
                part in ignored_dirs or part.startswith(".")
                for part in path.relative_to(base_dir).parts
            )
        ),
        key=lambda p: str(p).lower(),
    )

    for zip_path in zip_paths:
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                for info in sorted(zf.infolist(), key=lambda item: item.filename.lower()):
                    if info.is_dir() or "__MACOSX" in info.filename:
                        continue

                    # Evita archivos ocultos o entradas que no sean fotografías.
                    zip_parts = Path(info.filename).parts
                    if any(part.startswith(".") for part in zip_parts):
                        continue

                    suffix = Path(info.filename).suffix.lower()
                    if suffix in valid_exts:
                        try:
                            add_photo(zf.read(info), suffix)
                        except (RuntimeError, OSError, zipfile.BadZipFile):
                            continue
        except (zipfile.BadZipFile, OSError):
            continue

    # 2. Añadir también imágenes sueltas, sin duplicar las que ya estaban en ZIP.
    for path in sorted(base_dir.rglob("*"), key=lambda p: str(p).lower()):
        if not path.is_file() or path.suffix.lower() not in valid_exts:
            continue
        if any(
            part in ignored_dirs or part.startswith(".")
            for part in path.relative_to(base_dir).parts
        ):
            continue
        try:
            add_photo(path.read_bytes(), path.suffix)
        except OSError:
            continue

    print(f"[D&C] Carpeta: {base_dir} | Fotos cargadas: {len(data_uris)}")

    if data_uris:
        return data_uris, ""

    found_names = sorted(p.name for p in base_dir.iterdir() if not p.name.startswith("."))
    files_text = ", ".join(found_names) if found_names else "(carpeta vacía)"
    alert_html = (
        '<div class="photo-alert edit-only">'
        f'<strong>No se encontraron fotos todavía.</strong> '
        f'Python revisó la carpeta <code>{html.escape(str(base_dir))}</code> '
        f'y solo vio: <code>{html.escape(files_text)}</code>. '
        'Asegúrate de tener <code>fc-share.zip</code> (o la carpeta <code>fc</code>) '
        'exactamente dentro de esa carpeta y recarga la página.'
        '</div>'
    )
    return data_uris, alert_html


def build_photo_decorations(photos: list[str]) -> tuple[str, str, str, str, str]:
    """Genera las polaroids animadas laterales, las cintas móviles y el collage interactivo."""
    if not photos:
        return "", "", "", "", '<p class="collage-empty">Agrega tus fotos en la carpeta del proyecto para ver el collage aquí.</p>'

    left_photos = photos[0::2]
    right_photos = photos[1::2]

    left_rotations = [-4.2, 3.1, -3.3, 3.8, -2.7, 3.5, -3.9]
    right_rotations = [3.6, -3.5, 2.8, -4.0, 3.2, -2.8, 3.8]
    durations = [5.8, 6.6, 7.2, 6.1, 6.9, 5.5, 7.5]

    def make_side_html(items: list[str], rots: list[float], delay_offset: float) -> str:
        parts = []
        for idx, src in enumerate(items):
            rot = rots[idx % len(rots)]
            shift = "10px" if idx % 2 == 0 else "-8px"
            dur = durations[idx % len(durations)]
            delay = -((idx * 1.3) + delay_offset)
            sway = "2.2deg" if idx % 2 == 0 else "-2.2deg"
            parts.append(
                f'<div class="polaroid-float" style="--dur:{dur}s; --delay:{delay:.1f}s; --sway:{sway};">'
                f'  <figure class="polaroid-frame" style="--rot:{rot}deg; --shift:{shift};" '
                f'          data-lightbox-src="{src}" title="Haz clic para ver en grande">'
                f'    <img src="{src}" alt="Recuerdo de Dany y Catalina" />'
                f'  </figure>'
                f'</div>'
            )
        return "\n".join(parts)

    left_html = make_side_html(left_photos, left_rotations, 0.0)
    right_html = make_side_html(right_photos, right_rotations, 2.1)

    mid = max(1, len(photos) // 2)

    def make_mobile_strip(items: list[str], rots: list[float]) -> str:
        if not items:
            return ""
        cards = []
        for idx, src in enumerate(items):
            rot = rots[idx % len(rots)]
            delay = -(idx * 0.7)
            cards.append(
                f'<figure class="mobile-polaroid" style="--rot:{rot}deg; --delay:{delay:.1f}s;" '
                f'data-lightbox-src="{src}">'
                f'<img src="{src}" alt="Recuerdo de Dany y Catalina" />'
                f'</figure>'
            )
        return f'<div class="mobile-photo-ribbon">{"".join(cards)}</div>'

    mobile_top = make_mobile_strip(photos[:mid], left_rotations)
    mobile_bottom = make_mobile_strip(photos[mid:], right_rotations)

    # Collage editorial: mezcla tamaños destacados y leves inclinaciones orgánicas
    collage_tilts = [-2.4, 1.8, -1.5, 2.2, -2.0, 1.6, -1.8, 2.5, -1.4, 1.9, -2.2, 1.5]
    collage_cards = []
    for idx, src in enumerate(photos):
        tilt = collage_tilts[idx % len(collage_tilts)]
        # Destaca algunas fotos con formato más amplio o alto para dar ritmo de collage real
        span_class = ""
        if idx == 0:
            span_class = " collage-item--featured"
        elif idx in (3, 7):
            span_class = " collage-item--wide"
        collage_cards.append(
            f'<figure class="collage-item{span_class}" '
            f'style="--i:{idx}; --tilt:{tilt}deg;" '
            f'data-lightbox-src="{src}" title="Haz clic para ampliar">'
            f'  <img src="{src}" alt="Recuerdo {idx + 1} de Dany y Catalina" />'
            f'</figure>'
        )
    collage_html = "\n".join(collage_cards)

    return left_html, right_html, mobile_top, mobile_bottom, collage_html


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Dany &amp; Catalina — Nuestra Historia</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,500;0,600;0,700;1,400;1,600&family=DM+Sans:ital,wght@0,300;0,400;0,500;0,600;1,400&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg-cream: #fbf7f2;
      --bg-warm: #f5ede4;
      --surface: #fffdf9;
      --rose-soft: #f7e6e4;
      --rose-muted: #c88d8b;
      --rose-deep: #8c4a50;
      --burgundy: #5d2b35;
      --gold: #c69c53;
      --gold-light: #e5cfa3;
      --ink: #342528;
      --ink-soft: #6b565a;
      --border-soft: rgba(198, 156, 83, 0.25);
      --shadow-soft: 0 18px 45px rgba(93, 43, 53, 0.08);
      --shadow-gold: 0 22px 55px rgba(198, 156, 83, 0.18);
      --radius-lg: 24px;
      --radius-md: 16px;
    }

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }

    html {
      scroll-behavior: smooth;
    }

    body {
      font-family: 'DM Sans', system-ui, -apple-system, sans-serif;
      background-color: var(--bg-cream);
      background-image:
        radial-gradient(circle at 12% 10%, rgba(247, 230, 228, 0.7) 0%, transparent 42%),
        radial-gradient(circle at 88% 22%, rgba(229, 207, 163, 0.35) 0%, transparent 38%),
        radial-gradient(circle at 50% 85%, rgba(247, 230, 228, 0.55) 0%, transparent 48%);
      color: var(--ink);
      line-height: 1.7;
      overflow-x: hidden;
    }

    h1, h2, h3, h4, .serif {
      font-family: 'Cormorant Garamond', Georgia, serif;
      font-weight: 600;
      letter-spacing: 0.01em;
    }

    /* ===== Aviso de diagnóstico solo si faltan fotos ===== */
    .photo-alert {
      max-width: 820px;
      margin: 1rem auto 0;
      padding: 0.9rem 1.2rem;
      border-radius: 14px;
      background: #fff5e6;
      border: 1px solid #d9a441;
      color: #5c3d0e;
      font-size: 0.9rem;
      line-height: 1.5;
    }

    .photo-alert code {
      background: rgba(92, 61, 14, 0.09);
      padding: 0.1rem 0.35rem;
      border-radius: 5px;
      font-size: 0.84rem;
    }

    /* ===== Barra de navegación superior ===== */
    .topbar {
      position: sticky;
      top: 0;
      z-index: 60;
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      background: rgba(251, 247, 242, 0.88);
      border-bottom: 1px solid var(--border-soft);
    }

    .topbar-inner {
      max-width: 1180px;
      margin: 0 auto;
      padding: 0.85rem 1.4rem;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      flex-wrap: wrap;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 0.55rem;
      text-decoration: none;
      color: var(--burgundy);
      font-family: 'Cormorant Garamond', serif;
      font-size: 1.35rem;
      font-weight: 600;
    }

    .nav-links {
      display: flex;
      align-items: center;
      gap: 1.3rem;
      list-style: none;
    }

    .nav-links a {
      text-decoration: none;
      color: var(--ink-soft);
      font-size: 0.9rem;
      font-weight: 500;
      transition: color 0.25s ease;
    }

    .nav-links a:hover {
      color: var(--rose-deep);
    }

    /* Interruptor Modo Regalo */
    .gift-toggle {
      display: inline-flex;
      align-items: center;
      gap: 0.6rem;
      font-size: 0.85rem;
      font-weight: 500;
      color: var(--burgundy);
      background: var(--surface);
      border: 1px solid var(--border-soft);
      padding: 0.4rem 0.85rem;
      border-radius: 999px;
      cursor: pointer;
      user-select: none;
      transition: all 0.25s ease;
    }

    .gift-toggle:hover {
      border-color: var(--gold);
      box-shadow: 0 4px 14px rgba(198, 156, 83, 0.16);
    }

    .gift-toggle input {
      appearance: none;
      width: 34px;
      height: 19px;
      background: #e6d7ce;
      border-radius: 999px;
      position: relative;
      cursor: pointer;
      transition: background 0.25s ease;
    }

    .gift-toggle input::after {
      content: '';
      position: absolute;
      top: 2.5px;
      left: 3px;
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: #fff;
      box-shadow: 0 1px 4px rgba(0,0,0,0.18);
      transition: transform 0.25s ease;
    }

    .gift-toggle input:checked {
      background: var(--rose-deep);
    }

    .gift-toggle input:checked::after {
      transform: translateX(14px);
    }

    body.gift-mode .edit-only {
      display: none !important;
    }

    /* ===== Layout de 3 columnas: Fotos Izquierda | Contenido | Fotos Derecha ===== */
    .page-stage {
      display: grid;
      grid-template-columns: minmax(110px, 1fr) minmax(0, 760px) minmax(110px, 1fr);
      gap: clamp(0.8rem, 2vw, 2rem);
      max-width: 1440px;
      margin: 0 auto;
      padding: 0 clamp(0.6rem, 1.5vw, 1.6rem);
      align-items: stretch;
    }

    .center-column {
      grid-column: 2;
      min-width: 0;
    }

    .side-decor {
      display: flex;
      flex-direction: column;
      justify-content: space-evenly;
      align-items: center;
      gap: 2.5rem;
      padding: 4.5rem 0.25rem 5rem;
    }

    .side-decor--left {
      grid-column: 1;
    }

    .side-decor--right {
      grid-column: 3;
      padding-top: 10rem;
    }

    /* Contenedor con animación flotante continua */
    .polaroid-float {
      width: min(100%, 195px);
      animation: polaroidFloat var(--dur, 6.5s) ease-in-out var(--delay, 0s) infinite;
      will-change: transform;
    }

    .polaroid-float:hover {
      animation-play-state: paused;
      z-index: 30;
    }

    @keyframes polaroidFloat {
      0%, 100% {
        transform: translate3d(0, 0px, 0) rotate(0deg);
      }
      50% {
        transform: translate3d(0, -13px, 0) rotate(var(--sway, 2deg));
      }
    }

    .polaroid-frame {
      position: relative;
      width: 100%;
      background: #fffdf9;
      padding: 8px 8px 22px 8px;
      border-radius: 6px;
      border: 1px solid rgba(198, 156, 83, 0.36);
      box-shadow: 0 14px 32px rgba(93, 43, 53, 0.14);
      transform: translateX(var(--shift, 0px)) rotate(var(--rot, 0deg));
      transition: transform 0.38s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.38s ease;
      cursor: zoom-in;
    }

    /* Cintita decorativa dorada arriba de cada foto */
    .polaroid-frame::before {
      content: '';
      position: absolute;
      top: -9px;
      left: 50%;
      transform: translateX(-50%) rotate(-2deg);
      width: 50px;
      height: 15px;
      background: rgba(229, 207, 163, 0.68);
      border: 1px solid rgba(198, 156, 83, 0.3);
      border-radius: 2px;
      box-shadow: 0 2px 6px rgba(93, 43, 53, 0.08);
    }

    .polaroid-frame img {
      width: 100%;
      aspect-ratio: 4 / 5;
      object-fit: cover;
      display: block;
      border-radius: 3px;
      background: var(--bg-warm);
    }

    .polaroid-frame:hover {
      transform: translateX(0) rotate(0deg) scale(1.09);
      box-shadow: 0 24px 50px rgba(93, 43, 53, 0.25);
    }

    /* Cintas decorativas solo visibles en pantallas pequeñas (móvil/tablet) */
    .mobile-photo-ribbon {
      display: none;
    }

    @media (max-width: 820px) {
      .page-stage {
        display: block;
        padding: 0 1rem;
      }
      .side-decor {
        display: none;
      }
      .mobile-photo-ribbon {
        display: flex;
        gap: 1rem;
        overflow-x: auto;
        padding: 1.4rem 0.4rem 2rem;
        scroll-snap-type: x proximity;
        -webkit-overflow-scrolling: touch;
      }
      .mobile-photo-ribbon::-webkit-scrollbar {
        height: 5px;
      }
      .mobile-photo-ribbon::-webkit-scrollbar-thumb {
        background: rgba(198, 156, 83, 0.35);
        border-radius: 999px;
      }
      .mobile-polaroid {
        flex: 0 0 138px;
        scroll-snap-align: center;
        background: #fffdf9;
        padding: 6px 6px 18px 6px;
        border-radius: 5px;
        border: 1px solid rgba(198, 156, 83, 0.34);
        box-shadow: 0 10px 24px rgba(93, 43, 53, 0.12);
        cursor: zoom-in;
        animation: mobileSway 5.5s ease-in-out var(--delay, 0s) infinite;
      }
      .mobile-polaroid img {
        width: 100%;
        aspect-ratio: 4 / 5;
        object-fit: cover;
        display: block;
        border-radius: 2px;
      }
      @keyframes mobileSway {
        0%, 100% { transform: translateY(0px) rotate(var(--rot)); }
        50% { transform: translateY(-7px) rotate(calc(var(--rot) * -0.5)); }
      }
    }

    section {
      padding: 4.2rem 0;
    }

    .section-header {
      text-align: center;
      max-width: 640px;
      margin: 0 auto 2.8rem;
    }

    .eyebrow {
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      font-size: 0.78rem;
      letter-spacing: 0.18em;
      text-transform: uppercase;
      color: var(--gold);
      font-weight: 600;
      margin-bottom: 0.7rem;
    }

    .section-header h2 {
      font-size: clamp(2rem, 4vw, 2.9rem);
      color: var(--burgundy);
      line-height: 1.15;
      margin-bottom: 0.85rem;
    }

    .section-header p {
      color: var(--ink-soft);
      font-size: 1rem;
    }

    /* ===== Portada Hero ===== */
    .hero {
      padding: 3.8rem 0 3.5rem;
      text-align: center;
      position: relative;
    }

    .hero-card {
      position: relative;
      background: linear-gradient(160deg, rgba(255, 253, 249, 0.94), rgba(247, 230, 228, 0.45));
      border: 1px solid rgba(198, 156, 83, 0.32);
      border-radius: 32px;
      padding: clamp(2.5rem, 5vw, 4.2rem) clamp(1.4rem, 4vw, 3rem);
      box-shadow: var(--shadow-soft);
      overflow: hidden;
    }

    .hero-pill {
      display: inline-flex;
      align-items: center;
      gap: 0.5rem;
      padding: 0.4rem 1.1rem;
      border-radius: 999px;
      background: rgba(255, 253, 249, 0.9);
      border: 1px solid var(--gold-light);
      color: var(--rose-deep);
      font-size: 0.86rem;
      font-weight: 500;
      margin-bottom: 1.3rem;
    }

    .hero h1 {
      font-size: clamp(2.7rem, 6vw, 4.4rem);
      color: var(--burgundy);
      line-height: 1.06;
      margin-bottom: 0.8rem;
    }

    .hero h1 span {
      color: var(--gold);
      font-style: italic;
      font-weight: 500;
    }

    .hero-subtitle {
      max-width: 560px;
      margin: 0 auto 1.9rem;
      font-size: 1.03rem;
      color: var(--ink-soft);
    }

    .hero-divider {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 1rem;
      margin: 1.4rem auto 0;
      color: var(--gold);
    }

    .hero-divider::before,
    .hero-divider::after {
      content: '';
      width: 64px;
      height: 1px;
      background: linear-gradient(90deg, transparent, var(--gold-light), transparent);
    }

    .btn-primary {
      display: inline-flex;
      align-items: center;
      gap: 0.5rem;
      padding: 0.85rem 1.7rem;
      border-radius: 999px;
      background: linear-gradient(135deg, var(--rose-deep), var(--burgundy));
      color: #fffdf9;
      text-decoration: none;
      font-size: 0.94rem;
      font-weight: 500;
      border: none;
      cursor: pointer;
      box-shadow: 0 10px 26px rgba(93, 43, 53, 0.22);
      transition: transform 0.25s ease, box-shadow 0.25s ease;
    }

    .btn-primary:hover {
      transform: translateY(-2px);
      box-shadow: 0 14px 32px rgba(93, 43, 53, 0.28);
    }

    .btn-ghost {
      display: inline-flex;
      align-items: center;
      gap: 0.5rem;
      padding: 0.85rem 1.6rem;
      border-radius: 999px;
      background: rgba(255, 253, 249, 0.85);
      color: var(--burgundy);
      text-decoration: none;
      font-size: 0.94rem;
      font-weight: 500;
      border: 1px solid var(--gold-light);
      cursor: pointer;
      transition: all 0.25s ease;
    }

    .btn-ghost:hover {
      border-color: var(--gold);
      background: #fff;
    }

    /* ===== Ornamentos florales SVG ===== */
    .corner-ornament {
      position: absolute;
      width: 84px;
      height: 84px;
      color: var(--gold);
      opacity: 0.5;
      pointer-events: none;
    }

    .corner-tl { top: 14px; left: 14px; }
    .corner-tr { top: 14px; right: 14px; transform: scaleX(-1); }
    .corner-bl { bottom: 14px; left: 14px; transform: scaleY(-1); }
    .corner-br { bottom: 14px; right: 14px; transform: scale(-1); }

    /* ===== Momentos Inolvidables (Capítulos Editoriales) ===== */
    .chapters-grid {
      display: grid;
      grid-template-columns: 1fr;
      gap: 2.1rem;
    }

    .chapter-card {
      position: relative;
      background: var(--surface);
      border-radius: var(--radius-lg);
      padding: clamp(1.8rem, 3.8vw, 2.8rem);
      border: 1px solid var(--border-soft);
      box-shadow: var(--shadow-soft);
      overflow: hidden;
      transition: transform 0.3s ease, box-shadow 0.3s ease;
    }

    .chapter-card:hover {
      transform: translateY(-3px);
    }

    .chapter-card--first {
      background: linear-gradient(155deg, #fffdf9 0%, #fcf4ec 100%);
      border-color: rgba(198, 156, 83, 0.42);
    }

    .chapter-card--second {
      background: linear-gradient(155deg, #fffdf9 0%, #faeceb 100%);
      border-color: rgba(200, 141, 139, 0.42);
    }

    .chapter-card--special {
      background: linear-gradient(145deg, #fffdf9 0%, #fbf3e4 55%, #f9e8e6 100%);
      border: 1.5px solid var(--gold);
      box-shadow: var(--shadow-gold);
    }

    .chapter-top {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 1rem;
      flex-wrap: wrap;
      margin-bottom: 1.2rem;
      position: relative;
      z-index: 2;
    }

    .chapter-meta {
      display: flex;
      flex-direction: column;
      gap: 0.45rem;
    }

    .chapter-label {
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.18em;
      color: var(--gold);
      font-weight: 600;
    }

    .chapter-date-badge {
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      width: fit-content;
      padding: 0.35rem 0.9rem;
      border-radius: 999px;
      background: rgba(255, 253, 249, 0.92);
      border: 1px solid var(--gold-light);
      color: var(--burgundy);
      font-size: 0.84rem;
      font-weight: 500;
    }

    .chapter-card--special .chapter-date-badge {
      background: linear-gradient(135deg, rgba(198, 156, 83, 0.18), rgba(247, 230, 228, 0.65));
      border-color: var(--gold);
      color: var(--burgundy);
      font-weight: 600;
    }

    .edit-btn {
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      padding: 0.42rem 0.95rem;
      border-radius: 999px;
      border: 1px solid var(--border-soft);
      background: rgba(255, 253, 249, 0.9);
      color: var(--ink-soft);
      font-size: 0.82rem;
      font-weight: 500;
      cursor: pointer;
      transition: all 0.2s ease;
    }

    .edit-btn:hover {
      border-color: var(--rose-deep);
      color: var(--rose-deep);
      background: #fff;
    }

    .chapter-title {
      font-size: clamp(1.75rem, 3.4vw, 2.35rem);
      color: var(--burgundy);
      margin-bottom: 1.1rem;
      line-height: 1.15;
      position: relative;
      z-index: 2;
    }

    .chapter-quote {
      position: relative;
      z-index: 2;
      font-family: 'Cormorant Garamond', serif;
      font-style: italic;
      font-size: clamp(1.28rem, 2.3vw, 1.58rem);
      color: var(--rose-deep);
      line-height: 1.45;
      padding: 1.05rem 1.35rem;
      margin-bottom: 1.3rem;
      border-left: 3px solid var(--gold);
      background: rgba(255, 253, 249, 0.72);
      border-radius: 0 14px 14px 0;
    }

    .chapter-text {
      position: relative;
      z-index: 2;
      color: var(--ink);
      font-size: 1rem;
      line-height: 1.85;
      white-space: pre-line;
    }

    .chapter-seal {
      position: relative;
      z-index: 2;
      margin-top: 1.5rem;
      padding-top: 0.95rem;
      border-top: 1px dashed rgba(198, 156, 83, 0.35);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      flex-wrap: wrap;
      font-size: 0.86rem;
      color: var(--ink-soft);
      font-style: italic;
    }

    /* ===== Línea de Tiempo ===== */
    .timeline {
      position: relative;
      max-width: 700px;
      margin: 0 auto;
      padding-left: 2.2rem;
    }

    .timeline::before {
      content: '';
      position: absolute;
      left: 9px;
      top: 8px;
      bottom: 8px;
      width: 2px;
      background: linear-gradient(180deg, var(--gold-light), var(--rose-muted), var(--gold));
    }

    .timeline-item {
      position: relative;
      margin-bottom: 1.8rem;
      background: var(--surface);
      border: 1px solid var(--border-soft);
      border-radius: var(--radius-md);
      padding: 1.4rem 1.65rem;
      box-shadow: 0 10px 28px rgba(93, 43, 53, 0.05);
    }

    .timeline-item:last-child {
      margin-bottom: 0;
    }

    .timeline-item--gold {
      background: linear-gradient(135deg, #fffdf9, #fbf2e3);
      border: 1.5px solid var(--gold);
      box-shadow: var(--shadow-gold);
    }

    .timeline-dot {
      position: absolute;
      left: -2.2rem;
      top: 1.6rem;
      width: 20px;
      height: 20px;
      border-radius: 50%;
      background: var(--bg-cream);
      border: 3px solid var(--rose-deep);
    }

    .timeline-item--gold .timeline-dot {
      border-color: var(--gold);
      background: var(--gold);
      box-shadow: 0 0 0 5px rgba(198, 156, 83, 0.22);
    }

    .timeline-date {
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.14em;
      color: var(--gold);
      font-weight: 600;
      margin-bottom: 0.3rem;
    }

    .timeline-item h3 {
      font-size: 1.45rem;
      color: var(--burgundy);
      margin-bottom: 0.45rem;
    }

    .timeline-item p {
      color: var(--ink-soft);
      font-size: 0.95rem;
    }

    /* ===== Sección Corazón Interactivo -> Collage ===== */
    .collage-vault {
      position: relative;
      background: linear-gradient(160deg, rgba(255, 253, 249, 0.95), rgba(247, 230, 228, 0.52));
      border: 1px solid rgba(198, 156, 83, 0.38);
      border-radius: 30px;
      padding: clamp(2.2rem, 5vw, 3.4rem) clamp(1.3rem, 3.5vw, 2.4rem);
      box-shadow: var(--shadow-soft);
      text-align: center;
      overflow: hidden;
    }

    .heart-gate {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 1.4rem 0 0.8rem;
      transition: opacity 0.45s ease, transform 0.45s ease;
    }

    .heart-gate.is-hidden {
      display: none;
    }

    .heart-trigger {
      position: relative;
      width: 158px;
      height: 158px;
      border-radius: 50%;
      border: 1.5px solid rgba(198, 156, 83, 0.48);
      background: radial-gradient(circle at 35% 30%, #fffdf9 0%, #fae7e5 65%, #f3d7d5 100%);
      box-shadow: 0 18px 42px rgba(140, 74, 80, 0.2), 0 0 0 10px rgba(229, 207, 163, 0.16);
      cursor: pointer;
      display: grid;
      place-items: center;
      transition: transform 0.3s ease, box-shadow 0.3s ease;
      margin-bottom: 1.5rem;
    }

    .heart-trigger:hover {
      transform: scale(1.07);
      box-shadow: 0 22px 52px rgba(140, 74, 80, 0.3), 0 0 0 14px rgba(198, 156, 83, 0.22);
    }

    .heart-trigger:active {
      transform: scale(0.95);
    }

    .heart-trigger:disabled {
      cursor: default;
      pointer-events: none;
    }

    .heart-svg {
      width: 82px;
      height: 82px;
      filter: drop-shadow(0 8px 16px rgba(93, 43, 53, 0.32));
      animation: heartbeat 1.7s ease-in-out infinite;
    }

    @keyframes heartbeat {
      0%, 100% { transform: scale(1); }
      14% { transform: scale(1.13); }
      28% { transform: scale(1); }
      42% { transform: scale(1.09); }
      70% { transform: scale(1); }
    }

    .heart-ring {
      position: absolute;
      inset: -8px;
      border-radius: 50%;
      border: 1px solid rgba(140, 74, 80, 0.32);
      animation: heartRipple 2.4s ease-out infinite;
      pointer-events: none;
    }

    @keyframes heartRipple {
      0% { transform: scale(0.92); opacity: 0.75; }
      100% { transform: scale(1.32); opacity: 0; }
    }

    .heart-prompt-title {
      font-family: 'Cormorant Garamond', serif;
      font-size: clamp(1.55rem, 3vw, 2rem);
      color: var(--burgundy);
      margin-bottom: 0.35rem;
    }

    .heart-prompt-sub {
      font-size: 0.94rem;
      color: var(--ink-soft);
    }

    /* Partículas al tocar el corazón */
    .burst-heart {
      position: absolute;
      pointer-events: none;
      font-size: 1.25rem;
      z-index: 20;
      animation: burstFly 0.95s cubic-bezier(0.16, 1, 0.3, 1) forwards;
    }

    @keyframes burstFly {
      0% {
        opacity: 1;
        transform: translate(0, 0) scale(0.5) rotate(0deg);
      }
      100% {
        opacity: 0;
        transform: translate(var(--tx), var(--ty)) scale(1.35) rotate(var(--tr));
      }
    }

    /* Panel del Collage revelado */
    .collage-panel {
      display: none;
    }

    .collage-panel.is-revealed {
      display: block;
      animation: fadePanelIn 0.6s ease forwards;
    }

    @keyframes fadePanelIn {
      from { opacity: 0; transform: translateY(14px); }
      to { opacity: 1; transform: translateY(0); }
    }

    .collage-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      grid-auto-flow: dense;
      gap: 1.05rem;
      margin-top: 0.5rem;
      margin-bottom: 1.8rem;
    }

    .collage-item {
      position: relative;
      background: #fffdf9;
      padding: 7px 7px 16px 7px;
      border-radius: 8px;
      border: 1px solid rgba(198, 156, 83, 0.38);
      box-shadow: 0 12px 28px rgba(93, 43, 53, 0.13);
      cursor: zoom-in;
      opacity: 0;
      transform: scale(0.86) rotate(var(--tilt, 0deg));
      transition: transform 0.32s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.32s ease;
    }

    .collage-panel.is-revealed .collage-item {
      animation: collagePop 0.65s cubic-bezier(0.22, 1, 0.36, 1) forwards;
      animation-delay: calc(var(--i, 0) * 75ms);
    }

    @keyframes collagePop {
      0% {
        opacity: 0;
        transform: translateY(20px) scale(0.84) rotate(var(--tilt, 0deg));
      }
      100% {
        opacity: 1;
        transform: translateY(0) scale(1) rotate(var(--tilt, 0deg));
      }
    }

    .collage-item:hover {
      transform: translateY(-4px) scale(1.05) rotate(0deg) !important;
      box-shadow: 0 22px 44px rgba(93, 43, 53, 0.24);
      z-index: 15;
    }

    .collage-item img {
      width: 100%;
      height: 100%;
      min-height: 165px;
      aspect-ratio: 4 / 5;
      object-fit: cover;
      display: block;
      border-radius: 4px;
      background: var(--bg-warm);
    }

    .collage-item--featured {
      grid-column: span 2;
      grid-row: span 2;
    }

    .collage-item--featured img {
      aspect-ratio: 4 / 4.3;
    }

    .collage-item--wide {
      grid-column: span 2;
    }

    .collage-item--wide img {
      aspect-ratio: 16 / 10;
    }

    .collage-empty {
      grid-column: 1 / -1;
      color: var(--ink-soft);
      font-style: italic;
      padding: 1.5rem 0;
    }

    .collage-footer {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 0.9rem;
      flex-wrap: wrap;
    }

    @media (max-width: 620px) {
      .collage-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.8rem;
      }
      .collage-item--featured,
      .collage-item--wide {
        grid-column: span 2;
        grid-row: span 1;
      }
      .collage-item--featured img {
        aspect-ratio: 4 / 3.4;
      }
    }

    /* ===== Compatibilidad y Promesa ===== */
    .compat-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 1.5rem;
      margin-bottom: 2.3rem;
    }

    .compat-card {
      background: var(--surface);
      border: 1px solid var(--border-soft);
      border-radius: var(--radius-lg);
      padding: 1.8rem;
      box-shadow: var(--shadow-soft);
    }

    .compat-card--diff {
      background: linear-gradient(160deg, #fffdf9, #faf2eb);
    }

    .compat-card--same {
      background: linear-gradient(160deg, #fffdf9, #f9eceb);
    }

    .compat-card-header {
      display: flex;
      align-items: center;
      gap: 0.75rem;
      margin-bottom: 1.2rem;
    }

    .compat-icon {
      width: 42px;
      height: 42px;
      border-radius: 50%;
      display: grid;
      place-items: center;
      background: rgba(198, 156, 83, 0.14);
      font-size: 1.2rem;
      flex-shrink: 0;
    }

    .compat-card h3 {
      font-size: 1.5rem;
      color: var(--burgundy);
      line-height: 1.2;
    }

    .compat-subtitle {
      font-size: 0.85rem;
      color: var(--rose-deep);
      font-style: italic;
    }

    .compat-list {
      list-style: none;
      display: flex;
      flex-direction: column;
      gap: 0.95rem;
    }

    .compat-list li {
      padding-left: 1.35rem;
      position: relative;
      color: var(--ink-soft);
      font-size: 0.94rem;
    }

    .compat-list li::before {
      content: '✦';
      position: absolute;
      left: 0;
      top: 0.05rem;
      color: var(--gold);
      font-size: 0.82rem;
    }

    .compat-list strong {
      color: var(--burgundy);
      font-weight: 600;
    }

    /* Promesa Central */
    .promise-card {
      position: relative;
      text-align: center;
      padding: clamp(2.2rem, 4.8vw, 3.5rem) clamp(1.4rem, 4vw, 3rem);
      border-radius: 28px;
      background: linear-gradient(145deg, #5d2b35 0%, #7c3c48 55%, #582833 100%);
      color: #fffaf4;
      box-shadow: 0 24px 55px rgba(93, 43, 53, 0.28);
      overflow: hidden;
    }

    .promise-card::before {
      content: '';
      position: absolute;
      inset: 12px;
      border: 1px solid rgba(229, 207, 163, 0.35);
      border-radius: 20px;
      pointer-events: none;
    }

    .promise-eyebrow {
      font-size: 0.78rem;
      letter-spacing: 0.22em;
      text-transform: uppercase;
      color: var(--gold-light);
      margin-bottom: 0.9rem;
      font-weight: 600;
    }

    .promise-card h3 {
      font-size: clamp(1.8rem, 3.5vw, 2.55rem);
      color: #fffdf9;
      margin-bottom: 1.15rem;
      line-height: 1.2;
    }

    .promise-card p {
      max-width: 630px;
      margin: 0 auto 1.5rem;
      font-size: 1.02rem;
      color: rgba(255, 250, 244, 0.92);
      line-height: 1.85;
    }

    .promise-signature {
      font-family: 'Cormorant Garamond', serif;
      font-style: italic;
      font-size: 1.55rem;
      color: var(--gold-light);
    }

    /* ===== Footer ===== */
    footer {
      text-align: center;
      padding: 2.5rem 1.4rem 3.5rem;
      color: var(--ink-soft);
      font-size: 0.9rem;
      border-top: 1px solid var(--border-soft);
      background: rgba(251, 247, 242, 0.75);
    }

    .footer-heart {
      color: var(--rose-deep);
    }

    .reset-link {
      margin-top: 0.8rem;
      display: inline-block;
      background: none;
      border: none;
      color: var(--ink-soft);
      text-decoration: underline;
      font-size: 0.82rem;
      cursor: pointer;
    }

    /* ===== Modal de edición ===== */
    .modal-backdrop {
      position: fixed;
      inset: 0;
      z-index: 120;
      background: rgba(52, 37, 40, 0.58);
      backdrop-filter: blur(6px);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 1.2rem;
    }

    .modal-backdrop.is-open {
      display: flex;
    }

    .modal {
      width: 100%;
      max-width: 580px;
      max-height: 90vh;
      overflow-y: auto;
      background: var(--surface);
      border-radius: 24px;
      border: 1px solid var(--gold-light);
      padding: 2rem;
      box-shadow: 0 28px 60px rgba(52, 37, 40, 0.28);
    }

    .modal-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 1.4rem;
    }

    .modal-header h3 {
      font-size: 1.7rem;
      color: var(--burgundy);
    }

    .modal-close {
      background: none;
      border: none;
      font-size: 1.5rem;
      color: var(--ink-soft);
      cursor: pointer;
      line-height: 1;
    }

    .field {
      margin-bottom: 1.1rem;
    }

    .field label {
      display: block;
      font-size: 0.84rem;
      font-weight: 600;
      color: var(--burgundy);
      margin-bottom: 0.4rem;
    }

    .field input,
    .field textarea {
      width: 100%;
      font-family: inherit;
      font-size: 0.95rem;
      color: var(--ink);
      background: #fff;
      border: 1px solid rgba(198, 156, 83, 0.45);
      border-radius: 12px;
      padding: 0.72rem 0.95rem;
      transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }

    .field input:focus,
    .field textarea:focus {
      outline: none;
      border-color: var(--rose-deep);
      box-shadow: 0 0 0 3px rgba(140, 74, 80, 0.12);
    }

    .field textarea {
      min-height: 110px;
      resize: vertical;
      line-height: 1.6;
    }

    .modal-actions {
      display: flex;
      justify-content: flex-end;
      gap: 0.8rem;
      margin-top: 1.4rem;
    }

    /* ===== Lightbox para ver fotos en grande ===== */
    .lightbox-backdrop {
      position: fixed;
      inset: 0;
      z-index: 140;
      background: rgba(34, 22, 25, 0.84);
      backdrop-filter: blur(8px);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 1.5rem;
      cursor: zoom-out;
    }

    .lightbox-backdrop.is-open {
      display: flex;
    }

    .lightbox-frame {
      position: relative;
      background: #fffdf9;
      padding: 12px 12px 26px 12px;
      border-radius: 10px;
      border: 1px solid var(--gold-light);
      box-shadow: 0 30px 70px rgba(0, 0, 0, 0.45);
      max-width: min(92vw, 560px);
      max-height: 88vh;
      cursor: default;
    }

    .lightbox-frame img {
      display: block;
      max-width: 100%;
      max-height: 76vh;
      width: auto;
      height: auto;
      border-radius: 4px;
    }

    .lightbox-close {
      position: absolute;
      top: -14px;
      right: -14px;
      width: 34px;
      height: 34px;
      border-radius: 50%;
      border: 1px solid var(--gold-light);
      background: var(--burgundy);
      color: #fffdf9;
      font-size: 1.2rem;
      cursor: pointer;
      display: grid;
      place-items: center;
      box-shadow: 0 6px 16px rgba(0, 0, 0, 0.25);
    }

    @media (max-width: 720px) {
      .nav-links {
        display: none;
      }
      .compat-grid {
        grid-template-columns: 1fr;
      }
      .corner-ornament {
        width: 64px;
        height: 64px;
      }
    }
  </style>
</head>
<body>

  <!-- ===== Navegación ===== -->
  <header class="topbar">
    <div class="topbar-inner">
      <a href="#inicio" class="brand">Dany &amp; Catalina <span style="color:#8c4a50;">❤️</span></a>

      <ul class="nav-links">
        <li><a href="#momentos">Momentos</a></li>
        <li><a href="#linea-tiempo">Nuestra Historia</a></li>
        <li><a href="#recuerdos">Collage</a></li>
        <li><a href="#compatibilidad">Nosotros</a></li>
      </ul>

      <label class="gift-toggle" title="Oculta los botones de edición para mostrárselo a Catalina">
        <span>🎁 Modo Regalo</span>
        <input type="checkbox" id="giftModeToggle" />
      </label>
    </div>
  </header>

  __PHOTO_ALERT__

  <!-- ===== Contenido con Decoración Fotográfica Animada a los Lados ===== -->
  <main id="inicio" class="page-stage">
    <!-- Columna izquierda de fotos animadas -->
    <aside class="side-decor side-decor--left" aria-label="Recuerdos en fotos">
      __LEFT_PHOTOS__
    </aside>

    <!-- Columna central -->
    <div class="center-column">
      <!-- Portada Hero -->
      <section class="hero">
        <div class="hero-card">
          <svg class="corner-ornament corner-tl" viewBox="0 0 100 100" fill="none" aria-hidden="true">
            <path d="M10 90 C10 40, 40 10, 90 10" stroke="currentColor" stroke-width="1.3"/>
            <path d="M22 86 C22 48, 48 22, 86 22" stroke="currentColor" stroke-width="0.9" stroke-dasharray="3 3"/>
            <path d="M26 26 C34 18, 44 20, 40 30 C30 34, 22 32, 26 26 Z" fill="currentColor" opacity="0.45"/>
            <path d="M16 48 C10 38, 18 30, 26 38 C28 46, 22 52, 16 48 Z" fill="currentColor" opacity="0.35"/>
            <path d="M48 16 C38 10, 30 18, 38 26 C46 28, 52 22, 48 16 Z" fill="currentColor" opacity="0.35"/>
          </svg>
          <svg class="corner-ornament corner-tr" viewBox="0 0 100 100" fill="none" aria-hidden="true">
            <path d="M10 90 C10 40, 40 10, 90 10" stroke="currentColor" stroke-width="1.3"/>
            <path d="M22 86 C22 48, 48 22, 86 22" stroke="currentColor" stroke-width="0.9" stroke-dasharray="3 3"/>
            <path d="M26 26 C34 18, 44 20, 40 30 C30 34, 22 32, 26 26 Z" fill="currentColor" opacity="0.45"/>
            <path d="M16 48 C10 38, 18 30, 26 38 C28 46, 22 52, 16 48 Z" fill="currentColor" opacity="0.35"/>
            <path d="M48 16 C38 10, 30 18, 38 26 C46 28, 52 22, 48 16 Z" fill="currentColor" opacity="0.35"/>
          </svg>
          <svg class="corner-ornament corner-bl" viewBox="0 0 100 100" fill="none" aria-hidden="true">
            <path d="M10 90 C10 40, 40 10, 90 10" stroke="currentColor" stroke-width="1.3"/>
            <path d="M22 86 C22 48, 48 22, 86 22" stroke="currentColor" stroke-width="0.9" stroke-dasharray="3 3"/>
            <path d="M26 26 C34 18, 44 20, 40 30 C30 34, 22 32, 26 26 Z" fill="currentColor" opacity="0.45"/>
          </svg>
          <svg class="corner-ornament corner-br" viewBox="0 0 100 100" fill="none" aria-hidden="true">
            <path d="M10 90 C10 40, 40 10, 90 10" stroke="currentColor" stroke-width="1.3"/>
            <path d="M22 86 C22 48, 48 22, 86 22" stroke="currentColor" stroke-width="0.9" stroke-dasharray="3 3"/>
            <path d="M26 26 C34 18, 44 20, 40 30 C30 34, 22 32, 26 26 Z" fill="currentColor" opacity="0.45"/>
          </svg>

          <div class="hero-pill">✨ Para mi Amor ❤️ — Catalina</div>
          <h1>Dany <span>&amp;</span> Catalina</h1>
          <p class="hero-subtitle">
            Un rincón guardado en el tiempo para recordar cómo las risas cotidianas,
            las salidas sin prisa y cada palabra sincera nos fueron construyendo en el hogar que somos hoy.
          </p>

          <div class="hero-divider" aria-hidden="true">✦ ♡ ✦</div>
        </div>
      </section>

      __MOBILE_RIBBON_TOP__

      <!-- Sección 1: Momentos Inolvidables -->
      <section id="momentos">
        <div class="section-header">
          <div class="eyebrow">✦ Nuestros Capítulos ✦</div>
          <h2>Momentos Inolvidables para Nuestra Historia</h2>
          <p>
            Hay instantes que no solo pasan: se quedan grabados para siempre porque marcan el antes y el después de lo que sentimos.
          </p>
        </div>

        <div class="chapters-grid" id="chaptersContainer"></div>
      </section>

      <!-- Sección 2: Línea de Tiempo -->
      <section id="linea-tiempo">
        <div class="section-header">
          <div class="eyebrow">✦ Paso a paso ✦</div>
          <h2>Nuestra Línea de Tiempo</h2>
          <p>Cada fecha, cada charla y cada plan improvisado que nos trajo hasta aquí.</p>
        </div>

        <div class="timeline">
          <article class="timeline-item">
            <div class="timeline-dot"></div>
            <div class="timeline-date">29 de junio de 2026</div>
            <h3>Donde empezaron las risas sin fin</h3>
            <p>
              Entre turnos en Mega, bromas, memes y conversaciones largas después de la universidad,
              empezamos a darnos cuenta de que hablar contigo se volvía la mejor parte del día.
            </p>
          </article>

          <article class="timeline-item">
            <div class="timeline-dot"></div>
            <div class="timeline-date">1 de julio de 2026</div>
            <h3>Nuestra primera salida en el Jardín de las Delicias</h3>
            <p>
              El día en que salimos de la rutina para regalarnos tiempo solo para los dos.
              Entre miradas, nervios bonitos y conversaciones que fluían solas, nació algo imposible de ignorar.
            </p>
          </article>

          <article class="timeline-item">
            <div class="timeline-dot"></div>
            <div class="timeline-date">8 de julio de 2026</div>
            <h3>Conociéndonos el alma</h3>
            <p>
              Nos presentamos de verdad: tus siete perritos rescatados, tu amor por Studio Ghibli, el dibujo y el dulce;
              mi café, mis raíces en Pasto y nuestras metas universitarias. Todo empezó a encajar.
            </p>
          </article>

          <article class="timeline-item">
            <div class="timeline-dot"></div>
            <div class="timeline-date">10 y 11 de julio de 2026</div>
            <h3>La noche que no queríamos terminar y el primer «Te quiero»</h3>
            <p>
              Después de una salida que se extendió pasada la medianoche, el cariño dejó de guardarse en silencio
              y salió en forma de un «Te quiero mucho» honesto que lo iluminó todo.
            </p>
          </article>

          <article class="timeline-item">
            <div class="timeline-dot"></div>
            <div class="timeline-date">Mediados de julio de 2026</div>
            <h3>Películas, cerámica y planes por cumplir</h3>
            <p>
              Tardes de película con la excusa perfecta para abrazarnos, citas soñadas en Café Pintado
              y una lista infinita de lugares —como Casa Botero— que queremos recorrer de la mano.
            </p>
          </article>

          <article class="timeline-item timeline-item--gold">
            <div class="timeline-dot"></div>
            <div class="timeline-date">18 de septiembre de 2026</div>
            <h3>Nuestro primer «Te amo» ✨</h3>
            <p>
              El día en que confirmamos con el corazón en la mano que esto no es pasajero:
              es elección diaria, calma, complicidad y un amor que quiere quedarse para siempre.
            </p>
          </article>
        </div>
      </section>

      <!-- Sección 3: Corazón Interactivo -> Collage -->
      <section id="recuerdos">
        <div class="section-header">
          <div class="eyebrow">✦ Nuestros Instantes ✦</div>
          <h2>Nuestro Collage de Recuerdos</h2>
          <p>Guardé nuestros momentos favoritos dentro de este corazón para que los abras cuando quieras.</p>
        </div>

        <div class="collage-vault" id="collageVault">
          <!-- Estado inicial: Corazón latiendo -->
          <div class="heart-gate" id="heartGate">
            <button type="button" class="heart-trigger" id="heartTrigger" aria-label="Tocar el corazón para ver el collage">
              <span class="heart-ring" aria-hidden="true"></span>
              <svg class="heart-svg" viewBox="0 0 24 24" aria-hidden="true">
                <defs>
                  <linearGradient id="heartGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="#c86d74" />
                    <stop offset="55%" stop-color="#8c4a50" />
                    <stop offset="100%" stop-color="#5d2b35" />
                  </linearGradient>
                </defs>
                <path fill="url(#heartGrad)" stroke="#e5cfa3" stroke-width="0.6" d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
              </svg>
            </button>
            <h3 class="heart-prompt-title">Toca el corazón ❤️</h3>
            <p class="heart-prompt-sub">Haz clic para descubrir nuestro collage de fotos</p>
          </div>

          <!-- Estado revelado: Collage de fotos -->
          <div class="collage-panel" id="collagePanel" aria-hidden="true">
            <div class="collage-grid">
              __COLLAGE_ITEMS__
            </div>
            <div class="collage-footer">
              <button type="button" class="btn-ghost" id="closeCollageBtn">Cerrar y guardar en el corazón ♡</button>
            </div>
          </div>
        </div>
      </section>

      __MOBILE_RIBBON_BOTTOM__

      <!-- Sección 4: Compatibilidad y Promesa -->
      <section id="compatibilidad">
        <div class="section-header">
          <div class="eyebrow">✦ Tú y Yo ✦</div>
          <h2>Lo que nos Hace Nosotros</h2>
          <p>
            No nos enamoramos por ser idénticos, sino por la forma tan bonita en la que nuestros mundos se abrazan.
          </p>
        </div>

        <div class="compat-grid">
          <div class="compat-card compat-card--diff">
            <div class="compat-card-header">
              <div class="compat-icon">🌙</div>
              <div>
                <h3>Los contrastes que nos enamoran</h3>
                <div class="compat-subtitle">Dos mundos distintos que aprendieron a quererse</div>
              </div>
            </div>
            <ul class="compat-list">
              <li>
                <strong>Café y dulzura:</strong> Entre mi gusto infinito por el café y tu debilidad por el mecato y el dulce, siempre encontramos la combinación perfecta.
              </li>
              <li>
                <strong>Madrugadas y desvelos:</strong> Entre mis días de madrugador que se duerme con el chat abierto y tu energía de trasnochadora, siempre encontramos nuestra hora favorita para coincidir.
              </li>
              <li>
                <strong>Dos bandas sonoras:</strong> Mis boleros y salsas de siempre bailando al mismo ritmo que tus canciones favoritas, hasta terminar sonando como una sola melodía.
              </li>
              <li>
                <strong>Calma y chispa creativa:</strong> Tu sensibilidad artística, tus dibujos y tus mundos de Studio Ghibli llenan de color cada uno de mis días.
              </li>
            </ul>
          </div>

          <div class="compat-card compat-card--same">
            <div class="compat-card-header">
              <div class="compat-icon">☀️</div>
              <div>
                <h3>Donde nuestros corazones coinciden</h3>
                <div class="compat-subtitle">Los hilos invisibles que nos mantienen cerca</div>
              </div>
            </div>
            <ul class="compat-list">
              <li>
                <strong>Nuestra risa compartida:</strong> Esa recocha sana, los memes a cualquier hora y la facilidad con la que convertimos lo simple en inolvidable.
              </li>
              <li>
                <strong>Ganas de crecer y soñar:</strong> Ver cómo luchas por tus proyectos, tu emprendimiento y tus metas me inspira todos los días a dar lo mejor de mí.
              </li>
              <li>
                <strong>Ternura por lo que importa:</strong> El amor por la familia, por tus perritos y por cuidar de corazón a quienes elegimos tener cerca.
              </li>
              <li>
                <strong>Elegirnos sin máscaras:</strong> Poder ser exactamente quienes somos, con luces y días cansados, sabiendo que en el otro siempre hay refugio.
              </li>
            </ul>
          </div>
        </div>

        <!-- Promesa Romántica Central -->
        <div class="promise-card">
          <div class="promise-eyebrow">✦ Mi Promesa Para Ti ✦</div>
          <h3>A pesar de nuestras diferencias y gracias a todo lo que nos une, permaneceremos juntos</h3>
          <p>
            Sé que tenemos mundos distintos, manías propias y formas diferentes de ver muchas cosas,
            y aun así —o precisamente por eso— no cambiaría nada de ti. Porque nuestras diferencias nos enseñan
            a escucharnos con más cariño, y nuestras compatibilidades nos recuerdan por qué nuestros corazones
            se encontraron. No importa qué días tranquilos o qué tormentas vengan después: mi lugar favorito
            siempre será a tu lado, cuidándote, eligiéndote y caminando juntos todo lo que nos falta por vivir.
          </p>
          <div class="promise-signature">Siempre tuyo, Dany ❤️</div>
        </div>
      </section>
    </div>

    <!-- Columna derecha de fotos animadas -->
    <aside class="side-decor side-decor--right" aria-label="Recuerdos en fotos">
      __RIGHT_PHOTOS__
    </aside>
  </main>

  <footer>
    <p>Hecho con todo mi corazón para <strong>Catalina (Amor <span class="footer-heart">❤️</span>)</strong></p>
    <button type="button" class="reset-link edit-only" id="resetBtn">Restaurar textos originales</button>
  </footer>

  <!-- ===== Modal de Edición ===== -->
  <div class="modal-backdrop" id="editModal" aria-hidden="true">
    <div class="modal" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
      <div class="modal-header">
        <h3 id="modalTitle">Editar capítulo</h3>
        <button type="button" class="modal-close" id="closeModalBtn" aria-label="Cerrar">&times;</button>
      </div>
      <form id="editForm">
        <input type="hidden" id="editChapterId" />
        <div class="field">
          <label for="editDate">Fecha y hora (insignia destacada)</label>
          <input type="text" id="editDate" required />
        </div>
        <div class="field">
          <label for="editTitle">Título del capítulo</label>
          <input type="text" id="editTitle" required />
        </div>
        <div class="field">
          <label for="editQuote">Frase romántica destacada</label>
          <textarea id="editQuote" rows="2" required></textarea>
        </div>
        <div class="field">
          <label for="editBody">Párrafo romántico</label>
          <textarea id="editBody" rows="5" required></textarea>
        </div>
        <div class="field">
          <label for="editSeal">Nota al pie del capítulo</label>
          <input type="text" id="editSeal" />
        </div>
        <div class="modal-actions">
          <button type="button" class="btn-ghost" id="cancelModalBtn">Cancelar</button>
          <button type="submit" class="btn-primary">Guardar cambios</button>
        </div>
      </form>
    </div>
  </div>

  <!-- ===== Lightbox de Fotos ===== -->
  <div class="lightbox-backdrop" id="lightbox" aria-hidden="true">
    <div class="lightbox-frame" onclick="event.stopPropagation()">
      <button type="button" class="lightbox-close" id="closeLightboxBtn" aria-label="Cerrar">&times;</button>
      <img id="lightboxImg" src="" alt="Recuerdo ampliado" />
    </div>
  </div>

  <script>
    const STORAGE_KEY = 'dany_catalina_historia_v4';

    const DEFAULT_CHAPTERS = [
      {
        id: 'cap1',
        label: 'Capítulo I · El Comienzo',
        variant: 'chapter-card--first',
        floral: true,
        dateBadge: '📅 1 de julio de 2026 · Jardín de las Delicias',
        title: 'Nuestra Primera Salida',
        quote: '«Ese día entendí que no hacía falta un lugar extraordinario para que el tiempo se detuviera: solo hacías falta tú frente a mí.»',
        body: 'Llegamos con esa mezcla bonita de ilusión y nervios disimulados, pero bastaron unos minutos contigo para sentir que ya te conocía desde hace mucho tiempo. Entre sonrisas, miradas que duraban un segundo más de lo normal y una conversación que no quería terminarse nunca, el Jardín de las Delicias dejó de ser solo un lugar para convertirse en el punto exacto donde empezó nuestra historia. Ese día regresé a casa sabiendo que contigo quería repetir mil tardes más.',
        seal: 'Donde una salida sencilla se volvió nuestro primer recuerdo eterno ✨'
      },
      {
        id: 'cap2',
        label: 'Capítulo II · El Corazón Habló',
        variant: 'chapter-card--second',
        floral: false,
        dateBadge: '📅 11 de julio de 2026 · Después de una noche inolvidable',
        title: 'El Primer «Te quiero»',
        quote: '«Hay palabras que no se planean; simplemente crecen tanto en el pecho que un día encuentran la forma más sincera de salir.»',
        body: 'Apenas un día después de aquella salida que se alargó pasada la medianoche, el cariño ya no cabía solo en bromas ni en miradas cómplices. Decirte «Te quiero mucho» fue abrirte la puerta de lo que ya llevaba días sintiendo: la tranquilidad de saber que pensarte me sacaba sonrisas, que tu compañía me hacía bien y que no había nadie con quien quisiera compartir mis días más que contigo. Desde ese instante, quererte se volvió mi costumbre favorita.',
        seal: 'El momento en que la ternura le puso nombre a lo nuestro 🌷'
      },
      {
        id: 'cap3',
        label: 'Capítulo Especial · Para Siempre',
        variant: 'chapter-card--special',
        floral: true,
        dateBadge: '✨ 18 de septiembre de 2026 · Un instante eterno',
        title: 'El Primer «Te amo»',
        quote: '«El 18 de septiembre dejé de buscar palabras más grandes, porque entendí que amarte es lo más verdadero que me ha pasado.»',
        body: 'Llegó ese día en el que todo lo vivido —las risas, los abrazos, la paciencia, las charlas largas y cada detalle tuyo— se reunió en dos palabras que cambian la vida para siempre. Decirnos «Te amo» el 18 de septiembre no fue un impulso, sino una certeza: la certeza de que quiero cuidar tu corazón, celebrar tus logros, sostener tu mano en los días difíciles y seguir construyendo contigo una historia donde el amor no se mida en el tiempo que pasa, sino en todas las veces que elegimos quedarnos.',
        seal: '18 de septiembre de 2026 · Grabado en mi memoria y en mi corazón ❤️'
      }
    ];

    function loadChapters() {
      try {
        const saved = localStorage.getItem(STORAGE_KEY);
        if (!saved) return structuredClone(DEFAULT_CHAPTERS);
        const parsed = JSON.parse(saved);
        if (!Array.isArray(parsed) || parsed.length !== DEFAULT_CHAPTERS.length) {
          return structuredClone(DEFAULT_CHAPTERS);
        }
        return parsed;
      } catch {
        return structuredClone(DEFAULT_CHAPTERS);
      }
    }

    let chapters = loadChapters();

    function floralCornersMarkup() {
      return `
        <svg class="corner-ornament corner-tl" viewBox="0 0 100 100" fill="none" aria-hidden="true">
          <path d="M10 90 C10 40, 40 10, 90 10" stroke="currentColor" stroke-width="1.3"/>
          <path d="M26 26 C34 18, 44 20, 40 30 C30 34, 22 32, 26 26 Z" fill="currentColor" opacity="0.45"/>
          <path d="M16 48 C10 38, 18 30, 26 38 C28 46, 22 52, 16 48 Z" fill="currentColor" opacity="0.35"/>
        </svg>
        <svg class="corner-ornament corner-tr" viewBox="0 0 100 100" fill="none" aria-hidden="true">
          <path d="M10 90 C10 40, 40 10, 90 10" stroke="currentColor" stroke-width="1.3"/>
          <path d="M26 26 C34 18, 44 20, 40 30 C30 34, 22 32, 26 26 Z" fill="currentColor" opacity="0.45"/>
          <path d="M16 48 C10 38, 18 30, 26 38 C28 46, 22 52, 16 48 Z" fill="currentColor" opacity="0.35"/>
        </svg>
      `;
    }

    function escapeHtml(str) {
      return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
    }

    function renderChapters() {
      const container = document.getElementById('chaptersContainer');
      container.innerHTML = chapters.map((ch) => `
        <article class="chapter-card ${ch.variant}">
          ${ch.floral ? floralCornersMarkup() : ''}
          <div class="chapter-top">
            <div class="chapter-meta">
              <span class="chapter-label">${escapeHtml(ch.label)}</span>
              <span class="chapter-date-badge">${escapeHtml(ch.dateBadge)}</span>
            </div>
            <button type="button" class="edit-btn edit-only" data-edit-id="${ch.id}">
              ✏️ Editar capítulo
            </button>
          </div>
          <h3 class="chapter-title">${escapeHtml(ch.title)}</h3>
          <blockquote class="chapter-quote">${escapeHtml(ch.quote)}</blockquote>
          <p class="chapter-text">${escapeHtml(ch.body)}</p>
          ${ch.seal ? `<div class="chapter-seal"><span>${escapeHtml(ch.seal)}</span><span>D &amp; C</span></div>` : ''}
        </article>
      `).join('');

      container.querySelectorAll('[data-edit-id]').forEach((btn) => {
        btn.addEventListener('click', () => openEditModal(btn.dataset.editId));
      });
    }

    // ===== Corazón interactivo -> Collage =====
    const collageVault = document.getElementById('collageVault');
    const heartGate = document.getElementById('heartGate');
    const heartTrigger = document.getElementById('heartTrigger');
    const collagePanel = document.getElementById('collagePanel');
    const closeCollageBtn = document.getElementById('closeCollageBtn');

    function spawnHeartBurst() {
      const symbols = ['❤️', '✨', '🤍', '🌸', '💛'];
      const rect = heartTrigger.getBoundingClientRect();
      const vaultRect = collageVault.getBoundingClientRect();
      const originX = rect.left - vaultRect.left + rect.width / 2;
      const originY = rect.top - vaultRect.top + rect.height / 2;

      for (let i = 0; i < 16; i++) {
        const span = document.createElement('span');
        span.className = 'burst-heart';
        span.textContent = symbols[i % symbols.length];
        const angle = (Math.PI * 2 * i) / 16 + (Math.random() - 0.5) * 0.3;
        const dist = 75 + Math.random() * 95;
        span.style.left = `${originX}px`;
        span.style.top = `${originY}px`;
        span.style.setProperty('--tx', `${Math.cos(angle) * dist}px`);
        span.style.setProperty('--ty', `${Math.sin(angle) * dist - 25}px`);
        span.style.setProperty('--tr', `${(Math.random() - 0.5) * 90}deg`);
        collageVault.appendChild(span);
        setTimeout(() => span.remove(), 980);
      }
    }

    let collageOpening = false;

    heartTrigger.addEventListener('click', () => {
      if (collageOpening || collagePanel.classList.contains('is-revealed')) return;

      collageOpening = true;
      heartTrigger.disabled = true;
      spawnHeartBurst();

      // Primero explota el corazón; después aparecen las fotos una a una.
      setTimeout(() => {
        heartGate.classList.add('is-hidden');
        collagePanel.classList.add('is-revealed');
        collagePanel.setAttribute('aria-hidden', 'false');
        collageOpening = false;
      }, 420);
    });

    closeCollageBtn.addEventListener('click', () => {
      collagePanel.classList.remove('is-revealed');
      collagePanel.setAttribute('aria-hidden', 'true');
      heartGate.classList.remove('is-hidden');
      heartTrigger.disabled = false;
      collageOpening = false;
    });

    // ===== Modal de edición =====
    const modal = document.getElementById('editModal');
    const editForm = document.getElementById('editForm');
    const editChapterId = document.getElementById('editChapterId');
    const editDate = document.getElementById('editDate');
    const editTitle = document.getElementById('editTitle');
    const editQuote = document.getElementById('editQuote');
    const editBody = document.getElementById('editBody');
    const editSeal = document.getElementById('editSeal');
    const modalTitle = document.getElementById('modalTitle');

    function openEditModal(id) {
      const ch = chapters.find((item) => item.id === id);
      if (!ch) return;
      editChapterId.value = ch.id;
      modalTitle.textContent = `Editar · ${ch.title}`;
      editDate.value = ch.dateBadge;
      editTitle.value = ch.title;
      editQuote.value = ch.quote;
      editBody.value = ch.body;
      editSeal.value = ch.seal || '';
      modal.classList.add('is-open');
      modal.setAttribute('aria-hidden', 'false');
    }

    function closeEditModal() {
      modal.classList.remove('is-open');
      modal.setAttribute('aria-hidden', 'true');
    }

    document.getElementById('closeModalBtn').addEventListener('click', closeEditModal);
    document.getElementById('cancelModalBtn').addEventListener('click', closeEditModal);
    modal.addEventListener('click', (e) => {
      if (e.target === modal) closeEditModal();
    });

    editForm.addEventListener('submit', (e) => {
      e.preventDefault();
      const id = editChapterId.value;
      chapters = chapters.map((ch) =>
        ch.id === id
          ? {
              ...ch,
              dateBadge: editDate.value.trim(),
              title: editTitle.value.trim(),
              quote: editQuote.value.trim(),
              body: editBody.value.trim(),
              seal: editSeal.value.trim()
            }
          : ch
      );
      localStorage.setItem(STORAGE_KEY, JSON.stringify(chapters));
      renderChapters();
      closeEditModal();
    });

    document.getElementById('resetBtn').addEventListener('click', () => {
      if (confirm('¿Quieres restaurar los textos originales de los capítulos?')) {
        localStorage.removeItem(STORAGE_KEY);
        chapters = structuredClone(DEFAULT_CHAPTERS);
        renderChapters();
      }
    });

    // ===== Lightbox de fotos (para polaroids laterales y collage) =====
    const lightbox = document.getElementById('lightbox');
    const lightboxImg = document.getElementById('lightboxImg');

    function closeLightbox() {
      lightbox.classList.remove('is-open');
      lightbox.setAttribute('aria-hidden', 'true');
    }

    document.addEventListener('click', (e) => {
      const target = e.target.closest('[data-lightbox-src]');
      if (!target) return;
      lightboxImg.src = target.getAttribute('data-lightbox-src');
      lightbox.classList.add('is-open');
      lightbox.setAttribute('aria-hidden', 'false');
    });

    document.getElementById('closeLightboxBtn').addEventListener('click', closeLightbox);
    lightbox.addEventListener('click', closeLightbox);
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        closeLightbox();
        closeEditModal();
      }
    });

    // ===== Modo Regalo =====
    const giftToggle = document.getElementById('giftModeToggle');
    giftToggle.addEventListener('change', () => {
      document.body.classList.toggle('gift-mode', giftToggle.checked);
    });

    renderChapters();
  </script>
</body>
</html>
"""

photos, photo_alert_html = load_side_photos()
left_html, right_html, mobile_top_html, mobile_bottom_html, collage_html = build_photo_decorations(photos)

HTML_PAGE = (
    HTML_TEMPLATE
    .replace("__PHOTO_ALERT__", photo_alert_html)
    .replace("__LEFT_PHOTOS__", left_html)
    .replace("__RIGHT_PHOTOS__", right_html)
    .replace("__MOBILE_RIBBON_TOP__", mobile_top_html)
    .replace("__MOBILE_RIBBON_BOTTOM__", mobile_bottom_html)
    .replace("__COLLAGE_ITEMS__", collage_html)
)

components.html(HTML_PAGE, height=1000, scrolling=True)