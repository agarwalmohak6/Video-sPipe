"""
ANB Films — Hindi Kids Story Bible & 2-Stage 7-to-12-Minute Script Engine.

Architecture:
  1. Stage 1 (Story Bible): Generates locked English visual Cast Sheet, setting, and 4 Acts.
  2. Stage 2 (Chapter Expansion): Expands each Act into 9-10 dialogue-rich Devanagari Hindi scenes
     (~36-40 scenes total, ~1,150-1,450 Hindi words -> ~7.5 to 11.0 minutes!).
  3. Continuity Audit: Reviews English SDXL prompts against spoken Hindi lines before GPU render.
  4. Duration Extension: Supplies bonus epilogue/moral scenes if TTS totals under 420s (7 min).
"""
import json
import os
import random
import re

STORY_POOL = [
    "Baarish mein Chatpati Chowmein Wala aur Peepalpur Gaon ki Madad",
    "Chintu, Babloo aur Gaon ke Mele ki Udne Wali Jalebi",
    "Nani ke Bagiche ka Jaadui Aam aur Chhote Doston ki Imaandari",
    "Sardi ki Sham aur Garma-Garam Samosa Chacha ki Pyaari Dukaan",
    "Garmi ki Chutti mein Thandi Matka Kulfi aur Shararti Bandar Tinku",
    "Mitti ke Diye Banane Wale Kaka aur Gaon ki Sabse Bright Diwali",
    "Chintu ki Tooti Hui Cycle aur Pahadi Raste Par Dosti ka Imtihaan",
    "Panchatantra Style: Chatur Golu Khargosh aur Nadi Paar Karne ka Plan",
    "Baarish ke Pani mein Kagaz ki Naav aur Khoye Hue Puppy ki Kahani",
    "Peepalpur Gaon ka Chhota Cricket Match aur Babloo ka Sixer",
    "Dadi Maa ki Jaadui Kahaniyon Wali Lal Kitab aur Sapno ka Jahaaz",
    "Gaon ke Talab mein Sone ki Machhli aur Chintu ka Sabse Bada Vada",
    "Sunday Morning Pakode aur Chacha ji ki Bhoole Hue Chashme ka Rahasya",
    "Jungle ke Paas Naya School aur Nanhe Haathi Gappu ki Pahli Class",
    "Holi ke Rangon Wala Bhoot aur Gaon ke Bachhon ki Bahaduri",
    "Kisan Ramu Kaka ka Jaadui Beej aur Ek Raat mein Uga Tarbooz",
    "Gaon ki Train Patri aur Ek Chhote Pakshi ki Bachai Hui Zindagi",
    "Chintu ki Patang aur Aasmaan se Aaya Anokha Sandesh",
    "Chacha ki Chai Ki Tapri aur Thande Pahad Par Garm Biskut Ki Dosti",
    "Dussehra Mela, Ravan Dahan aur Chintu ke Chhote Bhai ki Khoj",
    "Gulli-Danda Champion Chintu aur Naye Shehar Se Aaya Dost",
    "Nadi Kinare Mitti ke Khilone aur Kumhar Chacha ka Anmol Hunar",
    "Sardiyon ki Dhoop, Moongfali Wale Bhaiya aur Ek Chhoti Madad",
    "School Picnic par Khoya Hua Tiffin Box aur Jungle ke Dost",
    "Babloo ka Janamdin aur Gaon Walon ka Surprise Mango Cake",
    "Chandni Raat mein Jugnuon ka Mela aur Neend Bhool Gaya Chintu",
    "Baarish mein Pakode Banate Chacha aur Bichhde Hue Bachhde ki Wapsi",
    "Gaanv ke Post Office ke Naye Chacha aur Chintu ki Pehli Chitti",
    "Khushboo Wale Gulab Jamun aur Chhote Halwai ki Mehnat",
    "Chintu, Babloo aur Purani Haveli ki Bhool-Bhulaiya mein Chhupa Khazana",
]

SDXL_STYLE_SUFFIX = (
    "vibrant 2D Indian village cartoon storybook art, KooKoo TV Hindi Kahaniya animated style, "
    "expressive round-eyed cartoon characters, colorful clay-tile cottages, rich foreground props, "
    "clean ink outlines, warm painterly shading, cinematic composition, no text, no letters, no watermark"
)
NEG_PROMPT = (
    "text, letters, typography, watermark, logo, signature, photorealistic, realistic photo, photography, "
    "3d render, cgi, empty flat blank minimalist background, plain pastel green hill, empty landscape without characters, "
    "western suburban house, blurry, deformed face, extra limbs, mutated hands, ugly"
)

ALLOWED_SPEAKERS = ("narrator", "kid_hero", "kid_funny", "uncle", "elder_female")
SPEAKER_LABELS_HI = {
    "narrator": "",
    "kid_hero": "चिंटू",
    "kid_funny": "बब्लू",
    "uncle": "राजू चाचा",
    "elder_female": "दादी माँ",
}
ALLOWED_AMBIENCES = {"rain", "village_day", "mela_night", "sunset", "kitchen_sizzle"}
ALLOWED_SFX = {"rain_thunder", "wok_sizzle", "bell", "laugh_pop", "magic_chime", "whoosh", "none"}
ALLOWED_CAMERAS = {"zoom_in", "zoom_out", "pan_right", "pan_left"}
ALLOWED_WEATHERS = {"rain", "sparkles", "petals", "sunbeams", "none"}
ALLOWED_FX = {"rain", "aroma_swirl", "wok_flame_toss", "thunder_flash", "sparkles", "sunbeams", "petals", "none"}
ALLOWED_ACTIONS = {"establishing", "talk", "walk", "push_cart", "cook_stir", "eat", "sleep", "help_bicycle", "wave"}

DEFAULT_CAST = {
    "kid_hero": "cheerful 9-year-old Indian village boy Chintu with bright round eyes, spiky black hair, yellow cotton kurta shirt and blue shorts",
    "kid_funny": "cute chubby 7-year-old Indian boy Babloo with bright round cheeks, red t-shirt and brown shorts smiling eagerly",
    "uncle": "jolly mustached Indian village uncle Raju Chacha with tied red cloth turban pagdi on head, bright red shirt and green waist sash",
    "elder_female": "kind smiling elderly Indian village grandma in cream cotton saree holding brass basket with warm expressive eyes",
}


def compile_sdxl_prompt(visual_prompt, topic="", extra="", action="establishing"):
    # Keep concrete subject, characters & props FIRST inside SDXL CLIP's 77-token priority window!
    clean = re.sub(r"\s+", " ", (visual_prompt or "").strip().strip("."))
    return f"{clean}, {SDXL_STYLE_SUFFIX}"


def _proxy_client(proxy_cfg):
    import openai
    return openai.OpenAI(
        api_key=proxy_cfg["MODEL_PROXY_API_KEY"],
        base_url=proxy_cfg["MODEL_PROXY_URL"].rstrip("/") + "/openapi",
        timeout=90.0,
    )


