"""Figuras de la presentación con la estética del cuadro de mando (fondo transparente, neón, letra monoespaciada).

Genera en docs/figuras
  pres_fondo.png         fondo negro con la rejilla tenue del suelo 3D y un halo central
  pres_fabrica.png       temperatura y potencia del ensayo con el perfil de fábrica (turbo y freno térmico)
  pres_ab.png            temperatura del experimento A/B, perfil de fábrica frente al gemelo
  pres_bucle.png         detalle de bc4, la predicción sube antes que la temperatura y el límite actúa en 1 s
  pres_cpu.png, pres_general.png, pres_planta.png, pres_aire.png   recortes de las capturas de la escena 3D
Uso. .venv\\Scripts\\python.exe src\\presentacion\\figuras_presentacion.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFilter

RAIZ = Path(__file__).resolve().parents[2]
FIG = RAIZ / "docs" / "figuras"
ENS = RAIZ / "data" / "ensayos"
CIAN, NARANJA, ROJO, VIOLETA, VERDE, TENUE, CLARO = "#00D4E6", "#FF8A3D", "#FF2A2A", "#A78BFA", "#34D399", "#64748B", "#CBD5E1"
plt.rcParams.update({"font.family": "Consolas", "font.size": 13, "text.color": CLARO, "axes.labelcolor": TENUE,
                     "xtick.color": TENUE, "ytick.color": TENUE, "axes.edgecolor": "#1F2937", "axes.facecolor": "none",
                     "savefig.transparent": True, "axes.spines.top": False, "axes.spines.right": False})


def ultimo(patron):
    return sorted(ENS.glob(patron))[-1]


def brillo(ax, x, y, color, ancho=2.2, **kw):
    """Línea con halo de neón (varias pasadas anchas y transparentes debajo)."""
    for w, a in ((ancho * 6, 0.05), (ancho * 3.5, 0.08), (ancho * 2, 0.15)):
        ax.plot(x, y, color=color, lw=w, alpha=a, solid_capstyle="round", **{k: v for k, v in kw.items() if k != "label"})
    ax.plot(x, y, color=color, lw=ancho, **kw)


def rejilla(ax):
    ax.grid(color="#94A3B8", alpha=0.08, lw=0.8)
    ax.tick_params(length=0)


def fondo():
    W, H = 1920, 1080
    im = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(im)
    for x in range(0, W, 64):
        d.line([(x, 0), (x, H)], fill=(10, 22, 30), width=1)
    for y in range(0, H, 64):
        d.line([(0, y), (W, y)], fill=(10, 22, 30), width=1)
    halo = Image.new("L", (W, H), 0)
    ImageDraw.Draw(halo).ellipse([W * 0.15, H * 0.05, W * 0.95, H * 1.1], fill=60)
    halo = halo.filter(ImageFilter.GaussianBlur(220))
    color = Image.new("RGB", (W, H), (0, 60, 70))
    im = Image.composite(color, im, halo)
    oscuro = Image.new("L", (W, H), 0)
    ImageDraw.Draw(oscuro).rectangle([0, 0, W, H], fill=0)
    im.save(FIG / "pres_fondo.png")


def velo():
    """Velo negro con transparencia degradada para fundir el render de la portada con el texto."""
    W, H = 1240, 16
    alfa = np.clip(np.concatenate([np.full(int(W * 0.62), 240), np.linspace(240, 0, W - int(W * 0.62))]), 0, 255).astype(np.uint8)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    im.putalpha(Image.fromarray(np.tile(alfa, (H, 1))))
    im.save(FIG / "pres_velo.png")


def fabrica():
    d = pd.read_csv(ultimo("bucle_abA2_*.csv")).dropna(subset=["T"])
    d = d[(d.s >= 0) & (d.s <= 1560)]
    t = d.s / 60
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(11, 6.2), sharex=True, gridspec_kw={"height_ratios": [2.2, 1], "hspace": 0.08})
    a1.axhspan(94, 100, color=ROJO, alpha=0.10, lw=0)
    a1.axhline(94, color=ROJO, lw=1.2, alpha=0.8, ls=(0, (4, 4)))
    a1.text(0.3, 95.2, "FRENO TÉRMICO 94 °C", color=ROJO, fontsize=11)
    brillo(a1, t, d["T"], CIAN, 1.8)
    a1.set_ylim(35, 100)
    a1.set_ylabel("°C")
    brillo(a2, t, d["P"], NARANJA, 1.5)
    a2.axhline(25, color="#FACC15", lw=1, alpha=0.6, ls=(0, (2, 3)))
    a2.text(0.3, 27, "PL1 25 W", color="#FACC15", fontsize=10)
    a2.set_ylabel("W")
    a2.set_xlabel("min")
    for a in (a1, a2):
        rejilla(a)
    fig.savefig(FIG / "pres_fabrica.png", dpi=170, bbox_inches="tight")
    plt.close(fig)


def ab():
    a = pd.read_csv(ultimo("bucle_abA2_*.csv")).dropna(subset=["T"])
    b = pd.read_csv(ultimo("bucle_abB4_*.csv")).dropna(subset=["T"])
    fig, ax = plt.subplots(figsize=(11, 5.4))
    ax.axhspan(94, 100, color=ROJO, alpha=0.10, lw=0)
    ax.axhline(94, color=ROJO, lw=1.2, alpha=0.8, ls=(0, (4, 4)))
    ax.text(0.3, 95.3, "FRENO TÉRMICO", color=ROJO, fontsize=11)
    brillo(ax, a.s / 60, a["T"], NARANJA, 1.6, label="PERFIL DE FÁBRICA")
    brillo(ax, b.s / 60, b["T"], CIAN, 2.0, label="GEMELO")
    ax.set_xlim(0, 26)
    ax.set_ylim(35, 100)
    ax.set_ylabel("°C")
    ax.set_xlabel("min")
    leg = ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=2, frameon=False, fontsize=12, handlelength=1.8)
    for txt, col in zip(leg.get_texts(), (NARANJA, CIAN)):
        txt.set_color(col)
    rejilla(ax)
    fig.savefig(FIG / "pres_ab.png", dpi=170, bbox_inches="tight")
    plt.close(fig)


def bucle():
    d = pd.read_csv(ultimo("bucle_bc4_*.csv"))
    d = d[(d.s >= 52) & (d.s <= 110)]
    t = d.s - 60
    fig, ax = plt.subplots(figsize=(11, 5.2))
    ax.axhline(88, color=NARANJA, lw=1, alpha=0.7, ls=(0, (4, 4)))
    ax.text(30, 88.8, "UMBRAL DE ACTUACIÓN 88 °C", color=NARANJA, fontsize=10)
    brillo(ax, t, d["T30"], NARANJA, 1.8, ls="--")
    brillo(ax, t, d["T"], CIAN, 2.2)
    ax.set_ylim(40, 96)
    ax.set_ylabel("°C")
    ax.set_xlabel("s desde el inicio de la carga")
    ax2 = ax.twinx()
    ax2.step(t, d["limite"], where="post", color=VIOLETA, lw=2)
    ax2.set_ylim(40, 105)
    ax2.set_yticks([90, 100])
    ax2.tick_params(colors=VIOLETA, length=0)
    ax2.spines["right"].set_visible(False)
    ax2.text(36, 101.5, "LÍMITE DEL PROCESADOR %", color=VIOLETA, fontsize=10)
    ax.text(7.5, 91.0, "LA PREVISIÓN A 30 s YA PASA DE 88 °C", color=NARANJA, fontsize=11)
    ax.text(30, 58.0, "TEMPERATURA MEDIDA, SIN FRENO", color=CIAN, fontsize=11)
    rejilla(ax)
    fig.savefig(FIG / "pres_bucle.png", dpi=170, bbox_inches="tight")
    plt.close(fig)


def recortes():
    """Recortes de las capturas 2000 x 1125 de la escena, centrados en la pieza que interesa."""
    cajas = {"pres_cpu.png": ("escena3d_cpucaliente.png", (330, 120, 1780, 1035)),
             "pres_general.png": ("escena3d_generalcaliente.png", (120, 170, 1860, 1040)),
             "pres_planta.png": ("escena3d_planta.png", (520, 0, 1530, 1125)),
             "pres_aire.png": ("escena3d_airecaliente.png", (0, 0, 2000, 900)),
             "pres_portada.png": ("escena3d_generalcaliente.png", (180, 120, 1820, 1060))}
    for dst, (src, caja) in cajas.items():
        Image.open(FIG / src).convert("RGB").crop(caja).save(FIG / dst)
    # la planta y el aire se recortan por su contenido (lo que es más claro que el fondo), con un margen
    for dst, src in (("pres_planta.png", "escena3d_planta.png"), ("pres_aire.png", "escena3d_airecaliente.png")):
        im = Image.open(FIG / src).convert("RGB")
        g = np.asarray(im.convert("L"))
        ys, xs = np.where(g > 48)
        m = 40
        caja = (max(0, xs.min() - m), max(0, ys.min() - m), min(im.width, xs.max() + m), min(im.height, ys.max() + m))
        im.crop(caja).save(FIG / dst)


if __name__ == "__main__":
    fondo()
    velo()
    fabrica()
    ab()
    bucle()
    recortes()
    print("figuras de la presentación generadas")
