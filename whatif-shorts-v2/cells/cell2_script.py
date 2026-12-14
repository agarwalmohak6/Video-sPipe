import gc, json, os, random, re

# ================================================================
#  CONFIG — Random from 30 Topics & Format
# ================================================================
TOPIC = "AUTO"
ASPECT = "9:16"   # "9:16" (1080x1920 Shorts/Reels) or "16:9" (1920x1080)
# ================================================================

WORK_DIR = os.environ.get("WHATIF_WORK_DIR") or "/tmp/video_work"
OUT_DIR = os.environ.get("WHATIF_OUTPUT_DIR") or ("/kaggle/working" if os.path.exists("/kaggle/working") else os.path.abspath("output"))
os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)
USED_TOPICS_FILE = os.path.join(OUT_DIR, "used_topics.json")

TOPIC_POOL = [
    # Cosmic & Space Spectacles
    "What if Saturn drifted right beside the Moon?",
    "What if Earth had Saturn's giant rings?",
    "What if Earth suddenly had two glowing moons?",
    "What if you stepped inside a cosmic wormhole?",
    "What if you fell from the edge of space?",
    "What if a meteor made of solid gold hit Earth?",
    "What if Earth drifted out of the solar system?",
    "What if a giant solar flare hit Earth tonight?",
    # Earth, Ocean & Extreme Weather Wonders
    "What if the Pacific Ocean drained in one night?",
    "What if diamonds rained down from storm clouds?",
    "What if every desert turned into a lush jungle?",
    "What if a mega tsunami swallowed Mount Everest?",
    "What if Earth spun backwards starting tonight?",
    "What if gravity reversed for ten seconds?",
    "What if clouds turned solid like giant mountains?",
    "What if lightning struck nonstop for seven days?",
    "What if the Sahara Desert froze into solid ice?",
    "What if volcanoes erupted freezing ice instead of lava?",
    "What if you rode an elevator down to Earth's core?",
    # Superhuman, Sci-Fi & Reality Twists
    "What if you woke up trapped inside a video game?",
    "What if time froze for everyone except you?",
    "What if you turned completely invisible for one day?",
    "What if humans grew giant eagle wings overnight?",
    "What if you became five hundred feet tall overnight?",
    "What if humans could breathe fire like dragons?",
    "What if you could walk straight through solid walls?",
    "What if gravity turned off inside every house?",
    "What if your exact clone knocked on your door?",
    "What if human shadows came alive at midnight?",
    "What if your dreams projected onto the night sky?",
    # Creatures & Wild Nature
    "What if giant megalodons still hunted in our oceans?",
    "What if blue whales could fly through the clouds?",
    "What if woolly mammoths roamed modern snowy cities?",
    "What if all trees grew as tall as skyscrapers overnight?",
    "What if humans built underwater glass cities?",
    "What if glowing bioluminescent plants replaced streetlights?",
]

ALLOWED_BGS = {
    "sky_sand", "sky_grass", "sky_ocean", "soil_layers",
    "night_city", "city_day", "space_void", "mars_surface",
    "body_interior", "lab_clean", "tech_grid", "prehistoric",
}
ALLOWED_PROPS = {
    "mascot", "sun", "earth", "dark_earth", "moon", "moon_ghost", "black_hole",
    "mars", "jupiter_sun", "asteroid", "cloud", "mountain", "trees", "stump",
    "water_pool", "wavy_rise", "tsunami_wave", "house", "city_buildings", "hospital",
    "brain", "heart", "lungs", "eye", "clock", "coffee", "sugar_cube", "bed",
    "magnet", "rocket", "volcano", "fire", "ice", "shield", "lightning", "atom",
    "bacteria", "bee", "flower", "ant", "dinosaur", "phone", "wifi_off",
    "network_web", "robot", "money_bill", "teleporter", "leaf_sunlight",
    "speech_bubble", "loop_arrow", "arrow_flow",
}
PROP_ALIASES = {
    "city": "city_buildings",
    "wifi": "wifi_off",
    "network": "network_web",
    "jupiter": "jupiter_sun",
    "money": "money_bill",
    "sugar": "sugar_cube",
    "leaf": "leaf_sunlight",
    "globe_dark": "dark_earth",
    "dark_moon": "moon_ghost",
}
ALLOWED_MOODS = {"happy", "shocked", "worried", "tired", "shiver", "sleeping", "angry", "storm", "dizzy", "green", "old", "tiny"}
ALLOWED_MOTIONS = {"bob", "shake", "float", "rotate", "pulse", "fly_right", "walk_right", "walk_left", "tilt", "sway", "stretch", "panic", "none"}
ALLOWED_PARTICLES = {"sparks", "stars", "bubbles", "pollen"}


