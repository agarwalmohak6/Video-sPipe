"""One authored science pilot. Timings are seconds, cuts are frames."""
from dataclasses import dataclass
from story import FPS, Line, caption, comparison, logo
from harbor import bay, coast
from illustrations import diagram, dimensions, harbor_view, section, compare_coasts

COUNT = 1302
TITLE = "What if the Moon doubled in diameter?"
SOURCES = [
    "https://physics.mercer.edu/labs/manuals/manualMECHlab/errorAnalysisDensity/ErrorAnalysis.pdf",
    "https://science.nasa.gov/moon/tides/",
    "https://oceanservice.noaa.gov/education/tutorial_tides/tides02_cause.html",
    "https://oceanservice.noaa.gov/education/tutorial_tides/tides08_othereffects.html",
]
# Start inclusive, end exclusive, then action and a region containing the action.
SHOTS = (
    (0, 68, "The observer points as the Moon grows", (74, 770, 799, 1300)),
    (68, 145, "The trawler rocks beside a tide staff", (364, 858, 903, 1260)),
    (145, 250, "Earth rotates under the fixed separation marker", (295, 752, 785, 1208)),
    (250, 317, "Double the three dimensions of a scale model", (245, 505, 845, 1100)),
    (317, 380, "Compare the mass with eight original moons", (136, 359, 922, 1208)),
    (380, 502, "Compare the pull at two sides of Earth", (285, 622, 800, 1178)),
    (502, 573, "Trace the differential pull on both sides", (268, 545, 807, 1198)),
    (573, 677, "Isolate the change in lunar tidal force", (297, 494, 780, 1075)),
    (677, 817, "Check the water level against the gauge", (331, 858, 914, 1241)),
    (817, 885, "Bring the Sun into the picture", (303, 719, 797, 1150)),
    (885, 966, "Follow water into a narrowing bay", (401, 580, 767, 1290)),
    (966, 1039, "Show dissipation over a shallow seabed", (144, 561, 860, 1011)),
    (1039, 1192, "Compare the same boat and two waterlines on the open coast and in a funnel bay", (152, 424, 900, 1299)),
    (1192, COUNT, "Return to the observer, the trawler and the tide staff", (85, 801, 887, 1245)),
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
    Cue(0.07, "What if the Moon grew twice as wide? Watch this boat. How high would it rise?",
        (0.157, 0.307, 0.457, 0.757, 0.982, 1.307, 1.482, 2.207, 2.532, 2.782, 3.407, 3.632, 3.857, 3.957, 4.057, 4.551), cuts=(4, 8, 11),
        phones="wˌʌt ɪf ðə mˈun ɡɹˈu twˈIs æz wˈId? wˈɑʧ ðɪs bˈOt. hˌW hˈI wʊd ɪt ɹˈIz?", speed=1.03, crop=(8752, 118737)),
    Cue(4.98, "Keep the Moon at the same distance, with the same density.",
        (0.28, 0.43, 0.705, 0.78, 0.93, 1.255, 2.03, 2.15, 2.305, 2.63, 3.189), cuts=(3, 7),
        phones="kˈip ðə mˈun æt ðə sˈAm dˈɪstəns, wɪððə sˈAm dˈɛnsᵻɾi.", speed=1.03, crop=(8211, 85509)),
    Cue(8.52, "Double its width, height, and depth, and you get eight times the mass.",
        (0.379, 0.604, 1.004, 1.279, 1.429, 1.923, 2.279, 2.379, 2.604, 2.854, 3.254, 3.354, 3.84), cuts=(3, 6, 9),
        phones="dˈʌbəl ɪts wˈɪtθ, hˈIt, ænd dˈɛpθ, ænd ju ɡɛt ˈAt tˈImz ðə mˈæs.", speed=1.02, crop=(8221, 101142)),
    Cue(12.83, "The Moon pulls harder on the near side of Earth than on the far side.",
        (0.16, 0.46, 0.785, 1.135, 1.235, 1.335, 1.585, 1.81, 1.96, 2.585, 2.71, 2.81, 2.935, 3.26, 3.698), cuts=(4, 10),
        phones="ðə mˈun pˈʊlz hˈɑɹdɚɹ ɔnðə nˌɪɹ sˈId ʌv ˈɜθ ðɐn ɔnðə fˈɑɹ sˈId.", speed=1.02, crop=(8694, 98224)),
    Cue(16.91, "That difference helps drive our tides.",
        (0.233, 0.583, 0.933, 1.258, 1.458, 1.994), cuts=(3,),
        phones="ðæt dˈɪfɹəns hˈɛlps dɹˈIv ˌWɚ tˈIdz.", speed=1.02, crop=(8725, 57337)),
    Cue(19.31, "Now the Moon's tidal force is eight times as strong.",
        (0.291, 0.391, 0.741, 1.141, 1.516, 1.691, 1.941, 2.291, 2.441, 2.872), cuts=(3, 6),
        phones="nˈW ðə mˈunz tˈIdəl fˈɔɹs ɪz ˈAt tˈImz æz stɹˈɔŋ.", speed=1.0, crop=(9152, 78854)),
    Cue(22.76, "So would our boat rise eight times higher? You can't tell from the Moon alone.",
        (0.262, 0.362, 0.537, 0.837, 1.187, 1.387, 1.787, 2.562, 2.687, 2.987, 3.237, 3.39, 3.512, 3.812, 4.276), cuts=(5, 8, 11),
        phones="sˌO wʊd ˌWɚ bˈOt ɹˈIz ˈAt tˈImz hˈIɚ? ju kˈænt tˈɛl fɹʌmðə mˈun ɐlˈOn.", speed=1.03, crop=(8034, 111414)),
    Cue(27.44, "The Sun pulls on the oceans, too.",
        (0.184, 0.459, 0.759, 0.865, 1.009, 1.559, 1.864), cuts=(3,),
        phones="ðə sˈʌn pˈʊlz ɔnðɪ ˈOʃənz, tˈu.", speed=1.03, crop=(8717, 54226)),
    Cue(29.72, "A funnel-shaped bay can push the water higher.",
        (0.2, 0.825, 1.15, 1.275, 1.525, 1.65, 1.95, 2.303), cuts=(3,),
        phones="ɐ fˈʌnəlʃˈApt bˈA kæn pˈʊʃ ðə wˈɔɾɚ hˈIɚ.", speed=1.03, crop=(8919, 64961)),
    Cue(32.45, "Shallow water can weaken the tide.",
        (0.486, 0.836, 1.036, 1.361, 1.486, 1.904), cuts=(2,),
        phones="ʃˈælO wˈɔɾɚ kæn wˈikən ðə tˈId.", speed=1.02, crop=(8054, 54527)),
    Cue(34.84, "Move our boat from the open coast into that bay, and it could rise much higher.",
        (0.268, 0.493, 0.793, 0.94, 1.118, 1.518, 1.818, 2.018, 2.243, 2.993, 3.093, 3.193, 3.393, 3.793, 4.043, 4.449), cuts=(3, 7, 10, 14),
        phones="mˈuv ˌWɚ bˈOt fɹʌmðɪ ˈOpən kˈOst ˌɪntʊ ðæt bˈA, ænd ɪt kʊd ɹˈIz mˈʌʧ hˈIɚ.", speed=1.03, crop=(9090, 116633)),
    Cue(39.9, "Same Moon. Two very different tides.",
        (0.436, 1.036, 1.311, 1.611, 1.911, 2.471), cuts=(2,),
        phones="sˈAm mˈun. tˈu vˈɛɹi dˈɪfɹənt tˈIdz.", speed=0.94, crop=(8673, 68755)),
)


def frame(index, lines=LINES):
    if not 0 <= index < COUNT:
        raise IndexError(index)
    t = index / FPS
    shot = next(i for i, (_, end, *_) in enumerate(SHOTS) if index < end)
    a, b = SHOTS[shot][:2]
    elapsed = (index-a)/FPS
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
        im = comparison(3.78 + 2.18*phase)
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
        im = bay(7.43+2.5*phase)
    elif shot == 11:
        im = section(elapsed)
    elif shot == 12:
        im = compare_coasts(elapsed)
    else:
        im = harbor_view(elapsed, 'return')
    im.alpha_composite(logo(), (32, 76))
    caption(im, t, lines, count=COUNT)
    return im.convert('RGB')
