"""Editorial cover contract for V3. Semantic and phone-size review is human/agent work."""
from hashlib import sha256
from pathlib import Path
import json
import re
from PIL import Image

from story import W, H, ROOT
from review import require

MOON = ROOT/'assets'/'moon-cover.jpg'
MOON_SHA = 'fb7f9ee86a7ccdc4b3e76f12d8520c872782c8df56721a93bd1300e7a68a6473'


def moon_plan():
    return json.loads((ROOT/'assets'/'moon-cover.json').read_text(encoding='utf-8'))


def validate_plan(plan, title, shots):
    require(plan['episode'] == title, 'Cover refers to a different episode')
    ideas = plan['concepts']
    require(len(ideas) == 3 and len({item['headline'].casefold() for item in ideas}) == 3,
            'Compare three distinct thumbnail concepts')
    for idea in ideas:
        require(2 <= len(idea['headline'].split()) <= 4, 'Use two to four words')
        require(1 <= idea['shot'] <= len(shots), 'Point to a real shot')
        for field in ('visual', 'promise', 'tradeoff'):
            require(len(idea[field].strip()) >= 12, 'Describe the visual, promise and tradeoff')
    require(plan['selected'] in {x['headline'] for x in ideas}, 'Choose a proposed headline')
    require(plan['decision'].strip() and plan['payoff'].strip(), 'Explain the winning idea and payoff')
    require(re.fullmatch('[a-f0-9]{64}', plan['checked_sha256']), 'Review the actual JPEG')
    require(all(plan['review'].get(k) is True for k in
                ('headline_matches', 'mobile_readable', 'face_clear', 'brand_correct', 'claim_supported')),
            'Finish the visual review at 180 by 320')
    return next(x for x in ideas if x['headline'] == plan['selected'])


def install_cover(plan, output, title, shots, *, path=MOON, pilot=False):
    chosen = validate_plan(plan, title, shots)
    data = Path(path).read_bytes()
    digest = sha256(data).hexdigest()
    require(digest == plan['checked_sha256'], 'The artwork changed after review')
    require((digest == MOON_SHA) == pilot, 'Keep the pilot artwork with the Moon episode')
    require(len(data) <= 2_000_000, 'Export a lighter thumbnail')
    with Image.open(path) as im:
        require(im.format == 'JPEG' and im.size == (W, H) and im.mode == 'RGB',
                'Need a portrait 1080 by 1920 RGB JPEG')
        require(im.getexif().get(274, 1) == 1, 'Bake orientation into the image')
        im.load()
    (output/'thumbnail.jpg').write_bytes(data)
    (output/'thumbnail-plan.json').write_text(json.dumps(plan, indent=2, ensure_ascii=False)+'\n',
                                              encoding='utf-8')
    return dict(headline=chosen['headline'], shot=chosen['shot'], sha256=digest)