def _num_to_words(n_str):
    try:
        n = int(n_str)
    except Exception:
        return n_str
    ones = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
    tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    if n < 0 or n > 9999:
        return n_str
    if n < 20:
        return ones[n]
    if n < 100:
        return tens[n // 10] + (f" {ones[n % 10]}" if n % 10 else "")
    if n < 1000:
        rem = f" {_num_to_words(str(n % 100))}" if n % 100 else ""
        return f"{ones[n // 100]} hundred{rem}"
    if 1900 <= n <= 2099:
        hi, lo = n // 100, n % 100
        return f"{_num_to_words(str(hi))} {_num_to_words(str(lo))}" if lo else f"{_num_to_words(str(hi))} hundred"
    rem = f" {_num_to_words(str(n % 1000))}" if n % 1000 else ""
    return f"{_num_to_words(str(n // 1000))} thousand{rem}"


def normalize_tts_text(text):
    text = re.sub(r"(\d+)\s*%", lambda m: f"{_num_to_words(m.group(1))} percent", text)
    text = text.replace("%", " percent")
    text = re.sub(r"\b\d{1,4}\b", lambda m: _num_to_words(m.group(0)), text)
    # Strip mid-clause ellipses/dashes so speech flows by real grammar; end ellipsis becomes a period
    text = text.replace("\u2026", "...")
    text = re.sub(r"\s*\.\.\.\s*$", ".", text)
    text = re.sub(r"\s*\.\.\.\s*", " ", text)
    text = re.sub(r"\s*[\u2014\u2013]\s*", ", ", text)
    text = re.sub(r"\s+([,.;:?!])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def pick_random_topic(used_list):
    used_lower = {t.lower().strip("? .") for t in used_list}
    rem = [t for t in TOPIC_POOL if t.lower().strip("? .") not in used_lower]
    return random.choice(rem) if rem else random.choice(TOPIC_POOL)


if TOPIC.strip().upper() == "AUTO":
    used = []
    if os.path.exists(USED_TOPICS_FILE):
        with open(USED_TOPICS_FILE) as f:
            used = json.load(f)
    TOPIC = pick_random_topic(used)
    used.append(TOPIC)
    with open(USED_TOPICS_FILE, "w") as f:
        json.dump(used, f, indent=2)


HERO_CHAR = "same 18yo 2D cel-shaded anime boy, messy spiky black hair, brown eyes, plain bright orange pullover hoodie, dark grey jeans"
ART_STYLE_SHORT = (
    "clean 2D flat cel-shaded anime cartoon illustration, bold clean black ink outlines, "
    "vibrant flat colors, uncluttered, no text, no watermark"
)
NEG_PROMPT_SDXL = (
    "text, letters, watermark, label, words, photorealistic, semi-realistic, realistic face, skin pores, "
    "beard, stubble, mustache, adult man, old man, child, toddler, chibi, blonde hair, brown hair, "
    "blue jacket, green shirt, jacket over hoodie, extra heads, cloned boy, two boys, 3d render, cgi, "
    "blurry, swirl, vortex, paint splatter, deformed face, extra limbs, mutated hands, ugly, dark mud"
)
CAMERA_MODES = [
    "push_in",
    "pull_out",
    "crane_down",
    "crane_up",
    "pan_right",
    "pan_left",
    "parallax_dolly",
    "slam_zoom",
]

SYSTEM_MSG = (
    "You are the lead retention editor for WhatIfShorts, a science-first YouTube Shorts channel. "
    "Create a complete 40-to-50 second story (95-115 spoken words total) with a powerful first-second visual and verbal hook. "
    "Use direct second-person language, conversational contractions, concrete stakes, escalating cause-and-effect, and one surprising payoff. "
    "Every sentence must add a new fact, consequence, image, or twist. Remove filler, repeated explanations, generic introductions, and generic subscribe outros. "
    "Do not invent scientific facts, exact statistics, biological organs, chemical mechanisms, or certainty. "
    "Use established science only for real-world claims; label every invented adaptation as a fictional assumption. "
    "Use natural spoken grammar and punctuation. Spell out numbers for text-to-speech. "
    "Each scene must have one concrete visual that directly depicts its narration."
)


def build_user_prompt(topic):
    return f"""Create a highly engaging 40-to-50 second YouTube Short about: {topic!r}

RETENTION-FIRST STORY STRUCTURE (95-115 SPOKEN WORDS TOTAL, 9-11 SCENES):
- Scene 0 (first 0-2 seconds, 4-7 words): Start inside the most surprising moment. No greeting, channel intro, setup, or "imagine if" preamble.
- Scene 1 (2-6 seconds, 8-11 words): Make the consequence personal to the viewer using "you".
- Scenes 2-7: Deliver a clear chain of escalating cause -> effect -> bigger consequence. Every scene must add new information; do not restate the premise.
- Penultimate scene: Reveal the most surprising consequence or scientific twist.
- Final scene: Close with a short thought-provoking question that loops back to the opening. No generic "follow/subscribe" spoken outro.
- Keep total narration between 95 and 115 words. Use 9-11 scenes. Aim for 4-6 seconds per scene.
- Prefer short, punchy sentences that are easy to understand on first listen. No long clauses or dense textbook explanations.
- Do not claim an outcome is certain when it is speculative. Separate known science from the hypothetical assumption.
- Never fabricate a biological organ, fuel, ignition mechanism, calorie cost, survival statistic, or precise number to make the story sound scientific.
- If the scenario requires impossible biology, state the minimum fictional assumption plainly, then reason from established physics/biology.

VISUAL & CHARACTER RULES:
- Every scene MUST include a literal, story-exact visual_prompt (18-26 concrete words) matching narration.
- Whenever the hero appears, begin with: "{HERO_CHAR}" and keep the same orange hoodie, dark grey jeans, hair and age.
- Vary composition and camera movement. Never repeat the same camera move in adjacent scenes.
- Show a meaningful visual change every scene. Avoid reusing the same mascot pose/background repeatedly.
- No abstract metaphors, logos, readable text, watermarks, fake UI, or random unrelated props inside generated keyframes.

OUTPUT SCHEMA:
- thumb_headline: JSON array of 2-3 crisp uppercase strings, each ideally 1-4 words; total headline under 28 characters where possible.
- thumb_prompt: 20-30 words, one instantly readable central visual conflict, clear hero expression, strong foreground/background separation, open space for headline.
- title: clear curiosity-driven title under 60 characters. Do not use misleading claims or excessive punctuation.
- description: two concise curiosity lines and 3-5 relevant hashtags including #WhatIfShorts.
- scenes: array of 9-11 scenes, each containing:
  - narration: 7-13 natural spoken words; all numbers spelled out in English.
  - visual_prompt: 18-26 literal, concrete, uncluttered 2D anime cartoon scene description.
  - bg: one of {sorted(ALLOWED_BGS)}
  - camera: one of {CAMERA_MODES}; vary adjacent scenes.
  - role: one of ["hook", "tether", "escalate", "boom", "turn", "loop"]
  - header_badge: 1-3 uppercase words.
  - props: 0-3 relevant props only.
  - pills: 0 or 1 short callout on at most 3 key scenes.
  - meter: optional only when a sourced, defensible numeric value is genuinely relevant; otherwise null.
  - sfx: "boom" | "chime" | "whoosh" | "none"

Return ONLY valid raw JSON. No markdown fences.
"""


# ================================================================
# STUDIO-CHOREOGRAPHED 14-15 SCENE SCRIPTS (65-85 SECONDS!)
# Matches user reference tone & escalating structure with crisp animation cues
# ================================================================
BUILTIN_SCRIPTS = {
    "What if the Moon disappeared tonight?": {
        "title": "What If the Moon Vanished Tonight?",
        "thumb_headline": ["WHAT IF", "THE MOON", "DISAPPEARED?"],
        "description": "No Moon tonight breaks our tides, darkens every coast, and destabilizes Earth's climate forever.\nFollow the second-by-second cartoon science breakdown! #WhatIfShorts #Moon #Space #Science #Animation",
        "scenes": [
            {
                "narration": "If the Moon vanished tonight, the first thing to break would not be the sky. It would be the ocean.",
                "bg": "night_city", "header_badge": "THE HOOK", "sfx": "boom", "particles": "stars", "camera": "push_in",
                "props": [
                    {"type": "moon_ghost", "pos": "top_right", "motion": "pulse", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "shocked", "motion": "bob", "enter_word": None},
                    {"type": "tsunami_wave", "pos": "right", "motion": "shake", "enter_word": "ocean"},
                ],
                "pills": [], "meter": None,
            },
            {
                "narration": "The Moon drives most of our tides, while the Sun adds only a smaller pull.",
                "bg": "space_void", "header_badge": "TIDAL PULL", "sfx": "chime", "camera": "pan_right",
                "props": [
                    {"type": "sun", "pos": "top_left", "mood": "happy", "motion": "rotate", "enter_word": "sun"},
                    {"type": "earth", "pos": "center", "mood": "happy", "motion": "rotate", "enter_word": None},
                    {"type": "moon", "pos": "top_right", "motion": "bob", "enter_word": None},
                ],
                "pills": [
                    {"text": "MOON TIDES", "color": "yellow", "pos": "top_left", "enter_word": "tides"},
                    {"text": "SMALL SUN PULL", "color": "white", "pos": "top_right", "enter_word": "smaller"},
                ],
                "meter": None,
            },
            {
                "narration": "Without the Moon, ocean tides drop suddenly to roughly one third of their normal size.",
                "bg": "sky_ocean", "header_badge": "TIDE CRASH", "sfx": "whoosh", "particles": "bubbles", "camera": "pan_left",
                "props": [
                    {"type": "moon_ghost", "pos": "top_right", "motion": "float", "enter_word": None},
                    {"type": "water_pool", "pos": "bottom", "motion": "bob", "enter_word": None},
                    {"type": "arrow_flow", "pos": "center", "extra": "down", "enter_word": "drop"},
                ],
                "pills": [{"text": "ONE THIRD TIDES", "color": "red", "pos": "top_left", "enter_word": "third"}],
                "meter": {"label": "TIDE STRENGTH", "from": 100, "to": 33, "suffix": "%", "enter_word": "drop"},
            },
            {
                "narration": "Coastal tidal pools and vibrant estuaries starve quickly without rising and falling water.",
                "bg": "sky_sand", "header_badge": "COAST CRISIS", "sfx": "chime", "camera": "zoom_pulse",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "worried", "motion": "walk_right", "enter_word": None},
                    {"type": "trees", "pos": "right", "motion": "sway", "enter_word": None},
                    {"type": "water_pool", "pos": "bottom", "motion": "bob", "enter_word": None},
                ],
                "pills": [
                    {"text": "ESTUARIES FAIL", "color": "red", "pos": "top_left", "enter_word": "starve"},
                    {"text": "STAGNANT COAST", "color": "white", "pos": "top_right", "enter_word": "water"},
                ],
                "meter": None,
            },
            {
                "narration": "Then comes pitch darkness. No moonlight means nights turn completely black everywhere.",
                "bg": "night_city", "header_badge": "BLACKOUT", "sfx": "boom", "particles": "stars", "camera": "push_in",
                "props": [
                    {"type": "moon_ghost", "pos": "top_right", "motion": "pulse", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "worried", "motion": "shake", "enter_word": None},
                    {"type": "eye", "pos": "right", "motion": "pulse", "enter_word": "dark"},
                ],
                "pills": [{"text": "PITCH BLACK", "color": "red", "pos": "top_left", "enter_word": "black"}],
                "meter": None,
            },
            {
                "narration": "Predators and migrating animals lose their bright silver guide in the night sky.",
                "bg": "night_city", "header_badge": "LOST GUIDES", "sfx": "whoosh", "camera": "pan_right",
                "props": [
                    {"type": "trees", "pos": "left", "motion": "sway", "enter_word": None},
                    {"type": "arrow_flow", "pos": "top_mid", "extra": "left", "enter_word": "guide"},
                    {"type": "mascot", "pos": "right", "mood": "dizzy", "motion": "walk_left", "enter_word": None},
                ],
                "pills": [{"text": "NO NAVIGATION", "color": "yellow", "pos": "top_right", "enter_word": "lose"}],
                "meter": None,
            },
            {
                "narration": "Even coral reefs timing their spawning to lunar cycles suddenly lose their ancient rhythm.",
                "bg": "sky_ocean", "header_badge": "CORAL CLOCK", "sfx": "chime", "particles": "bubbles", "camera": "pan_left",
                "props": [
                    {"type": "water_pool", "pos": "bottom", "motion": "bob", "enter_word": None},
                    {"type": "clock", "pos": "center", "motion": "rotate", "enter_word": "rhythm"},
                    {"type": "bacteria", "pos": "right", "motion": "float", "enter_word": "coral"},
                ],
                "pills": [{"text": "RHYTHM GONE", "color": "blue", "pos": "top_left", "enter_word": "gone"}],
                "meter": None,
            },
            {
                "narration": "Yet the scariest danger happens slowly. The Moon keeps our planet's twenty three degree tilt steady.",
                "bg": "space_void", "header_badge": "SLOW DANGER", "sfx": "chime", "particles": "stars", "camera": "push_in",
                "props": [
                    {"type": "earth", "pos": "center", "mood": "happy", "motion": "tilt", "enter_word": None},
                    {"type": "shield", "pos": "right", "motion": "pulse", "enter_word": "steady"},
                ],
                "pills": [{"text": "23 DEG TILT", "color": "yellow", "pos": "top_left", "enter_word": "tilt"}],
                "meter": None,
            },
            {
                "narration": "Without lunar gravity holding us steady, Earth's axis could wobble wildly across the cosmos.",
                "bg": "space_void", "header_badge": "AXIS WOBBLE", "sfx": "boom", "particles": "sparks", "camera": "zoom_pulse",
                "props": [
                    {"type": "earth", "pos": "center", "mood": "dizzy", "motion": "shake", "enter_word": None},
                    {"type": "loop_arrow", "pos": "center", "extra": "WOBBLE", "motion": "rotate", "enter_word": "wobble"},
                ],
                "pills": [{"text": "WILD WOBBLE", "color": "red", "pos": "top_right", "enter_word": "wildly"}],
                "meter": None,
            },
            {
                "narration": "Seasons swing to brutal extremes, plunging sunny tropics straight into freezing ice ages.",
                "bg": "sky_sand", "header_badge": "ICE EXTREMES", "sfx": "whoosh", "camera": "pan_right",
                "props": [
                    {"type": "fire", "pos": "left", "motion": "pulse", "enter_word": None},
                    {"type": "mascot", "pos": "center", "mood": "shiver", "motion": "shake", "enter_word": None},
                    {"type": "ice", "pos": "right", "motion": "float", "enter_word": "ice"},
                ],
                "pills": [{"text": "EXTREME SEASONS", "color": "red", "pos": "top_left", "enter_word": "extremes"}],
                "meter": {"label": "CLIMATE SWING", "from": 20, "to": 100, "suffix": "%", "enter_word": "extremes"},
            },
            {
                "narration": "Right now, the Moon drags slightly on Earth's spin, lengthening our days every century.",
                "bg": "space_void", "header_badge": "SPIN DRAG", "sfx": "chime", "camera": "pan_left",
                "props": [
                    {"type": "earth", "pos": "left", "mood": "worried", "motion": "rotate", "enter_word": None},
                    {"type": "clock", "pos": "right", "motion": "rotate", "enter_word": "days"},
                ],
                "pills": [{"text": "DAY LENGTH", "color": "yellow", "pos": "top_right", "enter_word": "days"}],
                "meter": None,
            },
            {
                "narration": "Lose the Moon, and that braking stops, freezing our twenty four hour day length forever.",
                "bg": "lab_clean", "header_badge": "TIME FROZEN", "sfx": "chime", "camera": "push_in",
                "props": [
                    {"type": "clock", "pos": "center", "motion": "none", "enter_word": None},
                    {"type": "ice", "pos": "right", "motion": "bob", "enter_word": "freezing"},
                ],
                "pills": [{"text": "SPIN FROZEN", "color": "blue", "pos": "top_left", "enter_word": "frozen"}],
                "meter": None,
            },
            {
                "narration": "Our Moon is no ordinary silver light. It is the silent guardian keeping Earth livable.",
                "bg": "sky_grass", "header_badge": "TRUE SHIELD", "sfx": "chime", "particles": "stars", "camera": "push_in",
                "props": [
                    {"type": "moon", "pos": "top_right", "motion": "float", "enter_word": None},
                    {"type": "earth", "pos": "center", "mood": "happy", "motion": "bob", "enter_word": None},
                    {"type": "shield", "pos": "left", "motion": "pulse", "enter_word": "guardian"},
                ],
                "pills": [{"text": "SILENT GUARDIAN", "color": "yellow", "pos": "top_left", "enter_word": "guardian"}],
                "meter": None,
            },
            {
                "narration": "Without it, ocean life, nights, and climate collapse. Follow WhatIfShorts for more what-ifs.",
                "bg": "sky_grass", "header_badge": "FOLLOW!", "sfx": "chime", "particles": "pollen", "camera": "zoom_pulse",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "happy", "motion": "walk_right", "enter_word": None},
                    {"type": "trees", "pos": "right", "motion": "sway", "enter_word": None},
                    {"type": "moon", "pos": "top_right", "motion": "bob", "enter_word": None},
                ],
                "pills": [{"text": "WHATIFSHORTS", "color": "yellow", "pos": "top_right", "enter_word": "whatifshorts"}],
                "meter": None,
            },
        ],
    },
    "What if the internet shut down for a week?": {
        "title": "What If The Internet Shut Down For 7 Days?",
        "thumb_headline": ["SEVEN DAYS", "WITHOUT", "THE INTERNET!"],
        "description": "Day one feels like a joke. By day five, payments, groceries, hospitals, and airlines grind to a halt.\n#WhatIfShorts #Internet #Technology #WhatIf #Animation",
        "scenes": [
            {
                "narration": "What if the entire internet went dark for seven days? Day one feels funny. Day seven does not.",
                "bg": "tech_grid", "header_badge": "THE HOOK", "sfx": "boom", "particles": "sparks", "camera": "push_in",
                "props": [
                    {"type": "wifi_off", "pos": "top_right", "motion": "pulse", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "shocked", "motion": "bob", "enter_word": None},
                    {"type": "phone", "pos": "right", "motion": "shake", "enter_word": "dark"},
                ],
                "pills": [], "meter": None,
            },
            {
                "narration": "Day one starts quiet: zero scrolling, zero streaming, and zero texts popping on phones.",
                "bg": "city_day", "header_badge": "DAY 1", "sfx": "whoosh", "camera": "pan_right",
                "props": [
                    {"type": "phone", "pos": "left", "motion": "shake", "enter_word": None},
                    {"type": "mascot", "pos": "right", "mood": "worried", "motion": "bob", "enter_word": None},
                ],
                "pills": [{"text": "NO STREAMING", "color": "white", "pos": "top_left", "enter_word": "streaming"}],
                "meter": None,
            },
            {
                "narration": "Annoying, sure, until you buy lunch. Suddenly, card readers and banking apps stop responding.",
                "bg": "city_day", "header_badge": "MONEY FREEZE", "sfx": "boom", "camera": "zoom_pulse",
                "props": [
                    {"type": "city_buildings", "pos": "right", "motion": "none", "enter_word": None},
                    {"type": "wifi_off", "pos": "top_left", "motion": "pulse", "enter_word": "stop"},
                    {"type": "mascot", "pos": "left", "mood": "shocked", "motion": "shake", "enter_word": None},
                ],
                "pills": [{"text": "CARDS DECLINED", "color": "red", "pos": "top_right", "enter_word": "card"}],
                "meter": None,
            },
            {
                "narration": "Empty ATMs cannot verify accounts, making paper bills the only accepted cash overnight.",
                "bg": "night_city", "header_badge": "CASH ONLY", "sfx": "chime", "camera": "pan_left",
                "props": [
                    {"type": "money_bill", "pos": "center", "motion": "pulse", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "worried", "motion": "walk_right", "enter_word": None},
                ],
                "pills": [{"text": "CASH IS KING", "color": "yellow", "pos": "top_left", "enter_word": "cash"}],
                "meter": None,
            },
            {
                "narration": "By day two, supply chains start slipping because modern shipping tracks trucks with live data.",
                "bg": "tech_grid", "header_badge": "DAY 2", "sfx": "whoosh", "camera": "pan_right",
                "props": [
                    {"type": "network_web", "pos": "center", "motion": "shake", "enter_word": None},
                    {"type": "arrow_flow", "pos": "right", "extra": "down", "enter_word": "slipping"},
                ],
                "pills": [{"text": "LOGISTICS HALT", "color": "red", "pos": "top_left", "enter_word": "supply"}],
                "meter": {"label": "SUPPLY FLOW", "from": 100, "to": 35, "suffix": "%", "enter_word": "slipping"},
            },
            {
                "narration": "Supermarkets carry just days of stock, so fresh produce and shelves empty alarmingly fast.",
                "bg": "city_day", "header_badge": "DAY 3", "sfx": "chime", "camera": "pan_left",
                "props": [
                    {"type": "house", "pos": "right", "motion": "shake", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "shocked", "motion": "walk_right", "enter_word": None},
                ],
                "pills": [{"text": "EMPTY SHELVES", "color": "red", "pos": "top_right", "enter_word": "empty"}],
                "meter": None,
            },
            {
                "narration": "Gas stations lose payment links too, stalling fuel deliveries across busy highways everywhere.",
                "bg": "sky_sand", "header_badge": "FUEL STALL", "sfx": "whoosh", "camera": "push_in",
                "props": [
                    {"type": "lightning", "pos": "left", "motion": "shake", "enter_word": None},
                    {"type": "arrow_flow", "pos": "right", "extra": "down", "enter_word": "stalling"},
                ],
                "pills": [{"text": "FUEL DISRUPTED", "color": "yellow", "pos": "top_left", "enter_word": "fuel"}],
                "meter": None,
            },
            {
                "narration": "Next, hospitals feel the crunch. Patient charts and lab tests normally rely on servers.",
                "bg": "lab_clean", "header_badge": "HOSPITALS HIT", "sfx": "boom", "camera": "zoom_pulse",
                "props": [
                    {"type": "hospital", "pos": "center", "motion": "shake", "enter_word": None},
                    {"type": "heart", "pos": "top_right", "motion": "pulse", "extra": "fast", "enter_word": None},
                ],
                "pills": [{"text": "OFFLINE RECORDS", "color": "red", "pos": "top_left", "enter_word": "servers"}],
                "meter": None,
            },
            {
                "narration": "Doctors switch to paper clipboards, slowing emergency care and ambulance coordination dramatically.",
                "bg": "lab_clean", "header_badge": "PAPER BACKUP", "sfx": "chime", "camera": "pan_right",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "worried", "motion": "walk_right", "enter_word": None},
                    {"type": "clock", "pos": "right", "motion": "rotate", "enter_word": "slowing"},
                ],
                "pills": [{"text": "SLOW RESPONSE", "color": "yellow", "pos": "top_right", "enter_word": "slowing"}],
                "meter": None,
            },
            {
                "narration": "By day five, global airlines, shipping ports, and remote companies lose millions every hour.",
                "bg": "night_city", "header_badge": "DAY 5", "sfx": "whoosh", "particles": "sparks", "camera": "pan_left",
                "props": [
                    {"type": "city_buildings", "pos": "left", "motion": "none", "enter_word": None},
                    {"type": "money_bill", "pos": "right", "motion": "shake", "enter_word": "millions"},
                ],
                "pills": [{"text": "MILLIONS LOST", "color": "red", "pos": "top_left", "enter_word": "millions"}],
                "meter": {"label": "GLOBAL COMMERCE", "from": 95, "to": 18, "suffix": "%", "enter_word": "lose"},
            },
            {
                "narration": "Governments struggle to share warnings quickly when fiber cables and cloud networks sit silent.",
                "bg": "tech_grid", "header_badge": "DAY 6", "sfx": "chime", "camera": "push_in",
                "props": [
                    {"type": "speech_bubble", "pos": "left", "motion": "bob", "enter_word": None},
                    {"type": "wifi_off", "pos": "right", "motion": "pulse", "enter_word": None},
                ],
                "pills": [{"text": "SILENT GRID", "color": "blue", "pos": "top_right", "enter_word": "silent"}],
                "meter": None,
            },
            {
                "narration": "We treat the internet like fun entertainment, forgetting it runs our entire modern world.",
                "bg": "space_void", "header_badge": "NERVOUS SYSTEM", "sfx": "chime", "particles": "stars", "camera": "zoom_pulse",
                "props": [
                    {"type": "earth", "pos": "left", "mood": "worried", "motion": "bob", "enter_word": None},
                    {"type": "network_web", "pos": "right", "motion": "pulse", "enter_word": "world"},
                ],
                "pills": [{"text": "MODERN LIFELINE", "color": "yellow", "pos": "top_left", "enter_word": "modern"}],
                "meter": None,
            },
            {
                "narration": "Unplug it for seven days, and everyday life freezes faster than anyone expects.",
                "bg": "city_day", "header_badge": "DAY 7", "sfx": "chime", "camera": "pan_right",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "happy", "motion": "bob", "enter_word": None},
                    {"type": "wifi_off", "pos": "right", "motion": "pulse", "enter_word": None},
                ],
                "pills": [{"text": "FOLLOW!", "color": "yellow", "pos": "top_right", "enter_word": "expectations"}],
                "meter": None,
            },
            {
                "narration": "Follow WhatIfShorts for more wild science what-ifs.",
                "bg": "sky_grass", "header_badge": "WHATIFSHORTS", "sfx": "chime", "particles": "pollen", "camera": "push_in",
                "props": [
                    {"type": "mascot", "pos": "center", "mood": "happy", "motion": "walk_right", "enter_word": None},
                    {"type": "trees", "pos": "right", "motion": "sway", "enter_word": None},
                ],
                "pills": [{"text": "SUBSCRIBE!", "color": "yellow", "pos": "top_left", "enter_word": "whatifshorts"}],
                "meter": None,
            },
        ],
    },
    "What if there was no gravity for one minute?": {
        "title": "What If Gravity Vanished For 60 Seconds?",
        "thumb_headline": ["NO GRAVITY", "FOR ONE", "WHOLE MINUTE!"],
        "description": "Sixty weightless seconds sounds fun—until spinning Earth flings oceans, houses, and air skyward.\n#WhatIfShorts #Gravity #Physics #Space #Animation",
        "scenes": [
            {
                "narration": "What if Earth lost all gravity for just sixty seconds? Everything unbolted would blast skyward immediately.",
                "bg": "sky_grass", "header_badge": "THE HOOK", "sfx": "boom", "particles": "sparks", "camera": "push_in",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "shocked", "motion": "fly_right", "enter_word": None},
                    {"type": "house", "pos": "right", "motion": "tilt", "enter_word": None},
                    {"type": "arrow_flow", "pos": "top_mid", "extra": "up", "enter_word": "skyward"},
                ],
                "pills": [], "meter": None,
            },
            {
                "narration": "Right now, Earth spins eastward at one thousand miles per hour beneath our feet.",
                "bg": "space_void", "header_badge": "SECOND 1", "sfx": "chime", "particles": "stars", "camera": "pan_right",
                "props": [
                    {"type": "earth", "pos": "center", "mood": "happy", "motion": "rotate", "enter_word": None},
                    {"type": "loop_arrow", "pos": "center", "extra": "SPINNING", "motion": "rotate", "enter_word": "spins"},
                ],
                "pills": [{"text": "1,000 MPH SPIN", "color": "yellow", "pos": "top_left", "enter_word": "thousand"}],
                "meter": None,
            },
            {
                "narration": "Without gravity holding you down, that spin hurls you upward at an angle like a slingshot.",
                "bg": "sky_sand", "header_badge": "SLINGSHOT", "sfx": "whoosh", "camera": "zoom_pulse",
                "props": [
                    {"type": "mascot", "pos": "center", "mood": "shocked", "motion": "float", "enter_word": None},
                    {"type": "arrow_flow", "pos": "top_right", "extra": "up", "enter_word": "upward"},
                ],
                "pills": [{"text": "LIFT OFF!", "color": "red", "pos": "top_left", "enter_word": "hurls"}],
                "meter": None,
            },
            {
                "narration": "Next, oceans, rivers, and swimming pools peel off the surface in floating glowing spheres.",
                "bg": "sky_ocean", "header_badge": "SECOND 10", "sfx": "whoosh", "particles": "bubbles", "camera": "pan_left",
                "props": [
                    {"type": "water_pool", "pos": "center", "motion": "float", "enter_word": None},
                    {"type": "arrow_flow", "pos": "top_left", "extra": "up", "enter_word": "floating"},
                ],
                "pills": [{"text": "OCEANS RISE", "color": "blue", "pos": "top_right", "enter_word": "oceans"}],
                "meter": None,
            },
            {
                "narration": "Even worse, Earth's entire breathable atmosphere starts leaking straight out into open space.",
                "bg": "space_void", "header_badge": "SECOND 25", "sfx": "boom", "particles": "stars", "camera": "push_in",
                "props": [
                    {"type": "earth", "pos": "center", "mood": "worried", "motion": "shake", "enter_word": None},
                    {"type": "wavy_rise", "pos": "center", "extra": "steam", "enter_word": "leaking"},
                ],
                "pills": [{"text": "AIR ESCAPES", "color": "red", "pos": "top_left", "enter_word": "atmosphere"}],
                "meter": {"label": "AIR PRESSURE", "from": 100, "to": 18, "suffix": "%", "enter_word": "leaking"},
            },
            {
                "narration": "In seconds, ear drums pop as air pressure plummets faster than climbing Mount Everest.",
                "bg": "lab_clean", "header_badge": "SECOND 35", "sfx": "chime", "camera": "pan_right",
                "props": [
                    {"type": "lungs", "pos": "left", "motion": "shake", "enter_word": None},
                    {"type": "mountain", "pos": "right", "motion": "none", "enter_word": "everest"},
                ],
                "pills": [{"text": "PRESSURE DROP", "color": "red", "pos": "top_right", "enter_word": "plummets"}],
                "meter": None,
            },
            {
                "narration": "Deep inside Earth, molten rock pressure vanishes, cracking volcanoes and tectonic plates apart.",
                "bg": "soil_layers", "header_badge": "CRUST CRACK", "sfx": "boom", "particles": "sparks", "camera": "zoom_pulse",
                "props": [
                    {"type": "volcano", "pos": "center", "motion": "shake", "enter_word": None},
                    {"type": "fire", "pos": "top_right", "motion": "pulse", "enter_word": "volcanoes"},
                ],
                "pills": [{"text": "QUAKES + LAVA", "color": "red", "pos": "top_left", "enter_word": "cracking"}],
                "meter": None,
            },
            {
                "narration": "High above, the Moon breaks free from orbit, drifting sideways into deep space forever.",
                "bg": "space_void", "header_badge": "SECOND 45", "sfx": "whoosh", "particles": "stars", "camera": "pan_left",
                "props": [
                    {"type": "earth", "pos": "left", "mood": "shocked", "motion": "bob", "enter_word": None},
                    {"type": "moon", "pos": "top_right", "motion": "fly_right", "enter_word": "drifting"},
                ],
                "pills": [{"text": "ORBIT LOST", "color": "yellow", "pos": "top_left", "enter_word": "orbit"}],
                "meter": None,
            },
            {
                "narration": "Then at second sixty, gravity slams right back on with terrifying vertical force.",
                "bg": "sky_sand", "header_badge": "SECOND 60!", "sfx": "boom", "camera": "push_in",
                "props": [
                    {"type": "clock", "pos": "top_left", "motion": "rotate", "enter_word": None},
                    {"type": "mascot", "pos": "center", "mood": "dizzy", "motion": "shake", "enter_word": None},
                    {"type": "arrow_flow", "pos": "right", "extra": "down", "enter_word": "back"},
                ],
                "pills": [{"text": "GRAVITY SLAM!", "color": "red", "pos": "top_right", "enter_word": "slams"}],
                "meter": None,
            },
            {
                "narration": "Floating oceans and buildings crash down hard, triggering planet-wide floods and thunder.",
                "bg": "sky_ocean", "header_badge": "CRASH DOWN", "sfx": "boom", "camera": "zoom_pulse",
                "props": [
                    {"type": "tsunami_wave", "pos": "left", "motion": "pulse", "enter_word": None},
                    {"type": "lightning", "pos": "right", "motion": "shake", "enter_word": "thunder"},
                ],
                "pills": [{"text": "MEGA SPLASH", "color": "blue", "pos": "top_left", "enter_word": "floods"}],
                "meter": None,
            },
            {
                "narration": "Meanwhile, Earth's orbit slightly shifts, changing seasons slightly for decades afterward.",
                "bg": "space_void", "header_badge": "NEW ORBIT", "sfx": "chime", "camera": "pan_right",
                "props": [
                    {"type": "sun", "pos": "top_left", "mood": "happy", "motion": "rotate", "enter_word": None},
                    {"type": "earth", "pos": "right", "mood": "worried", "motion": "tilt", "enter_word": None},
                ],
                "pills": [{"text": "ORBIT SHIFT", "color": "yellow", "pos": "top_right", "enter_word": "shifts"}],
                "meter": None,
            },
            {
                "narration": "Thankfully, gravity never blinks—anchoring every drop of air, water, and life safely down.",
                "bg": "sky_grass", "header_badge": "SAFE GROUND", "sfx": "chime", "particles": "pollen", "camera": "push_in",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "happy", "motion": "bob", "enter_word": None},
                    {"type": "trees", "pos": "right", "motion": "sway", "enter_word": None},
                ],
                "pills": [{"text": "STAY GROUNDED", "color": "yellow", "pos": "top_left", "enter_word": "safely"}],
                "meter": None,
            },
            {
                "narration": "One invisible force holds our entire world together. Follow WhatIfShorts for more wild what-ifs.",
                "bg": "sky_grass", "header_badge": "FOLLOW!", "sfx": "chime", "camera": "zoom_pulse",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "happy", "motion": "walk_right", "enter_word": None},
                    {"type": "earth", "pos": "top_right", "mood": "happy", "motion": "rotate", "enter_word": None},
                ],
                "pills": [{"text": "WHATIFSHORTS", "color": "yellow", "pos": "top_right", "enter_word": "whatifshorts"}],
                "meter": None,
            },
        ],
    },
    "What if you never slept again?": {
        "title": "What If You Stopped Sleeping Forever?",
        "thumb_headline": ["WHAT IF YOU", "NEVER", "SLEPT AGAIN?"],
        "description": "Day one tricks you with coffee. By day three, hallucinations begin—and sleep deprivation turns deadly.\n#WhatIfShorts #Sleep #Brain #Health #Animation",
        "scenes": [
            {
                "narration": "What if you never slept again? Your brain would answer that question for you, remarkably fast.",
                "bg": "night_city", "header_badge": "THE HOOK", "sfx": "boom", "particles": "stars", "camera": "push_in",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "shocked", "motion": "bob", "enter_word": None},
                    {"type": "brain", "pos": "right", "motion": "pulse", "enter_word": "brain"},
                    {"type": "clock", "pos": "top_right", "motion": "rotate", "enter_word": "fast"},
                ],
                "pills": [], "meter": None,
            },
            {
                "narration": "After twenty four hours awake, your reaction speed drops like someone legally drunk.",
                "bg": "lab_clean", "header_badge": "24 HOURS", "sfx": "chime", "camera": "pan_right",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "tired", "motion": "bob", "enter_word": None},
                    {"type": "coffee", "pos": "right", "motion": "float", "enter_word": None},
                ],
                "pills": [{"text": "SLOW REFLEXES", "color": "yellow", "pos": "top_left", "enter_word": "reaction"}],
                "meter": {"label": "FOCUS LEVEL", "from": 100, "to": 45, "suffix": "%", "enter_word": "drops"},
            },
            {
                "narration": "By forty eight hours, your brain forces tiny blackouts called microsleeps without warning.",
                "bg": "night_city", "header_badge": "48 HOURS", "sfx": "whoosh", "camera": "zoom_pulse",
                "props": [
                    {"type": "eye", "pos": "top_mid", "motion": "pulse", "enter_word": None},
                    {"type": "mascot", "pos": "center", "mood": "sleeping", "motion": "shake", "enter_word": "blackouts"},
                ],
                "pills": [{"text": "MICROSLEEPS", "color": "red", "pos": "top_left", "enter_word": "microsleeps"}],
                "meter": None,
            },
            {
                "narration": "You stare right through conversations, blanking out for seconds without even noticing.",
                "bg": "city_day", "header_badge": "BLACKOUTS", "sfx": "chime", "camera": "pan_left",
                "props": [
                    {"type": "speech_bubble", "pos": "right", "motion": "bob", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "dizzy", "motion": "bob", "enter_word": None},
                ],
                "pills": [{"text": "BRAIN BLANKS", "color": "blue", "pos": "top_right", "enter_word": "blanking"}],
                "meter": None,
            },
            {
                "narration": "By day three, things turn bizarre. Your mood swings wildly and shadows appear to move.",
                "bg": "night_city", "header_badge": "DAY 3", "sfx": "boom", "camera": "push_in",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "worried", "motion": "shake", "enter_word": None},
                    {"type": "bacteria", "pos": "right", "motion": "float", "enter_word": "shadows"},
                ],
                "pills": [{"text": "HALLUCINATIONS", "color": "red", "pos": "top_left", "enter_word": "shadows"}],
                "meter": None,
            },
            {
                "narration": "Phantom sounds echo from nowhere while your starved brain invents images to fill gaps.",
                "bg": "body_interior", "header_badge": "PHANTOM NOISE", "sfx": "whoosh", "particles": "sparks", "camera": "zoom_pulse",
                "props": [
                    {"type": "brain", "pos": "center", "motion": "shake", "enter_word": None},
                    {"type": "lightning", "pos": "right", "motion": "pulse", "enter_word": "sounds"},
                ],
                "pills": [{"text": "FAKE SIGNALS", "color": "yellow", "pos": "top_right", "enter_word": "invents"}],
                "meter": None,
            },
            {
                "narration": "The longest documented record belongs to Randy Gardner, staying awake eleven days straight.",
                "bg": "lab_clean", "header_badge": "11 DAYS RECORD", "sfx": "chime", "camera": "pan_right",
                "props": [
                    {"type": "clock", "pos": "left", "motion": "rotate", "enter_word": None},
                    {"type": "mascot", "pos": "right", "mood": "tired", "motion": "bob", "enter_word": None},
                ],
                "pills": [{"text": "1964 RECORD", "color": "yellow", "pos": "top_left", "enter_word": "eleven"}],
                "meter": None,
            },
            {
                "narration": "Near the finish, Randy slurred his words, struggled with simple tasks, and slept fifteen hours.",
                "bg": "night_city", "header_badge": "RECOVERY", "sfx": "chime", "camera": "pan_left",
                "props": [
                    {"type": "bed", "pos": "center", "motion": "bob", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "sleeping", "motion": "bob", "enter_word": None},
                ],
                "pills": [{"text": "15 HOUR CRASH", "color": "blue", "pos": "top_right", "enter_word": "fifteen"}],
                "meter": None,
            },
            {
                "narration": "Yet nobody survives permanently without sleep. Lab rats totally deprived die within weeks.",
                "bg": "body_interior", "header_badge": "FATAL LIMIT", "sfx": "boom", "camera": "push_in",
                "props": [
                    {"type": "heart", "pos": "center", "motion": "pulse", "extra": "fast", "enter_word": None},
                    {"type": "bacteria", "pos": "right", "motion": "shake", "enter_word": "die"},
                ],
                "pills": [{"text": "ORGAN FAILURE", "color": "red", "pos": "top_left", "enter_word": "survives"}],
                "meter": {"label": "SURVIVAL RESERVE", "from": 80, "to": 10, "suffix": "%", "enter_word": "deprived"},
            },
            {
                "narration": "A tragic rare disease called fatal familial insomnia proves losing sleep is eventually deadly.",
                "bg": "body_interior", "header_badge": "RARE DISORDER", "sfx": "chime", "camera": "zoom_pulse",
                "props": [
                    {"type": "brain", "pos": "left", "motion": "shake", "enter_word": None},
                    {"type": "shield", "pos": "right", "motion": "shake", "enter_word": "insomnia"},
                ],
                "pills": [{"text": "NO SLEEP CURE", "color": "red", "pos": "top_right", "enter_word": "deadly"}],
                "meter": None,
            },
            {
                "narration": "Sleep is never wasted time. Every night your brain flushes toxins and locks in memories.",
                "bg": "lab_clean", "header_badge": "NIGHT CLEANUP", "sfx": "chime", "particles": "bubbles", "camera": "pan_right",
                "props": [
                    {"type": "brain", "pos": "center", "motion": "pulse", "enter_word": None},
                    {"type": "loop_arrow", "pos": "center", "extra": "CLEANUP", "motion": "rotate", "enter_word": "flushes"},
                ],
                "pills": [{"text": "MEMORY SAVED", "color": "blue", "pos": "top_left", "enter_word": "memories"}],
                "meter": None,
            },
            {
                "narration": "Skip rest, and everything falls apart. Follow WhatIfShorts, and maybe get some sleep tonight.",
                "bg": "night_city", "header_badge": "FOLLOW!", "sfx": "chime", "particles": "stars", "camera": "push_in",
                "props": [
                    {"type": "moon", "pos": "top_left", "motion": "float", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "sleeping", "motion": "bob", "enter_word": None},
                    {"type": "bed", "pos": "right", "motion": "bob", "enter_word": "sleep"},
                ],
                "pills": [{"text": "GOOD NIGHT!", "color": "yellow", "pos": "top_right", "enter_word": "sleep"}],
                "meter": None,
            },
        ],
    },
}


