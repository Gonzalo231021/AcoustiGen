#!/usr/bin/env python3
"""AcoustiGen — Pitch deck para U-TAD INNOVA 2026."""
from dotenv import load_dotenv
load_dotenv()

import os, io, sys, math, colorsys, shutil, tempfile
import numpy as np
import trimesh

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from lxml import etree

# ── Paleta ──────────────────────────────────────────────────────────────────
BG    = RGBColor(0x0d, 0x11, 0x17)
SURF  = RGBColor(0x16, 0x1b, 0x22)
CARD  = RGBColor(0x21, 0x26, 0x2d)
RED   = RGBColor(0xe6, 0x39, 0x46)
REDM  = RGBColor(0x7d, 0x1f, 0x26)
GREEN = RGBColor(0x3f, 0xb9, 0x50)
BLUE  = RGBColor(0x3b, 0x82, 0xf6)
STEEL = RGBColor(0x1d, 0x6f, 0xa5)   # structural accent — stable, professional
TEXT  = RGBColor(0xe6, 0xed, 0xf3)
MUTED = RGBColor(0x8b, 0x94, 0x9e)
DARK2 = RGBColor(0x1c, 0x21, 0x28)

SLD_W = Inches(13.33)
SLD_H = Inches(7.5)
TMP   = tempfile.mkdtemp()

ICLOUD = os.path.expanduser(
    "~/Library/Mobile Documents/com~apple~CloudDocs/"
    "0-UTAD/ConvocatoriaEmprendimiento/2026"
)

# ── Helpers PPTX ────────────────────────────────────────────────────────────