def _extract_json(raw_text):
    clean = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw_text or "").strip(), flags=re.IGNORECASE | re.DOTALL).strip()
    m = re.search(r"\{.*\}", clean, flags=re.DOTALL)
    return json.loads(m.group(0)) if m else None


def pick_unique_story_topic(used_topics, proxy_cfg):
    used_lower = {t.lower().strip("? .") for t in used_topics}
    unused = [t for t in STORY_POOL if t.lower().strip("? .") not in used_lower]
    if unused:
        # Prefer first story on fresh channel setup so the user gets their requested classic first
        if not used_topics and STORY_POOL[0] in unused:
            return STORY_POOL[0]
        return random.choice(unused)

    if proxy_cfg.get("MODEL_PROXY_API_KEY"):
        client = _proxy_client(proxy_cfg)
        prompt = (
            "Invent ONE brand-new, cheerful Hindi/Indian village kids cartoon story title idea (under 14 words, Romanized Hinglish or Hindi, fun for ages 4-11, like Chhota Bheem / village adventure / street food / festival warmth) NOT in this list:\n"
            + "\n".join(used_topics[-30:])
            + "\nReturn ONLY the single topic line."
        )
        for m in ("google/gemini-3-flash-preview", "anthropic/claude-sonnet-5@default"):
            try:
                r = client.chat.completions.create(
                    model=m, messages=[{"role": "user", "content": prompt}], max_tokens=1024
                )
                cand = (r.choices[0].message.content or "").strip().splitlines()[0].strip('"\' ')
                if cand and cand.lower().strip("? .") not in used_lower:
                    return cand
            except Exception:
                pass
    return random.choice(STORY_POOL)


def generate_story_bible(topic, proxy_cfg):
    """Stage 1: Create locked visual Cast Sheet, Hindi title/thumb, and 4 story acts."""
    client = _proxy_client(proxy_cfg)
    prompt = f"""Design a 4-Act Hindi kids cartoon story bible (8 to 10 minutes spoken, joyful, funny, heartwarming moral like Chhota Bheem / Indian village stories) on:
{topic!r}

Requirements:
1. Kid-friendly, vibrant Indian village/town setting, ZERO horror/gore/darkness.
2. Characters: Define 3-4 distinct visual appearances in concrete English (clothes, colors, age, prop) so SDXL draws consistent characters across 36 scenes.
3. Spoken dialogues & title must be heartwarming Indian storytelling.
4. `thumb_title_hi`: 3 to 5 punchy Devanagari Hindi words ONLY (for the YouTube thumbnail!).
5. `speaker_names`: friendly Hindi display labels for speakers (`kid_hero`, `kid_funny`, `uncle`, `elder_female`).

Return ONLY valid JSON:
{{
  "title": "Catchy Hindi + Hinglish YT title under 85 chars | ANB Films",
  "thumb_title_hi": "बारिश में चटपटी चाउमीन!",
  "description": "2 engaging lines in Hindi/Hinglish + #ANBFilms #HindiStories #KidsStories #MoralStory",
  "thumb_prompt": "26-34 word richly detailed Indian Hindi Kahaniya cartoon cover illustration packing foreground food/props, expressive central character, colorful village cottages & rainy puddle reflections, keeping top-right sky uncluttered bright mist for title, no text",
  "cast": {{
    "kid_hero": "exact English appearance string",
    "kid_funny": "exact English appearance string",
    "uncle": "exact English appearance string",
    "elder_female": "exact English appearance string"
  }},
  "speaker_names": {{
    "kid_hero": "चिंटू",
    "kid_funny": "बब्लू",
    "uncle": "चाचा",
    "elder_female": "दादी माँ"
  }},
  "setting": "short concrete English background setting description",
  "acts": [
    {{"act": 1, "name": "Act 1 title", "ambience": "rain|village_day|mela_night|sunset|kitchen_sizzle", "summary": "What happens in scenes 1-9"}},
    {{"act": 2, "name": "Act 2 title", "ambience": "...", "summary": "Fun conflict / adventure in scenes 10-18"}},
    {{"act": 3, "name": "Act 3 title", "ambience": "...", "summary": "Teamwork / climax in scenes 19-27"}},
    {{"act": 4, "name": "Act 4 title", "ambience": "...", "summary": "Happy ending, kids moral & ANB Films subscribe CTA in scenes 28-36"}}
  ]
}}"""
    for model in ("google/gemini-3-flash-preview", "anthropic/claude-sonnet-5@default", "openai/gpt-oss-120b"):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=4096,
            )
            data = _extract_json(resp.choices[0].message.content)
            if data and len(data.get("acts") or []) >= 4:
                return data, f"kaggle-proxy/{model}"
        except Exception as e:
            print(f"  Story Bible {model} skipped: {str(e)[:120]}")
    return None, None


def expand_act_scenes(bible, act_info, proxy_cfg, n_scenes=9):
    """Stage 2: Expand one Story Act into n_scenes multi-voice Devanagari scenes."""
    client = _proxy_client(proxy_cfg)
    cast_json = json.dumps(bible.get("cast", DEFAULT_CAST), ensure_ascii=False)
    acts_overview = "\n".join(f"Act {a['act']} ({a['name']}): {a['summary']}" for a in bible["acts"])
    is_final = int(act_info["act"]) == len(bible["acts"])
    outro_rule = (
        "- Final scene MUST include a joyful closing invitation telling kids to Like & Subscribe to 'ANB Films' ('ANB Films को लाइक और सब्सक्राइब ज़रूर करें!').\n"
        if is_final
        else ""
    )
    prompt = f"""Write Act {act_info['act']} ({act_info['name']}) of the Hindi kids cartoon story:
Title: {bible['title']}
Setting: {bible.get('setting', 'colorful Indian village')}
Cast Visual Bible (use exact clothes/looks in English visual_prompt whenever a character appears!): {cast_json}
Full 4-Act Story Arc:
{acts_overview}

Current Act Focus: {act_info['summary']}
{outro_rule}
CRITICAL STORYTELLING & LANGUAGE RULES:
- Return EXACTLY {n_scenes} sequential scenes for THIS Act.
- EVERY scene MUST have 2 to 4 lively spoken lines (`lines`) totaling 34 to 44 Devanagari Hindi words per scene (~14-16 seconds spoken per scene, making the full 4-act movie ~8.5-10 minutes!).
- Write ALL spoken `text` in natural, sweet, expressive PURE DEVANAGARI HINDI (`अरे वाह!`, `मज़ा आ गया!`, `चलो दोस्तों!`) suitable for Chhota Bheem style Indian kids voice acting! Write ALL numbers as Hindi words (e.g. `पाँच`, `दस`).
- Alternate speakers naturally between `narrator`, `kid_hero`, `kid_funny`, `uncle`, `elder_female` so kids hear multiple fun characters talking!
- `visual_prompt` (both at scene level AND per line inside `lines[]`) MUST be 22 to 34 concrete English words placing characters, interior/house/street setting, and props FIRST (matching exact Hindi line meaning: e.g. cozy village mud house interior with open blue door for indoor lines; glowing aroma steam wisps floating through doorway for smell lines; giant Peepal tree + glowing chowmein cart for stall lines; sizzling iron kadhai tossing noodles over blue flames for cooking lines). NO text/letters inside images.

Allowed enums:
- speaker: {list(ALLOWED_SPEAKERS)}
- ambience: {sorted(ALLOWED_AMBIENCES)}
- sfx: {sorted(ALLOWED_SFX)}
- camera: {sorted(ALLOWED_CAMERAS)}
- weather: {sorted(ALLOWED_WEATHERS)}
- fx: {sorted(ALLOWED_FX)}
- action: {sorted(ALLOWED_ACTIONS)}

Return ONLY valid JSON:
{{
  "scenes": [
    {{
      "lines": [
        {{"speaker": "narrator", "text": "सुहावने पीपलपुर गाँव में...", "visual_prompt": "Wide rainy Peepalpur village mud-brick house with clay tiles and open blue doorway framing pouring monsoon rain, no text", "camera": "zoom_in", "fx": "rain"}},
        {{"speaker": "kid_hero", "text": "अरे बब्लू, बाहर देखो!", "visual_prompt": "Inside cozy Indian mud house with woven charpai cot and glowing lantern, Chintu in yellow kurta peeking outside window beside chubby Babloo in red shirt, no text", "camera": "pan_right", "fx": "rain"}}
      ],
      "visual_prompt": "Cozy Indian mud-brick house interior with Chintu and Babloo watching rain outside open doorway, no text",
      "action": "talk",
      "characters": ["kid_hero", "kid_funny"],
      "ambience": "{act_info.get('ambience', 'village_day')}",
      "sfx": "laugh_pop",
      "camera": "zoom_in",
      "weather": "rain"
    }}
  ]
}}"""
    for model in ("google/gemini-3-flash-preview", "anthropic/claude-sonnet-5@default"):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=8192,
            )
            data = _extract_json(resp.choices[0].message.content)
            scenes = (data or {}).get("scenes") or []
            if len(scenes) >= max(5, n_scenes - 2):
                return scenes
        except Exception as e:
            print(f"  Act {act_info['act']} {model} skipped: {str(e)[:120]}")
    return None