BUILTIN_VISUAL_PROMPTS = {
    "What if the Moon disappeared tonight?": {
        "thumb": f"{HERO_CHAR} standing shocked on a coastal boardwalk under a starry night sky where the glowing white moon is shattering into dust above breaking ocean waves, clean dark sky space at top",
        "scenes": [
            f"{HERO_CHAR} standing shocked on a dark seaside dock looking up at a faint dashed outline where the moon vanished from a starry night sky, foaming ocean waves rising below",
            "Planet Earth with tiny friendly cartoon continents centered between a bright smiling yellow sun on the left and a pale round cratered moon on the right in clean deep blue space",
            "Split coastal harbor view at sunset showing ocean tidewater dropping drastically low and stranding little colorful fishing boats on exposed sandy seabed",
            "Coastal tide pool and green grassy estuary marsh drying up under clear blue sky, cartoon small fish and crabs gathered in shrinking shallow puddles",
            f"Pitch black midnight city street under an empty starry moonless sky, {HERO_CHAR} holding a glowing yellow flashlight looking around nervously",
            "Cute cartoon snowy owl perched confused on a tree branch in a dark forest under moonless starry night sky, dim twilight trail below",
            "Colorful underwater ocean coral reef glowing softly beneath dark midnight surface water, small orange cartoon clownfish swimming around silent pale corals",
            "Planet Earth in clear deep blue space tilted gently at twenty three degrees on a simple dashed axis line with soft bright stars around",
            "Planet Earth in deep space wobbling crookedly sideways on a tilting axis with dramatic arrows curved around its poles",
            f"Split weather landscape: scorching dry sunlit desert cactus on left and snowy frozen palm tree on right with {HERO_CHAR} shivering in winter scarf",
            "Side view of spinning Planet Earth in space with blue ocean tides lagging behind beside a clean round wall clock showing fast spinning hands",
            f"Planet Earth spinning rapidly in bright space beside a large glowing blue twenty-four-hour dial clock frozen in ice crystals, {HERO_CHAR} pointing amazed",
            f"{HERO_CHAR} hugging Earth joyfully beside the shining full silver Moon glowing safely above calm green hills and ocean horizon",
            f"{HERO_CHAR} waving happily from a sunny green hilltop boardwalk with vibrant ocean shoreline and faint daytime Moon visible in cheerful blue sky",
        ],
    },
    "What if the internet shut down for a week?": {
        "thumb": f"{HERO_CHAR} staring shocked at a dark cracked smartphone showing a red no-wifi icon while glowing city windows go dark around him, dark blue top space",
        "scenes": [
            f"{HERO_CHAR} staring shocked in a living room as his phone, laptop, and TV screens all turn black with simple red X disconnection icons",
            f"{HERO_CHAR} sitting bored on a couch looking at a dark blank smartphone screen with zero notifications in a bright sunny apartment",
            f"{HERO_CHAR} holding a yellow coffee tray at a cafe counter looking stunned as a card payment terminal flashes red X behind a cashier",
            "Busy night city street corner with long line of people holding crumpled green dollar bills outside an out-of-order glowing ATM machine",
            "Long highway backed up with stationary red delivery trucks beside a dark offline logistics tower with red crossed antenna waves",
            f"Bright supermarket aisle with completely empty wooden produce shelves and {HERO_CHAR} pushing an empty metal shopping cart looking dismayed",
            "Suburban gas station pumps covered in yellow out-of-order bags beside parked cars along an empty highway under warm afternoon sky",
            "Clean bright hospital corridor with worried cartoon nurse holding stacks of paper clipboards next to switched-off dark computer monitors",
            f"Doctor and {HERO_CHAR} hurrying beside a parked red-and-white ambulance checking paper street maps instead of a dark GPS screen",
            "Silent international airport terminal runway parked with idle passenger planes and quiet shipping harbor cranes at dusk",
            "Newsroom desk with confused reporters staring at dead broadcast screens and silent wall telephones under cool blue studio light",
            "Bright cartoon Planet Earth wrapped around its equator by silent unplugged fiber cables in starry deep blue space",
            f"Calm sunlit neighborhood street where neighbors talk face to face on porches while smartphones rest face down on wooden tables",
            f"{HERO_CHAR} smiling and waving happily outdoors on a sunny green park path beneath a bright blue sky",
        ],
    },
    "What if there was no gravity for one minute?": {
        "thumb": f"{HERO_CHAR} floating upside down in midair outside his house with spilled breakfast apples, water droplets, and a neighborhood dog floating skyward",
        "scenes": [
            f"{HERO_CHAR} suddenly lifting off a grassy front lawn in surprise as sneakers, a bicycle, and picnic chairs float upward into blue sky",
            "Planet Earth spinning swiftly on its vertical axis in bright starry space with subtle circular motion arrows around the equator",
            f"{HERO_CHAR} flying playfully yet terrified sideways above suburban rooftops and treetops like a human slingshot trajectory",
            "Sparkling blue swimming pool water peeling out into giant floating translucent water spheres hovering high above coastal beach houses",
            "Planet Earth in space with thin pale blue atmospheric air layers drifting gently outward into dark starry cosmos",
            f"{HERO_CHAR} floating beside snowy mountain peaks holding his ears as delicate puffy clouds rise rapidly higher above",
            "Cross-section cartoon landscape of smoking red volcano mountain peak trembling with bright orange glowing magma rising up from deep underground",
            "Planet Earth in deep space waving goodbye as the white Moon drifts slowly off a dotted circular orbital path into distant stars",
            f"{HERO_CHAR} dropping downward through the air toward a trampoline in a grassy backyard with panicked wide cartoon eyes",
            "Massive dramatic ocean splash crashing down onto a coastal boardwalk harbor beside swaying palm trees and dramatic clouds",
            "Golden sunny solar system diagram showing Earth tilted slightly along a new dotted oval path around a cheerful glowing Sun",
            f"{HERO_CHAR} standing safely planted on green meadow grass hugging the ground cheerfully beneath calm blue clouds and warm sunshine",
            f"{HERO_CHAR} smiling on a sunny hilltop watching an apple sit peacefully on grass below a faint glowing blue Earth in daytime sky",
        ],
    },
    "What if you never slept again?": {
        "thumb": f"{HERO_CHAR} with huge tired dark circles under red eyes holding three tall mugs of steaming coffee in front of a midnight ticking alarm clock",
        "scenes": [
            f"{HERO_CHAR} sitting wide-eyed on his bed at midnight staring at a glowing bedroom clock while a pink cartoon brain hovers worried beside him",
            f"{HERO_CHAR} slumped over a sunny kitchen table holding an oversized white coffee mug with heavy half-closed eyelids",
            f"{HERO_CHAR} sitting on a bright bus nodding off unexpectedly mid-blink with floating tiny cartoon Zzz symbols drifting above his head",
            f"{HERO_CHAR} staring blankly past a talking friend in a bright cafe while funny faded thought clouds float above his head",
            f"{HERO_CHAR} walking nervously down a dimly lit blue twilight sidewalk as cute harmless shadowy bush shapes look spooky beside him",
            f"Inside a colorful clean cartoon head silhouette showing a glowing pink brain firing playful bright yellow lightning sparks across neurons",
            "Cartoon man sitting at an old 1960s lab desk beside a wall calendar reading eleven days and a friendly scientist with clipboard",
            f"{HERO_CHAR} curled up fast asleep in a cozy blue bed smiling peacefully under a warm blanket with floating Zzz clouds",
            "Friendly pink cartoon heart and tiny shield glowing warmly inside a simple clean medical diagram with low battery bar",
            "Clean pastel bedroom illustration showing an alarm clock at 3 AM while soft moonbeams shine peacefully through a window",
            "Clean cutaway cartoon brain being gently rinsed sparkling clean by soft glowing blue water wave bubbles at night",
            f"{HERO_CHAR} jumping out of a cozy sunlit bed refreshed and waving happily beside a calm morning window",
        ],
    },
}

