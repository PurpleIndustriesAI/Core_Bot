"""Render the Core Bot pentagon at desktop and web icon sizes."""
from pathlib import Path

from PIL import Image, ImageDraw


SIZE = 768
SCALE = SIZE / 256


def points(coords):
    return tuple(round(value * SCALE) for value in coords)


def rounded_pentagon(inset):
    base = [(128, 12), (237, 90), (196, 231), (60, 231), (19, 90)]
    center = (128, 129)
    vertices = [
        tuple(c + (coord - c) * (1 - inset) for coord, c in zip(point, center))
        for point in base
    ]
    outline = []
    for index, vertex in enumerate(vertices):
        previous, next_vertex = vertices[index - 1], vertices[(index + 1) % len(vertices)]
        start, end = [
            tuple(v + 0.10 * (x - v) for v, x in zip(vertex, neighbor))
            for neighbor in (previous, next_vertex)
        ]
        for step in range(13):
            t = step / 12
            outline.append(points(tuple(
                (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t ** 2 * c
                for a, b, c in zip(start, vertex, end)
            )))
    return outline


def pentagon():
    image = Image.new("RGBA", (SIZE, SIZE))
    draw = ImageDraw.Draw(image)
    draw.polygon(rounded_pentagon(0), fill="#21133D")
    draw.polygon(rounded_pentagon(0.065), fill="#C8A8FF")
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).polygon(rounded_pentagon(0.12), fill=255)
    face = Image.new("RGBA", image.size)
    fill = ImageDraw.Draw(face)
    top, bottom = (173, 128, 253), (128, 83, 220)
    for y in range(SIZE):
        shade = tuple(round(a + (b - a) * y / (SIZE - 1)) for a, b in zip(top, bottom))
        fill.line((0, y, SIZE, y), (*shade, 255))
    image.paste(face, (0, 0), mask)
    ink = ImageDraw.Draw(image)
    for x in (107, 149):
        ink.rounded_rectangle(points((x - 7, 103, x + 7, 129)),
                              radius=round(7 * SCALE), fill="#000000")
    ink.arc(points((109, 124, 147, 157)), 28, 152, fill="#000000", width=round(7 * SCALE))
    return image.resize((512, 512), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    artwork = pentagon()
    directory = Path(__file__).resolve().parent
    artwork.save(directory / "Core_Bot.png")
    artwork.resize((192, 192), Image.Resampling.LANCZOS).save(directory / "Core_Bot_192.png")
    artwork.resize((180, 180), Image.Resampling.LANCZOS).save(directory / "Core_Bot_180.png")
    artwork.save(directory / "Core_Bot.ico", sizes=[(n, n) for n in (16, 32, 48, 64, 128, 256)])
