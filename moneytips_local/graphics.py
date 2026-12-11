"""Original receipt and fuel graphics rendered by FFmpeg's ASS renderer."""
import math
import textwrap

PAPER = "F6F1DD"
INK = "14342E"
MINT = "A2E7AC"
MUTED = "9AB5A6"
ORANGE = "FFB184"


def color(rgb):
    return "&H" + rgb[4:6] + rgb[2:4] + rgb[0:2] + "&"


def stamp(seconds):
    t = round(seconds * 100)
    return f"{t // 360000}:{t // 6000 % 60:02}:{t // 100 % 60:02}.{t % 100:02}"


def escape(text):
    return text.replace("\\", " ").replace("{", "(").replace("}", ")").replace("\n", r"\N")


def subtitles(episode, starts, duration, cues, target):
    lines = ["""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Segoe UI,48,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""]
    for idx, (scene, start, end) in enumerate(zip(episode["scenes"], starts, starts[1:] + [duration])):
        def event(layer, style, body, interval=None):
            a, b = interval if interval else (start, end)
            lines.append(f"Dialogue: {layer},{stamp(a)},{stamp(b)},Default,,0,0,0,,{{{style}}}{body}")

        def label(x, y, size, value, rgb=PAPER, face="Segoe UI", bold=False):
            event(3, rf"\an7\pos({x},{y})\fn{face}\fs{size}\b{int(bold)}\c{color(rgb)}", escape(value))

        def shape(points, rgb, offset=(0, 0), anim=""):
            path = "m " + " l ".join(f"{x} {y}" for x, y in points)
            pos = anim or rf"\pos({offset[0]},{offset[1]})"
            event(1, rf"\an7{pos}\c{color(rgb)}\p1", path)

        def rect(x, y, w, h, rgb):
            shape([(0, 0), (w, 0), (w, h), (0, h)], rgb, (x, y))

        def dot(x, y, radius, rgb):
            points = [(round(radius + radius * math.cos(i * math.pi / 12)),
                       round(radius + radius * math.sin(i * math.pi / 12))) for i in range(24)]
            shape(points, rgb, (x - radius, y - radius))

        label(74, 152, 34, episode["series"].upper(), MINT, "Consolas", True)
        rect(76, 222, 800, 3, MUTED)
        label(74, 281, 31, scene["label"], ORANGE, "Consolas")
        label(73, 352, 68, scene["title"], PAPER, "Segoe UI Semibold")
        rect(76, 515, 800, 500, PAPER)
        for j in range(20):
            shape([(0, 0), (40, 0), (20, 19)], PAPER, (76 + j * 40, 1014))
        label(112, 550, 25, "FIELD RECEIPT   /   " + episode.get("subject", "GAS MATH"), INK, "Consolas", True)
        label(106, 640, 90, scene["figure"], INK, "Segoe UI Black")
        rect(112, 823, 720, 3, INK)
        label(112, 871, 38, scene["detail"], INK, "Segoe UI Semibold")
        if scene["art"] == "route":
            rect(152, 1174, 578, 6, MUTED)
            for x in (150, 730):
                dot(x, 1177, 18, PAPER)
                dot(x, 1177, 9, INK)
            shape([(0, 9), (16, 0), (72, 0), (85, 12), (98, 18), (98, 38), (0, 38)],
                  ORANGE, anim=r"\move(158,1135,620,1135,60,2450)")
            label(95, 1236, 29, "NEAR HOME", MUTED, "Consolas")
            label(580, 1236, 29, "ACROSS TOWN", MUTED, "Consolas")
        elif scene["art"] in {"gauge", "pump"}:
            count = 8 if scene["art"] == "gauge" else (10 if idx == 1 else 16)
            for j in range(16):
                rect(98 + 45 * j, 1140, 35, 105, "36544A")
                if j < count:
                    event(2, rf"\an7\pos({98 + 45*j},1140)\p1\c{color(MINT)}",
                          "m 0 0 l 35 0 l 35 105 l 0 105", (start + 0.075*j, end))
            label(96, 1274, 28, "HALF OF ONE GALLON" if scene["art"] == "gauge" else "GALLONS PURCHASED",
                  MUTED, "Consolas")
        elif scene["art"] == "receipt":
            label(105, 1110, 37, "PUMP SAVINGS", MUTED, "Consolas")
            label(650, 1110, 37, "+ $2.00", MINT, "Consolas")
            label(105, 1210, 37, "DETOUR FUEL", MUTED, "Consolas")
            label(650, 1210, 37, "− $1.80", ORANGE, "Consolas")
        elif scene["art"] == "compare":
            for j, item in enumerate(scene["items"]):
                y = 1130 + j * 105
                label(100, y, 30, item["label"], MUTED, "Consolas")
                rect(100, y + 50, 704, 21, "36544A")
                width = round(704 * item["share"])
                if width > 0:
                    rect(100, y + 50, width, 21, MINT if j == 0 else ORANGE)
        else:
            raise ValueError("Unknown art: " + scene["art"])
        rect(76, 1634, 800, 4, "385449")
        rect(76, 1634, round(800 * (idx + 1) / len(starts)), 4, MINT)
    for a, b, content in cues:
        body = escape("\n".join(textwrap.wrap(content, 29)))
        lines.append(f"Dialogue: 5,{stamp(a)},{stamp(b)},Default,,0,0,0,,"
                     + r"{\an8\pos(473,1390)\fnSegoe UI Semibold\fs52\c&HFFFFFF&}" + body)
    target.write_text("\n".join(lines), encoding="utf-8-sig")