def bg(slide, color=BG):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def txt(slide, text, l, t, w, h, size=18, bold=False, color=TEXT,
        align=PP_ALIGN.LEFT, italic=False):
    tb = slide.shapes.add_textbox(l, t, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    p  = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size  = Pt(size)
    run.font.bold  = bold
    run.font.color.rgb = color
    run.font.italic = italic
    run.font.name  = 'Calibri'
    return tb


def txt_lines(slide, lines, l, t, w, h):
    """Multi-paragraph text box. lines = list of (text, size, bold, color, space_before_pt)."""
    tb = slide.shapes.add_textbox(l, t, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    for i, (text, size, bold, color, space) in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        if space:
            p.space_before = Pt(space)
        run = p.add_run()
        run.text = text
        run.font.size  = Pt(size)
        run.font.bold  = bold
        run.font.color.rgb = color
        run.font.name  = 'Calibri'
    return tb


def rect(slide, l, t, w, h, fill=CARD, line=None, lw=1.5):
    shape = slide.shapes.add_shape(1, l, t, w, h)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    if line:
        shape.line.color.rgb = line
        shape.line.width = Pt(lw)
    else:
        shape.line.fill.background()
    return shape


def pic(slide, path_or_bytes, l, t, w, h):
    if isinstance(path_or_bytes, bytes):
        fp = os.path.join(TMP, f'img_{abs(hash(path_or_bytes))}.png')
        with open(fp, 'wb') as f:
            f.write(path_or_bytes)
        path_or_bytes = fp
    slide.shapes.add_picture(path_or_bytes, l, t, w, h)


def header(slide, title, subtitle=None):
    rect(slide, Inches(0.45), Inches(0.3), Inches(0.06), Inches(0.55), fill=STEEL)
    txt(slide, title, Inches(0.6), Inches(0.28), Inches(12), Inches(0.6),
        size=30, bold=True, color=TEXT)
    if subtitle:
        txt(slide, subtitle, Inches(0.6), Inches(0.88), Inches(10), Inches(0.35),
            size=13, color=MUTED)


def badge(slide, label, l, t, color=STEEL):
    rect(slide, l, t, Inches(2.0), Inches(0.3), fill=RGBColor(0x0d, 0x2f, 0x4a), line=color, lw=1)
    txt(slide, label, l, t, Inches(2.0), Inches(0.3),
        size=9, bold=True, color=color, align=PP_ALIGN.CENTER)


# ── Matplotlib renders ───────────────────────────────────────────────────────

def render_stl(stl_path, output_path, wall_factors=None, elev=22, azim=215):
    mesh  = trimesh.load(stl_path)
    tris  = mesh.vertices[mesh.faces]
    norms = mesh.face_normals
    light = np.array([0.6, 0.4, 1.0])
    light /= np.linalg.norm(light)

    if wall_factors:
        fmap = {'px': wall_factors.get('right', 1.0), 'nx': wall_factors.get('left', 1.0),
                'py': wall_factors.get('top', 1.0),   'ny': wall_factors.get('bottom', 1.0),
                'pz': wall_factors.get('back', 1.0),  'nz': wall_factors.get('front', 1.0)}
        mn, mx = min(fmap.values()), max(fmap.values())
        span = mx - mn or 0.001
        fcolors = []
        for n in norms:
            ax, ay, az = abs(n[0]), abs(n[1]), abs(n[2])
            if ax >= ay and ax >= az:
                f = fmap['px'] if n[0] > 0 else fmap['nx']
            elif ay >= ax and ay >= az:
                f = fmap['py'] if n[1] > 0 else fmap['ny']
            else:
                f = fmap['pz'] if n[2] > 0 else fmap['nz']
            t = (f - mn) / span
            r, g, b = colorsys.hls_to_rgb(0.667 * (1-t), 0.44, 0.92)
            ints = max(0.25, np.dot(n, light))
            fcolors.append((r*ints, g*ints, b*ints, 1.0))
    else:
        # dark matte charcoal — matches the product photo aesthetic
        fcolors = [(max(0.25, np.dot(n, light)) * 0.22,
                    max(0.25, np.dot(n, light)) * 0.24,
                    max(0.25, np.dot(n, light)) * 0.28, 1.0) for n in norms]

    fig = plt.figure(figsize=(10, 7.5), facecolor='#0d1117')
    ax  = fig.add_subplot(111, projection='3d', computed_zorder=False)
    ax.set_facecolor('#0d1117')
    poly = Poly3DCollection(tris, zsort='max')
    poly.set_facecolor(fcolors); poly.set_edgecolor('none')
    ax.add_collection3d(poly)

    b = mesh.bounds
    cx, cy = (b[0]+b[1])[:2] / 2
    sz = max(b[1]-b[0]) * 0.62
    ax.set_xlim(cx-sz, cx+sz); ax.set_ylim(cy-sz, cy+sz)
    ax.set_zlim(b[0][2]-5, b[0][2]+sz*2.1)

    gx = np.linspace(b[0][0]-15, b[1][0]+15, 8)
    gy = np.linspace(b[0][1]-15, b[1][1]+15, 8)
    gX, gY = np.meshgrid(gx, gy)
    ax.plot_surface(gX, gY, np.full_like(gX, b[0][2]),
                    alpha=0.07, color='#30363d', linewidth=0)
    ax.set_axis_off(); ax.view_init(elev=elev, azim=azim)
    plt.subplots_adjust(left=0, right=1, top=1, bottom=0)
    plt.savefig(output_path, dpi=160, bbox_inches='tight', facecolor='#0d1117')
    plt.close()
    print(f'  ✓ {output_path}')


def chart_noise_levels(output_path):
    devices = [('Cafetera',72,'#e63946'),('Impresora',62,'#e68a39'),
               ('Ventilador',55,'#e6b400'),('Purificador',58,'#c9e639'),
               ('Mini PC / NUC',42,'#3fb950')]
    fig, ax = plt.subplots(figsize=(8, 4.5), facecolor='#0d1117')
    ax.set_facecolor('#0d1117')
    bars = ax.barh([d[0] for d in devices], [d[1] for d in devices],
                   color=[d[2] for d in devices], height=0.5, left=30, edgecolor='none')
    for bar, val in zip(bars, [d[1] for d in devices]):
        ax.text(val+31.5, bar.get_y()+bar.get_height()/2,
                f'{val} dB', va='center', ha='left',
                color='#e6edf3', fontsize=12, fontweight='bold')
    ax.axvline(x=55, color='#30363d', linewidth=1, linestyle='--')
    ax.text(55.5, -0.6, 'Límite conversación', color='#8b949e', fontsize=9, va='top')
    ax.set_xlim(30, 95)
    ax.tick_params(axis='y', colors='#e6edf3'); ax.tick_params(axis='x', colors='#8b949e')
    ax.set_xlabel('Nivel de ruido (dB SPL)', color='#8b949e', fontsize=10)
    for sp in ax.spines.values(): sp.set_edgecolor('#30363d')
    ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
    plt.tight_layout(pad=0.5)
    plt.savefig(output_path, dpi=160, bbox_inches='tight', facecolor='#0d1117')
    plt.close(); print(f'  ✓ {output_path}')


def chart_noise_reduction(output_path):
    cats = ['Simple\n4 mm', 'Simple\n6 mm', 'Doble pared\n6 mm', 'Doble pared\n+ espuma']
    mn   = [5.0, 7.0, 12.0, 17.0]
    mx   = [10.0, 14.0, 20.0, 27.0]
    cols = ['#3b82f6', '#60a5fa', '#e68a39', '#e63946']
    fig, ax = plt.subplots(figsize=(8.5, 4), facecolor='#0d1117')
    ax.set_facecolor('#0d1117')
    x = np.arange(len(cats))
    ax.bar(x, mn, 0.55, color=[c+'99' for c in cols], edgecolor='none')
    ax.bar(x, [b-a for a,b in zip(mn,mx)], 0.55, bottom=mn,
           color=cols, edgecolor='none')
    for i,(a,b) in enumerate(zip(mn,mx)):
        ax.text(i, b+0.5, f'{a}–{b} dB', ha='center', va='bottom',
                color='#e6edf3', fontsize=10, fontweight='bold')
    ax.set_xticks(x); ax.set_xticklabels(cats, color='#e6edf3', fontsize=9.5)
    ax.set_ylabel('Reducción (dB)', color='#8b949e', fontsize=10)
    ax.tick_params(colors='#8b949e')
    for sp in ax.spines.values(): sp.set_edgecolor('#30363d')
    ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
    ax.set_ylim(0, 32); ax.yaxis.grid(True, color='#30363d', linewidth=0.5)
    ax.set_axisbelow(True)
    plt.tight_layout(pad=0.5)
    plt.savefig(output_path, dpi=160, bbox_inches='tight', facecolor='#0d1117')
    plt.close(); print(f'  ✓ {output_path}')


def diagram_workflow(output_path):
    fig, ax = plt.subplots(figsize=(13, 3.5), facecolor='#0d1117')
    ax.set_facecolor('#0d1117'); ax.set_xlim(0, 13); ax.set_ylim(0, 3.5)
    ax.set_axis_off()
    steps = [('Foto del\nproducto','#e63946'),
             ('Gemini Vision\n+ DuckDuckGo\ndimensiones','#3b82f6'),
             ('Generador\nparamétrico\nacústico','#e68a39'),
             ('Manifold3D\nmalla watertight\nSTL listo','#3fb950'),
             ('Impresion\n3D en casa','#e63946')]
    icons = ['📷','🤖','⚙️','📦','🖨️']
    xs = [1.1, 3.5, 6.5, 9.5, 12.2]
    for i, ((label, color), icon) in enumerate(zip(steps, icons)):
        x = xs[i]
        ax.add_patch(mpatches.FancyBboxPatch(
            (x-0.85, 0.4), 1.7, 2.5, boxstyle='round,pad=0.05',
            facecolor='#21262d', edgecolor=color, linewidth=2))
        ax.text(x, 2.45, icon, ha='center', va='center', fontsize=22)
        ax.text(x, 1.25, label, ha='center', va='center', fontsize=9.5,
                color='#e6edf3', multialignment='center')
        circle = plt.Circle((x-0.62, 2.72), 0.22, color=color, zorder=5)
        ax.add_patch(circle)
        ax.text(x-0.62, 2.72, str(i+1), ha='center', va='center',
                fontsize=9, color='white', fontweight='bold', zorder=6)
        if i < len(steps)-1:
            ax.annotate('', xy=(xs[i+1]-0.88, 1.65), xytext=(x+0.87, 1.65),
                        arrowprops=dict(arrowstyle='->', color='#30363d', lw=2.0))
    plt.tight_layout(pad=0)
    plt.savefig(output_path, dpi=160, bbox_inches='tight', facecolor='#0d1117')
    plt.close(); print(f'  ✓ {output_path}')


def diagram_double_wall(output_path):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), facecolor='#0d1117')
    fig.patch.set_facecolor('#0d1117')
    for ax, (title, layers, col, dbs) in zip(axes, [
        ('Pared simple  —  4 mm', [('PLA',4,'#e63946')], '#e63946', '8–14 dB'),
        ('Doble pared  —  6 mm', [('PLA',1.5,'#e63946'),('Aire',3.0,'#3b82f6'),('PLA',1.5,'#e63946')],
         '#3b82f6', '16–25 dB'),
    ]):
        ax.set_facecolor('#0d1117'); ax.set_axis_off()
        tw = sum(l[1] for l in layers)
        ax.set_xlim(-1, tw+3); ax.set_ylim(-0.5, 5.5)
        ax.text(tw/2, 5.1, title, ha='center', va='center',
                color='#e6edf3', fontsize=12, fontweight='bold')
        x = 0
        for name, w, c in layers:
            ax.add_patch(mpatches.FancyBboxPatch(
                (x, 0.5), w, 4.0, boxstyle='square,pad=0',
                facecolor=c+'55' if name=='Aire' else c+'cc', edgecolor=c, linewidth=1.5))
            ax.text(x+w/2, 2.5, name, ha='center', va='center',
                    color='#e6edf3', fontsize=10,
                    fontweight='bold' if name=='PLA' else 'normal')
            ax.text(x+w/2, 0.1, f'{w} mm', ha='center', va='top',
                    color='#8b949e', fontsize=8)
            x += w
        ax.text(tw+0.5, 2.5, dbs, ha='left', va='center',
                color=col, fontsize=15, fontweight='bold')
        ax.annotate('', xy=(-0.05, 2.5), xytext=(-1.5, 2.5),
                    arrowprops=dict(arrowstyle='->', color='#e63946', lw=2))
        ax.text(-1.5, 2.9, 'Ruido', color='#e63946', fontsize=9)
    plt.tight_layout(pad=0.8)
    plt.savefig(output_path, dpi=160, bbox_inches='tight', facecolor='#0d1117')
    plt.close(); print(f'  ✓ {output_path}')


