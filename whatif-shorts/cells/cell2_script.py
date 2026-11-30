import gc, json, os, re, shutil, time

# ================================================================
#  CONFIG — Pick Topic & Format
# ================================================================
TOPIC = "What if Earth stopped spinning for five seconds?"
ASPECT = "9:16"   # "9:16" (1080x1920 Shorts/Reels) or "16:9" (1920x1080)
# ================================================================

WORK_DIR = "/tmp/video_work"
OUT_DIR = "/kaggle/working" if os.path.exists("/kaggle/working") else os.path.abspath("output")
os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)
USED_TOPICS_FILE = os.path.join(OUT_DIR, "used_topics.json")

CURATED_TOPICS = [
    "What if Earth stopped spinning for five seconds?",
    "What if you never slept again?",
    "What if oxygen doubled on Earth for one day?",
    "What if you fell into a black hole?",
    "How does the water cycle actually work?",
    "What if you stopped drinking water for seven days?",
    "What if gravity suddenly vanished for ten seconds?",
    "What if you swallowed a powerful magnet?",
]

if TOPIC.strip().upper() == "AUTO":
    used = []
    if os.path.exists(USED_TOPICS_FILE):
        with open(USED_TOPICS_FILE) as f:
            used = json.load(f)
    rem = [t for t in CURATED_TOPICS if t not in used]
    TOPIC = rem[0] if rem else CURATED_TOPICS[len(used) % len(CURATED_TOPICS)]
    used.append(TOPIC)
    with open(USED_TOPICS_FILE, "w") as f:
        json.dump(used, f, indent=2)

print(f"Topic  : {TOPIC}")
print(f"Aspect : {ASPECT}")

ALLOWED_BGS = {
    "sky_sand", "sky_grass", "sky_ocean", "soil_layers",
    "night_city", "space_void", "body_interior", "lab_clean",
}
ALLOWED_PROPS = {
    "mascot", "sun", "earth", "moon", "black_hole", "cloud",
    "mountain", "trees", "water_pool", "wavy_rise", "tsunami_wave", "house",
    "brain", "heart", "lungs", "eye", "clock", "coffee",
    "magnet", "rocket", "volcano", "fire", "ice", "shield", "lightning", "atom",
    "bacteria", "loop_arrow", "arrow_flow",
}
ALLOWED_MOODS = {"happy", "shocked", "worried", "tired", "shiver", "sleeping", "angry", "storm", "dizzy"}
ALLOWED_MOTIONS = {"bob", "shake", "float", "rotate", "pulse", "fly_right", "tilt", "none"}

SYSTEM_MSG = (
    "You are a viral 2D cartoon explainer director (like Knowledge Toon and Kurzgesagt-lite). "
    "You write crystal-clear, logical, scientifically accurate scripts where EVERY visual prop and pill label "
    "directly illustrates the exact words being spoken at that moment. "
    "Write numbers as plain English words for text-to-speech (e.g., 'five seconds', 'one thousand miles per hour')."
)

USER_MSG = f"""Create a 50-to-56 second animated 2D explainer video script on: {TOPIC!r}

STYLE RULES:
- Exactly 8 or 9 purposeful scenes (each 1-2 tight punchy sentences, 12-18 words per scene).
- Scene 1 hooks immediately with zero intro ("Imagine if...", "If Earth...", "Right now...").
- Each scene progresses logically step-by-step and makes complete sense.
- Final scene wraps cleanly or loops back to Scene 1.

CHOREOGRAPHY SCHEMA (ONLY use these exact names):
- bg: one of {sorted(ALLOWED_BGS)}
- header_badge: short uppercase milestone badge e.g. "SECOND 1", "DAY 3", "96% OCEAN", or null
- props: list of 2 to 4 minimal visual elements from {sorted(ALLOWED_PROPS)}, each with:
    type, pos ("left" | "center" | "right" | "top_left" | "top_right" | "bottom"),
    mood ("happy" | "shocked" | "worried" | "tired" | "shiver" | "angry" | "storm" | "dizzy"),
    motion ("bob" | "shake" | "float" | "rotate" | "pulse" | "fly_right" | "tilt" | "none"),
    enter_word (single spoken lowercase word in narration when it pops in, or null for start of scene),
    extra (optional string e.g. "rain", "snow", "snowmelt", "steam", "right", "down", "up", "flatline")
- pills: 1 or 2 crisp short pill callouts (1-2 uppercase words like "1,000 MPH", "EVAPORATE", "NO SPIN"):
    text, color ("white" | "yellow" | "red" | "blue"), pos ("top_left" | "top_right" | "upper_mid"), enter_word
- meter: optional animated bar {{"label": "SPEED", "from": 0, "to": 100, "suffix": "%", "enter_word": "..."}} or null
- sfx: "boom" | "chime" | "whoosh" | null

Return ONLY valid JSON:
{{
  "title": "Short Viral Title under 55 chars",
  "description": "2 short lines + 5 hashtags",
  "scenes": [ ... ]
}}"""

