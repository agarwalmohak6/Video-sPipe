"""One authored science pilot. Timings are seconds, cuts are frames."""
from dataclasses import dataclass
from story import FPS, Line, caption, comparison, logo
from harbor import bay, coast
from illustrations import diagram, dimensions, harbor_view, section, compare_coasts

COUNT = 1335
TITLE = "What if the Moon doubled in diameter?"
SOURCES = [
    "https://physics.mercer.edu/labs/manuals/manualMECHlab/errorAnalysisDensity/ErrorAnalysis.pdf",
    "https://science.nasa.gov/moon/tides/",
    "https://oceanservice.noaa.gov/education/tutorial_tides/tides02_cause.html",
    "https://oceanservice.noaa.gov/education/tutorial_tides/tides08_othereffects.html",
]
# Start inclusive, end exclusive, then action and a region containing the action.
SHOTS = (
    (0, 73, "The observer points as the Moon grows", (74, 770, 799, 1300)),
    (73, 157, "The trawler rocks beside a tide staff", (364, 858, 903, 1260)),
    (157, 249, "Earth rotates under the fixed separation marker", (295, 752, 785, 1208)),
    (249, 320, "Double the three dimensions of a scale model", (245, 505, 845, 1100)),
    (320, 381, "Compare the mass with eight original moons", (136, 359, 922, 1208)),
    (381, 514, "Compare the pull at two sides of Earth", (285, 622, 800, 1178)),
    (514, 594, "Trace the differential pull on both sides", (268, 545, 807, 1198)),
    (594, 707, "Isolate the change in lunar tidal force", (297, 494, 780, 1075)),
    (707, 834, "Check the water level against the gauge", (331, 858, 914, 1241)),
    (834, 909, "Bring the Sun into the picture", (303, 719, 797, 1150)),
    (909, 993, "Follow water into a narrowing bay", (401, 580, 767, 1290)),
    (993, 1056, "Show dissipation over a shallow seabed", (144, 561, 860, 1011)),
    (1056, 1220, "Compare the same boat and two waterlines on the open coast and in a funnel bay", (152, 424, 900, 1299)),
    (1220, COUNT, "Return to the observer, the trawler and the tide staff", (85, 801, 887, 1245)),
)


@dataclass(frozen=True)
class Cue(Line):
    cuts: tuple = ()
    phones: str = ''
    speed: float = 1.
    # Native 24 kHz sample indices, start inclusive, end exclusive.
    crop: tuple = ()

    def cues(self):
        words = self.text.split()
        boundary = (0,) + self.ends
        groups = (0,) + self.cuts + (len(words),)
        for a, b in zip(groups, groups[1:]):
            yield self.start+boundary[a], self.start+boundary[b], words[a:b], boundary[a:b+1]


