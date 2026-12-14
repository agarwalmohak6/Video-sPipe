"""One authored forty-second science pilot. Timings are seconds, cuts are frames."""
from dataclasses import dataclass
from story import FPS, Line, caption, comparison, logo
from harbor import bay, coast
from illustrations import diagram, dimensions, harbor_view, section, survey

COUNT = 40 * FPS
TITLE = "What if the Moon doubled in diameter?"
SOURCES = [
    "https://physics.mercer.edu/labs/manuals/manualMECHlab/errorAnalysisDensity/ErrorAnalysis.pdf",
    "https://science.nasa.gov/moon/tides/",
    "https://oceanservice.noaa.gov/education/tutorial_tides/tides02_cause.html",
    "https://oceanservice.noaa.gov/education/tutorial_tides/tides08_othereffects.html",
]
# Start inclusive, end exclusive, then action and a region containing the action.
SHOTS = (
    (0, 69, "The observer points as the Moon grows", (74, 770, 799, 1300)),
    (69, 137, "The trawler rocks beside a tide staff", (364, 858, 903, 1260)),
    (137, 244, "Earth rotates under the fixed separation marker", (295, 752, 785, 1208)),
    (244, 322, "Double the three dimensions of a scale model", (245, 505, 845, 1100)),
    (322, 391, "Compare the mass with eight original moons", (136, 359, 922, 1208)),
    (391, 523, "Compare the pull at two sides of Earth", (285, 622, 800, 1178)),
    (523, 597, "Trace the differential pull on both sides", (268, 545, 807, 1198)),
    (597, 694, "Isolate the change in lunar tidal force", (297, 494, 780, 1075)),
    (694, 824, "Check the water level against the gauge", (331, 858, 914, 1241)),
    (824, 900, "Bring the Sun into the picture", (303, 719, 797, 1150)),
    (900, 981, "Follow water into a narrowing bay", (401, 580, 767, 1290)),
    (981, 1044, "Show dissipation over a shallow seabed", (144, 561, 860, 1011)),
    (1044, 1112, "The observer turns back to the boat", (81, 755, 853, 1270)),
    (1112, COUNT, "Survey the shape and depth of the harbor", (400, 500, 738, 1214)),
)


@dataclass(frozen=True)
class Cue(Line):
    cuts: tuple = ()

    def cues(self):
        words = self.text.split()
        boundary = (0,) + self.ends
        groups = (0,) + self.cuts + (len(words),)
        for a, b in zip(groups, groups[1:]):
            yield self.start+boundary[a], self.start+boundary[b], words[a:b], boundary[a:b+1]


LINES = (
    Cue(0.1, "What if the Moon grew twice as wide?", (0.172, 0.334, 0.398, 0.653, 0.833, 1.333, 1.525, 2.051), cuts=(4,)),
    Cue(2.5, "How far would this boat rise?", (0.289, 0.67, 0.829, 1.059, 1.296, 1.839), cuts=(3,)),
    Cue(4.76, "Keep the same distance from Earth, and the same density.", (0.346, 0.407, 0.759, 1.268, 1.466, 1.839, 2.171, 2.235, 2.592, 3.189), cuts=(3, 6)),
    Cue(8.31, "Double the width, the height, and the depth.", (0.286, 0.34, 0.777, 0.991, 1.385, 1.706, 1.782, 2.267), cuts=(3, 5)),
    Cue(10.86, "That gives us eight times the mass.", (0.221, 0.563, 0.743, 0.93, 1.296, 1.366, 1.914), cuts=(3,)),
    Cue(13.22, "The Moon pulls harder on the near side of Earth", (0.061, 0.313, 0.671, 1.115, 1.251, 1.328, 1.524, 1.882, 1.994, 2.368), cuts=(4,)),
    Cue(15.66, "than it does on the far side.", (0.203, 0.328, 0.55, 0.737, 0.821, 1.128, 1.639), cuts=(4,)),
    Cue(17.57, "That difference helps drive our tides.", (0.208, 0.669, 1.057, 1.354, 1.5, 2.129), cuts=(3,)),
    Cue(20.02, "Now the lunar tidal force is eight times stronger.", (0.271, 0.375, 0.635, 1.075, 1.492, 1.648, 1.813, 2.197, 2.828), cuts=(3, 6)),
    Cue(23.39, "So would this tide rise eight times higher?", (0.239, 0.426, 0.676, 0.927, 1.222, 1.388, 1.782, 2.177), cuts=(5,)),
    Cue(26.04, "Not necessarily.", (0.411, 1.26), cuts=()),
    Cue(27.64, "The Sun also pulls on our oceans.", (0.061, 0.37, 0.806, 1.138, 1.343, 1.643, 2.202), cuts=(3,)),
    Cue(30.17, "A funnel-shaped bay can amplify the tide.", (0.091, 0.765, 0.918, 1.158, 1.697, 1.809, 2.311), cuts=(3,)),
    Cue(32.83, "Shallow water can weaken it.", (0.462, 0.723, 1.056, 1.419, 1.684), cuts=(2,)),
    Cue(34.89, "To predict how high our boat would rise,", (0.147, 0.625, 0.741, 0.932, 1.122, 1.352, 1.503, 2.076), cuts=(4,)),
    Cue(37.05, "we need the shape and depth of this harbor.", (0.279, 0.469, 0.546, 0.894, 1.048, 1.332, 1.416, 1.661, 2.15), cuts=(4,)),
)


def frame(index, lines=LINES):
    if not 0 <= index < COUNT:
        raise IndexError(index)
    t = index / FPS
    if index < 69:
        im = coast(t)
    elif index < 137:
        im = harbor_view(t-69/FPS, 'question')
    elif index < 244:
        im = diagram(t-137/FPS, 'distance')
    elif index < 322:
        im = dimensions(t-244/FPS)
    elif index < 391:
        im = comparison(3.78 + (index-322)*.032)
    elif index < 523:
        im = diagram(t-391/FPS, 'pull')
    elif index < 597:
        im = diagram(t-523/FPS, 'tides')
    elif index < 694:
        im = diagram(t-597/FPS, 'force')
    elif index < 824:
        im = harbor_view(t-694/FPS, 'rise')
    elif index < 900:
        im = diagram(t-824/FPS, 'sun')
    elif index < 981:
        im = bay(7.43+(index-900)*.031)
    elif index < 1044:
        im = section(t-981/FPS)
    elif index < 1112:
        im = harbor_view(t-1044/FPS, 'return')
    else:
        im = survey(t-1112/FPS)
    im.alpha_composite(logo(), (32, 76))
    caption(im, t, lines, count=COUNT)
    return im.convert('RGB')