# ================================================================
# STUDIO-CHOREOGRAPHED FLAGSHIP SCRIPTS
# Every prop, pill, animation, and sound is synchronized to the exact spoken word!
# ================================================================
BUILTIN_SCRIPTS = {
    "What if Earth stopped spinning for five seconds?": {
        "title": "What If Earth Stopped Spinning for 5 Seconds?",
        "description": "Stopping Earth for just five seconds triggers instant supersonic chaos. Watch the science step by step.\n#whatif #science #earth #physics #shorts",
        "scenes": [
            {
                "narration": "If Earth suddenly stopped spinning for five seconds, everything not bolted down would instantly fly east.",
                "bg": "sky_grass",
                "header_badge": "SECOND 1",
                "sfx": "boom",
                "props": [
                    {"type": "earth", "pos": "top_left", "mood": "shocked", "motion": "shake", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "shocked", "motion": "fly_right", "enter_word": None},
                    {"type": "house", "pos": "right", "motion": "tilt", "enter_word": None},
                    {"type": "arrow_flow", "pos": "top_mid", "extra": "right", "enter_word": "fly"},
                ],
                "pills": [
                    {"text": "NO SPIN", "color": "red", "pos": "top_left", "enter_word": "stopped"},
                    {"text": "FLY EAST", "color": "yellow", "pos": "top_right", "enter_word": "fly"},
                ],
                "meter": None,
            },
            {
                "narration": "Right now, our planet spins at one thousand miles per hour, carrying the air and oceans with it.",
                "bg": "space_void",
                "header_badge": "1,000 MPH",
                "sfx": "chime",
                "props": [
                    {"type": "loop_arrow", "pos": "center", "extra": "", "motion": "rotate", "enter_word": None},
                    {"type": "earth", "pos": "center", "mood": "happy", "motion": "rotate", "enter_word": None},
                ],
                "pills": [
                    {"text": "1,000 MPH", "color": "yellow", "pos": "top_left", "enter_word": "thousand"},
                    {"text": "AIR + OCEANS", "color": "blue", "pos": "top_right", "enter_word": "oceans"},
                ],
                "meter": {"label": "EQUATOR SPEED", "from": 0, "to": 1000, "suffix": " MPH", "enter_word": "spins"},
            },
            {
                "narration": "When the crust brakes, the atmosphere keeps racing, unleashing supersonic winds stronger than any atomic blast.",
                "bg": "sky_sand",
                "header_badge": "SECOND 2",
                "sfx": "whoosh",
                "props": [
                    {"type": "cloud", "pos": "top_left", "mood": "storm", "motion": "shake", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "worried", "motion": "fly_right", "enter_word": None},
                    {"type": "trees", "pos": "right", "motion": "tilt", "enter_word": None},
                    {"type": "arrow_flow", "pos": "top_right", "extra": "right", "enter_word": "racing"},
                ],
                "pills": [
                    {"text": "SUPERSONIC WIND", "color": "red", "pos": "top_left", "enter_word": "supersonic"},
                    {"text": "NO BRAKES", "color": "white", "pos": "top_right", "enter_word": "brakes"},
                ],
                "meter": None,
            },
            {
                "narration": "Next, all the oceans surge inland in giant wall-like tsunamis, swallowing coastal cities within seconds.",
                "bg": "sky_sand",
                "header_badge": "SECOND 3",
                "sfx": "chime",
                "props": [
                    {"type": "tsunami_wave", "pos": "left", "motion": "pulse", "enter_word": None},
                    {"type": "house", "pos": "right", "motion": "shake", "enter_word": None},
                    {"type": "arrow_flow", "pos": "top_mid", "extra": "right", "enter_word": "surge"},
                ],
                "pills": [
                    {"text": "MEGA TSUNAMI", "color": "red", "pos": "top_left", "enter_word": "tsunamis"},
                    {"text": "COASTS FLOODED", "color": "yellow", "pos": "top_right", "enter_word": "cities"},
                ],
                "meter": {"label": "WAVE HEIGHT", "from": 10, "to": 100, "suffix": "%", "enter_word": "surge"},
            },
            {
                "narration": "Because Earth loses its rotational bulge, ocean water rushes straight toward the north and south poles.",
                "bg": "space_void",
                "header_badge": "SECOND 4",
                "sfx": "whoosh",
                "props": [
                    {"type": "earth", "pos": "center", "mood": "dizzy", "motion": "shake", "enter_word": None},
                    {"type": "arrow_flow", "pos": "top_mid", "extra": "up", "enter_word": "north"},
                    {"type": "arrow_flow", "pos": "bottom", "extra": "down", "enter_word": "south"},
                ],
                "pills": [
                    {"text": "POLES FLOOD", "color": "blue", "pos": "top_left", "enter_word": "poles"},
                    {"text": "NO BULGE", "color": "white", "pos": "top_right", "enter_word": "bulge"},
                ],
                "meter": None,
            },
            {
                "narration": "Even Earth's molten iron core slows down, briefly weakening our magnetic shield against deadly solar radiation.",
                "bg": "space_void",
                "header_badge": "SECOND 5",
                "sfx": "chime",
                "props": [
                    {"type": "sun", "pos": "left", "mood": "angry", "motion": "pulse", "enter_word": None},
                    {"type": "earth", "pos": "right", "mood": "worried", "motion": "shake", "enter_word": None},
                    {"type": "arrow_flow", "pos": "center", "extra": "right", "enter_word": "solar"},
                ],
                "pills": [
                    {"text": "SHIELD DOWN", "color": "red", "pos": "top_left", "enter_word": "weakening"},
                    {"text": "SOLAR RAYS", "color": "yellow", "pos": "top_right", "enter_word": "solar"},
                ],
                "meter": {"label": "MAGNETIC SHIELD", "from": 100, "to": 12, "suffix": "%", "enter_word": "weakening"},
            },
            {
                "narration": "Then five seconds later, Earth snaps back to full speed, slamming the rushing air and water in reverse.",
                "bg": "sky_sand",
                "header_badge": "RESTART!",
                "sfx": "boom",
                "props": [
                    {"type": "clock", "pos": "top_left", "motion": "rotate", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "dizzy", "motion": "shake", "enter_word": None},
                    {"type": "loop_arrow", "pos": "right", "extra": "REVERSE", "motion": "rotate", "enter_word": None},
                ],
                "pills": [
                    {"text": "SECOND WHIPLASH", "color": "red", "pos": "top_left", "enter_word": "snaps"},
                    {"text": "REVERSE SLAM", "color": "yellow", "pos": "top_right", "enter_word": "reverse"},
                ],
                "meter": None,
            },
            {
                "narration": "Thankfully, only a planet-sized collision could stop Earth's spin, keeping our invisible speed safe every single day.",
                "bg": "sky_grass",
                "header_badge": "SAFE SPIN",
                "sfx": "chime",
                "props": [
                    {"type": "sun", "pos": "top_left", "mood": "happy", "motion": "rotate", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "happy", "motion": "bob", "enter_word": None},
                    {"type": "earth", "pos": "top_right", "mood": "happy", "motion": "rotate", "enter_word": None},
                    {"type": "trees", "pos": "right", "motion": "bob", "enter_word": None},
                ],
                "pills": [
                    {"text": "STEADY 1,000 MPH", "color": "yellow", "pos": "top_left", "enter_word": "speed"},
                    {"text": "SAFE EVERY DAY", "color": "white", "pos": "top_right", "enter_word": "safe"},
                ],
                "meter": None,
            },
        ],
    },
    "What if you never slept again?": {
        "title": "What If You Stopped Sleeping Forever?",
        "description": "Every hour awake pushes your brain and heart closer to shutdown. Here is the exact timeline.\n#whatif #sleep #science #brain #shorts",
        "scenes": [
            {
                "narration": "If you never slept again, your own brain would slowly start eating itself within days.",
                "bg": "night_city",
                "header_badge": "HOUR 1",
                "sfx": "boom",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "shocked", "motion": "bob", "enter_word": None},
                    {"type": "brain", "pos": "right", "motion": "pulse", "enter_word": "brain"},
                ],
                "pills": [
                    {"text": "NO SLEEP", "color": "red", "pos": "top_left", "enter_word": "never"},
                    {"text": "BRAIN ALERT", "color": "yellow", "pos": "top_right", "enter_word": "brain"},
                ],
                "meter": None,
            },
            {
                "narration": "On day one, adrenaline and coffee trick you into feeling strangely awake and energized.",
                "bg": "lab_clean",
                "header_badge": "DAY 1",
                "sfx": "chime",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "happy", "motion": "bob", "enter_word": None},
                    {"type": "coffee", "pos": "right", "motion": "float", "enter_word": "coffee"},
                ],
                "pills": [
                    {"text": "ADRENALINE SPIKE", "color": "yellow", "pos": "top_left", "enter_word": "adrenaline"},
                    {"text": "FAKE ENERGY", "color": "white", "pos": "top_right", "enter_word": "energized"},
                ],
                "meter": {"label": "ENERGY ILLUSION", "from": 40, "to": 95, "suffix": "%", "enter_word": "energized"},
            },
            {
                "narration": "By day two, toxic waste proteins build up because your brain only washes itself during deep sleep.",
                "bg": "body_interior",
                "header_badge": "DAY 2",
                "sfx": "whoosh",
                "props": [
                    {"type": "brain", "pos": "center", "motion": "shake", "enter_word": None},
                    {"type": "bacteria", "pos": "right", "motion": "float", "enter_word": "toxic"},
                ],
                "pills": [
                    {"text": "TOXIC BUILDUP", "color": "red", "pos": "top_left", "enter_word": "toxic"},
                    {"text": "NO CLEANUP", "color": "white", "pos": "top_right", "enter_word": "washes"},
                ],
                "meter": {"label": "BRAIN TOXINS", "from": 15, "to": 75, "suffix": "%", "enter_word": "toxic"},
            },
            {
                "narration": "On day three, your eyes glaze into microsleeps, and your mind projects creepy shadows in empty corners.",
                "bg": "night_city",
                "header_badge": "DAY 3",
                "sfx": "chime",
                "props": [
                    {"type": "eye", "pos": "top_left", "motion": "pulse", "enter_word": "eyes"},
                    {"type": "mascot", "pos": "center", "mood": "worried", "motion": "shake", "enter_word": "shadows"},
                ],
                "pills": [
                    {"text": "MICROSLEEPS", "color": "blue", "pos": "top_left", "enter_word": "microsleeps"},
                    {"text": "HALLUCINATIONS", "color": "red", "pos": "top_right", "enter_word": "shadows"},
                ],
                "meter": None,
            },
            {
                "narration": "At day five, freezing shivers hit your muscles while your lungs struggle to keep a steady rhythm.",
                "bg": "sky_sand",
                "header_badge": "DAY 5",
                "sfx": "chime",
                "props": [
                    {"type": "mascot", "pos": "left", "mood": "shiver", "motion": "shake", "enter_word": "shivers"},
                    {"type": "lungs", "pos": "right", "motion": "pulse", "enter_word": "lungs"},
                ],
                "pills": [
                    {"text": "TEMP CRASH", "color": "blue", "pos": "top_left", "enter_word": "freezing"},
                    {"text": "MUSCLE TREMORS", "color": "yellow", "pos": "top_right", "enter_word": "muscles"},
                ],
                "meter": None,
            },
            {
                "narration": "By day seven, starving cleanup cells begin digesting healthy brain connections, breaking down memory and speech.",
                "bg": "body_interior",
                "header_badge": "DAY 7",
                "sfx": "chime",
                "props": [
                    {"type": "brain", "pos": "center", "motion": "shake", "enter_word": None},
                    {"type": "mascot", "pos": "left", "mood": "tired", "motion": "bob", "enter_word": "memory"},
                ],
                "pills": [
                    {"text": "SYNAPSE LOSS", "color": "red", "pos": "top_left", "enter_word": "digesting"},
                    {"text": "MEMORY FAIL", "color": "yellow", "pos": "top_right", "enter_word": "memory"},
                ],
                "meter": {"label": "MEMORY POWER", "from": 70, "to": 15, "suffix": "%", "enter_word": "memory"},
            },
            {
                "narration": "Around day eleven, your heart pounds erratically until severe exhaustion stops your body for good.",
                "bg": "body_interior",
                "header_badge": "DAY 11",
                "sfx": "boom",
                "props": [
                    {"type": "heart", "pos": "center", "motion": "pulse", "extra": "fast", "enter_word": "heart"},
                    {"type": "clock", "pos": "right", "motion": "rotate", "enter_word": "eleven"},
                ],
                "pills": [
                    {"text": "HEART OVERLOAD", "color": "red", "pos": "top_left", "enter_word": "heart"},
                    {"text": "SYSTEM SHUTDOWN", "color": "red", "pos": "top_right", "enter_word": "stops"},
                ],
                "meter": None,
            },
            {
                "narration": "That is why every night of deep sleep literally resets the survival clock keeping you alive.",
                "bg": "night_city",
                "header_badge": "SLEEP RESETS",
                "sfx": "chime",
                "props": [
                    {"type": "moon", "pos": "top_left", "motion": "float", "enter_word": "night"},
                    {"type": "mascot", "pos": "left", "mood": "sleeping", "motion": "bob", "enter_word": "sleep"},
                    {"type": "loop_arrow", "pos": "right", "extra": "RESET", "motion": "rotate", "enter_word": "resets"},
                ],
                "pills": [
                    {"text": "BRAIN WASHED", "color": "blue", "pos": "top_left", "enter_word": "resets"},
                    {"text": "CLOCK RESET", "color": "yellow", "pos": "top_right", "enter_word": "clock"},
                ],
                "meter": None,
            },
        ],
    },
    "How does the water cycle actually work?": {
        "title": "How Does The Water Cycle Actually Work?",
        "description": "From boiling oceans to underground aquifers, see how Earth recycles every drop in one endless loop.\n#watercycle #science #explained #animation #shorts",
        "scenes": [
            {
                "narration": "How does the water cycle work? It is one giant loop powered by the sun and gravity.",
                "bg": "sky_sand",
                "header_badge": "WATER CYCLE",
                "sfx": "chime",
                "props": [
                    {"type": "sun", "pos": "top_left", "mood": "happy", "motion": "rotate", "enter_word": "sun"},
                    {"type": "mascot", "pos": "left", "mood": "happy", "motion": "bob", "enter_word": None},
                    {"type": "loop_arrow", "pos": "center", "extra": "A LOOP", "motion": "rotate", "enter_word": "loop"},
                    {"type": "water_pool", "pos": "bottom", "motion": "bob", "enter_word": "water"},
                ],
                "pills": [
                    {"text": "WATER", "color": "white", "pos": "top_right", "enter_word": "water"},
                    {"text": "SUN + GRAVITY", "color": "yellow", "pos": "top_left", "enter_word": "sun"},
                ],
                "meter": None,
            },
            {
                "narration": "Oceans hold ninety six percent of Earth's water, and the sun heats it up to evaporate into vapor.",
                "bg": "sky_sand",
                "header_badge": "EVAPORATION",
                "sfx": "chime",
                "props": [
                    {"type": "sun", "pos": "top_left", "mood": "happy", "motion": "rotate", "enter_word": "sun"},
                    {"type": "water_pool", "pos": "bottom", "motion": "bob", "enter_word": None},
                    {"type": "wavy_rise", "pos": "center", "extra": "steam", "enter_word": "evaporate"},
                ],
                "pills": [
                    {"text": "OCEAN 96%", "color": "white", "pos": "top_left", "enter_word": "oceans"},
                    {"text": "EVAPORATE", "color": "red", "pos": "top_right", "enter_word": "evaporate"},
                ],
                "meter": {"label": "OCEAN WATER", "from": 0, "to": 96, "suffix": "%", "enter_word": "ninety"},
            },
            {
                "narration": "Trees and plants also breathe invisible moisture up into the sky through a process called evapotranspiration.",
                "bg": "sky_grass",
                "header_badge": "PLANTS",
                "sfx": "whoosh",
                "props": [
                    {"type": "trees", "pos": "center", "extra": "steam", "motion": "bob", "enter_word": None},
                    {"type": "wavy_rise", "pos": "center", "extra": "steam", "enter_word": "sky"},
                ],
                "pills": [
                    {"text": "PLANTS", "color": "white", "pos": "top_left", "enter_word": "plants"},
                    {"text": "EVAPOTRANSPIRATION", "color": "yellow", "pos": "top_right", "enter_word": "evapotranspiration"},
                ],
                "meter": None,
            },
            {
                "narration": "High in the cold air, that vapor cools into fluffy clouds until heavy drops fall back down as rain.",
                "bg": "sky_sand",
                "header_badge": "CONDENSATION",
                "sfx": "chime",
                "props": [
                    {"type": "cloud", "pos": "center", "mood": "storm", "extra": "rain", "motion": "float", "enter_word": None},
                    {"type": "arrow_flow", "pos": "top_right", "extra": "down", "enter_word": "rain"},
                ],
                "pills": [
                    {"text": "CLOUDS COOL", "color": "blue", "pos": "top_left", "enter_word": "cools"},
                    {"text": "PRECIPITATION", "color": "yellow", "pos": "top_right", "enter_word": "rain"},
                ],
                "meter": None,
            },
            {
                "narration": "On tall peaks, winter snow waits as snowpack, then melts into streams that race downhill toward the sea.",
                "bg": "sky_grass",
                "header_badge": "RUNOFF",
                "sfx": "chime",
                "props": [
                    {"type": "mountain", "pos": "center", "extra": "snowmelt", "motion": "none", "enter_word": None},
                    {"type": "cloud", "pos": "top_left", "mood": "happy", "extra": "snow", "motion": "float", "enter_word": "snow"},
                    {"type": "water_pool", "pos": "right", "motion": "bob", "enter_word": "sea"},
                ],
                "pills": [
                    {"text": "MELTS", "color": "blue", "pos": "top_left", "enter_word": "melts"},
                    {"text": "SNOWMELT RUNOFF", "color": "white", "pos": "top_right", "enter_word": "downhill"},
                ],
                "meter": None,
            },
            {
                "narration": "Some rain soaks deep underground into hidden aquifers, where gravity pulls it slowly back to the ocean.",
                "bg": "soil_layers",
                "header_badge": "GROUNDWATER",
                "sfx": "whoosh",
                "props": [
                    {"type": "arrow_flow", "pos": "top_left", "extra": "down", "enter_word": "gravity"},
                    {"type": "water_pool", "pos": "right", "motion": "bob", "enter_word": "ocean"},
                ],
                "pills": [
                    {"text": "SOAKS IN", "color": "white", "pos": "top_left", "enter_word": "soaks"},
                    {"text": "AQUIFERS", "color": "yellow", "pos": "top_right", "enter_word": "aquifers"},
                ],
                "meter": None,
            },
            {
                "narration": "And the very moment it hits the water, the sun warms it again and the whole loop starts over.",
                "bg": "sky_sand",
                "header_badge": "REPEAT",
                "sfx": "chime",
                "props": [
                    {"type": "sun", "pos": "top_left", "mood": "happy", "motion": "rotate", "enter_word": "sun"},
                    {"type": "mascot", "pos": "left", "mood": "happy", "motion": "bob", "enter_word": None},
                    {"type": "loop_arrow", "pos": "center", "extra": "STARTS OVER", "motion": "rotate", "enter_word": "loop"},
                    {"type": "cloud", "pos": "top_right", "mood": "happy", "extra": "rain", "motion": "float", "enter_word": None},
                    {"type": "water_pool", "pos": "bottom", "motion": "bob", "enter_word": "water"},
                ],
                "pills": [
                    {"text": "ENDLESS CYCLE", "color": "yellow", "pos": "top_right", "enter_word": "over"},
                ],
                "meter": None,
            },
        ],
    },
}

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
                messages=[{"role": "system", "content": SYSTEM_MSG}, {"role": "user", "content": USER_MSG}],
                temperature=0.75,
                max_tokens=4096,
                response_format={"type": "json_object"},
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
                contents=f"{SYSTEM_MSG}\n\n{USER_MSG}",
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.75),
            )
            raw = resp.text.strip().removeprefix("```json").removesuffix("```").strip()
            return json.loads(raw), f"gemini/{m}"
        except Exception as e:
            print(f"  Gemini {m} skipped: {str(e)[:110]}")
    return None, None