def diagram_curved_acoustics(output_path):
    """
    3 panels: flat specular | sinusoidal diffuse | QRD Schroeder profile.
    Based on: D_flat≈0.05, D_QRD≈0.85+, d_n = (n² mod N)·λ/(4N), N prime.
    """
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 5.2), facecolor='#0d1117',
                             gridspec_kw={'wspace': 0.35})
    fig.patch.set_facecolor('#0d1117')

    panel_titles = [
        'Pared plana\nD ≈ 0.05  (reflexión especular)',
        'Pared sinusoidal\nD ≈ 0.45  (difusión parcial)',
        'Difusor QRD (Schroeder)\nD ≈ 0.85+  (difusión máxima)',
    ]
    for ax, title in zip(axes, panel_titles):
        ax.set_facecolor('#161b22')
        ax.set_title(title, color='#e6edf3', fontsize=9.5, pad=6,
                     fontfamily='DejaVu Sans', linespacing=1.5)
        ax.tick_params(left=False, bottom=False, labelleft=False, labelbottom=False)
        for sp in ax.spines.values():
            sp.set_edgecolor('#30363d')

    # ── Panel 1: Flat wall ──────────────────────────────────────────────
    ax1 = axes[0]
    ax1.set_xlim(-1.1, 1.1); ax1.set_ylim(0, 1)
    ax1.axvline(x=0, color='#e63946', linewidth=3, ymin=0.02, ymax=0.98)
    for y, a in [(0.22, 28), (0.5, 42), (0.78, 18)]:
        dx = 0.55 * math.cos(math.radians(a))
        dy = 0.12 * math.sin(math.radians(a))
        # incoming
        ax1.annotate('', xy=(-0.03, y), xytext=(-dx, y+dy),
                     arrowprops=dict(arrowstyle='->', color='#3b82f6', lw=2.0))
        # reflected (same angle = specular)
        ax1.annotate('', xy=(dx, y+dy), xytext=(0.03, y),
                     arrowprops=dict(arrowstyle='->', color='#e68a39', lw=2.0))
    ax1.text(-0.55, 0.04, 'Fuente sonora', color='#3b82f6',
             fontsize=8, ha='center', fontfamily='DejaVu Sans')
    ax1.text(0.55, 0.04, 'Reflexion\ndirecta', color='#e68a39',
             fontsize=8, ha='center', fontfamily='DejaVu Sans', multialignment='center')
    ax1.text(-0.5, 0.95, 'Standing waves\nf = c/(2L)', color='#e63946',
             fontsize=8, va='top', fontfamily='DejaVu Sans', multialignment='center',
             bbox=dict(boxstyle='round,pad=0.3', fc='#0d1117', ec='#e6394650'))

    # ── Panel 2: Sinusoidal curved wall ────────────────────────────────
    ax2 = axes[1]
    ax2.set_xlim(-1.1, 1.1); ax2.set_ylim(0, 1)
    y_pts = np.linspace(0.04, 0.96, 300)
    x_surf = 0.05 + 0.09 * np.sin(y_pts * 4.5 * math.pi)
    ax2.plot(x_surf, y_pts, color='#e63946', linewidth=2.5)
    for y_src, scatter_angles in [
        (0.18, [55, 20, -15, -50]),
        (0.5,  [60, 25, -5,  -45]),
        (0.82, [50, 15, -20, -60]),
    ]:
        idx = int((y_src - 0.04) / 0.92 * 299)
        xh  = x_surf[idx]
        ax2.annotate('', xy=(xh, y_src), xytext=(-0.75, y_src+0.08),
                     arrowprops=dict(arrowstyle='->', color='#3b82f6', lw=1.8))
        for a in scatter_angles:
            rad = math.radians(a)
            ax2.annotate('', xy=(xh+0.3*math.cos(rad), y_src+0.3*math.sin(rad)),
                         xytext=(xh, y_src),
                         arrowprops=dict(arrowstyle='->', color='#3fb950', lw=1.0, alpha=0.75))
    ax2.text(0.55, 0.93, 'Energia\ndistribuida', color='#3fb950',
             fontsize=8, va='top', ha='center', fontfamily='DejaVu Sans',
             multialignment='center',
             bbox=dict(boxstyle='round,pad=0.3', fc='#0d1117', ec='#3fb95050'))

    # ── Panel 3: QRD Schroeder diffuser ────────────────────────────────
    ax3 = axes[2]
    N = 7  # primer prime for good mid-frequency diffusion
    depths_raw = [(n*n) % N for n in range(N)]
    max_d = max(depths_raw)
    ax3.set_xlim(-0.3, N + 0.3); ax3.set_ylim(-1.15, 0.45)

    # Top surface line
    ax3.axhline(y=0, color='#e63946', linewidth=3, xmin=0.02, xmax=0.98)
    ax3.text(N/2, 0.25, 'Superficie exterior', ha='center', va='bottom',
             color='#e6edf3', fontsize=8.5, fontfamily='DejaVu Sans')

    qrd_colors = ['#3b82f6','#60a5fa','#93c5fd','#3b82f6','#60a5fa','#93c5fd','#3b82f6']
    for i, d in enumerate(depths_raw):
        depth = 0.88 * d / max_d
        ax3.add_patch(mpatches.Rectangle(
            (i + 0.06, -depth), 0.88, depth,
            facecolor=qrd_colors[i]+'60', edgecolor=qrd_colors[i], linewidth=1.8
        ))
        ax3.text(i + 0.5, 0.07, str(i), ha='center', va='bottom',
                 color='#8b949e', fontsize=8, fontfamily='DejaVu Sans')
        ax3.text(i + 0.5, -depth - 0.07, f'd={d}', ha='center', va='top',
                 color='#60a5fa', fontsize=8, fontfamily='DejaVu Sans')

    ax3.text(N/2, -1.05,
             'dₙ = (n² mod 7) × λ / (4N)\nf_diseño ≈ c / (4 × d_max)',
             ha='center', va='bottom', color='#3b82f6', fontsize=8.5,
             fontfamily='DejaVu Sans', multialignment='center',
             bbox=dict(boxstyle='round,pad=0.3', fc='#0d1117', ec='#3b82f650'))

    # Incoming sound arrow (top)
    for yi, xi in [(0.35, 1.5), (0.35, 3.5), (0.35, 5.5)]:
        ax3.annotate('', xy=(xi, 0.01), xytext=(xi - 0.3, yi),
                     arrowprops=dict(arrowstyle='->', color='#3b82f6', lw=1.5))

    plt.savefig(output_path, dpi=160, bbox_inches='tight', facecolor='#0d1117')
    plt.close(); print(f'  ✓ {output_path}')


