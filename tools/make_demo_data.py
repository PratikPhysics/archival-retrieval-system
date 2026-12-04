"""Creates a small mixed demo archive in data/demo so you can try the app straight away.

    python tools/make_demo_data.py

Safe to re-run; delete data/demo whenever you like.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "demo"

ARTICLES = {
    # ---------------------------------------------------------------- PDFs
    "pdf/Uranium_Fission_and_Chain_Reactions.pdf": ("How Fission Powers a Reactor", [
        "When a slow neutron strikes a uranium-235 nucleus, the nucleus becomes unstable and splits into two lighter "
        "fragments such as barium and krypton. The split releases roughly 200 MeV of energy together with two or three "
        "fresh neutrons. If at least one of those neutrons goes on to split another nucleus, the process sustains "
        "itself: this is the chain reaction at the heart of every commercial power station.",
        "Engineers control the rate of fission with control rods made of boron or cadmium, which absorb neutrons. A "
        "moderator, usually ordinary water or graphite, slows the neutrons so they are more likely to be captured by "
        "U-235. The heat from the core boils water, the steam spins a turbine, and the turbine drives a generator.",
        "The criticality of a core describes whether the neutron population is growing, steady or shrinking. Operators "
        "keep the reactor exactly critical during normal running. Spent fuel remains intensely radioactive and must be "
        "cooled for years in pools before dry cask storage.",
    ]),
    "pdf/Stellar_Fusion_How_the_Sun_Shines.pdf": ("How the Sun Shines: Stellar Fusion", [
        "Deep in the core of the Sun, at temperatures near fifteen million kelvin, hydrogen nuclei overcome their "
        "electrical repulsion and fuse into helium. This proton-proton chain converts about four million tonnes of "
        "mass into energy every second, following Einstein's relation E = mc².",
        "Heavier stars fuse carbon, oxygen and eventually silicon, building elements up to iron. Elements heavier than "
        "iron are forged in supernova explosions and neutron star mergers through rapid neutron capture.",
        "On Earth, tokamak and laser-confinement experiments such as ITER and the National Ignition Facility attempt to "
        "reproduce fusion in the laboratory as a source of clean energy with no long-lived waste.",
    ]),
    "pdf/Radiotherapy_and_Medical_Isotopes.pdf": ("Radiation in Medicine", [
        "Hospitals rely on radioactive isotopes for both diagnosis and treatment. Technetium-99m, produced from "
        "molybdenum-99 in research reactors, is injected for bone and heart scans. Its six-hour half-life keeps the "
        "patient's dose low.",
        "Radiotherapy uses beams of high-energy X-rays or protons to damage the DNA of tumour cells. Cobalt-60 sources "
        "and linear accelerators deliver carefully planned doses measured in gray.",
        "Positron emission tomography (PET) detects pairs of gamma rays produced when positrons from fluorine-18 "
        "annihilate with electrons, revealing metabolic activity in the brain and in cancers.",
    ]),
    "pdf/Solar_Panels_and_Photovoltaics.pdf": ("Photovoltaics: Turning Sunlight into Electricity", [
        "A solar cell is a silicon semiconductor junction. Photons knock electrons loose, and the built-in electric "
        "field drives them through an external circuit as direct current. Inverters convert this to alternating current "
        "for the grid.",
        "Panel efficiency has climbed from under 15 percent to more than 22 percent for mainstream modules, while prices "
        "have fallen by around ninety percent in a decade. Rooftop systems and utility-scale solar farms are now among "
        "the cheapest sources of new electricity.",
        "Because sunlight is intermittent, batteries, pumped hydro storage and smart grids are needed to balance supply "
        "and demand across the day.",
    ]),
    "pdf/Indian_Monsoon_and_Climate_Change.pdf": ("The Monsoon in a Warming World", [
        "The Indian summer monsoon delivers about seventy percent of the country's annual rainfall between June and "
        "September. Farmers time the sowing of rice, cotton and pulses to its arrival.",
        "Climate models suggest that a warmer atmosphere holds more moisture, making extreme downpours more likely even "
        "when the total number of rainy days declines. Floods and dry spells may both become more frequent.",
        "Greenhouse gas emissions from coal, oil and gas combustion are the main driver of warming, which is why the "
        "energy transition toward renewable and low-carbon power matters for agriculture.",
    ]),
    "pdf/Classic_Butter_Chicken_Recipe.pdf": ("Classic Butter Chicken", [
        "Marinate chicken thighs in yoghurt, lemon juice, garam masala, turmeric, chilli powder and ginger-garlic paste "
        "for at least two hours, then grill or pan-sear until charred at the edges.",
        "For the gravy, melt butter, add tomato puree, cashew paste and kasuri methi, and simmer gently. Finish with "
        "fresh cream and a pinch of sugar.",
        "Serve hot with naan or steamed basmati rice, garnished with coriander leaves.",
    ]),
    # ---------------------------------------------------------------- articles / newspaper clippings
    "articles/1986-04-29_Chernobyl_Accident_Report.txt": ("Soviet Power Plant Disaster Spreads Radioactive Cloud Over Europe", [
        "KIEV, April 29, 1986 — An explosion and fire at the Chernobyl power station in Soviet Ukraine has released a "
        "plume of radioactive material that has been detected as far away as Sweden. Officials confirmed that reactor "
        "number four was destroyed during a safety test.",
        "Thousands of residents of the nearby town of Pripyat were evacuated by bus. Firefighters battled the graphite "
        "fire while helicopters dropped sand, lead and boron onto the open core. Iodine tablets have been distributed "
        "in Poland to protect children from radioactive iodine-131.",
        "Western experts say the RBMK design, which uses a graphite moderator, can become unstable at low power, "
        "allowing a runaway surge in the fission rate.",
    ]),
    "articles/1945-08-07_Atomic_Bomb_Dropped_on_Hiroshima.html": ("Atomic Bomb Dropped on Japan", [
        "WASHINGTON, August 7, 1945 — The President announced that an American aircraft had dropped a single bomb on "
        "Hiroshima with more power than twenty thousand tons of TNT. The weapon harnesses the basic power of the "
        "universe, the energy released by splitting the atom.",
        "Scientists of the Manhattan Project worked for years at Los Alamos, Oak Ridge and Hanford to separate uranium "
        "isotopes and produce plutonium. The explosion produced a towering mushroom cloud visible for miles.",
    ]),
    "articles/2024_World_Cup_Cricket_Final.md": ("India Win Thrilling T20 World Cup Final", [
        "BRIDGETOWN — India held their nerve to beat South Africa by seven runs in a tense T20 World Cup final at "
        "Kensington Oval. A brilliant boundary catch in the last over sealed the victory.",
        "Virat Kohli anchored the innings with 76 runs, while the bowlers defended a modest total on a slow pitch. "
        "Celebrations erupted across the country as fans poured into the streets.",
    ]),
    "articles/James_Webb_Telescope_Deep_Field.txt": ("Webb Telescope Reveals the Early Universe", [
        "NASA's James Webb Space Telescope has captured the deepest infrared image of the universe yet, showing "
        "thousands of galaxies whose light left them more than thirteen billion years ago.",
        "The telescope's gold-coated beryllium mirror and sunshield allow it to observe faint heat signatures from the "
        "first stars, whose cores ignited when hydrogen began fusing under gravity.",
    ]),
    # ---------------------------------------------------------------- a short history of nuclear physics
    # (original summaries written for this demo; they share people, places and dates so the
    #  knowledge graph and timeline have real connections to show)
    "history/1911_Rutherford_and_the_Atomic_Nucleus.md": ("Rutherford Finds the Atomic Nucleus", [
        "In 1911 Ernest Rutherford, working at the University of Manchester, explained a puzzling result from "
        "experiments by Hans Geiger and Ernest Marsden: a few alpha particles fired at thin gold foil bounced "
        "almost straight back.",
        "Rutherford concluded that nearly all of an atom's mass is packed into a tiny, positively charged nucleus, "
        "with electrons far outside it. The nuclear model of the atom replaced the earlier plum-pudding picture and "
        "opened the field of nuclear physics.",
    ]),
    "history/1928-02-28_Raman_Discovers_Light_Scattering_Effect.pdf": ("C. V. Raman and the Raman Effect", [
        "On 28 February 1928 C. V. Raman and his student K. S. Krishnan, working in Calcutta, announced that light "
        "scattered by liquids contains new colours: a tiny fraction of the photons gain or lose energy to the "
        "vibrations of the molecules.",
        "The Raman effect became a powerful tool for identifying molecules, and Raman received the Nobel Prize in "
        "Physics in 1930, the first Nobel Prize in science awarded to an Asian scientist. India celebrates "
        "National Science Day on 28 February in honour of the discovery.",
    ]),
    "history/1930-07-14_Einstein_Meets_Tagore.txt": ("When Einstein Met Tagore", [
        "On 14 July 1930 the poet Rabindranath Tagore visited Albert Einstein at his summer house in Caputh, near "
        "Berlin. Their conversation about whether truth and beauty exist independently of human beings was "
        "recorded and later published.",
        "Einstein argued for a reality independent of the observer, while Tagore held that truth is realised "
        "through human experience. The two met again that year, and photographs of the pair became some of the "
        "best known images of a meeting between science and art.",
    ]),
    "history/1932-02_Chadwick_Discovers_the_Neutron.md": ("Chadwick Discovers the Neutron", [
        "In February 1932 James Chadwick, at the Cavendish Laboratory in Cambridge, showed that a mysterious "
        "radiation knocked out of beryllium by alpha particles consisted of neutral particles about as heavy as "
        "protons: neutrons.",
        "Because neutrons carry no electric charge they can approach a nucleus without being repelled, which made "
        "them the ideal probe for nuclear reactions. Chadwick received the Nobel Prize in Physics in 1935.",
    ]),
    "history/1938-12_Hahn_Strassmann_Discovery_of_Fission.pdf": ("The Discovery of Nuclear Fission", [
        "In December 1938 Otto Hahn and Fritz Strassmann in Berlin found barium among the products of uranium "
        "bombarded with neutrons, a result they could not explain with known nuclear reactions.",
        "Lise Meitner and her nephew Otto Frisch, then in Sweden, interpreted it as the splitting of the uranium "
        "nucleus into two lighter nuclei, releasing about 200 MeV, and named the process fission. Physicists soon "
        "realised that the extra neutrons released could sustain a chain reaction.",
    ]),
    "history/1939-08-02_Einstein_Szilard_Letter_Summary.txt": ("Einstein's Letter to Roosevelt", [
        "On 2 August 1939 Albert Einstein signed a letter, drafted with Leo Szilard, warning President Franklin D. "
        "Roosevelt that a nuclear chain reaction in a large mass of uranium might lead to extremely powerful "
        "bombs.",
        "The letter urged the United States to secure supplies of uranium ore and to support the chain-reaction "
        "research of Enrico Fermi and Szilard. It led to the Advisory Committee on Uranium and, eventually, the "
        "Manhattan Project.",
    ]),
    "history/1942-12-02_Chicago_Pile-1_First_Chain_Reaction.pdf": ("Chicago Pile-1: The First Chain Reaction", [
        "On 2 December 1942, beneath the stands of Stagg Field at the University of Chicago, a team led by Enrico "
        "Fermi achieved the first self-sustaining nuclear chain reaction in Chicago Pile-1, a stack of graphite "
        "blocks and uranium.",
        "Leo Szilard was among the scientists present. Cadmium control rods were withdrawn slowly until the "
        "neutron count kept rising on its own. The experiment proved that a nuclear reactor could work and was a "
        "key step in the Manhattan Project.",
    ]),
    "history/1945_Bhabha_Founds_TIFR.md": ("Homi Bhabha Founds the Tata Institute of Fundamental Research", [
        "In March 1944 Homi J. Bhabha wrote to the Sir Dorabji Tata Trust proposing a school of research in "
        "fundamental physics, with special attention to cosmic rays and nuclear physics. The Tata Institute of "
        "Fundamental Research (TIFR) was founded in 1945 with Bhabha as its director and soon settled in Bombay.",
        "TIFR became the cradle of India's atomic energy programme. Its permanent campus at Colaba, Bombay, was "
        "inaugurated by Prime Minister Jawaharlal Nehru on 15 January 1962.",
    ]),
    "history/1955-08_Geneva_Atoms_for_Peace_Conference.html": ("Atoms for Peace: The Geneva Conference", [
        "In August 1955 the first International Conference on the Peaceful Uses of Atomic Energy met in Geneva "
        "under the United Nations. Homi J. Bhabha of India served as its president.",
        "Scientists from East and West shared previously secret data on nuclear reactors, isotopes and fusion "
        "research. Bhabha told the delegates that cheap nuclear power could transform developing countries such "
        "as India.",
    ]),
}

VIDEO_SUBS = [
    (0, 4, "Welcome to the control room of a pressurised water reactor."),
    (4, 8, "Neutrons split uranium atoms, and the heat turns water into steam."),
    (8, 12, "Control rods absorb neutrons to keep the chain reaction steady."),
    (12, 16, "Cooling towers release water vapour, not smoke."),
]


def write_pdf(path: Path, title: str, paras: list[str]):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    page.insert_text((72, y), title, fontsize=18, fontname="helv")
    y += 34
    for para in paras:
        rect = fitz.Rect(72, y, 523, 770)
        rest = page.insert_textbox(rect, para, fontsize=11, fontname="helv", align=0)
        used = rect.height - rest if rest >= 0 else rect.height
        y += used + 14
        if y > 700:
            page = doc.new_page()
            y = 72
    doc.set_metadata({"title": title, "author": "Demo Archive"})
    doc.save(path)


def write_text(path: Path, title: str, paras: list[str]):
    if path.suffix == ".html":
        body = "".join(f"<p>{p}</p>" for p in paras)
        path.write_text(f"<html><head><title>{title}</title></head><body><h1>{title}</h1>{body}</body></html>", encoding="utf-8")
    elif path.suffix == ".md":
        path.write_text(f"# {title}\n\n" + "\n\n".join(paras), encoding="utf-8")
    else:
        path.write_text(title + "\n\n" + "\n\n".join(paras), encoding="utf-8")


def draw_images(folder: Path):
    from PIL import Image, ImageDraw
    W, H = 900, 600
    # sunset over the sea
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H // 2 + 60):
        t = y / (H / 2 + 60)
        d.line([(0, y), (W, y)], fill=(int(250 - 60 * t), int(120 + 60 * (1 - t) - 40 * t), int(60 + 100 * t)))
    d.ellipse((380, 250, 520, 390), fill=(255, 200, 80))
    for y in range(H // 2 + 60, H):
        t = (y - H / 2) / (H / 2)
        d.line([(0, y), (W, y)], fill=(int(20 + 30 * (1 - t)), int(50 + 40 * (1 - t)), int(110 + 50 * (1 - t))))
    img.save(folder / "IMG_2031_beach_sunset.jpg", quality=90)
    # cooling towers (nuclear plant silhouette)
    img = Image.new("RGB", (W, H), (176, 196, 222))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 470, W, H), fill=(90, 120, 80))
    for x0 in (180, 470):
        d.polygon([(x0, 470), (x0 + 30, 300), (x0 + 15, 200), (x0 + 205, 200), (x0 + 190, 300), (x0 + 220, 470)], fill=(200, 200, 205))
        for k in range(6):
            d.ellipse((x0 + 40 + k * 18, 120 - k * 18, x0 + 160 + k * 22, 220 - k * 14), fill=(240, 240, 245))
    d.rectangle((720, 380, 860, 470), fill=(150, 150, 160))
    img.save(folder / "plant_visit_cooling_towers.png")
    # warning sign
    img = Image.new("RGB", (700, 700), (250, 210, 30))
    d = ImageDraw.Draw(img)
    cx = cy = 350
    d.ellipse((cx - 45, cy - 45, cx + 45, cy + 45), fill=(20, 20, 20))
    for a in (90, 210, 330):
        d.pieslice((cx - 280, cy - 280, cx + 280, cy + 280), a - 30, a + 30, fill=(20, 20, 20))
    d.ellipse((cx - 70, cy - 70, cx + 70, cy + 70), outline=(250, 210, 30), width=22)
    img.save(folder / "scan_0042.png")
    # cricket ball on grass
    img = Image.new("RGB", (W, H), (60, 140, 60))
    d = ImageDraw.Draw(img)
    for x in range(0, W, 60):
        d.rectangle((x, 0, x + 30, H), fill=(70, 155, 70))
    d.ellipse((350, 200, 550, 400), fill=(170, 20, 30))
    d.arc((360, 210, 540, 390), 60, 120, fill=(240, 240, 240), width=5)
    d.arc((360, 210, 540, 390), 240, 300, fill=(240, 240, 240), width=5)
    img.save(folder / "DSC_7781.jpg", quality=90)


def make_video(folder: Path):
    import cv2
    import numpy as np
    fps, secs, W, H = 20, 16, 640, 360
    # WebM/VP8 plays inside the app; fall back to MPEG-4 if this OpenCV build lacks VP8
    path = folder / "reactor_control_room_tour.webm"
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"VP80"), fps, (W, H))
    if not vw.isOpened():
        path = folder / "reactor_control_room_tour.mp4"
        vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    for f in range(fps * secs):
        t = f / fps
        frame = np.zeros((H, W, 3), np.uint8)
        frame[:] = (60, 50, 40)
        if t < 8:  # control panels with blinking lights
            for i in range(8):
                for j in range(4):
                    on = (i + j + int(t * 3)) % 3 == 0
                    cv2.rectangle(frame, (40 + i * 72, 60 + j * 60), (90 + i * 72, 100 + j * 60), (40, 200, 60) if on else (30, 60, 200), -1)
        else:  # cooling tower with steam
            frame[:] = (222, 196, 176)
            pts = np.array([[220, 330], [250, 200], [240, 120], [400, 120], [390, 200], [420, 330]], np.int32)
            cv2.fillPoly(frame, [pts], (205, 200, 200))
            for k in range(5):
                r = 40 + k * 12
                cv2.circle(frame, (320 + int(20 * math.sin(t + k)), 100 - k * 18), r, (245, 245, 245), -1)
        cv2.putText(frame, f"{t:4.1f}s", (W - 90, H - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 230), 1)
        vw.write(frame)
    vw.release()
    srt = []
    for i, (a, b, text) in enumerate(VIDEO_SUBS, 1):
        srt.append(f"{i}\n00:00:{a:02d},000 --> 00:00:{b:02d},000\n{text}\n")
    path.with_suffix(".srt").write_text("\n".join(srt), encoding="utf-8")


def main(out: Path | None = None):
    out = Path(out) if out else OUT
    for rel, (title, paras) in ARTICLES.items():
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.suffix == ".pdf":
            write_pdf(p, title, paras)
        else:
            write_text(p, title, paras)
    photos = out / "photos"
    photos.mkdir(parents=True, exist_ok=True)
    draw_images(photos)
    # a sidecar description: "<file name>.txt" is attached to the file as searchable notes
    (photos / "plant_visit_cooling_towers.png.txt").write_text(
        "School trip to the atomic power station, cooling towers seen from the visitor centre.", encoding="utf-8")
    videos = out / "videos"
    videos.mkdir(parents=True, exist_ok=True)
    try:
        make_video(videos)
    except Exception as exc:
        print("video skipped:", exc)
    print(f"Demo archive written to {out}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", help="folder to write the demo archive to (default: data/demo)")
    sys.exit(main(ap.parse_args().out))