_BANNED_VISUAL_RE = re.compile(r"\b(abstract|vortex|swirl|swirling|chaotic|chaos|glitch|matrix|fractal|Kaleidoscope)\b", re.IGNORECASE)


_HERO_MENTION_RE = re.compile(
    r"\b(guy|boy|young man|man|hero|cartoon character|hoodie|his hand|wakes up|shivers|watches|stands|pointing)\b",
    re.IGNORECASE,
)
_HERO_SUBJECT_RE = re.compile(
    r"\b(?:a |the |same |our )?(?:cute |18yo )?(?:2d )?(?:cel-shaded )?(?:cartoon |anime )?"
    r"(?:young )?(?:guy|boy|man|person|hero)\b"
    r"(?:\s+with\s+(?:messy\s+)?(?:spiky\s+)?(?:dark|black)\s+hair)?"
    r"(?:\s+(?:in|wearing)\s+(?:a |an |the |his )?(?:plain |bright )?orange(?:\s+pullover)?\s+hoodie(?:\s+sleeve)?)?",
    re.IGNORECASE,
)
_HOODIE_TRAIL_RE = re.compile(
    r"\b(?:in|wearing)\s+(?:a|an|the|his)\s+(?:plain\s+|bright\s+)?orange(?:\s+pullover)?\s+hoodie(?:\s+sleeve)?\b",
    re.IGNORECASE,
)