def diagram_market(output_path):
    fig, ax = plt.subplots(figsize=(8, 5), facecolor='#0d1117')
    ax.set_facecolor('#0d1117'); ax.set_xlim(0,10); ax.set_ylim(0,6); ax.set_axis_off()
    for r, fc, lc, label, fs in [
        (4.2,'#3b82f680','#3b82f6','TAM\nMercado control ruido global\n€2.1B', 9),
        (2.8,'#e6893960','#e68a39','SAM\nMakers + Oficinas Europa\n€180M', 9),
        (1.4,'#e6394690','#e63946','SOM\nPrimeros 3 años\n€8M', 9),
    ]:
        ax.add_patch(plt.Circle((5,3), r, color=fc))
        ax.add_patch(plt.Circle((5,3), r, fill=False, edgecolor=lc, linewidth=1.5))
    ax.text(5, 3,   'SOM\nPrimeros 3 años\n€8M', ha='center', va='center',
            color='white', fontsize=9, fontweight='bold', multialignment='center')
    ax.text(5, 4.5, 'SAM  Europa  €180M', ha='center', va='center',
            color='#e6edf3', fontsize=9, multialignment='center')
    ax.text(5, 5.7, 'TAM  Global  €2.1B', ha='center', va='top',
            color='#8b949e', fontsize=9)
    plt.tight_layout(pad=0)
    plt.savefig(output_path, dpi=160, bbox_inches='tight', facecolor='#0d1117')
    plt.close(); print(f'  ✓ {output_path}')


def try_gemini_image(prompt, output_path):
    try:
        from google import genai
        from google.genai import types as gt
        key = os.environ.get("GEMINI_API_KEY")
        if not key: return False
        client = genai.Client(api_key=key)
        resp = client.models.generate_images(
            model='imagen-3.0-generate-002', prompt=prompt,
            config=gt.GenerateImagesConfig(number_of_images=1, aspect_ratio='16:9'))
        with open(output_path, 'wb') as f:
            f.write(resp.generated_images[0].image.image_bytes)
        print(f'  ✓ Gemini Imagen → {output_path}')
        return True
    except Exception as e:
        print(f'  ⚠  Gemini Imagen no disponible ({e.__class__.__name__})')
        return False


# ── Build presentation ───────────────────────────────────────────────────────