def generate_extension_scenes(story_data, proxy_cfg, needed_seconds=50):
    """Add heartwarming moral epilogue / post-story joke scenes if total audio < 420s."""
    if not proxy_cfg.get("MODEL_PROXY_API_KEY"):
        return []
    n_add = max(2, min(5, int((needed_seconds + 12) // 16)))
    client = _proxy_client(proxy_cfg)
    last_lines = " ".join(
        ln["text"] for sc in story_data["scenes"][-3:] for ln in sc.get("lines", [])
    )
    prompt = f"""The Hindi kids cartoon episode "{story_data['title']}" ended slightly short of 7 minutes.
Write {n_add} cheerful, heartwarming bonus epilogue scenes (each 38-45 Devanagari Hindi words across 2-3 lively dialogue lines between kids/uncle/narrator — sweet comedy + sharing snacks + moral + final goodbye to ANB Films viewers).
Previous scene context: {last_lines}
Cast visuals: {json.dumps(story_data.get('cast', DEFAULT_CAST))}

Return ONLY valid JSON: {{"scenes": [ ...same scene schema with lines, visual_prompt, ambience, sfx, camera, weather... ]}}"""
    try:
        resp = client.chat.completions.create(
            model="google/gemini-3-flash-preview",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=4096,
        )
        data = _extract_json(resp.choices[0].message.content)
        return (data or {}).get("scenes") or []
    except Exception as e:
        print(f"  Extension scene generation skipped: {str(e)[:100]}")
        return []


def _infer_beat_fx(text, vp, weather, sfx, explicit_fx=None):
    if explicit_fx in ALLOWED_FX:
        return explicit_fx
    txt = f"{text} {vp}".lower()
    if any(k in txt for k in ("खुशबू", "महक", "aroma", "sniff", "scent", "swirl", "fragrant")):
        return "aroma_swirl"
    if any(k in txt for k in ("उछाल", "कड़ाही", "तड़का", "चाउमीन बना", "wok", "tossing", "toss", "flame", "sizzl", "भून")):
        return "wok_flame_toss"
    if sfx == "rain_thunder" or any(k in txt for k in ("बिजली", "गड़गड़", "thunder", "storm")):
        return "thunder_flash"
    if weather in ("rain", "sparkles", "sunbeams", "petals"):
        return weather
    return "none"


def _vary_prompt_for_line(scene_vp, line_text, speaker, line_idx, n_lines):
    """Give secondary lines a distinct expressive framing when an explicit line prompt isn't present."""
    clean_base = re.sub(r",?\s*no text\s*$", "", (scene_vp or "").strip(), flags=re.IGNORECASE).strip(" ,.")
    txt = line_text or ""
    if any(k in txt for k in ("खुशबू", "महक", "सूँघ")):
        return f"Expressive close-up inside room of characters smiling and sniffing glowing golden aromatic steam wisps drifting through doorway, {clean_base}"
    if any(k in txt for k in ("उछाल", "कड़ाही", "कढ़ाई", "तड़का", "भून")):
        return f"Dynamic close-up action shot over black iron wok on blue gas flames tossing golden chowmein noodles high into air with steam, {clean_base}"
    if any(k in txt for k in ("कमरे", "अंदर", "घर", "खिड़की")):
        return f"Warm interior of traditional Indian mud-brick house with woven charpai cot, oil lantern, clay pots and wooden window looking at monsoon rain, {clean_base}"
    if n_lines > 1 and line_idx == 1:
        who = speaker if speaker != "narrator" else "story characters"
        return f"Medium animated close-up framing {who} with joyful expressive faces and vibrant props matching action, {clean_base}"
    if n_lines > 1 and line_idx >= 2:
        return f"Wide storybook reaction angle showing bustling Indian village courtyard and glowing foreground props, {clean_base}"
    return clean_base


def rebuild_beats(story_data):
    """Flatten every scene's spoken lines into beat-by-beat shots (~75-100+ keyframes per story)."""
    beats = []
    cam_cycle = ("zoom_in", "pan_right", "zoom_out", "pan_left")
    for s_i, sc in enumerate(story_data.get("scenes") or []):
        lines = sc.get("lines") or []
        n_l = len(lines)
        for l_i, ln in enumerate(lines):
            raw_vp = (ln.get("visual_prompt") or "").strip()
            if not raw_vp or len(raw_vp.split()) < 8:
                raw_vp = _vary_prompt_for_line(sc.get("visual_prompt", ""), ln.get("text", ""), ln.get("speaker", "narrator"), l_i, n_l)
            cam = ln.get("camera") if ln.get("camera") in ALLOWED_CAMERAS else cam_cycle[len(beats) % len(cam_cycle)]
            fx = _infer_beat_fx(ln.get("text", ""), raw_vp, sc.get("weather", "none"), sc.get("sfx", "none"), ln.get("fx"))
            beats.append({
                "key": f"b{len(beats):03d}",
                "scene_idx": s_i,
                "line_idx": l_i,
                "sub_slice": [0.0, 1.0],
                "hi_line": ln.get("text", ""),
                "speaker": ln.get("speaker", "narrator"),
                "visual_prompt": raw_vp,
                "sdxl_prompt": compile_sdxl_prompt(raw_vp),
                "ambience": sc.get("ambience", "village_day"),
                "sfx": sc.get("sfx", "none") if l_i == 0 else "none",
                "camera": cam,
                "weather": sc.get("weather", "none"),
                "fx": fx,
                "characters": sc.get("characters") or [],
            })
    story_data["beats"] = beats
    return beats


def audit_story_visuals(story_data, proxy_cfg):
    """Pre-GPU Director review ensuring every visual_prompt stays 100% locked to cast & spoken Hindi beat."""
    beats = story_data.get("beats") or rebuild_beats(story_data)
    if not proxy_cfg.get("MODEL_PROXY_API_KEY"):
        return story_data
    try:
        client = _proxy_client(proxy_cfg)
        cast_json = json.dumps(story_data.get("cast", DEFAULT_CAST))
        # Audit in chunks of 30 beats so every beat prompt gets concrete review
        fixed = 0
        for off in range(0, len(beats), 30):
            chunk = beats[off:off + 30]
            batch = [
                {"key": b["key"], "hi_dialogue": b["hi_line"], "visual_prompt": b["visual_prompt"], "fx": b["fx"]}
                for b in chunk
            ]
            msg = (
                "Audit these 2D Indian Hindi Kahaniya cartoon frame prompts (subject FIRST, character clothes from Cast Bible).\n"
                f"Locked Cast: {cast_json}\n"
                "Fix any `visual_prompt` where:\n"
                "  1) it misses key house interior, doorway, aroma wisps, Peepal/banyan tree, chowmein cart, or flying noodles mentioned in `hi_dialogue`;\n"
                "  2) it repeats another adjacent shot identically without changing framing/focus;\n"
                "  3) it requests text/letters or changes cast clothing.\n"
                "Return JSON ONLY: {\"fixes\": {\"<beat_key>\": {\"visual_prompt\": \"22-32 concrete English words with subject FIRST\", \"fx\": \"rain|aroma_swirl|wok_flame_toss|thunder_flash|sparkles|sunbeams|petals|none\"}}}\n\n"
                + json.dumps(batch, ensure_ascii=False, indent=2)
            )
            try:
                r = client.chat.completions.create(
                    model="google/gemini-3-flash-preview",
                    messages=[{"role": "user", "content": msg}],
                    max_tokens=4096,
                )
                fixes = (_extract_json(r.choices[0].message.content) or {}).get("fixes", {})
                by_k = {b["key"]: b for b in chunk}
                for bk, fix_obj in fixes.items():
                    if bk not in by_k:
                        continue
                    vp = fix_obj.get("visual_prompt") if isinstance(fix_obj, dict) else fix_obj
                    if isinstance(vp, str) and len(vp.split()) >= 10:
                        by_k[bk]["visual_prompt"] = vp.strip()
                        by_k[bk]["sdxl_prompt"] = compile_sdxl_prompt(vp.strip())
                        fixed += 1
                    if isinstance(fix_obj, dict) and fix_obj.get("fx") in ALLOWED_FX:
                        by_k[bk]["fx"] = fix_obj["fx"]
            except Exception as e:
                print(f"  Beat audit batch skipped: {str(e)[:90]}")
        if fixed:
            print(f"Story Director refined {fixed} beat visual prompt(s) before Kaggle GPU run.")
    except Exception as e:
        print(f"  Visual prompt audit skipped: {str(e)[:100]}")
    return story_data


def _infer_action_and_cast(sc, clean_lines, idx):
    txt_all = " ".join(l["text"] for l in clean_lines)
    speakers = [l["speaker"] for l in clean_lines if l["speaker"] != "narrator"]
    chars = []
    for c in sc.get("characters") or speakers:
        if c in ("kid_hero", "kid_funny", "uncle", "elder_female", "villager_a", "villager_b") and c not in chars:
            chars.append(c)

    explicit = sc.get("action")
    if explicit in ALLOWED_ACTIONS:
        action = explicit
    elif not speakers and any(k in txt_all for k in ("इंद्रधनुष", "बादल", "आसमान", "बसा था", "खुशबू")):
        action = "establishing"
    elif any(k in txt_all for k in ("साइकिल", "कीचड़", "टमाटर")):
        action = "help_bicycle"
    elif any(k in txt_all for k in ("तिरपाल", "ठेला", "गाड़ी")):
        action = "push_cart" if "ले आए" in txt_all or "तान" in txt_all else "cook_stir"
    elif any(k in txt_all for k in ("खाई", "चम्मच", "सुर्प", "दावत", "कटोरियों", "लड्डू")):
        action = "eat"
    elif any(k in txt_all for k in ("कड़ाही", "तड़का", "भूनने", "उबाल", "प्याज़")):
        action = "cook_stir"
    elif any(k in txt_all for k in ("सो ", "नींद", "चारपाई")):
        action = "sleep"
    elif any(k in txt_all for k in ("सब्सक्राइब", "अलविदा", "मिलते हैं")):
        action = "wave"
    elif any(k in txt_all for k in ("भाग", "दौड़", "चल", "स्कूल")):
        action = "walk"
    else:
        action = "talk"

    if action != "establishing" and not chars:
        chars = ["kid_hero", "kid_funny"]
    if action == "eat" and "villager_a" not in chars and len(chars) < 4:
        chars.extend(["villager_a", "villager_b"])
    return action, chars[:5]


def sanitize_scene(sc, idx=0):
    raw_lines = sc.get("lines") or []
    clean_lines = []
    for ln in raw_lines:
        txt = re.sub(r"[\*\#_`]+", "", str(ln.get("text", "")).strip())
        if not txt:
            continue
        spk = str(ln.get("speaker", "narrator")).strip().lower()
        if spk not in ALLOWED_SPEAKERS:
            spk = "narrator"
        item_ln = {
            "speaker": spk,
            "text": txt,
            "pause_after": float(ln.get("pause_after", 0.22)),
        }
        if isinstance(ln.get("visual_prompt"), str) and ln["visual_prompt"].strip():
            item_ln["visual_prompt"] = ln["visual_prompt"].strip()
        if ln.get("camera") in ALLOWED_CAMERAS:
            item_ln["camera"] = ln["camera"]
        if ln.get("fx") in ALLOWED_FX:
            item_ln["fx"] = ln["fx"]
        clean_lines.append(item_ln)
    if not clean_lines:
        clean_lines = [{"speaker": "narrator", "text": "गाँव में सब बच्चे बहुत खुश थे।", "pause_after": 0.25}]

    vp = str(sc.get("visual_prompt") or "Colorful sunny Indian village cartoon courtyard with smiling kids, no text").strip()
    amb = sc.get("ambience", "village_day")
    if amb not in ALLOWED_AMBIENCES:
        amb = "village_day"
    sfx = sc.get("sfx", "none")
    if sfx not in ALLOWED_SFX:
        sfx = "none"
    cam = sc.get("camera") or ("zoom_in" if idx % 2 == 0 else "pan_right")
    if cam not in ALLOWED_CAMERAS:
        cam = "zoom_in"
    weather = sc.get("weather", "rain" if amb == "rain" else "none")
    if weather not in ALLOWED_WEATHERS:
        weather = "none"
    action, chars = _infer_action_and_cast(sc, clean_lines, idx)

    return {
        "key": sc.get("key") or f"s{idx:02d}",
        "lines": clean_lines,
        "visual_prompt": vp,
        "sdxl_prompt": compile_sdxl_prompt(vp, action=action),
        "ambience": amb,
        "sfx": sfx,
        "camera": cam,
        "weather": weather,
        "action": action,
        "characters": chars,
    }


def sanitize_story(raw_story, topic):
    scenes = [sanitize_scene(s, i) for i, s in enumerate(raw_story.get("scenes") or [])]
    thumb_prompt = str(
        raw_story.get("thumb_prompt")
        or "Cheerful Indian village cartoon boy and chubby friend smiling beside glowing street food stall in colorful rain, clean sky at left for title, no text"
    ).strip()
    story_obj = {
        "topic": topic,
        "title": str(raw_story.get("title") or f"{topic} | ANB Films").strip()[:95],
        "thumb_title_hi": str(raw_story.get("thumb_title_hi") or "प्यारी गाँव की कहानी!").strip(),
        "description": str(raw_story.get("description") or f"{topic}\n#ANBFilms #HindiStories #KidsStories #MoralStory").strip(),
        "cast": raw_story.get("cast") or DEFAULT_CAST,
        "speaker_names": raw_story.get("speaker_names") or SPEAKER_LABELS_HI,
        "render_mode": "cinematic_fx",
        "thumb_prompt": thumb_prompt,
        "thumb_sdxl_prompt": compile_sdxl_prompt(thumb_prompt),
        "neg_prompt": NEG_PROMPT,
        "aspect": "16:9",
        "scenes": scenes,
    }
    rebuild_beats(story_obj)
    return story_obj


def _sc(lines, vp, amb="village_day", sfx="none", cam="zoom_in", weather="none"):
    return {
        "lines": [{"speaker": spk, "text": txt} for spk, txt in lines],
        "visual_prompt": vp,
        "ambience": amb,
        "sfx": sfx,
        "camera": cam,
        "weather": weather,
    }


# Full ~34-scene built-in Hindi episode (~1,240 words -> ~8.5-9 min!) for offline / fallback reliability
BUILTIN_FALLBACK_STORY = {
    "title": "बारिश में चटपटी चाउमीन वाला और गाँव की मदद | ANB Films",
    "thumb_title_hi": "बारिश में चटपटी चाउमीन वाला",
    "description": "पीपलपुर गाँव की ठंडी बारिश में राजू चाचा की गरमा-गरम चटपटी चाउमीन और चिंटू-बब्लू की दोस्ती की प्यारी कहानी!\nसब्सक्राइब करें ANB Films हर दिन नई हिंदी कहानियों के लिए! #ANBFilms #HindiStories #KidsStories",
    "thumb_prompt": "Jolly mustached Indian uncle in red turban gamcha and bright red shirt tossing steaming colorful chowmein in huge black iron wok over glowing blue gas flames, foreground lined with stainless steel bowls of noodles, chopped purple onions, shredded orange carrots, green chilies and sauce bottles, wet rainy village street with tiled mud cottages and villagers eating noodles under black umbrella on wooden bench, bright soft misty upper-right sky, no text",
    "cast": DEFAULT_CAST,
    "speaker_names": SPEAKER_LABELS_HI,
    "scenes": [
        _sc([("narrator", "बहुत समय पहले की बात है, हरे-भरे पहाड़ों की गोद में पीपलपुर नाम का एक सुंदर और शांत गाँव बसा था।"), ("narrator", "यहाँ के लोग बड़े ही मिलनसार थे, और गाँव के बीचो-बीच खड़ा एक विशाल और पुराना पीपल का पेड़ सबकी शान था।")],
            "Wide richly detailed Indian village Peepalpur nestled beside lush green hills with terracotta clay-tile brick houses, wooden carts, towering peepal tree in square and warm sunlit mud path, Hindi Kahaniya illustration, no text", "village_day", "bell", "zoom_in", "sunbeams"),
        _sc([("narrator", "आज सुबह से ही मौसम बदला हुआ था। नीले आसमान पर धीरे-धीरे काले और रुई जैसे भारी बादल इकट्ठा होने लगे।"), ("narrator", "ठंडी-ठंडी हवा पेड़ों की पत्तियों को हिला रही थी और मिट्टी से प्यारी सौंधी खुशबू उठ रही थी।")],
            "Dark fluffy monsoon clouds gathering above green Indian village rooftops and swaying coconut and peepal trees, cool wind bending green grass, crisp cartoon art, no text", "village_day", "rain_thunder", "pan_right", "none"),
        _sc([("narrator", "जैसे ही शाम के चार बजे, पीपलपुर के छोटे स्कूल की बड़ी पीतल वाली घंटी ज़ोर से टन-टन बजी।"), ("kid_hero", "छुट्टी हो गई दोस्तों! अरे बब्लू, अपना बस्ता जल्दी बाँधो, बाहर देखो आसमान कितना काला हो गया है!")],
            "9-year-old Indian boy Chintu in yellow kurta and blue shorts excitedly packing school bag near classroom doorway talking to chubby friend Babloo in red shirt, colorful classroom, no text", "village_day", "bell", "zoom_in", "none"),
        _sc([("kid_funny", "रुको तो सही चिंटू भैया! मेरी पेंसिल और टिफ़िन तो अंदर जाने दो। वैसे, तुम इतनी जल्दी में क्यों भाग रहे हो?"), ("kid_hero", "अरे बुद्धू, मौसम देखो! आज ज़रूर झमाझम बारिश होगी, और बारिश में पीपल के नीचे कौन आता है, भूल गए क्या?")],
            "Chintu in yellow kurta pointing dramatically toward stormy window while chubby Babloo in red shirt holds blue pencil box looking surprised at village school corridor, cartoon style, no text", "village_day", "laugh_pop", "pan_left", "none"),
        _sc([("narrator", "जैसे ही चिंटू ने इशारा किया, बब्लू की दोनों आँखें रसगुल्ले की तरह बड़ी और चमकदार हो गईं!"), ("kid_funny", "अरे वाह! राजू चाचा का गरमा-गरम चटपटी चाउमीन वाला ठेला! आज तो मज़ा ही आ जाएगा चिंटू भैया!")],
            "Cute cartoon close-up of chubby Babloo in red shirt with huge sparkling starry eyes and dreamy steam clouds above smiling cheerfully with Chintu in yellow kurta beside school gate, no text", "village_day", "magic_chime", "zoom_in", "sparkles"),
        _sc([("narrator", "उधर पीपल के पेड़ के नीचे, हमारे प्यारे राजू चाचा अपने लकड़ी के साफ-सुथरे ठेले पर नीली तिरपाल तान रहे थे।"), ("uncle", "चलो भई, आज तो इंद्र देवता भी मेहरबान हैं! जल्दी से बत्ती जला देता हूँ, अभी बच्चे स्कूल से दौड़े आते होंगे।")],
            "Jolly mustached Indian uncle Raju Chacha in striped apron and orange gamcha tying bright blue tarpaulin roof over wooden street food cart under giant peepal tree as golden bulb turns on, no text", "rain", "whoosh", "zoom_out", "rain"),
        _sc([("narrator", "तभी टप-टप करके बारिश की पहली बड़ी बूँदें धरती पर गिरने लगीं और देखते ही देखते झमाझम बारिश शुरू हो गई।"), ("narrator", "ताज़ा पत्ता गोभी, लाल गाजर और हरी शिमला मिर्च राजू चाचा की थाली में मोतियों की तरह चमक रही थीं।")],
            "Warm close view of street food stall wooden counter showing neatly chopped fresh cabbage, bright orange carrots, crisp green bell peppers and spice jars beside glowing lantern while silver rain pours outside, no text", "rain", "wok_sizzle", "pan_right", "rain"),
        _sc([("kid_hero", "नमस्ते राजू चाचा! देखिए हम बिल्कुल सही समय पर पहुँचे न? बाहर तो पूरा गाँव पानी से भर रहा है!"), ("kid_funny", "राजू चाचा, आज तो इतनी चटपटी और धुआँ उड़ाती चाउमीन बनाइए कि खाते ही सारी ठंड भाग जाए!")],
            "Chintu in yellow kurta and Babloo in red shirt happily shaking raindrops off umbrellas under dry blue tarpaulin roof smiling at Raju Chacha with orange gamcha behind cart, cozy warm yellow light, no text", "rain", "laugh_pop", "zoom_in", "rain"),
        _sc([("uncle", "बिल्कुल मेरे प्यारे बच्चों! पहले तुम दोनों अपने भीगे हुए बस्ते किनारे रखो और यह गरमा-गरम पानी पियो।"), ("narrator", "राजू चाचा जितने स्वादिष्ट खाने के उस्ताद थे, दिल के भी उतने ही नेक और मददगार इंसान थे।")],
            "Kind Raju Chacha handing warm cups cheerfully to wet-haired Chintu in yellow kurta and Babloo in red shirt sheltering comfortably beneath bright blue tarpaulin awning during steady rain, no text", "kitchen_sizzle", "magic_chime", "pan_left", "rain"),
        _sc([("narrator", "चाचा ने लोहे की बड़ी कड़ाही आग पर रखी। सरसों के तेल से प्यारी खुशबू उठी और सुनहरा लहसुन छन-छन करने लगा।"), ("uncle", "ये डली कटी हुई पत्ता गोभी, लाल गाजर और मेरे गाँव वाले ख़ास मसाले का तड़का! छन्न-छन्न-छन्न!")],
            "Vibrant 2D cartoon close-up of shiny black iron wok over warm flames as Raju Chacha tosses golden noodles, crisp green peppers and bright carrots high into air with aromatic steam swirls, no text", "kitchen_sizzle", "wok_sizzle", "zoom_in", "sparkles"),
        _sc([("kid_funny", "आहा! चिंटू भैया, खुशबू सूँघकर तो मेरे मुँह में गंगा-जमुना बहने लगी! कितनी देर और लगेगी चाचा?"), ("uncle", "बस दो मिनट और बब्लू राजा! तेज़ आँच पर चाउमीन को अच्छे से भूनने दो, तभी तो असली चटपटा स्वाद आएगा।")],
            "Chubby Babloo in red shirt standing on tiptoes leaning over cart rail sniffing rising noodle steam with blissful expression while Chintu laughs next to him and Raju Chacha stirs wok, no text", "kitchen_sizzle", "wok_sizzle", "pan_right", "rain"),
        _sc([("narrator", "तभी अचानक गाँव के कच्चे मोड़ के पास से तेज़ हवा का एक बड़ा झोंका आया और दूर से किसी के पुकारने की आवाज़ सुनाई दी।"), ("elder_female", "अरे कोई मदद करो भाई! मेरी सब्ज़ियों की टोकरी और साइकिल कीचड़ में फँस गई है!")],
            "Heavy monsoon wind blowing sideways over muddy village path near small stone bridge where elderly farmer lady in cream saree struggles to pull bicycle laden with vegetable baskets from deep puddle, no text", "rain", "rain_thunder", "zoom_out", "rain"),
        _sc([("kid_hero", "राजू चाचा! वह तो हरिया चाची की आवाज़ लग रही है! बेचारे बारिश में पुलिया के पास फँस गए हैं!"), ("uncle", "हे भगवान! चिंटू बेटा, जल्दी आँच धीमी करो और ठेले का ध्यान रखो—या चलो हम सब मिलकर भागते हैं!")],
            "Chintu in yellow kurta pointing urgently into dark rainy village lane while Raju Chacha immediately turns down gas knob beneath iron wok with concerned determined expression, no text", "rain", "whoosh", "zoom_in", "rain"),
        _sc([("kid_funny", "चाउमीन थोड़ी देर रुक सकती है चाचा, लेकिन चाची को बारिश में अकेला नहीं छोड़ सकते! चलो चिंटू भैया!"), ("narrator", "चाउमीन का लालच भूलकर नन्हा बब्लू भी छाता खोलकर चिंटू और राजू चाचा के साथ कीचड़ भरी सड़क पर दौड़ पड़ा।")],
            "Raju Chacha with orange gamcha running swiftly down rain-splashed village road beside brave Chintu in yellow kurta and Babloo in red shirt holding green umbrella bravely against wind, no text", "rain", "whoosh", "pan_left", "rain"),
        _sc([("narrator", "पुलिया के पास पहुँचकर उन्होंने देखा कि हरिया चाची की साइकिल का अगला पहिया फिसलन वाले कीचड़ में गहरा धँसा हुआ था।"), ("elder_female", "अरे चिंटू, बब्लू और राजू भैया! तुम लोग इस तेज़ बारिश में भीगते हुए आ गए? मेरे टमाटर और मटर सब बिखर गए!")],
            "Warm dramatic cartoon shot near mossy village culvert showing red tomatoes and green peas scattered around stuck bicycle wheel while elderly lady in cream saree looks relieved seeing Raju Chacha and two boys arrive, no text", "rain", "rain_thunder", "zoom_in", "rain"),
        _sc([("uncle", "अरे काकी, आप बिल्कुल चिंता मत कीजिए! बच्चे सारे ताज़े टमाटर और मटर चुन लाएंगे, और मैं साइकिल निकालता हूँ।"), ("kid_hero", "एक, दो, तीन—जोर लगाओ बब्लू! मिलजुल कर धक्का देंगे तो अभी यह साइकिल बाहर आ जाएगी!")],
            "Raju Chacha lifting front handlebars while Chintu and Babloo push bicycle wheel together out of muddy puddle with teamwork determination, splashing raindrops everywhere cleanly, no text", "rain", "laugh_pop", "pan_right", "rain"),
        _sc([("kid_funny", "हुर्रे! निकल गई साइकिल! और देखो चाची, मैंने सारे लाल-लाल टमाटर टोकरी में वापस भर दिए हैं, एक भी नहीं बचा!"), ("elder_female", "तुम तीनों कितने अच्छे हो बच्चों! भगवान तुम्हें हमेशा ऐसे ही नेक और खुश रखे।")],
            "Smiling Babloo in red shirt proudly placing last clean bright red tomato into woven bamboo basket on rescued bicycle while smiling grandma hugs his shoulder warmly under big umbrella, no text", "rain", "magic_chime", "zoom_in", "rain"),
        _sc([("narrator", "तीनों हरिया चाची को सहारा देकर सीधे राजू चाचा के नीली तिरपाल वाले चमकते ठेले के नीचे ले आए।"), ("uncle", "काकी, आप यहाँ सूखे में बैठिए। आज तो बारिश बहुत तेज़ है, पहले गरम चाय-पानी और मेरी चाउमीन खाइए।")],
            "Cozy bright glowing cartoon shelter beneath blue tarpaulin cart where Raju Chacha offers dry wooden stool to grateful smiling grandma while Chintu and Babloo wipe faces with towels, rain pouring outside, no text", "rain", "bell", "pan_left", "rain"),
        _sc([("narrator", "काकी के चेहरे पर मुस्कान लौट आई। उन्होंने अपनी टोकरी खोली और बड़े प्यार से ताज़े हरे प्याज़ और धनिया निकाला।"), ("elder_female", "राजू बेटा, जब इतनी मेहनत से खिला रहे हो तो मेरी तरफ से यह ताज़ी हरी प्याज़ और देसी धनिया भी चाउमीन में डालो!")],
            "Elderly farmer lady smiling warmly handing fresh crisp green spring onions and fragrant coriander bunches to amazed cheerful Raju Chacha behind wooden chowmein counter, bright golden glow inside shelter, no text", "kitchen_sizzle", "magic_chime", "zoom_in", "sparkles"),
        _sc([("narrator", "जैसे ही राजू चाचा ने कड़ाही फिर से तेज़ की और उसमें हरी प्याज़ और धनिया का तड़का लगाया, हवा में जादू सा बिखर गया।"), ("uncle", "वाह काकी! यह ताज़ी सब्ज़ियाँ डलते ही तो मेरी चाउमीन में सौ गुना ज़्यादा महक और स्वाद आ गया है!")],
            "Dynamic bright cartoon shot of Raju Chacha tossing glistening steaming chowmein mixed with vibrant green spring onions and herbs inside hot iron wok, bright golden aroma sparkles rising upward, no text", "kitchen_sizzle", "wok_sizzle", "zoom_in", "sparkles"),
        _sc([("narrator", "वह स्वादिष्ट चटपटी खुशबू बारिश की बूंदों के साथ उड़ती हुई गाँव के मुख्य रास्ते और बस स्टॉप तक पहुँच गई।"), ("narrator", "बारिश में भीगते हुए दो मुसाफिर और गाँव के डाकिया मुंशीजी भी खुशबू सूँघते-सूँघते ठेले के पास आ पहुँचे।")],
            "Village postman Munshiji in khaki cap and two travelers holding umbrellas walking happily along wet lane following golden aromatic steam curls drifting from cozy glowing chowmein cart under peepal tree, no text", "rain", "bell", "pan_right", "rain"),
        _sc([("kid_hero", "अरे मुंशीजी अंकल, आप भी आइए! बाहर बहुत तेज़ पानी है, राजू चाचा की स्पेशल बारिश वाली चाउमीन तैयार है!"), ("uncle", "आइए आइए सब लोग! आज हरिया चाची के खेत की ताज़ी सब्ज़ियों से बनी दावत-स्पेशल चाउमीन सबके लिए है!")],
            "Cheerful Chintu waving postman Munshiji and villagers warmly under wide lit blue tarpaulin awning as happy crowd gathers comfortably away from heavy rain, glowing festive mood, no text", "kitchen_sizzle", "laugh_pop", "zoom_out", "rain"),
        _sc([("narrator", "राजू चाचा ने बड़े प्यार से गरमा-गरम पत्तों की कटोरियों में धुआँ उड़ाती चटपटी चाउमीन परोसी।"), ("kid_funny", "सुर्प-सुर्प! अरे बाप रे! इतनी कुरकुरी, खट्टी-मीठी और चटपटी चाउमीन तो मैंने पूरे साल में नहीं खाई!")],
            "Cute cartoon close-up of chubby Babloo in red shirt holding leaf bowl piled high with colorful steaming chowmein noodles taking giant delighted bite with rosy smiling cheeks, warm golden lamp glow, no text", "kitchen_sizzle", "laugh_pop", "zoom_in", "sparkles"),
        _sc([("narrator", "हमेशा गंभीर रहने वाले डाकिया मुंशीजी ने भी जैसे ही पहला चम्मच खाया, उनकी मूँछें खुशी से खिल उठीं।"), ("uncle", "मुंशीजी, कैसी बनी है? तीखा और मसाला ठीक है न?"), ("narrator", "मुंशीजी सिर हिलाकर हँस पड़े और बोले कि ऐसी चाउमीन तो बड़े शहर के होटलों में भी नहीं मिलती।")],
            "Mustached Indian village postman in khaki cap tasting steaming bowl of noodles with wide delighted surprise smile beside nodding cheerful Raju Chacha and giggling village children, no text", "kitchen_sizzle", "magic_chime", "pan_left", "sparkles"),
        _sc([("narrator", "उस छोटे से नीली तिरपाल वाले ठेले के नीचे मानो पूरा पीपलपुर गाँव एक परिवार बनकर बैठा था।"), ("elder_female", "देखा बच्चों, बाहर इतनी ठंडी बारिश बरस रही है, पर यहाँ हम सबके दिल कितने गरम और खुश हैं।")],
            "Heartwarming wide cartoon scene beneath glowing rainproof blue awning showing elderly grandma, postman, Raju Chacha, Chintu, Babloo and neighbors sharing warm noodle bowls laughing together peacefully, no text", "rain", "bell", "zoom_out", "rain"),
        _sc([("kid_hero", "और यह सब इसलिए हुआ चाची, क्योंकि हम समय पर आपकी मदद करने पहुँच गए और आपने ताज़ी सब्ज़ियाँ दे दीं!"), ("kid_funny", "सही कहा भैया! मदद का स्वाद तो चाउमीन के चटपटे मसाले से भी ज़्यादा मीठा और मज़ेदार होता है!")],
            "Chintu in yellow kurta smiling warmly putting friendly arm around cheerful Babloo in red shirt holding warm bowl while friendly glowing embers sparkle gently around cart canopy, no text", "sunset", "magic_chime", "zoom_in", "sparkles"),
        _sc([("narrator", "राजू चाचा ने भी अपना बकाया हिसाब गिनने के बजाय सबको मुस्कुराते देखकर अपनी जेब से छोटे-छोटे गुड़ के लड्डू निकाले।"), ("uncle", "चलो बच्चों, मीठे के बिना दावत पूरी नहीं होती! हरिया काकी की तरफ से और मेरी तरफ से सबको मीठा इनाम!")],
            "Happy Raju Chacha opening bright brass dabba offering round golden jaggery laddoos to cheering kids and smiling elders under warm glowing lantern bulb as monsoon rain slows to soft drizzle, no text", "sunset", "laugh_pop", "pan_right", "sparkles"),
        _sc([("narrator", "धीरे-धीरे काले बादल दूर पहाड़ियों के पीछे सरक गए और रिमझिम बारिश पूरी तरह से रुक गई।"), ("narrator", "धूप की सुनहरी किरणें गीले पत्तों पर चमकीं और पीपलपुर के नीले आसमान पर सात रंगों वाला विशाल इंद्रधनुष सज गया।")],
            "Magical peaceful cartoon wide landscape of lush green Indian village after monsoon rain, giant vibrant seven-color rainbow arching brightly across golden sunset sky over wet glistening mud road and peepal tree, no text", "sunset", "magic_chime", "zoom_out", "sunbeams"),
        _sc([("elder_female", "चलो बच्चों, अब शाम हो रही है। अपने-अपने घर जाओ और मम्मी-पापा को आज की बहादुरी की कहानी ज़रूर सुनाना!"), ("kid_hero", "जी दादी माँ! और मुंशीजी अंकल, चलिए हम आपको आपके घर की गली तक छोड़ देते हैं।")],
            "Elderly farmer lady pushing lightened bicycle waving happily beside sunset rainbow road while polite Chintu and Babloo adjust school bags cheerfully beside smiling villagers, warm golden glow, no text", "sunset", "bell", "pan_left", "sunbeams"),
        _sc([("narrator", "मुंशीजी ने ख़ुशी-ख़ुशी दोनों बच्चों की पीठ थपथपाई और कहा कि कल गाँव की चौपाल में वह सबके सामने चिंटू और बब्लू की तारीफ़ करेंगे।"), ("kid_funny", "अरे वाह! पर चिंटू भैया, कल छुट्टी के बाद फिर से राजू चाचा के ठेले पर आना मत भूलना, ठीक है न?")],
            "Postman gently patting shoulder of smiling Chintu while Babloo in red shirt grins sheepishly waving one hand beside sparkling sunset puddles along colorful village houses, no text", "sunset", "laugh_pop", "zoom_in", "sunbeams"),
        _sc([("uncle", "ज़िंदगी भर स्वागत है मेरे छोटे दोस्तों! जब भी बारिश आए या पेट में चूहे दौड़ें, राजू चाचा की कड़ाही हमेशा तैयार मिलेगी!"), ("narrator", "सब हँसते-खेलते अपने घरों की ओर चल पड़े, और हवा में अब भी गरमा-गरम चटपटी चाउमीन की प्यारी खुशबू तैर रही थी।")],
            "Warm sunset wide shot of joyful Raju Chacha waving goodbye beside glowing clean wooden chowmein cart beneath huge peepal tree while Chintu and Babloo walk happily homeward along golden path, no text", "sunset", "whoosh", "pan_right", "sunbeams"),
        _sc([("narrator", "तो प्यारे बच्चों, पीपलपुर गाँव की इस प्यारी शाम ने हमें एक बहुत बड़ी और सच्ची बात सिखाई है।"), ("narrator", "जब भी कोई मुसीबत में हो, तो अपने छोटे-छोटे स्वार्थ छोड़कर दूसरों की मदद करने के लिए आगे बढ़ना चाहिए।")],
            "Cheerful bright cartoon close portrait of Chintu, Babloo, Raju Chacha and smiling grandma together smiling gently toward camera against warm sunset rainbow garden filled with floating golden petals, no text", "sunset", "magic_chime", "zoom_in", "petals"),
        _sc([("kid_hero", "क्योंकि जब हम सब मिलजुल कर एक-दूसरे का साथ देते हैं, तो छोटी सी कोशिश से भी पूरा गाँव खुशियों से भर जाता है!"), ("kid_funny", "बिल्कुल! और तब साधारण सी चाउमीन भी दुनिया की सबसे स्वादिष्ट दावत बन जाती है!")],
            "Happy Chintu in yellow kurta and Babloo in red shirt high-fiving joyfully in sunlit village meadow with bright flowers, fluttering butterflies and clear pastel sky, joyful cartoon illustration, no text", "sunset", "laugh_pop", "zoom_in", "petals"),
        _sc([("narrator", "उम्मीद है आपको बारिश में चटपटी चाउमीन वाले की यह मज़ेदार कहानी बहुत पसंद आई होगी।"), ("narrator", "ऐसी ही प्यारी, ज्ञानवर्धक और मज़ेदार हिंदी कहानियों के लिए हमारे चैनल ANB Films को अभी लाइक, शेयर और सब्सक्राइब ज़रूर करें! मिलते हैं अगली कहानी में!")],
            "Joyful bright celebration cartoon scene showing Chintu, Babloo and cute golden clapperboard friends waving cheerfully toward viewer beneath festive bunting flags and glowing rainbow sky, open space for studio badge, no text", "sunset", "magic_chime", "zoom_out", "sparkles"),
    ],
}


def create_story_script(topic, proxy_cfg, offline=False):
    """Build a complete ~36-scene Hindi story script using Stage 1+2 LLM or offline fallback."""
    if not offline and proxy_cfg.get("MODEL_PROXY_API_KEY"):
        bible, model_used = generate_story_bible(topic, proxy_cfg)
        if bible:
            all_scenes = []
            ok = True
            for act in bible["acts"][:4]:
                act_scenes = expand_act_scenes(bible, act, proxy_cfg, n_scenes=9)
                if not act_scenes:
                    ok = False
                    break
                all_scenes.extend(act_scenes)
            if ok and len(all_scenes) >= 24:
                bible["scenes"] = all_scenes
                script_data = sanitize_story(bible, topic)
                return audit_story_visuals(script_data, proxy_cfg), f"{model_used}+2Stage"

    if topic == STORY_POOL[0] or offline:
        base = json.loads(json.dumps(BUILTIN_FALLBACK_STORY))
        if topic != STORY_POOL[0]:
            base["title"] = f"{topic[:70]} | ANB Films"
        return sanitize_story(base, topic), "studio/hindi-storybook"

    # Last resort fallback to built-in full Hindi story if proxy fails
    return sanitize_story(json.loads(json.dumps(BUILTIN_FALLBACK_STORY)), STORY_POOL[0]), "studio/fallback-hindi"