def compile_sdxl_prompt(raw_visual, topic="", narration=""):
    txt = (raw_visual or "").strip()
    if not txt:
        clean_nar = re.sub(r"[^a-zA-Z0-9 ,'-]", " ", narration or topic or "science world")
        txt = f"{HERO_CHAR} reacting to {clean_nar.strip()}"
    txt = _BANNED_VISUAL_RE.sub("clear", txt)
    if _HERO_MENTION_RE.search(txt):
        txt = re.sub(re.escape(HERO_CHAR), "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"^(?:close\s+up\s+of|detailed\s+2d\s+view\s+of)\s+", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\b(?:the\s+|our\s+)?(?:guy|boy|man|hero)'s\b", "his", txt, flags=re.IGNORECASE)
        txt = _HERO_SUBJECT_RE.sub("he", txt)
        txt = _HOODIE_TRAIL_RE.sub("", txt)
        txt = re.sub(r"^(?:and\s+)?(?:he|him)\b[,\s]*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\b(?:with|as)\s+he\b", "while he", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s+,", ",", re.sub(r"\s+", " ", txt)).strip(" ,.")
        action_tail = " ".join(txt.split()[:22]).strip(" ,.")
        body = f"{HERO_CHAR}, {action_tail}" if action_tail else HERO_CHAR
    else:
        body = " ".join(txt.split()[:30])
    body = re.sub(r"\s+", " ", body).strip(" ,.")
    return f"2D anime cartoon illustration of {body}, {ART_STYLE_SHORT}"


def normalize_thumb_headline(raw_th, topic="", title=""):
    if isinstance(raw_th, str):
        parts = [p.strip() for p in re.split(r"[\n|/]+", raw_th) if p.strip()]
        if len(parts) < 2:
            ws = raw_th.strip().split()
            if len(ws) >= 3:
                parts = [ws[0], " ".join(ws[1:-1]), ws[-1]]
            else:
                parts = []
        raw_th = parts
    if isinstance(raw_th, list):
        clean = [str(x).upper().strip() for x in raw_th if str(x).strip()]
        if len(clean) >= 2 and all(len(x) <= 20 for x in clean[:3]) and sum(len(x) for x in clean[:3]) >= 6:
            return clean[:3]
    words_t = [w.strip("?!.,") for w in (topic or title or "WHAT IF THIS").split() if w.strip("?!.,")]
    if len(words_t) >= 5:
        mid = max(2, len(words_t) // 2)
        return [" ".join(words_t[:2]).upper(), " ".join(words_t[2:mid + 1]).upper(), (" ".join(words_t[mid + 1:]) + "?").upper()]
    return ["WHAT IF...", (words_t[-1] if words_t else "THIS").upper(), "HAPPENED?"]


def _as_list(val):
    if isinstance(val, list):
        return val
    if isinstance(val, dict):
        return [val]
    return []


def sanitize_script(data, topic):
    if not isinstance(data, dict):
        data = {}
    raw_scenes = [dict(s) for s in _as_list(data.get("scenes")) if isinstance(s, dict)][:18]
    if not raw_scenes:
        fallback_topic = next(iter(BUILTIN_SCRIPTS))
        raw_scenes = json.loads(json.dumps(BUILTIN_SCRIPTS[fallback_topic]["scenes"]))[:18]
    scenes = raw_scenes
    bv = BUILTIN_VISUAL_PROMPTS.get(topic)
    if not isinstance(data.get("title"), str) or not data.get("title", "").strip():
        data["title"] = str(data.get("title") or topic).strip() or topic
    data["thumb_headline"] = normalize_thumb_headline(data.get("thumb_headline"), topic, data.get("title", ""))
    raw_tp = data.get("thumb_prompt")
    if isinstance(raw_tp, str):
        data["thumb_prompt"] = raw_tp.strip()
    else:
        data["thumb_prompt"] = ""
    if not data.get("thumb_prompt"):
        data["thumb_prompt"] = (bv["thumb"] if bv else f"{HERO_CHAR} looking shocked reacting dramatically to {topic.rstrip('?!')}, clear open space at top and bottom")
    elif "orange hoodie" not in data["thumb_prompt"].lower():
        data["thumb_prompt"] = f"{HERO_CHAR}, {data['thumb_prompt']}"
    data["thumb_sdxl_prompt"] = compile_sdxl_prompt(data["thumb_prompt"], topic)
    data["art_style"] = ART_STYLE_SHORT
    data["neg_prompt"] = NEG_PROMPT_SDXL
    for idx, s in enumerate(scenes):
        if s.get("narration") is not None:
            s["narration"] = normalize_tts_text(str(s["narration"]))
        else:
            s["narration"] = ""
        raw_vp = s.get("visual_prompt")
        s_vp = raw_vp.strip() if isinstance(raw_vp, str) else ""
        if bv and not s_vp:
            b_scenes = bv["scenes"]
            s_vp = b_scenes[min(idx, len(b_scenes) - 1)]
        s["visual_prompt"] = s_vp
        s["sdxl_prompt"] = compile_sdxl_prompt(s["visual_prompt"], topic, s.get("narration", ""))
        if s.get("bg") not in ALLOWED_BGS:
            s["bg"] = "sky_grass"
        # Eliminate repetitive dot particles permanently in V2
        s["particles"] = None
        cam = s.get("camera")
        prev_cam = scenes[idx - 1].get("camera") if idx > 0 else None
        if cam not in CAMERA_MODES or cam == prev_cam:
            offset = (idx * 3 + (1 if cam == prev_cam else 0)) % len(CAMERA_MODES)
            cand_cam = CAMERA_MODES[offset]
            if cand_cam == prev_cam:
                cand_cam = CAMERA_MODES[(offset + 1) % len(CAMERA_MODES)]
            cam = cand_cam
        s["camera"] = cam
        if idx == 0:
            s["role"] = "hook"
        elif idx == 1:
            s["role"] = "tether"
        elif idx == len(scenes) - 1:
            s["role"] = "loop"
        elif s.get("role") not in ("hook", "tether", "escalate", "boom", "turn", "loop"):
            s["role"] = "boom" if s.get("sfx") == "boom" else ("turn" if idx >= len(scenes) - 3 else "escalate")
        used_pos = set()
        clean_props = []
        for p in _as_list(s.get("props"))[:4]:
            if not isinstance(p, dict):
                continue
            pt = PROP_ALIASES.get(p.get("type", "mascot"), p.get("type", "mascot"))
            if pt not in ALLOWED_PROPS:
                continue
            p["type"] = pt
            pos = p.get("pos", "center")
            if pos in used_pos and pt != "loop_arrow":
                for alt in ["left", "right", "top_left", "top_right", "center", "top_mid", "bottom"]:
                    if alt not in used_pos:
                        pos = alt
                        break
            used_pos.add(pos)
            p["pos"] = pos
            if p.get("mood") not in ALLOWED_MOODS:
                p["mood"] = "happy"
            if p.get("motion") not in ALLOWED_MOTIONS:
                p["motion"] = "bob"
            if len(clean_props) < 2:
                p["enter_word"] = None
            clean_props.append(p)
        if idx == 0 and not any(p["type"] == "mascot" for p in clean_props):
            clean_props.insert(0, {"type": "mascot", "pos": "left", "mood": "shocked", "motion": "bob", "enter_word": None})
            clean_props = clean_props[:4]
        if not clean_props:
            clean_props = [{"type": "mascot", "pos": "center", "mood": "happy", "motion": "bob", "enter_word": None}]
        s["props"] = clean_props
        raw_pills = [pl for pl in _as_list(s.get("pills")) if isinstance(pl, dict) and pl.get("text")]
        s["pills"] = [] if idx in (0, 1) else raw_pills[:1]
        if idx in (0, 1) or not isinstance(s.get("meter"), dict):
            s["meter"] = None
    data["scenes"] = scenes
    data["topic"] = topic
    data["aspect"] = ASPECT
    data["out_dir"] = OUT_DIR
    return data


def get_secret_optional(name):
    val = os.environ.get(name)
    if val:
        return val.strip()
    try:
        from kaggle_secrets import UserSecretsClient
        val = UserSecretsClient().get_secret(name)
        return val.strip() if val else None
    except Exception:
        return None


def try_groq(api_key):
    from groq import Groq
    client = Groq(api_key=api_key)
    for m in ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"]:
        try:
            resp = client.chat.completions.create(
                model=m,
                messages=[{"role": "system", "content": SYSTEM_MSG}, {"role": "user", "content": build_user_prompt(TOPIC)}],
                temperature=0.75, max_tokens=8192, response_format={"type": "json_object"},
            )
            return json.loads(resp.choices[0].message.content.strip()), f"groq/{m}"
        except Exception as e:
            print(f"  Groq {m} skipped: {str(e)[:110]}")
    return None, None


def try_gemini(api_key):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=api_key)
    for m in ["gemini-2.5-flash", "gemini-2.5-flash-lite"]:
        try:
            resp = client.models.generate_content(
                model=m,
                contents=f"{SYSTEM_MSG}\n\n{build_user_prompt(TOPIC)}",
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.75),
            )
            raw = resp.text.strip().removeprefix("```json").removesuffix("```").strip()
            return json.loads(raw), f"gemini/{m}"
        except Exception as e:
            print(f"  Gemini {m} skipped: {str(e)[:110]}")
    return None, None


if __name__ == "__main__":
    print(f"Topic  : {TOPIC}\nAspect : {ASPECT}")
    script_data, used_model = None, None
    if TOPIC in BUILTIN_SCRIPTS:
        script_data = json.loads(json.dumps(BUILTIN_SCRIPTS[TOPIC]))
        used_model = "studio-choreographed"
    else:
        gk = get_secret_optional("GROQ_API_KEY")
        if gk:
            script_data, used_model = try_groq(gk)
        if not script_data:
            gemk = get_secret_optional("GEMINI_API_KEY")
            if gemk:
                script_data, used_model = try_gemini(gemk)

    if not script_data:
        fallback_topic = next(iter(BUILTIN_SCRIPTS))
        script_data = json.loads(json.dumps(BUILTIN_SCRIPTS[fallback_topic]))
        TOPIC = fallback_topic
        used_model = "studio-fallback"

    script_data = sanitize_script(script_data, TOPIC)
    with open(f"{WORK_DIR}/script.json", "w") as f:
        json.dump(script_data, f, indent=2)
    print(f"Script ready ({used_model}) | Title: {script_data['title']} | Scenes: {len(script_data['scenes'])}")
