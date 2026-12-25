import os
from PIL import Image, ImageDraw

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
os.makedirs(ASSETS_DIR, exist_ok=True)
ICO_PATH = os.path.join(ASSETS_DIR, "umbra.ico")


def draw_icon(size: int) -> Image.Image:
    # desenha em 1024 e reduz
    S, r, k = 256, 22, 4
    img = Image.new("RGBA", (S * k, S * k), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def p(*valores):
        return [v * k for v in valores]

    amarelo = "#ffd54f"
    draw.rounded_rectangle(p(0, 0, S - 1, S - 1), radius=56 * k, fill="#111111")
    for x in (70, 186):
        draw.line(p(x, 66, x, 142), fill=amarelo, width=2 * r * k)
        draw.ellipse(p(x - r, 66 - r, x + r, 66 + r), fill=amarelo)
    draw.arc(p(48, 62, 208, 222), 0, 180, fill=amarelo, width=2 * r * k)
    draw.ellipse(p(108, 108, 148, 148), fill="#f5f5f5")

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [draw_icon(sz) for sz in sizes]
    # O maior frame salva os outros tamanhos dentro do mesmo .ico
    frames[-1].save(
        ICO_PATH,
        format="ICO",
        sizes=[(sz, sz) for sz in sizes],
    )
    print(f"Ícone gerado em: {ICO_PATH}")


if __name__ == "__main__":
    main()