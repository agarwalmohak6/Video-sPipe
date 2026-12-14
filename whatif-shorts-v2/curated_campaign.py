"""Editorially curated pilot stories. Each tuple pairs narration and scene art."""
STORIES = [
("What if the Moon doubled in diameter?", "What If the Moon Doubled in Size?", ["GIANT MOON", "BIG TROUBLE"], [
("Tonight, the Moon suddenly looks twice as wide as usual.", "Enormous full moon above a quiet city skyline"),
("Assume its density stays the same, and its orbit doesn't change.", "Two moons shown side by side in a space diagram"),
("That means eight times the mass, not just twice.", "Large moon beside eight small equal spheres"),
("Its stronger gravity would pull much harder on our oceans.", "Ocean bulges facing a giant moon in space"),
("Coastal cities could face much more extreme tidal flooding.", "Seawater rising along a coastal city promenade"),
("The exact tides would depend on local coastlines and depth.", "Aerial view of bays and shallow coastal waters"),
("Even the rhythm of Earth's rotation could change over time.", "Earth rotating beside a giant orbiting moon"),
("The night sky would look spectacular, but coastlines might become dangerous.", "Huge luminous moon over flooded coastal streets"),
("That beautiful giant Moon could become our biggest coastal problem.", "Orange hoodie hero watching the enormous moon from high ground")]),
("What if dinosaurs returned to modern cities?", "What If Dinosaurs Returned Today?", ["DINOSAURS", "ARE BACK"], [
("You open your window and see a dinosaur outside.", "Huge sauropod walking past apartment windows"),
("Assume these extinct animals could survive our modern climate.", "Dinosaurs grazing beside modern buildings"),
("Huge plant eaters would need enormous amounts of vegetation.", "Sauropods feeding from tall trees in a park"),
("City parks alone probably couldn't support herds of them.", "Large herd stripping leaves from a small park"),
("Farmers would need barriers to protect their valuable crops.", "Dinosaurs approaching farmland behind sturdy barriers"),
("Predators would create another challenge for people and wildlife.", "Large theropod walking through an empty street"),
("Scientists would study their behaviour from protected observation stations.", "Researchers observing dinosaurs from a protected station"),
("But habitat loss might threaten these giants more than us.", "Dinosaurs surrounded by expanding roads and buildings"),
("Their biggest challenge could be finding room to live.", "Small dinosaur herd in a vast protected nature reserve")]),
("What if every elevator stopped for a week?", "What If Every Elevator Stopped?", ["NO", "ELEVATORS"], [
("You're on the hundredth floor when every elevator stops working.", "Orange hoodie hero beside closed elevator doors"),
("Suddenly, getting groceries becomes a serious daily endurance challenge.", "Person carrying grocery bags up a long stairwell"),
("But the biggest problems wouldn't be about tired legs.", "Crowded building lobby with stairs and closed lifts"),
("People with limited mobility could become trapped on upper floors.", "Wheelchair user waiting beside an inaccessible stairwell"),
("Hospitals would need alternative ways to move patients safely.", "Hospital staff planning patient transport near closed lifts"),
("Deliveries would slow down, especially in the tallest buildings.", "Delivery boxes stacked in a skyscraper lobby"),
("Some offices might temporarily move their work closer to ground.", "Workers setting up desks on a ground floor"),
("Cities would discover how much they depend on vertical transport.", "Wide skyline of tall buildings with busy stairwells"),
("One broken system could make an entire city feel taller.", "Orange hoodie hero looking up a towering staircase")]),
("What if Earth suddenly had rings?", "What If Earth Had Saturn's Rings?", ["EARTH", "HAS RINGS"], [
("Imagine giant shining rings stretching across the entire night sky.", "Spectacular planetary rings arching above a city"),
("Assume Earth somehow gains a stable ring of orbiting debris.", "Earth surrounded by a thin rocky ring in space"),
("Near the equator, you'd see them almost edge on.", "Thin bright ring line above an equatorial landscape"),
("Farther north or south, the rings could appear much wider.", "Broad ring arc above a northern mountain landscape"),
("Their shadows might change how sunlight reaches some regions.", "Ring shadows crossing Earth from orbit"),
("Satellites crossing the debris would face serious collision risks.", "Satellite near a field of orbiting rocky particles"),
("Space missions would need carefully planned paths around the rings.", "Spacecraft traveling above the ring plane"),
("Astronomers might also struggle with brighter skies at night.", "Astronomer looking through telescope beneath luminous rings"),
("The world's most beautiful sky could complicate our future in space.", "Orange hoodie hero watching rings above a launch site")]),
("What if GPS satellites went offline?", "What If GPS Suddenly Vanished?", ["GPS", "IS GONE"], [
("Your phone suddenly has no idea where you are.", "Orange hoodie hero looking at a lost map marker"),
("Imagine every GPS satellite stops transmitting its navigation signals.", "Silent navigation satellites orbiting Earth"),
("Other navigation systems could still work if they remain available.", "Different satellite constellations surrounding Earth"),
("But devices relying only on GPS would lose accurate positioning.", "Car dashboard with unavailable satellite navigation"),
("Ships and aircraft would switch to their backup navigation methods.", "Ship bridge with charts and aircraft instruments"),
("Some networks also depend on GPS for precise timing.", "Telecommunications equipment beside a precision clock"),
("Operators would need alternative clocks to keep systems synchronized.", "Technicians checking backup timing equipment"),
("Paper maps and local knowledge could suddenly become valuable again.", "People consulting a folded street map"),
("Losing GPS wouldn't end civilization, but we'd notice its absence.", "Busy city with people navigating using signs and maps")]),
]

# Continuity notes describe a single evolving story, not independent posters.
CONTINUITY = [
    "Same coastal neighborhood at night; recurring apartment window, waterfront and hill; moon stays enormous.",
    "Same modern city and nearby park; recurring dinosaur herd; consistent daylight and scale.",
    "Same skyscraper, stairwell and lobby; recurring residents; consistent architecture.",
    "Same ring orientation throughout; recurring city and observatory; consistent night lighting.",
    "Same city and recurring phone user; follow the disruption from street to transport and infrastructure.",
]

def curated_scripts(hero):
    result = {}
    for story_index, (topic, title, headline, beats) in enumerate(STORIES):
        scenes = []
        for i, (narration, visual) in enumerate(beats):
            if "Orange hoodie hero" in visual:
                visual = visual.replace("Orange hoodie hero", hero)
            previous = beats[i-1][1].replace("Orange hoodie hero", hero) if i else "opening action"
            visual = (visual + ". Continuity: " + CONTINUITY[story_index]
                      + " Previous shot context: " + previous
                      + ". Depict the current action only, preserve recurring character design and screen direction; "
                      "dynamic mid-action pose, clear foreground and background depth, no collage, no text.")
            scenes.append({"narration": narration, "visual_prompt": visual,
                           "role": "hook" if i == 0 else "tether" if i == 1 else "turn" if i == len(beats)-2 else "loop" if i == len(beats)-1 else "escalate",
                           "header_badge": "",
                           "props": [], "pills": [], "meter": None, "sfx": "none"})
        result[topic] = {"title": title, "description": title + " Explore the hypothetical consequences. #WhatIfShorts #Science #Shorts",
                         "thumb_headline": headline, "thumb_prompt": hero + ", " + beats[0][1] + ", dramatic clear composition",
                         "scenes": scenes}
    return result