# Authored Kokoro pronunciations. Word breaks follow the model's 25 ms
# phoneme durations, with joined function words split inside their token.
LINES = (
    Cue(0.08, "What if the Moon grew twice as wide? Watch this boat. How high would it rise?",
        (0.216, 0.366, 0.516, 0.816, 1.041, 1.416, 1.591, 2.366, 2.691, 2.941, 3.591, 3.816, 4.091, 4.216, 4.316, 4.853), cuts=(4, 8, 11),
        phones="wˌʌt ɪf ðə mˈun ɡɹˈu twˈIs æz wˈId? wˈɑʧ ðɪs bˈOt. hˌW hˈI wʊd ɪt ɹˈIz?", speed=0.94, crop=(9141, 126376)),
    Cue(5.46, "Keep its distance and density the same.",
        (0.27, 0.495, 1.22, 1.395, 1.895, 2.07, 2.52), cuts=(3,),
        phones="kˈip ɪts dˈɪstəns ænd dˈɛnsᵻɾi ðə sˈAm.", speed=0.92, crop=(9037, 70281)),
    Cue(8.48, "Double its width, height, and depth. That's eight times the mass.",
        (0.413, 0.638, 1.063, 1.363, 1.513, 2.338, 2.613, 2.863, 3.263, 3.388, 3.903), cuts=(3, 6),
        phones="dˈʌbəl ɪts wˈɪtθ, hˈIt, ænd dˈɛpθ. ðæts ˈAt tˈImz ðə mˈæs.", speed=0.93, crop=(8620, 103060)),
    Cue(12.93, "The Moon pulls harder on Earth's near side than on its far side.",
        (0.196, 0.521, 0.846, 1.171, 1.371, 1.721, 1.996, 2.796, 2.896, 3.021, 3.221, 3.596, 4.042), cuts=(4, 8),
        phones="ðə mˈun pˈʊlz hˈɑɹdɚɹ ˌɔn ˈɜθz nˌɪɹ sˈId ðɐn ˌɔn ɪts fˈɑɹ sˈId.", speed=0.92, crop=(9018, 106806)),
    Cue(17.39, "That difference helps drive our tides.",
        (0.268, 0.643, 0.993, 1.343, 1.543, 2.133), cuts=(3,),
        phones="ðæt dˈɪfɹəns hˈɛlps dɹˈIv ˌWɚ tˈIdz.", speed=0.92, crop=(9085, 61046)),
    Cue(20.06, "Now the Moon's tidal force is eight times as strong.",
        (0.35, 0.45, 0.825, 1.225, 1.6, 1.775, 2.05, 2.45, 2.6, 3.108), cuts=(3, 6),
        phones="nˈW ðə mˈunz tˈIdəl fˈɔɹs ɪz ˈAt tˈImz æz stɹˈɔŋ.", speed=0.91, crop=(9534, 84898)),
    Cue(23.83, "Would our boat rise eight times higher? Not necessarily.",
        (0.183, 0.408, 0.733, 1.108, 1.333, 1.733, 2.583, 2.808, 3.656), cuts=(4, 7),
        phones="wʊd ˌWɚ bˈOt ɹˈIz ˈAt tˈImz hˈIɚ? nˌɑt nˌɛsɪsˈɛɹᵻli.", speed=0.91, crop=(9325, 97835)),
    Cue(28.07, "The Sun pulls on the oceans, too.",
        (0.205, 0.53, 0.88, 1.008, 1.155, 1.705, 2.038), cuts=(3,),
        phones="ðə sˈʌn pˈʊlz ɔnðɪ ˈOʃənz, tˈu.", speed=0.93, crop=(8811, 58491)),
    Cue(30.59, "A narrowing bay can amplify the tide.",
        (0.17, 0.62, 0.945, 1.145, 1.72, 1.845, 2.289), cuts=(3,),
        phones="ɐ nˈæɹOɪŋ bˈA kæn ˈæmplᵻfˌI ðə tˈId.", speed=0.94, crop=(9058, 64768)),
    Cue(33.36, "Shallow water can weaken it.",
        (0.55, 0.9, 1.1, 1.475, 1.565), cuts=(2,),
        phones="ʃˈælO wˈɔɾɚ kæn wˈikən ɪt.", speed=0.92, crop=(8324, 46653)),
    Cue(35.49, "Move our boat from the open coast into that bay, and it could rise much higher.",
        (0.326, 0.551, 0.851, 1.027, 1.176, 1.576, 1.876, 2.101, 2.351, 3.201, 3.301, 3.401, 3.601, 4.051, 4.326, 4.76), cuts=(3, 7, 10, 14),
        phones="mˈuv ˌWɚ bˈOt fɹʌmðɪ ˈOpən kˈOst ˌɪntʊ ðæt bˈA, ænd ɪt kʊd ɹˈIz mˈʌʧ hˈIɚ.", speed=0.94, crop=(9507, 124519)),
    Cue(40.91, "Same Moon. Two very different tides.",
        (0.442, 1.067, 1.342, 1.642, 1.942, 2.509), cuts=(2,),
        phones="sˈAm mˈun. tˈu vˈɛɹi dˈɪfɹənt tˈIdz.", speed=0.91, crop=(8523, 69512)),
)


def frame(index, lines=LINES):
    if not 0 <= index < COUNT:
        raise IndexError(index)
    t = index / FPS
    shot = next(i for i, (_, end, *_) in enumerate(SHOTS) if index < end)
    a, b = SHOTS[shot][:2]
    # Slow continuous motion independently of shot boundaries.
    elapsed = .90*(index-a)/FPS
    phase = (index-a)/(b-a)
    if shot == 0:
        im = coast(2.30*phase)
    elif shot == 1:
        im = harbor_view(elapsed, 'question')
    elif shot == 2:
        im = diagram(elapsed, 'distance')
    elif shot == 3:
        im = dimensions(2.48*phase)
    elif shot == 4:
        im = comparison(3.78 + 1.98*phase)
    elif shot == 5:
        im = diagram(elapsed, 'pull')
    elif shot == 6:
        im = diagram(elapsed, 'tides')
    elif shot == 7:
        im = diagram(elapsed, 'force')
    elif shot == 8:
        im = harbor_view(elapsed, 'rise')
    elif shot == 9:
        im = diagram(elapsed, 'sun')
    elif shot == 10:
        im = bay(7.43+2.26*phase)
    elif shot == 11:
        im = section(elapsed)
    elif shot == 12:
        im = compare_coasts(elapsed)
    else:
        im = harbor_view(elapsed, 'return')
    im.alpha_composite(logo(), (32, 76))
    caption(im, t, lines, count=COUNT)
    return im.convert('RGB')