def try_local_qwen():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    qwen_id = "Qwen/Qwen2.5-3B-Instruct"
    print(f"Running local {qwen_id} on GPU for custom topic...")
    tok = AutoTokenizer.from_pretrained(qwen_id)
    mdl = AutoModelForCausalLM.from_pretrained(qwen_id, torch_dtype=torch.float16, device_map="auto")
    msgs = [{"role": "system", "content": SYSTEM_MSG}, {"role": "user", "content": USER_MSG}]
    text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    inp = tok([text], return_tensors="pt").to(mdl.device)
    with torch.no_grad():
        out = mdl.generate(**inp, max_new_tokens=2600, temperature=0.7, do_sample=True)
    raw = tok.decode(out[0][inp.input_ids.shape[1]:], skip_special_tokens=True)
    m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    del mdl, tok
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    if not m:
        raise RuntimeError("Local Qwen output did not contain valid JSON.")
    return json.loads(m.group(0)), f"local/{qwen_id}"

script_data, used_model = None, None

# Prefer exact studio-choreographed flagship script if topic matches, or live API for custom topics!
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
        script_data, used_model = try_local_qwen()

# Sanitize every scene so renderer never crashes even on dynamic LLM output
for s in script_data["scenes"]:
    if s.get("bg") not in ALLOWED_BGS:
        s["bg"] = "sky_grass"
    clean_props = []
    for p in s.get("props", [])[:4]:
        ptype = p.get("type", "mascot")
        if ptype not in ALLOWED_PROPS:
            continue
        if p.get("mood") not in ALLOWED_MOODS:
            p["mood"] = "happy"
        if p.get("motion") not in ALLOWED_MOTIONS:
            p["motion"] = "bob"
        clean_props.append(p)
    if not clean_props:
        clean_props = [{"type": "mascot", "pos": "center", "mood": "happy", "motion": "bob", "enter_word": None}]
    s["props"] = clean_props
    s["pills"] = s.get("pills", [])[:2]

script_data["topic"] = TOPIC
script_data["aspect"] = ASPECT
script_data["out_dir"] = OUT_DIR

with open(f"{WORK_DIR}/script.json", "w") as f:
    json.dump(script_data, f, indent=2)

print(f"\nScript ready ({used_model}) | Title: {script_data['title']}")
print(f"Scenes: {len(script_data['scenes'])}")
for idx, sc in enumerate(script_data["scenes"], 1):
    hb = sc.get("header_badge") or "---"
    print(f"  {idx:02d} [{hb:12s}] {sc['narration']}")