def build(stl_path, out_pptx):
    prs = Presentation()
    prs.slide_width  = SLD_W
    prs.slide_height = SLD_H
    blank = prs.slide_layouts[6]

    wall_factors = {'left':1.4,'right':1.4,'back':1.3,'top':1.0,'front':1.5,'bottom':1.0}

    # ── Images ────────────────────────────────────────────────────────────
    print('\n[1/8] Renderizando modelo 3D...')
    p_render   = os.path.join(TMP, 'render.png')
    p_heatmap  = os.path.join(TMP, 'heatmap.png')
    p_workflow = os.path.join(TMP, 'workflow.png')
    p_nlvl     = os.path.join(TMP, 'noise_levels.png')
    p_nred     = os.path.join(TMP, 'noise_red.png')
    p_dwall    = os.path.join(TMP, 'double_wall.png')
    p_curved   = os.path.join(TMP, 'curved.png')
    p_market   = os.path.join(TMP, 'market.png')
    p_gemini   = os.path.join(TMP, 'gemini.png')

    render_stl(stl_path, p_render)
    render_stl(stl_path, p_heatmap, wall_factors=wall_factors)

    print('[2/8] Diagramas...')
    diagram_workflow(p_workflow)
    chart_noise_levels(p_nlvl)
    chart_noise_reduction(p_nred)
    diagram_double_wall(p_dwall)
    diagram_curved_acoustics(p_curved)
    diagram_market(p_market)

    print('[3/8] Gemini Imagen...')
    gemini_ok  = try_gemini_image(
        "Photorealistic 3D render of a dark matte black acoustic enclosure box for a coffee machine, "
        "3D printed in PLA plastic, modern product design, dark studio background, professional photography",
        p_gemini)
    cover_img  = p_gemini if gemini_ok else p_render

    print('[4/8] Construyendo slides...')

    # ── S1: PORTADA ────────────────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    pic(s, cover_img, Inches(6.8), Inches(0), Inches(6.53), Inches(7.5))
    rect(s, Inches(6.5), Inches(0), Inches(0.6), Inches(7.5), fill=BG)
    rect(s, Inches(0), Inches(0), Inches(7.0), Inches(7.5), fill=BG)
    rect(s, Inches(0.45), Inches(1.2), Inches(0.08), Inches(2.5), fill=RED)
    txt(s, 'AcoustiGen', Inches(0.65), Inches(1.1), Inches(6.0), Inches(1.4),
        size=68, bold=True)
    txt(s, 'Una foto · Un algoritmo · Una carcasa impresa en 3D',
        Inches(0.65), Inches(2.5), Inches(6.2), Inches(0.6), size=16, color=MUTED)
    txt(s, 'El ruido de tus dispositivos, resuelto con IA y fabricación digital.',
        Inches(0.65), Inches(3.15), Inches(6.0), Inches(0.8), size=14, italic=True)
    rect(s, Inches(0.65), Inches(4.05), Inches(3.5), Pt(1), fill=SURF)
    txt(s, 'Gonzalo Martínez · Lino Vives · Pablo Franco',
        Inches(0.65), Inches(4.15), Inches(6.0), Inches(0.45), size=13, bold=True)
    txt(s, 'U-TAD · Grado en Ingeniería Informática',
        Inches(0.65), Inches(4.55), Inches(6.0), Inches(0.4), size=12, color=MUTED)
    badge(s, 'U-TAD INNOVA 2026', Inches(0.65), Inches(5.2))

    # ── S2: PROBLEMA ──────────────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'El ruido que nadie aguanta',
           'El ruido de electrodomésticos reduce la concentración hasta un 66%')
    for i, (ico, tit, desc) in enumerate([
        ('🧠','Concentración','-66% con ruido > 55 dB en oficinas y hogar'),
        ('😤','Salud','65 dB sostenidos elevan el cortisol y la tensión arterial'),
        ('💸','Soluciones actuales','Cajas genéricas de foam: €80–300 · Cabinas: €500–3000'),
    ]):
        y = Inches(1.4 + i*1.7)
        rect(s, Inches(0.45), y, Inches(5.2), Inches(1.5), fill=CARD, line=SURF, lw=1)
        txt(s, ico+'  '+tit, Inches(0.65), y+Inches(0.12), Inches(4.8), Inches(0.45),
            size=15, bold=True)
        txt(s, desc, Inches(0.65), y+Inches(0.55), Inches(4.8), Inches(0.8),
            size=12, color=MUTED)
    pic(s, p_nlvl, Inches(5.9), Inches(1.2), Inches(7.1), Inches(5.8))

    # ── S3: SOLUCIÓN ──────────────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'La solución: carcasa acústica personalizada',
           'Generada por IA · Imprimible en casa · Coste < 15 € en filamento')
    pic(s, p_workflow, Inches(0.35), Inches(1.3), Inches(12.63), Inches(3.4))
    rect(s, Inches(0.35), Inches(5.0), Inches(12.63), Inches(2.15), fill=CARD, line=SURF, lw=1)
    for i, (val, label, col) in enumerate([
        ('10–25 dB','Reducción de ruido',RED),
        ('< 15 €','Filamento PLA bio-degradable',GREEN),
        ('8–16 h','Tiempo de impresión FDM',BLUE),
        ('100%','Personalizado para tu dispositivo',RED),
    ]):
        x = Inches(0.35 + i*3.16)
        txt(s, val, x+Inches(0.3), Inches(5.15), Inches(2.5), Inches(0.7),
            size=26, bold=True, color=col)
        txt(s, label, x+Inches(0.3), Inches(5.8), Inches(2.6), Inches(1.2),
            size=12, color=MUTED)
        if i < 3:
            rect(s, x+Inches(3.05), Inches(5.1), Pt(1), Inches(1.9), fill=SURF)

    # ── S4: TECNOLOGÍA ────────────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Stack tecnológico',
           'IA, acústica física y geometría computacional en un flujo automático')
    for i, (tit, desc, col) in enumerate([
        ('Gemini 2.5 Flash','Vision + extracción de specs\ndesde web (DuckDuckGo)',RED),
        ('Manifold3D','Boolean difference watertight\nMalla lista para slicer',BLUE),
        ('Ley de masa','TL = 20·log(m·f) – 47 dB\nPerfiles por frecuencia dominante',GREEN),
        ('Mapa de calor','Coloreado por factor de emisión\nde ruido por cara del modelo',RED),
        ('Doble pared','Cámara de aire en paredes\n+8–15 dB de aislamiento extra',BLUE),
        ('Three.js viewer','Visualizador 3D interactivo\ndirectamente en el navegador',GREEN),
    ]):
        col_ = i % 3; row = i // 3
        x = Inches(0.45 + col_*4.3); y = Inches(1.45 + row*2.6)
        rect(s, x, y, Inches(4.0), Inches(2.3), fill=CARD, line=SURF, lw=1)
        rect(s, x, y, Inches(4.0), Inches(0.06), fill=col)
        txt(s, tit, x+Inches(0.18), y+Inches(0.18), Inches(3.65), Inches(0.5),
            size=13, bold=True)
        txt(s, desc, x+Inches(0.18), y+Inches(0.7), Inches(3.65), Inches(1.4),
            size=11.5, color=MUTED)

    # ── S5: MAPA DE CALOR ─────────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Mapa de calor acústico',
           'Cada cara del modelo coloreada según su nivel de emisión de ruido')
    pic(s, p_heatmap, Inches(4.5), Inches(1.1), Inches(8.65), Inches(6.15))
    txt(s, 'Factor de emisión por cara', Inches(0.4), Inches(1.3),
        Inches(3.8), Inches(0.5), size=13, bold=True)
    for i, (face, f, col_hex) in enumerate([
        ('Frontal',1.5,'#e63946'),('Lateral',1.4,'#e68a39'),
        ('Trasera',1.3,'#c8e639'),('Superior',1.0,'#3fb950'),('Base',1.0,'#3fb950'),
    ]):
        y = Inches(1.9 + i*0.8)
        rect(s, Inches(0.4), y+Inches(0.08), Inches(0.25), Inches(0.35),
             fill=RGBColor.from_string(col_hex.replace('#','')))
        txt(s, face, Inches(0.75), y, Inches(1.6), Inches(0.5), size=12)
        rect(s, Inches(2.4), y+Inches(0.08), f*Inches(1.2), Inches(0.32),
             fill=RGBColor.from_string(col_hex.replace('#','')))
        txt(s, f'x{f}', Inches(2.4)+f*Inches(1.2)+Inches(0.08), y,
            Inches(0.6), Inches(0.5), size=10, color=MUTED)
    txt(s, 'Las paredes mas rojas son\nlas que mas aislan el ruido\n(mas gruesas y densas).',
        Inches(0.4), Inches(5.8), Inches(3.8), Inches(1.4),
        size=11.5, color=MUTED, italic=True)

    # ── S6: DOBLE PARED ───────────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Doble pared con camara de aire',
           'Principio de decoupling: dos pieles de PLA con gap de aire entre ellas')
    pic(s, p_dwall, Inches(0.4), Inches(1.3), Inches(8.6), Inches(4.8))
    txt(s, 'Por que funciona?', Inches(9.2), Inches(1.5),
        Inches(3.9), Inches(0.5), size=15, bold=True)
    for i, (tit, desc, col) in enumerate([
        ('Desacoplamiento','Las dos pieles vibran de forma independiente, '
         'rompiendo la transmision directa del sonido.',RED),
        ('Masa de aire','El aire actua como amortiguador elastico, '
         'especialmente eficaz en bajas frecuencias.',BLUE),
        ('+8-15 dB mas','Comparado con pared simple de igual masa total de material.',GREEN),
    ]):
        y = Inches(2.1 + i*1.65)
        txt(s, tit, Inches(9.2), y, Inches(3.9), Inches(0.45), size=12.5, bold=True, color=col)
        txt(s, desc, Inches(9.2), y+Inches(0.42), Inches(3.9), Inches(1.1),
            size=11, color=MUTED)
    pic(s, p_nred, Inches(0.4), Inches(5.85), Inches(8.5), Inches(1.55))

    # ── S7: GEOMETRÍA ADAPTATIVA (nueva) ─────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Geometria adaptativa y difusion acustica',
           'Las formas calculadas dispersan el sonido mejor que las paredes planas — imposible con moldeo por inyeccion')

    # Big diagram (top 2/3)
    pic(s, p_curved, Inches(0.35), Inches(1.1), Inches(12.63), Inches(4.0))

    # Bottom: 3 explanation cards
    explanations = [
        ('Paredes planas', 'Reflexion especular unica.\nModos estacionarios a f_n = c·n / (2L).\n'
         'La energia se acumula en frecuencias resonantes.', RED),
        ('Perfil sinusoidal / eliptico', 'Aumenta el area efectiva un 30%.\nRompe los modos axiales rectangulares.\n'
         'Coeficiente de absorcion +0.2 en 1–2 kHz.', BLUE),
        ('Difusor QRD (Schroeder)', 'Wells d_n = (n² mod N)·λ/(4N)  con N primo.\n'
         'D pasa de 0.05 (plano) a 0.85+ en f de diseno.\n'
         '3D printing = geometria arbitraria gratis.', GREEN),
    ]
    for i, (tit, desc, col) in enumerate(explanations):
        x = Inches(0.35 + i*4.32)
        rect(s, x, Inches(5.3), Inches(4.15), Inches(1.95),
             fill=CARD, line=col, lw=1.5)
        rect(s, x, Inches(5.3), Inches(4.15), Inches(0.05), fill=col)
        txt(s, tit, x+Inches(0.15), Inches(5.38), Inches(3.85), Inches(0.4),
            size=11.5, bold=True, color=col)
        txt(s, desc, x+Inches(0.15), Inches(5.82), Inches(3.85), Inches(1.3),
            size=10.5, color=MUTED)

    # ── S8: DEMO — STL REAL ───────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Demo — Prototipo real generado',
           'Cafetera Nespresso Lattissima EN640 · 6 mm pared doble · filamento PLA rojo')
    pic(s, p_render, Inches(0.35), Inches(1.1), Inches(7.0), Inches(6.1))
    rect(s, Inches(7.6), Inches(1.1), Inches(5.4), Inches(6.1), fill=CARD, line=SURF, lw=1)
    txt(s, 'Perfil: Maquina de cafe', Inches(7.8), Inches(1.25),
        Inches(5.0), Inches(0.45), size=13, bold=True, color=RED)
    specs = [
        ('Exterior (mm)','240.8 x 318.0 x 169.8'),
        ('Cavidad interior','224.0 x 312.0 x 162.0'),
        ('Grosor pared base','6.0 mm'),
        ('Pared izquierda','8.4 mm  (factor x1.4)'),
        ('Pared trasera','7.8 mm  (factor x1.3)'),
        ('Malla','Watertight  Manifold  OK'),
        ('Filamento estimado','~321 g  PLA'),
        ('Tiempo impresion','~14.6 h'),
        ('Reduccion de ruido','12-25 dB  (+espuma)'),
        ('Ventilacion superior','Rejillas automaticas'),
        ('Doble pared','Camara de aire 3 mm'),
    ]
    for i, (k, v) in enumerate(specs):
        y = Inches(1.9 + i*0.46)
        txt(s, k, Inches(7.8), y, Inches(2.5), Inches(0.44), size=10, color=MUTED)
        txt(s, v, Inches(10.35), y, Inches(2.5), Inches(0.44), size=10, bold=True)
        if i < len(specs)-1:
            rect(s, Inches(7.8), y+Inches(0.42), Inches(4.9), Pt(0.5), fill=SURF)

    # ── S9: PERFILES ──────────────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Perfiles acusticos por dispositivo',
           '6 perfiles predefinidos · factores de pared calibrados · frecuencias dominantes')
    profiles = [
        ('Cafetera',    '72 dB','80, 160, 320 Hz',  'x1.4 / x1.4 / x1.3',RED),
        ('Ventilador',  '55 dB','50, 100, 200 Hz',  'x1.5 / x1.5 / x1.2',BLUE),
        ('Impresora',   '62 dB','200, 400, 800 Hz', 'x1.3 / x1.3 / x1.5',GREEN),
        ('Mini PC/NUC', '42 dB','400, 800, 1600 Hz','x1.3 / x1.3 / x1.5',BLUE),
        ('Purificador', '58 dB','100, 200, 500 Hz', 'x1.3 / x1.3 / x1.3',GREEN),
        ('Custom',      '65 dB','200, 400, 800 Hz', 'x1.2 uniforme',      MUTED),
    ]
    cols_h = ['Dispositivo','Ruido','Frecuencias dominantes','Paredes L/R/Back']
    col_x  = [Inches(0.45),Inches(3.3),Inches(4.5),Inches(8.2)]
    col_w  = [Inches(2.7), Inches(1.1),Inches(3.5), Inches(4.5)]
    rect(s, Inches(0.45), Inches(1.35), Inches(12.6), Inches(0.48), fill=SURF)
    for cx,cw,ch in zip(col_x,col_w,cols_h):
        txt(s, ch, cx+Inches(0.1), Inches(1.38), cw, Inches(0.4),
            size=10, bold=True, color=MUTED)
    for i, (name,db,freqs,walls,col) in enumerate(profiles):
        y = Inches(1.9 + i*0.8)
        rect(s, Inches(0.45), y, Inches(12.6), Inches(0.75),
             fill=CARD if i%2==0 else DARK2)
        rect(s, Inches(0.45), y, Inches(0.05), Inches(0.75), fill=col)
        for cx,cw,datum in zip(col_x,col_w,[name,db,freqs,walls]):
            txt(s, datum, cx+Inches(0.1), y+Inches(0.15), cw, Inches(0.45),
                size=11.5 if datum==name else 11,
                bold=(datum==name), color=TEXT if datum==name else MUTED)

    # ── S10: MERCADO ──────────────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Mercado y modelo de negocio', 'B2C + B2B · SaaS + marketplace de disenos')
    pic(s, p_market, Inches(0.35), Inches(1.2), Inches(5.5), Inches(5.9))
    for i, (tit,desc,col) in enumerate([
        ('SaaS basico',    'Free + Premium 9 EUR/mes\nGeneraciones ilimitadas, heatmap avanzado',GREEN),
        ('Marketplace',    'Disenos premium por categoria\n4.99-14.99 EUR · 30% comision',BLUE),
        ('API B2B',        'Integracion con fabricantes\n0.50 EUR por generacion',RED),
    ]):
        y = Inches(1.45 + i*1.95)
        rect(s, Inches(6.1), y, Inches(6.9), Inches(1.75), fill=CARD, line=SURF, lw=1)
        rect(s, Inches(6.1), y, Inches(0.06), Inches(1.75), fill=col)
        txt(s, tit, Inches(6.3), y+Inches(0.12), Inches(6.4), Inches(0.45),
            size=13, bold=True)
        txt(s, desc, Inches(6.3), y+Inches(0.55), Inches(6.4), Inches(1.1),
            size=11, color=MUTED)

    # ── S11: ROADMAP (fixed) ──────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Roadmap', 'De MVP local a plataforma SaaS global')

    milestones = [
        ('Q2 2026', 'hoy', 'MVP local funcionando\nApp web · STL watertight\nHeatmap · Doble pared\nGeometria adaptativa', RED, True),
        ('Q3 2026', '',    'Beta publica en cloud\nApp movil · mas perfiles\nQRD en paredes internas', BLUE, False),
        ('Q4 2026', '',    'Marketplace de disenos\nPlugin OrcaSlicer/Bambu\nBundle filamento PLA', GREEN, False),
        ('2027',    '',    'API B2B fabricantes\nCertificacion acustica\nExpansion Europa', MUTED, False),
    ]

    # Fixed layout: 4 boxes, each 2.9" wide, left-anchored
    BOX_W = Inches(2.9)
    GAP   = Inches(0.42)
    X0    = Inches(0.45)
    TL_Y  = Inches(3.6)
    BOX_T = Inches(4.1)
    BOX_H = Inches(2.95)

    # Timeline bar from center of box0 to center of box3
    tl_start = X0 + BOX_W/2
    tl_end   = X0 + 3*(BOX_W+GAP) + BOX_W/2
    rect(s, tl_start, TL_Y, tl_end-tl_start, Pt(2), fill=SURF)

    for i, (period, sub, desc, col, current) in enumerate(milestones):
        xl = X0 + i * (BOX_W + GAP)   # left edge of box
        xc = xl + BOX_W / 2            # center x

        # Period label (above timeline)
        txt(s, period, xl, Inches(1.4), BOX_W, Inches(0.5),
            size=13, bold=True, color=col, align=PP_ALIGN.CENTER)
        if sub:
            txt(s, '(' + sub + ')', xl, Inches(1.88), BOX_W, Inches(0.35),
                size=10, color=col, align=PP_ALIGN.CENTER)
        if current:
            badge(s, 'Estamos aqui', xc - Inches(1.0), Inches(2.25), color=RED)

        # Dot on timeline
        ds = Inches(0.24) if current else Inches(0.18)
        rect(s, xc-ds/2, TL_Y-ds/2+Pt(1), ds, ds, fill=col)

        # Description box
        rect(s, xl+Inches(0.05), BOX_T, BOX_W-Inches(0.1), BOX_H,
             fill=CARD if current else DARK2,
             line=col if current else SURF, lw=1.5 if current else 1)
        txt(s, desc, xl+Inches(0.2), BOX_T+Inches(0.15),
            BOX_W-Inches(0.3), BOX_H-Inches(0.25),
            size=11, color=TEXT if current else MUTED)

    # ── S12: EJEMPLOS — renders close-up ──────────────────────────────────
    IMG_FAN    = '/Users/gonmf1/Downloads/ChatGPT Image 4 may 2026, 23_41_54.png'
    IMG_COFFEE = '/Users/gonmf1/Downloads/ChatGPT Image 4 may 2026, 23_40_24.png'
    IMG_GRID   = '/Users/gonmf1/Downloads/ChatGPT Image 4 may 2026, 23_44_20.png'
    IMG_CPD    = '/Users/gonmf1/Downloads/ChatGPT Image 4 may 2026, 23_46_47.png'

    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Ejemplos aplicados — renders de producto',
           'Carcasas adaptadas al dispositivo, textura de impresion FDM y forro acustico interior')

    # Left image: fan
    pic(s, IMG_FAN,    Inches(0.4),  Inches(1.2), Inches(5.85), Inches(5.65))
    # Right image: coffee machine
    pic(s, IMG_COFFEE, Inches(6.55), Inches(1.2), Inches(6.38), Inches(5.65))

    # Caption bar fan
    rect(s, Inches(0.4), Inches(6.88), Inches(5.85), Inches(0.44), fill=CARD)
    txt(s, 'Ventilador de escritorio — frente abierto, control tactil accesible',
        Inches(0.5), Inches(6.91), Inches(5.65), Inches(0.38), size=10, color=MUTED)

    # Caption bar coffee
    rect(s, Inches(6.55), Inches(6.88), Inches(6.38), Inches(0.44), fill=CARD)
    txt(s, "Cafetera De'Longhi — dispensador y pantalla expuestos, laterales aislados",
        Inches(6.65), Inches(6.91), Inches(6.18), Inches(0.38), size=10, color=MUTED)

    # ── S13: CATÁLOGO — 6 dispositivos ────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s, RGBColor(0x18, 0x18, 0x18))
    # Full-bleed composite image (has its own title built-in)
    pic(s, IMG_GRID, Inches(0), Inches(0), SLD_W, SLD_H)

    # ── S14: ESCALABILIDAD — CPD ──────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    header(s, 'Escalabilidad — Centro de Procesamiento de Datos',
           'Del electrodomestico al rack: el mismo algoritmo, geometria modular y coste 10x menor')
    pic(s, IMG_CPD, Inches(4.7), Inches(1.1), Inches(8.28), Inches(6.15))
    rect(s, Inches(0.35), Inches(1.1), Inches(4.2), Inches(6.1), fill=CARD, line=SURF, lw=1)
    txt(s, 'Aplicacion a CPD / Sala de servidores', Inches(0.52), Inches(1.22),
        Inches(3.85), Inches(0.45), size=12, bold=True, color=BLUE)
    for i, (tit, desc, col) in enumerate([
        ('Rack completo (42U)',
         '600 x 1200 x 2000 mm\nModulos de 1U–4U apilables', GREEN),
        ('Reduccion de ruido',
         '−15 a −30 dB en sala de servidores\nFrec. dominantes: 100–800 Hz', RED),
        ('Coste vs soluciones actuales',
         'Cabinas acusticas: €2 000–8 000\nAcoustiGen: 10–15x mas economico', STEEL),
        ('Mantenimiento y acceso',
         'Modulos desmontables por unidad\nCompatible con ciclos de mantenimiento', GREEN),
    ]):
        y = Inches(1.85 + i*1.05)
        txt(s, tit, Inches(0.52), y, Inches(3.85), Inches(0.38),
            size=12, bold=True, color=col)
        txt(s, desc, Inches(0.52), y+Inches(0.36), Inches(3.85), Inches(0.62),
            size=10.5, color=MUTED)

    # ── S15: CIERRE ───────────────────────────────────────────────────────
    s = prs.slides.add_slide(blank); bg(s)
    pic(s, p_heatmap, Inches(5.5), Inches(0), Inches(7.83), Inches(7.5))
    rect(s, Inches(5.2), Inches(0), Inches(0.8), Inches(7.5), fill=BG)
    rect(s, Inches(0),   Inches(0), Inches(5.5), Inches(7.5), fill=BG)
    rect(s, Inches(0.45), Inches(1.5), Inches(0.08), Inches(2.0), fill=RED)
    txt(s, 'Preguntas?', Inches(0.65), Inches(1.45), Inches(5.0), Inches(1.0),
        size=52, bold=True)
    txt(s, 'Demo en directo   localhost:8000',
        Inches(0.65), Inches(2.55), Inches(5.0), Inches(0.5),
        size=16, bold=True, color=RED)
    txt(s, 'Gonzalo Martinez · Lino Vives · Pablo Franco',
        Inches(0.65), Inches(3.4), Inches(5.0), Inches(0.45), size=13, bold=True)
    txt(s, 'gonmf05@gmail.com\nU-TAD · INNOVA 2026 · Madrid, Mayo 2026',
        Inches(0.65), Inches(3.95), Inches(5.0), Inches(0.9), size=12, color=MUTED)
    badge(s, 'U-TAD INNOVA 2026', Inches(0.65), Inches(5.4))
    txt(s, 'AcoustiGen', Inches(0.65), Inches(6.3), Inches(4.0), Inches(0.8),
        size=36, bold=True, color=RED)

    # ── Save ──────────────────────────────────────────────────────────────
    print(f'[5/8] Guardando PPTX...')
    prs.save(out_pptx)
    sz = prs.slides.__len__()
    print(f'  ✓ {out_pptx}  ({sz} slides · {os.path.getsize(out_pptx)//1024} KB)')

    # ── Export PDF via Keynote ─────────────────────────────────────────────
    print('[6/8] Exportando PDF con Keynote...')
    out_pdf = out_pptx.replace('.pptx', '.pdf')
    os.system(f'''osascript -e '
tell application "Keynote"
    set theFile to POSIX file "{os.path.abspath(out_pptx)}"
    open theFile
    delay 5
    set theDoc to front document
    export theDoc to POSIX file "{os.path.abspath(out_pdf)}" as PDF
    close theDoc saving no
end tell' ''')
    if os.path.exists(out_pdf):
        print(f'  ✓ {out_pdf}  ({os.path.getsize(out_pdf)//1024} KB)')
    else:
        print('  ⚠  PDF no generado (Keynote no disponible)')
        out_pdf = None

    # ── Copy to iCloud Drive ───────────────────────────────────────────────
    print('[7/8] Copiando a iCloud Drive...')
    os.makedirs(ICLOUD, exist_ok=True)
    icloud_pptx = os.path.join(ICLOUD, os.path.basename(out_pptx))
    shutil.copy2(out_pptx, icloud_pptx)
    print(f'  ✓ {icloud_pptx}')
    if out_pdf and os.path.exists(out_pdf):
        icloud_pdf = os.path.join(ICLOUD, os.path.basename(out_pdf))
        shutil.copy2(out_pdf, icloud_pdf)
        print(f'  ✓ {icloud_pdf}')

    print('[8/8] Abriendo...')
    if out_pdf and os.path.exists(out_pdf):
        os.system(f'open "{out_pdf}"')
    os.system(f'open "{out_pptx}"')

    print('\n✅  Todo listo!')
    print(f'   Carpeta iCloud: {ICLOUD}')


if __name__ == '__main__':
    stl_candidates = sorted(
        [f for f in os.listdir('outputs') if f.endswith('.stl')],
        key=lambda f: os.path.getmtime(os.path.join('outputs', f)), reverse=True)
    if not stl_candidates:
        print('❌ No hay STLs. Genera uno con la app primero.')
        sys.exit(1)
    stl = os.path.join('outputs', stl_candidates[0])
    print(f'STL: {stl}')
    build(stl, 'AcoustiGen_INNOVA2026.pptx')
