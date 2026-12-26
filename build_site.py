"""Build the reading edition in docs/ (served by GitHub Pages from main:/docs).

  uv run build_site.py

Pages: an index, one page per document (a whole entry or a single translated page) with German
and English side by side, and a searchable abbreviation table. Built only from files in data/;
no model calls. Scans are shown from Frankfurt's IIIF server.
"""

import difflib
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from oskit import translit

import fetch
import translate as T
from scripts import species

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
DATA = ROOT / "data"
OUT = ROOT / "docs"
REPO = "https://github.com/openseforim/loew"
OCR_SOURCE = "or-claude-opus-5.5@low+ital"
TRANSLATION = f"claude-opus-5.5@medium-{T.RULES_VERSION}"
IIIF = "https://sammlungen.ub.uni-frankfurt.de/i3f/v20"
VIEWER = "https://sammlungen.ub.uni-frankfurt.de/freimann/content/pageview"

DOCS = [
    {"slug": "pistacia", "kind": "entry", "entry": "pistacia", "vol": "I", "pages": list(range(191, 201)),
     "title": "Pistacia", "sub": "Terebinth, mastic, pistachio · Vol. I pp. 191–200 · the whole entry"},
    {"slug": "olea-II-289", "kind": "page", "vol": "II", "pages": [289],
     "title": "Olea", "sub": "Olive · Vol. II p. 289 · one page"},
    {"slug": "citrus-III-287", "kind": "page", "vol": "III", "pages": [287],
     "title": "Citrus", "sub": "The etrog · Vol. III p. 287 · one page"},
]
# Volume I plant families (from Itkin's CC BY 4.0 digital edition, v1.0.0, DOI 10.5281/zenodo.24701838)
VOL1_DOCS = [
    {"slug": "i-vorwort", "kind": "entry", "entry": "i-vorwort", "vol": "I",
     "pages": [], "source": "itkin", "title": "Preface", "title_de": "Vorbemerkung",
     "short": "Vol. I: Preface", "sub": "Volume I, preface"},
    {"slug": "i-kryptogamae", "kind": "entry", "entry": "i-kryptogamae", "vol": "I",
     "pages": list(range(1, 45)), "source": "itkin", "title": "Cryptogams", "title_de": "Kryptogamae",
     "short": "Vol. I: Cryptogams", "sub": "Volume I, pp. 1–44"},
    {"slug": "i-acanthaceae", "kind": "entry", "entry": "i-acanthaceae", "vol": "I",
     "pages": list(range(45, 48)), "source": "itkin", "title": "Acanthaceae (Acanthus Family)",
     "short": "Vol. I: Acanthaceae", "sub": "Volume I, pp. 45–47"},
    {"slug": "i-aceraceae", "kind": "entry", "entry": "i-aceraceae", "vol": "I",
     "pages": list(range(47, 48)), "source": "itkin", "title": "Aceraceae (Maple Family)",
     "short": "Vol. I: Aceraceae", "sub": "Volume I, p. 47"},
    {"slug": "i-ampelidaceae-1", "kind": "entry", "entry": "i-ampelidaceae-1", "vol": "I",
     "pages": list(range(48, 77)), "source": "itkin", "title": "Ampelidaceae (Vine Family), 1: Viticulture and the Vine",
     "short": "Vol. I: Vine Family, 1", "sub": "Volume I, pp. 48–76"},
    {"slug": "i-ampelidaceae-2", "kind": "entry", "entry": "i-ampelidaceae-2", "vol": "I",
     "pages": list(range(76, 108)), "source": "itkin", "title": "Ampelidaceae (Vine Family), 2: Wine and Vinegar",
     "short": "Vol. I: Vine Family, 2", "sub": "Volume I, pp. 76–107"},
    {"slug": "i-ampelidaceae-3", "kind": "entry", "entry": "i-ampelidaceae-3", "vol": "I",
     "pages": list(range(107, 132)), "source": "itkin", "title": "Ampelidaceae (Vine Family), 3: Halakhah",
     "short": "Vol. I: Vine Family, 3", "sub": "Volume I, pp. 107–131"},
    {"slug": "i-ampelidaceae-4", "kind": "entry", "entry": "i-ampelidaceae-4", "vol": "I",
     "pages": list(range(131, 155)), "source": "itkin", "title": "Ampelidaceae (Vine Family), 4: Ritual",
     "short": "Vol. I: Vine Family, 4", "sub": "Volume I, pp. 131–154"},
    {"slug": "i-ampelidaceae-5", "kind": "entry", "entry": "i-ampelidaceae-5", "vol": "I",
     "pages": list(range(154, 190)), "source": "itkin", "title": "Ampelidaceae (Vine Family), 5: Aggadah, Poetry, Medicine",
     "short": "Vol. I: Vine Family, 5", "sub": "Volume I, pp. 154–189"},
    {"slug": "i-anacardiaceae", "kind": "entry", "entry": "i-anacardiaceae", "vol": "I",
     "pages": list(range(190, 205)), "source": "itkin", "title": "Anacardiaceae (Pistachio Family)",
     "short": "Vol. I: Anacardiaceae", "sub": "Volume I, pp. 190–204"},
    {"slug": "i-apocynaceae", "kind": "entry", "entry": "i-apocynaceae", "vol": "I",
     "pages": list(range(205, 213)), "source": "itkin", "title": "Apocynaceae (Oleander Family)",
     "short": "Vol. I: Apocynaceae", "sub": "Volume I, pp. 205–212"},
    {"slug": "i-araceae", "kind": "entry", "entry": "i-araceae", "vol": "I",
     "pages": list(range(213, 219)), "source": "itkin", "title": "Araceae (Arum Family)",
     "short": "Vol. I: Araceae", "sub": "Volume I, pp. 213–218"},
    {"slug": "i-araliaceae", "kind": "entry", "entry": "i-araliaceae", "vol": "I",
     "pages": list(range(219, 222)), "source": "itkin", "title": "Araliaceae (Ivy Family)",
     "short": "Vol. I: Araliaceae", "sub": "Volume I, pp. 219–221"},
    {"slug": "i-aristolochiaceae", "kind": "entry", "entry": "i-aristolochiaceae", "vol": "I",
     "pages": list(range(222, 224)), "source": "itkin", "title": "Aristolochiaceae (Birthwort Family)",
     "short": "Vol. I: Aristolochiaceae", "sub": "Volume I, pp. 222–223"},
    {"slug": "i-artocarpaceae-1", "kind": "entry", "entry": "i-artocarpaceae-1", "vol": "I",
     "pages": list(range(224, 255)), "source": "itkin", "title": "Artocarpaceae (Fig Family), 1: The Fig",
     "short": "Vol. I: Fig Family, 1", "sub": "Volume I, pp. 224–254"},
    {"slug": "i-artocarpaceae-2", "kind": "entry", "entry": "i-artocarpaceae-2", "vol": "I",
     "pages": list(range(255, 281)), "source": "itkin", "title": "Artocarpaceae (Fig Family), 2: Hemp, Hops, Mulberry, Sycamore",
     "short": "Vol. I: Fig Family, 2", "sub": "Volume I, pp. 255–280"},
    {"slug": "i-asclepiadaceae", "kind": "entry", "entry": "i-asclepiadaceae", "vol": "I",
     "pages": list(range(281, 287)), "source": "itkin", "title": "Asclepiadaceae (Milkweed Family)",
     "short": "Vol. I: Asclepiadaceae", "sub": "Volume I, pp. 281–286"},
    {"slug": "i-berberidaceae", "kind": "entry", "entry": "i-berberidaceae", "vol": "I",
     "pages": list(range(287, 290)), "source": "itkin", "title": "Berberidaceae (Barberry Family)",
     "short": "Vol. I: Berberidaceae", "sub": "Volume I, pp. 287–289"},
    {"slug": "i-betulaceae", "kind": "entry", "entry": "i-betulaceae", "vol": "I",
     "pages": list(range(290, 291)), "source": "itkin", "title": "Betulaceae (Birch Family)",
     "short": "Vol. I: Betulaceae", "sub": "Volume I, p. 290"},
    {"slug": "i-borraginaceae", "kind": "entry", "entry": "i-borraginaceae", "vol": "I",
     "pages": list(range(290, 299)), "source": "itkin", "title": "Boraginaceae (Borage Family)", "title_de": "Borraginaceae",
     "short": "Vol. I: Boraginaceae", "sub": "Volume I, pp. 290–298"},
    {"slug": "i-bromeliaceae", "kind": "entry", "entry": "i-bromeliaceae", "vol": "I",
     "pages": list(range(298, 299)), "source": "itkin", "title": "Bromeliaceae (Pineapple Family)",
     "short": "Vol. I: Bromeliaceae", "sub": "Volume I, p. 298"},
    {"slug": "i-burseraceae", "kind": "entry", "entry": "i-burseraceae", "vol": "I",
     "pages": list(range(299, 316)), "source": "itkin", "title": "Burseraceae (Balsam, Myrrh and Frankincense)",
     "short": "Vol. I: Burseraceae", "sub": "Volume I, pp. 299–315"},
    {"slug": "i-buxaceae", "kind": "entry", "entry": "i-buxaceae", "vol": "I",
     "pages": list(range(316, 320)), "source": "itkin", "title": "Buxaceae (Boxwood Family)",
     "short": "Vol. I: Buxaceae", "sub": "Volume I, pp. 316–319"},
    {"slug": "i-cactaceae", "kind": "entry", "entry": "i-cactaceae", "vol": "I",
     "pages": list(range(320, 322)), "source": "itkin", "title": "Cactaceae (Cactus Family)",
     "short": "Vol. I: Cactaceae", "sub": "Volume I, pp. 320–321"},
    {"slug": "i-campanulaceae", "kind": "entry", "entry": "i-campanulaceae", "vol": "I",
     "pages": list(range(321, 322)), "source": "itkin", "title": "Campanulaceae (Bellflower Family)",
     "short": "Vol. I: Campanulaceae", "sub": "Volume I, p. 321"},
    {"slug": "i-capparidaceae", "kind": "entry", "entry": "i-capparidaceae", "vol": "I",
     "pages": list(range(322, 332)), "source": "itkin", "title": "Capparidaceae (Caper Family)",
     "short": "Vol. I: Capparidaceae", "sub": "Volume I, pp. 322–331"},
    {"slug": "i-caprifoliaceae", "kind": "entry", "entry": "i-caprifoliaceae", "vol": "I",
     "pages": list(range(332, 334)), "source": "itkin", "title": "Caprifoliaceae (Honeysuckle Family)",
     "short": "Vol. I: Caprifoliaceae", "sub": "Volume I, pp. 332–333"},
    {"slug": "i-caryophyllaceae", "kind": "entry", "entry": "i-caryophyllaceae", "vol": "I",
     "pages": list(range(334, 337)), "source": "itkin", "title": "Caryophyllaceae (Carnation Family)",
     "short": "Vol. I: Caryophyllaceae", "sub": "Volume I, pp. 334–336"},
    {"slug": "i-casuarinaceae", "kind": "entry", "entry": "i-casuarinaceae", "vol": "I",
     "pages": list(range(337, 338)), "source": "itkin", "title": "Casuarinaceae (She-Oak Family)",
     "short": "Vol. I: Casuarinaceae", "sub": "Volume I, p. 337"},
    {"slug": "i-celastraceae", "kind": "entry", "entry": "i-celastraceae", "vol": "I",
     "pages": list(range(337, 338)), "source": "itkin", "title": "Celastraceae (Spindle Tree Family)",
     "short": "Vol. I: Celastraceae", "sub": "Volume I, p. 337"},
    {"slug": "i-ceratophyllaceae", "kind": "entry", "entry": "i-ceratophyllaceae", "vol": "I",
     "pages": list(range(337, 338)), "source": "itkin", "title": "Ceratophyllaceae (Hornwort Family)",
     "short": "Vol. I: Ceratophyllaceae", "sub": "Volume I, p. 337"},
    {"slug": "i-chenopodiaceae", "kind": "entry", "entry": "i-chenopodiaceae", "vol": "I",
     "pages": list(range(338, 361)), "source": "itkin", "title": "Chenopodiaceae (Beet, Saltbush, Amaranth, Dock)",
     "short": "Vol. I: Chenopodiaceae", "sub": "Volume I, pp. 338–360"},
    {"slug": "i-cistaceae", "kind": "entry", "entry": "i-cistaceae", "vol": "I",
     "pages": list(range(361, 367)), "source": "itkin", "title": "Cistaceae (Rockrose Family)",
     "short": "Vol. I: Cistaceae", "sub": "Volume I, pp. 361–366"},
    {"slug": "i-compositae-1", "kind": "entry", "entry": "i-compositae-1", "vol": "I",
     "pages": list(range(367, 405)), "source": "itkin", "title": "Compositae (Daisy Family), 1: Chamomile, Wormwood, Safflower", "title_de": "Composaceae",
     "short": "Vol. I: Daisy Family, 1", "sub": "Volume I, pp. 367–404"},
    {"slug": "i-compositae-2", "kind": "entry", "entry": "i-compositae-2", "vol": "I",
     "pages": list(range(404, 425)), "source": "itkin", "title": "Compositae (Daisy Family), 2: Thistles, Artichoke, Chicory", "title_de": "Composaceae",
     "short": "Vol. I: Daisy Family, 2", "sub": "Volume I, pp. 404–424"},
    {"slug": "i-compositae-3", "kind": "entry", "entry": "i-compositae-3", "vol": "I",
     "pages": list(range(424, 449)), "source": "itkin", "title": "Compositae (Daisy Family), 3: Lettuce and Bitter Herbs", "title_de": "Composaceae",
     "short": "Vol. I: Daisy Family, 3", "sub": "Volume I, pp. 424–448"},
    {"slug": "i-convolvulaceae", "kind": "entry", "entry": "i-convolvulaceae", "vol": "I",
     "pages": list(range(449, 464)), "source": "itkin", "title": "Convolvulaceae (Bindweed Family)",
     "short": "Vol. I: Convolvulaceae", "sub": "Volume I, pp. 449–463"},
    {"slug": "i-cornaceae", "kind": "entry", "entry": "i-cornaceae", "vol": "I",
     "pages": list(range(464, 466)), "source": "itkin", "title": "Cornaceae (Dogwood Family)",
     "short": "Vol. I: Cornaceae", "sub": "Volume I, pp. 464–465"},
    {"slug": "i-crassulaceae", "kind": "entry", "entry": "i-crassulaceae", "vol": "I",
     "pages": list(range(466, 468)), "source": "itkin", "title": "Crassulaceae (Stonecrop Family)",
     "short": "Vol. I: Crassulaceae", "sub": "Volume I, pp. 466–467"},
    {"slug": "i-cruciferae-1", "kind": "entry", "entry": "i-cruciferae-1", "vol": "I",
     "pages": list(range(468, 506)), "source": "itkin", "title": "Cruciferae (Mustard Family), 1: Cabbage, Turnip, Woad",
     "short": "Vol. I: Mustard Family, 1", "sub": "Volume I, pp. 468–505"},
    {"slug": "i-cruciferae-2", "kind": "entry", "entry": "i-cruciferae-2", "vol": "I",
     "pages": list(range(505, 528)), "source": "itkin", "title": "Cruciferae (Mustard Family), 2: Cress, Radish, Mustard",
     "short": "Vol. I: Mustard Family, 2", "sub": "Volume I, pp. 505–527"},
    {"slug": "i-cucurbitaceae", "kind": "entry", "entry": "i-cucurbitaceae", "vol": "I",
     "pages": list(range(528, 555)), "source": "itkin", "title": "Cucurbitaceae (Gourd Family)",
     "short": "Vol. I: Cucurbitaceae", "sub": "Volume I, pp. 528–554"},
    {"slug": "i-cyperaceae", "kind": "entry", "entry": "i-cyperaceae", "vol": "I",
     "pages": list(range(555, 585)), "source": "itkin", "title": "Cyperaceae (Papyrus and Water Plants)", "title_de": "Cyperaceae und Wasserpflanzen",
     "short": "Vol. I: Cyperaceae", "sub": "Volume I, pp. 555–584"},
    {"slug": "i-dioscoraceae", "kind": "entry", "entry": "i-dioscoraceae", "vol": "I",
     "pages": list(range(585, 586)), "source": "itkin", "title": "Dioscoraceae (Yam Family)",
     "short": "Vol. I: Dioscoraceae", "sub": "Volume I, p. 585"},
    {"slug": "i-dipsacaceae", "kind": "entry", "entry": "i-dipsacaceae", "vol": "I",
     "pages": list(range(586, 588)), "source": "itkin", "title": "Dipsacaceae (Teasel Family)",
     "short": "Vol. I: Dipsacaceae", "sub": "Volume I, pp. 586–587"},
    {"slug": "i-ebenaceae", "kind": "entry", "entry": "i-ebenaceae", "vol": "I",
     "pages": list(range(588, 590)), "source": "itkin", "title": "Ebenaceae (Ebony Family)",
     "short": "Vol. I: Ebenaceae", "sub": "Volume I, pp. 588–589"},
    {"slug": "i-elaeagnaceae", "kind": "entry", "entry": "i-elaeagnaceae", "vol": "I",
     "pages": list(range(590, 591)), "source": "itkin", "title": "Elaeagnaceae (Oleaster Family)",
     "short": "Vol. I: Elaeagnaceae", "sub": "Volume I, p. 590"},
    {"slug": "i-ericaceae", "kind": "entry", "entry": "i-ericaceae", "vol": "I",
     "pages": list(range(591, 594)), "source": "itkin", "title": "Ericaceae (Heath Family)",
     "short": "Vol. I: Ericaceae", "sub": "Volume I, pp. 591–593"},
    {"slug": "i-euphorbiaceae", "kind": "entry", "entry": "i-euphorbiaceae", "vol": "I",
     "pages": list(range(594, 612)), "source": "itkin", "title": "Euphorbiaceae (Spurge Family)",
     "short": "Vol. I: Euphorbiaceae", "sub": "Volume I, pp. 594–611"},
    {"slug": "i-fagaceae", "kind": "entry", "entry": "i-fagaceae", "vol": "I",
     "pages": list(range(612, 635)), "source": "itkin", "title": "Fagaceae (Beech Family: Chestnut, Oak)",
     "short": "Vol. I: Fagaceae", "sub": "Volume I, pp. 612–634"},
    {"slug": "i-ficoideae", "kind": "entry", "entry": "i-ficoideae", "vol": "I",
     "pages": list(range(635, 651)), "source": "itkin", "title": "Ficoideae (Ice Plant and Other Soap Plants)", "title_de": "Ficoideae und andere Seifenpflanzen",
     "short": "Vol. I: Ficoideae", "sub": "Volume I, pp. 635–650"},
    {"slug": "i-fumariaceae", "kind": "entry", "entry": "i-fumariaceae", "vol": "I",
     "pages": list(range(651, 652)), "source": "itkin", "title": "Fumariaceae (Fumitory Family)",
     "short": "Vol. I: Fumariaceae", "sub": "Volume I, p. 651"},
    {"slug": "i-gentianaceae", "kind": "entry", "entry": "i-gentianaceae", "vol": "I",
     "pages": list(range(652, 654)), "source": "itkin", "title": "Gentianaceae (Gentian Family)",
     "short": "Vol. I: Gentianaceae", "sub": "Volume I, pp. 652–653"},
    {"slug": "i-geraniaceae", "kind": "entry", "entry": "i-geraniaceae", "vol": "I",
     "pages": list(range(654, 655)), "source": "itkin", "title": "Geraniaceae (Geranium Family)",
     "short": "Vol. I: Geraniaceae", "sub": "Volume I, p. 654"},
    {"slug": "i-guttiferaceae", "kind": "entry", "entry": "i-guttiferaceae", "vol": "I",
     "pages": list(range(655, 658)), "source": "itkin", "title": "Guttiferaceae (St John's Wort Family)",
     "short": "Vol. I: Guttiferaceae", "sub": "Volume I, pp. 655–657"},
    {"slug": "i-graminaceae-1", "kind": "entry", "entry": "i-graminaceae-1", "vol": "I",
     "pages": list(range(658, 687)), "source": "itkin", "title": "Graminaceae (Grass Family), 1: Reeds",
     "short": "Vol. I: Grass Family, 1", "sub": "Volume I, pp. 658–686"},
    {"slug": "i-graminaceae-2", "kind": "entry", "entry": "i-graminaceae-2", "vol": "I",
     "pages": list(range(686, 708)), "source": "itkin", "title": "Graminaceae (Grass Family), 2: Oats, Scented and Wild Grasses",
     "short": "Vol. I: Grass Family, 2", "sub": "Volume I, pp. 686–707"},
    {"slug": "i-graminaceae-3", "kind": "entry", "entry": "i-graminaceae-3", "vol": "I",
     "pages": list(range(707, 730)), "source": "itkin", "title": "Graminaceae (Grass Family), 3: Barley and Darnel",
     "short": "Vol. I: Grass Family, 3", "sub": "Volume I, pp. 707–729"},
    {"slug": "i-graminaceae-4", "kind": "entry", "entry": "i-graminaceae-4", "vol": "I",
     "pages": list(range(730, 747)), "source": "itkin", "title": "Graminaceae (Grass Family), 4: Rice, Millet, Sorghum",
     "short": "Vol. I: Grass Family, 4", "sub": "Volume I, pp. 730–746"},
    {"slug": "i-graminaceae-5", "kind": "entry", "entry": "i-graminaceae-5", "vol": "I",
     "pages": list(range(746, 766)), "source": "itkin", "title": "Graminaceae (Grass Family), 5: Sugar",
     "short": "Vol. I: Grass Family, 5", "sub": "Volume I, pp. 746–765"},
    {"slug": "i-graminaceae-6", "kind": "entry", "entry": "i-graminaceae-6", "vol": "I",
     "pages": list(range(765, 799)), "source": "itkin", "title": "Graminaceae (Grass Family), 6: Rye and Wheat",
     "short": "Vol. I: Grass Family, 6", "sub": "Volume I, pp. 765–798"},
    {"slug": "i-graminaceae-7", "kind": "entry", "entry": "i-graminaceae-7", "vol": "I",
     "pages": list(range(799, 808)), "source": "itkin", "title": "Graminaceae (Grass Family), 7: Maize; Arabian Grasses",
     "short": "Vol. I: Grass Family, 7", "sub": "Volume I, pp. 799–807"},
]
# Volume IV sections (from Igor Mendel Itkin's CC BY 4.0 digital edition, v1.0.0, DOI 10.5281/zenodo.24701838)
ITKIN_DOI = "https://doi.org/10.5281/zenodo.24701838"
ITKIN_REPO = "https://github.com/mitkin89/loew-flora-der-juden"
ITKIN_CREDIT = (
    'German text from Igor Mendel Itkin (ed.), <i>Immanuel Löw, Die Flora der Juden – digital edition</i>, '
    f'v1.0.0 (2026), <a href="{ITKIN_DOI}">DOI 10.5281/zenodo.24701838</a> '
    '(<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>); '
    'all <code>[?]</code> readings and footnotes checked against the Frankfurt UB IIIF scans.'
)
VOL2_DOCS = [
    {"slug": "ii-iridaceae", "kind": "entry", "entry": "ii-iridaceae", "vol": "II",
     "pages": list(range(1, 29)), "source": "itkin", "title": "Iridaceae (Iris Family): Iris and Saffron",
     "short": "Vol. II: Iridaceae", "sub": "Volume II, pp. 1–28"},
    {"slug": "ii-juglandaceae", "kind": "entry", "entry": "ii-juglandaceae", "vol": "II",
     "pages": list(range(29, 65)), "source": "itkin", "title": "Juglandaceae (Walnut Family), with Nutmeg",
     "short": "Vol. II: Juglandaceae", "sub": "Volume II, pp. 29–64"},
    {"slug": "ii-labiatae-1", "kind": "entry", "entry": "ii-labiatae-1", "vol": "II",
     "pages": list(range(65, 85)), "source": "itkin", "title": "Labiatae (Mint Family), 1: The Names",
     "short": "Vol. II: Mint Family, 1", "sub": "Volume II, pp. 65–84"},
    {"slug": "ii-labiatae-2", "kind": "entry", "entry": "ii-labiatae-2", "vol": "II",
     "pages": list(range(84, 107)), "source": "itkin", "title": "Labiatae (Mint Family), 2: Hyssop",
     "short": "Vol. II: Mint Family, 2", "sub": "Volume II, pp. 84–106"},
    {"slug": "ii-lauraceae", "kind": "entry", "entry": "ii-lauraceae", "vol": "II",
     "pages": list(range(107, 125)), "source": "itkin", "title": "Lauraceae (Laurel Family)",
     "short": "Vol. II: Lauraceae", "sub": "Volume II, pp. 107–124"},
    {"slug": "ii-liliaceae-1", "kind": "entry", "entry": "ii-liliaceae-1", "vol": "II",
     "pages": list(range(125, 139)), "source": "itkin", "title": "Liliaceae (Lily Family), 1: Onion and Leek",
     "short": "Vol. II: Lily Family, 1", "sub": "Volume II, pp. 125–138"},
    {"slug": "ii-liliaceae-2", "kind": "entry", "entry": "ii-liliaceae-2", "vol": "II",
     "pages": list(range(138, 153)), "source": "itkin", "title": "Liliaceae (Lily Family), 2: Garlic and Aloe",
     "short": "Vol. II: Lily Family, 2", "sub": "Volume II, pp. 138–152"},
    {"slug": "ii-liliaceae-3", "kind": "entry", "entry": "ii-liliaceae-3", "vol": "II",
     "pages": list(range(152, 161)), "source": "itkin", "title": "Liliaceae (Lily Family), 3: Asphodel and Autumn Crocus",
     "short": "Vol. II: Lily Family, 3", "sub": "Volume II, pp. 152–160"},
    {"slug": "ii-liliaceae-4", "kind": "entry", "entry": "ii-liliaceae-4", "vol": "II",
     "pages": list(range(160, 185)), "source": "itkin", "title": "Liliaceae (Lily Family), 4: The Lily",
     "short": "Vol. II: Lily Family, 4", "sub": "Volume II, pp. 160–184"},
    {"slug": "ii-liliaceae-5", "kind": "entry", "entry": "ii-liliaceae-5", "vol": "II",
     "pages": list(range(184, 195)), "source": "itkin", "title": "Liliaceae (Lily Family), 5: Grape Hyacinth, Star-of-Bethlehem, Squill",
     "short": "Vol. II: Lily Family, 5", "sub": "Volume II, pp. 184–194"},
    {"slug": "ii-liliaceae-6", "kind": "entry", "entry": "ii-liliaceae-6", "vol": "II",
     "pages": list(range(195, 208)), "source": "itkin", "title": "Liliaceae (Lily Family), 6: Asparagus, Butcher’s Broom, Narcissus",
     "short": "Vol. II: Lily Family, 6", "sub": "Volume II, pp. 195–207"},
    {"slug": "ii-linaceae", "kind": "entry", "entry": "ii-linaceae", "vol": "II",
     "pages": list(range(208, 217)), "source": "itkin", "title": "Linaceae (Flax Family)",
     "short": "Vol. II: Linaceae", "sub": "Volume II, pp. 208–216"},
    {"slug": "ii-loranthaceae", "kind": "entry", "entry": "ii-loranthaceae", "vol": "II",
     "pages": list(range(217, 218)), "source": "itkin", "title": "Loranthaceae (Mistletoe Family)",
     "short": "Vol. II: Loranthaceae", "sub": "Volume II, p. 217"},
    {"slug": "ii-lythrariaceae", "kind": "entry", "entry": "ii-lythrariaceae", "vol": "II",
     "pages": list(range(218, 226)), "source": "itkin", "title": "Lythrariaceae (Loosestrife Family): Henna",
     "short": "Vol. II: Lythrariaceae", "sub": "Volume II, pp. 218–225"},
    {"slug": "ii-malvaceae", "kind": "entry", "entry": "ii-malvaceae", "vol": "II",
     "pages": list(range(226, 251)), "source": "itkin", "title": "Malvaceae (Mallow Family): Cotton and Mallow",
     "short": "Vol. II: Malvaceae", "sub": "Volume II, pp. 226–250"},
    {"slug": "ii-meliaceae", "kind": "entry", "entry": "ii-meliaceae", "vol": "II",
     "pages": list(range(251, 252)), "source": "itkin", "title": "Meliaceae (Mahogany Family)",
     "short": "Vol. II: Meliaceae", "sub": "Volume II, p. 251"},
    {"slug": "ii-menispermaceae", "kind": "entry", "entry": "ii-menispermaceae", "vol": "II",
     "pages": list(range(252, 253)), "source": "itkin", "title": "Menispermaceae (Moonseed Family)",
     "short": "Vol. II: Menispermaceae", "sub": "Volume II, p. 252"},
    {"slug": "ii-musaceae", "kind": "entry", "entry": "ii-musaceae", "vol": "II",
     "pages": list(range(253, 257)), "source": "itkin", "title": "Musaceae (Banana Family)",
     "short": "Vol. II: Musaceae", "sub": "Volume II, pp. 253–256"},
    {"slug": "ii-myrtaceae", "kind": "entry", "entry": "ii-myrtaceae", "vol": "II",
     "pages": list(range(257, 280)), "source": "itkin", "title": "Myrtaceae (Myrtle Family): Myrtle and Clove",
     "short": "Vol. II: Myrtaceae", "sub": "Volume II, pp. 257–279"},
    {"slug": "ii-nyctaginaceae", "kind": "entry", "entry": "ii-nyctaginaceae", "vol": "II",
     "pages": list(range(279, 280)), "source": "itkin", "title": "Nyctaginaceae (Four-o’clock Family)",
     "short": "Vol. II: Nyctaginaceae", "sub": "Volume II, p. 279"},
    {"slug": "ii-nymphaeaceae", "kind": "entry", "entry": "ii-nymphaeaceae", "vol": "II",
     "pages": list(range(280, 284)), "source": "itkin", "title": "Nymphaeaceae (Water-lily Family)",
     "short": "Vol. II: Nymphaeaceae", "sub": "Volume II, pp. 280–283"},
    {"slug": "ii-ochnaceae", "kind": "entry", "entry": "ii-ochnaceae", "vol": "II",
     "pages": list(range(283, 284)), "source": "itkin", "title": "Ochnaceae (Ochna Family)",
     "short": "Vol. II: Ochnaceae", "sub": "Volume II, p. 283"},
    {"slug": "ii-onagraceae", "kind": "entry", "entry": "ii-onagraceae", "vol": "II",
     "pages": list(range(284, 286)), "source": "itkin", "title": "Onagraceae (Willowherb Family)",
     "short": "Vol. II: Onagraceae", "sub": "Volume II, pp. 284–285"},
    {"slug": "ii-oleaceae", "kind": "entry", "entry": "ii-oleaceae", "vol": "II",
     "pages": list(range(286, 296)), "source": "itkin", "title": "Oleaceae (Olive Family)",
     "short": "Vol. II: Oleaceae", "sub": "Volume II, pp. 286–295"},
    {"slug": "ii-orchidaceae", "kind": "entry", "entry": "ii-orchidaceae", "vol": "II",
     "pages": list(range(296, 299)), "source": "itkin", "title": "Orchidaceae (Orchid Family)",
     "short": "Vol. II: Orchidaceae", "sub": "Volume II, pp. 296–298"},
    {"slug": "ii-orobanchaceae", "kind": "entry", "entry": "ii-orobanchaceae", "vol": "II",
     "pages": list(range(299, 302)), "source": "itkin", "title": "Orobanchaceae (Broomrape Family)",
     "short": "Vol. II: Orobanchaceae", "sub": "Volume II, pp. 299–301"},
    {"slug": "ii-oxalidaceae", "kind": "entry", "entry": "ii-oxalidaceae", "vol": "II",
     "pages": list(range(301, 302)), "source": "itkin", "title": "Oxalidaceae (Wood-sorrel Family)",
     "short": "Vol. II: Oxalidaceae", "sub": "Volume II, p. 301"},
    {"slug": "ii-palmae-1", "kind": "entry", "entry": "ii-palmae-1", "vol": "II",
     "pages": list(range(302, 318)), "source": "itkin", "title": "Palmaceae (Palm Family), 1: Kinds, Lands and Names",
     "short": "Vol. II: Palm Family, 1", "sub": "Volume II, pp. 302–317"},
    {"slug": "ii-palmae-2", "kind": "entry", "entry": "ii-palmae-2", "vol": "II",
     "pages": list(range(317, 334)), "source": "itkin", "title": "Palmaceae (Palm Family), 2: The Tree and Its Leaves",
     "short": "Vol. II: Palm Family, 2", "sub": "Volume II, pp. 317–333"},
    {"slug": "ii-palmae-3", "kind": "entry", "entry": "ii-palmae-3", "vol": "II",
     "pages": list(range(333, 354)), "source": "itkin", "title": "Palmaceae (Palm Family), 3: Blossom, Dates and Baskets",
     "short": "Vol. II: Palm Family, 3", "sub": "Volume II, pp. 333–353"},
    {"slug": "ii-palmae-4", "kind": "entry", "entry": "ii-palmae-4", "vol": "II",
     "pages": list(range(353, 363)), "source": "itkin", "title": "Palmaceae (Palm Family), 4: Symbol and Lore",
     "short": "Vol. II: Palm Family, 4", "sub": "Volume II, pp. 353–362"},
    {"slug": "ii-papaveraceae", "kind": "entry", "entry": "ii-papaveraceae", "vol": "II",
     "pages": list(range(363, 376)), "source": "itkin", "title": "Papaveraceae (Poppy Family)",
     "short": "Vol. II: Papaveraceae", "sub": "Volume II, pp. 363–375"},
    {"slug": "ii-papilionaceae-1", "kind": "entry", "entry": "ii-papilionaceae-1", "vol": "II",
     "pages": list(range(376, 394)), "source": "itkin", "title": "Papilionaceae (Legume Family), 1: Acacia",
     "short": "Vol. II: Legume Family, 1", "sub": "Volume II, pp. 376–393"},
    {"slug": "ii-papilionaceae-2", "kind": "entry", "entry": "ii-papilionaceae-2", "vol": "II",
     "pages": list(range(393, 408)), "source": "itkin", "title": "Papilionaceae (Legume Family), 2: The Carob",
     "short": "Vol. II: Legume Family, 2", "sub": "Volume II, pp. 393–407"},
    {"slug": "ii-papilionaceae-3", "kind": "entry", "entry": "ii-papilionaceae-3", "vol": "II",
     "pages": list(range(407, 420)), "source": "itkin", "title": "Papilionaceae (Legume Family), 3: Cassia, Tamarind, Camel Thorn",
     "short": "Vol. II: Legume Family, 3", "sub": "Volume II, pp. 407–419"},
    {"slug": "ii-papilionaceae-4", "kind": "entry", "entry": "ii-papilionaceae-4", "vol": "II",
     "pages": list(range(419, 438)), "source": "itkin", "title": "Papilionaceae (Legume Family), 4: Tragacanth, Chickpea, Licorice",
     "short": "Vol. II: Legume Family, 4", "sub": "Volume II, pp. 419–437"},
    {"slug": "ii-papilionaceae-5", "kind": "entry", "entry": "ii-papilionaceae-5", "vol": "II",
     "pages": list(range(437, 453)), "source": "itkin", "title": "Papilionaceae (Legume Family), 5: Grass Pea and Lentil",
     "short": "Vol. II: Legume Family, 5", "sub": "Volume II, pp. 437–452"},
    {"slug": "ii-papilionaceae-6", "kind": "entry", "entry": "ii-papilionaceae-6", "vol": "II",
     "pages": list(range(452, 474)), "source": "itkin", "title": "Papilionaceae (Legume Family), 6: Lupine, Lucerne, Broom",
     "short": "Vol. II: Legume Family, 6", "sub": "Volume II, pp. 452–473"},
    {"slug": "ii-papilionaceae-7", "kind": "entry", "entry": "ii-papilionaceae-7", "vol": "II",
     "pages": list(range(473, 492)), "source": "itkin", "title": "Papilionaceae (Legume Family), 7: Clover, Fenugreek, Vetch",
     "short": "Vol. II: Legume Family, 7", "sub": "Volume II, pp. 473–491"},
    {"slug": "ii-papilionaceae-8", "kind": "entry", "entry": "ii-papilionaceae-8", "vol": "II",
     "pages": list(range(492, 506)), "source": "itkin", "title": "Papilionaceae (Legume Family), 8: The Broad Bean",
     "short": "Vol. II: Legume Family, 8", "sub": "Volume II, pp. 492–505"},
    {"slug": "ii-papilionaceae-9", "kind": "entry", "entry": "ii-papilionaceae-9", "vol": "II",
     "pages": list(range(505, 524)), "source": "itkin", "title": "Papilionaceae (Legume Family), 9: Cowpea; Arabic Names",
     "short": "Vol. II: Legume Family, 9", "sub": "Volume II, pp. 505–523"},
    {"slug": "ii-nachtraege", "kind": "entry", "entry": "ii-nachtraege", "vol": "II",
     "pages": list(range(524, 531)), "source": "itkin", "title": "Addenda to Volume II",
     "title_de": "Nachträge", "short": "Vol. II: Addenda", "sub": "Volume II, pp. 524–530"},
    {"slug": "ii-berichtigungen", "kind": "entry", "entry": "ii-berichtigungen", "vol": "II",
     "pages": list(range(531, 532)), "source": "itkin", "title": "Corrections to Volume II",
     "title_de": "Berichtigungen", "short": "Vol. II: Corrections", "sub": "Volume II, p. 531"},
]
VOL3_DOCS = [
    {"slug": "iii-pedaliaceae", "kind": "entry", "entry": "iii-pedaliaceae", "vol": "III",
     "pages": list(range(1, 12)), "source": "itkin", "title": "Pedaliaceae (Sesame Family)",
     "short": "Vol. III: Sesame Family", "sub": "Volume III, pp. 1–11"},
    {"slug": "iii-phytolaccaceae", "kind": "entry", "entry": "iii-phytolaccaceae", "vol": "III",
     "pages": list(range(12, 13)), "source": "itkin", "title": "Phytolaccaceae (Pokeweed Family)",
     "short": "Vol. III: Phytolaccaceae", "sub": "Volume III, p. 12"},
    {"slug": "iii-pinaceae-1", "kind": "entry", "entry": "iii-pinaceae-1", "vol": "III",
     "pages": list(range(13, 27)), "source": "itkin", "title": "Pinaceae (Pine Family), 1: The Cedar",
     "short": "Vol. III: Pine Family, 1", "sub": "Volume III, pp. 13–26"},
    {"slug": "iii-pinaceae-2", "kind": "entry", "entry": "iii-pinaceae-2", "vol": "III",
     "pages": list(range(26, 41)), "source": "itkin", "title": "Pinaceae (Pine Family), 2: Cypress, Juniper, Fir",
     "short": "Vol. III: Pine Family, 2", "sub": "Volume III, pp. 26–40"},
    {"slug": "iii-pinaceae-3", "kind": "entry", "entry": "iii-pinaceae-3", "vol": "III",
     "pages": list(range(40, 49)), "source": "itkin", "title": "Pinaceae (Pine Family), 3: Pine; Related Families",
     "short": "Vol. III: Pine Family, 3", "sub": "Volume III, pp. 40–48"},
    {"slug": "iii-piperaceae", "kind": "entry", "entry": "iii-piperaceae", "vol": "III",
     "pages": list(range(49, 63)), "source": "itkin", "title": "Piperaceae (Pepper Family)",
     "short": "Vol. III: Pepper Family", "sub": "Volume III, pp. 49–62"},
    {"slug": "iii-plantaginaceae", "kind": "entry", "entry": "iii-plantaginaceae", "vol": "III",
     "pages": list(range(63, 65)), "source": "itkin", "title": "Plantaginaceae (Plantain Family)",
     "short": "Vol. III: Plantaginaceae", "sub": "Volume III, pp. 63–64"},
    {"slug": "iii-platanaceae", "kind": "entry", "entry": "iii-platanaceae", "vol": "III",
     "pages": list(range(65, 68)), "source": "itkin", "title": "Platanaceae (Plane-Tree Family)",
     "short": "Vol. III: Platanaceae", "sub": "Volume III, pp. 65–67"},
    {"slug": "iii-plumbaginaceae", "kind": "entry", "entry": "iii-plumbaginaceae", "vol": "III",
     "pages": list(range(68, 70)), "source": "itkin", "title": "Plumbaginaceae (Leadwort Family)",
     "short": "Vol. III: Plumbaginaceae", "sub": "Volume III, pp. 68–69"},
    {"slug": "iii-portulacaceae", "kind": "entry", "entry": "iii-portulacaceae", "vol": "III",
     "pages": list(range(70, 76)), "source": "itkin", "title": "Portulacaceae (Purslane Family)",
     "short": "Vol. III: Purslane Family", "sub": "Volume III, pp. 70–75"},
    {"slug": "iii-primulaceae", "kind": "entry", "entry": "iii-primulaceae", "vol": "III",
     "pages": list(range(76, 80)), "source": "itkin", "title": "Primulaceae (Primrose Family)",
     "short": "Vol. III: Primulaceae", "sub": "Volume III, pp. 76–79"},
    {"slug": "iii-punicaceae-1", "kind": "entry", "entry": "iii-punicaceae-1", "vol": "III",
     "pages": list(range(80, 93)), "source": "itkin", "title": "Punicaceae (Pomegranate Family), 1: Tree and Fruit",
     "short": "Vol. III: Pomegranate, 1", "sub": "Volume III, pp. 80–92"},
    {"slug": "iii-punicaceae-2", "kind": "entry", "entry": "iii-punicaceae-2", "vol": "III",
     "pages": list(range(92, 103)), "source": "itkin", "title": "Punicaceae (Pomegranate Family), 2: Blossom, Peel, Seeds; Uses",
     "short": "Vol. III: Pomegranate, 2", "sub": "Volume III, pp. 92–102"},
    {"slug": "iii-punicaceae-3", "kind": "entry", "entry": "iii-punicaceae-3", "vol": "III",
     "pages": list(range(102, 114)), "source": "itkin", "title": "Punicaceae (Pomegranate Family), 3: Food, Ritual, Symbol, Poetry",
     "short": "Vol. III: Pomegranate, 3", "sub": "Volume III, pp. 102–113"},
    {"slug": "iii-ranunculaceae", "kind": "entry", "entry": "iii-ranunculaceae", "vol": "III",
     "pages": list(range(114, 127)), "source": "itkin", "title": "Ranunculaceae (Buttercup Family)",
     "short": "Vol. III: Buttercup Family", "sub": "Volume III, pp. 114–126"},
    {"slug": "iii-resedaceae", "kind": "entry", "entry": "iii-resedaceae", "vol": "III",
     "pages": list(range(127, 133)), "source": "itkin", "title": "Resedaceae (Mignonette Family)",
     "short": "Vol. III: Resedaceae", "sub": "Volume III, pp. 127–132"},
    {"slug": "iii-rhamnaceae", "kind": "entry", "entry": "iii-rhamnaceae", "vol": "III",
     "pages": list(range(133, 142)), "source": "itkin", "title": "Rhamnaceae (Buckthorn Family)",
     "short": "Vol. III: Buckthorn Family", "sub": "Volume III, pp. 133–141"},
    {"slug": "iii-rosaceae-1", "kind": "entry", "entry": "iii-rosaceae-1", "vol": "III",
     "pages": list(range(142, 156)), "source": "itkin", "title": "Rosaceae (Rose Family), 1: The Almond",
     "short": "Vol. III: Almond", "sub": "Volume III, pp. 142–155"},
    {"slug": "iii-rosaceae-2", "kind": "entry", "entry": "iii-rosaceae-2", "vol": "III",
     "pages": list(range(155, 164)), "source": "itkin", "title": "Rosaceae (Rose Family), 2: Apricot, Peach, Mahaleb Cherry",
     "short": "Vol. III: Apricot, Peach", "sub": "Volume III, pp. 155–163"},
    {"slug": "iii-rosaceae-3", "kind": "entry", "entry": "iii-rosaceae-3", "vol": "III",
     "pages": list(range(163, 176)), "source": "itkin", "title": "Rosaceae (Rose Family), 3: Plum and Cherry",
     "short": "Vol. III: Plum, Cherry", "sub": "Volume III, pp. 163–175"},
    {"slug": "iii-rosaceae-4", "kind": "entry", "entry": "iii-rosaceae-4", "vol": "III",
     "pages": list(range(175, 194)), "source": "itkin", "title": "Rosaceae (Rose Family), 4: Bramble and Small Herbs",
     "short": "Vol. III: Bramble", "sub": "Volume III, pp. 175–193"},
    {"slug": "iii-rosaceae-5", "kind": "entry", "entry": "iii-rosaceae-5", "vol": "III",
     "pages": list(range(193, 203)), "source": "itkin", "title": "Rosaceae (Rose Family), 5: The Rose: Names, Rose Oil, Rose Water",
     "short": "Vol. III: Rose, 1", "sub": "Volume III, pp. 193–202"},
    {"slug": "iii-rosaceae-6", "kind": "entry", "entry": "iii-rosaceae-6", "vol": "III",
     "pages": list(range(202, 212)), "source": "itkin", "title": "Rosaceae (Rose Family), 6: The Rose in Poetry, Legend, and Medicine",
     "short": "Vol. III: Rose, 2", "sub": "Volume III, pp. 202–211"},
    {"slug": "iii-rosaceae-7", "kind": "entry", "entry": "iii-rosaceae-7", "vol": "III",
     "pages": list(range(211, 223)), "source": "itkin", "title": "Rosaceae (Rose Family), 7: The Apple: Bible, Names, Law, Poetry",
     "short": "Vol. III: Apple, 1", "sub": "Volume III, pp. 211–222"},
    {"slug": "iii-rosaceae-8", "kind": "entry", "entry": "iii-rosaceae-8", "vol": "III",
     "pages": list(range(222, 236)), "source": "itkin", "title": "Rosaceae (Rose Family), 8: The Apple: Aggadah, Custom, Glosses",
     "short": "Vol. III: Apple, 2", "sub": "Volume III, pp. 222–235"},
    {"slug": "iii-rosaceae-9", "kind": "entry", "entry": "iii-rosaceae-9", "vol": "III",
     "pages": list(range(235, 245)), "source": "itkin", "title": "Rosaceae (Rose Family), 9: Pear and Quince",
     "short": "Vol. III: Pear, Quince", "sub": "Volume III, pp. 235–244"},
    {"slug": "iii-rosaceae-10", "kind": "entry", "entry": "iii-rosaceae-10", "vol": "III",
     "pages": list(range(244, 260)), "source": "itkin", "title": "Rosaceae (Rose Family), 10: Azarole, Medlar, and Others",
     "short": "Vol. III: Azarole, Medlar", "sub": "Volume III, pp. 244–259"},
    {"slug": "iii-rubiaceae-1", "kind": "entry", "entry": "iii-rubiaceae-1", "vol": "III",
     "pages": list(range(260, 270)), "source": "itkin", "title": "Rubiaceae (Madder Family), 1: Cinchona and Coffee",
     "short": "Vol. III: Coffee", "sub": "Volume III, pp. 260–269"},
    {"slug": "iii-rubiaceae-2", "kind": "entry", "entry": "iii-rubiaceae-2", "vol": "III",
     "pages": list(range(269, 278)), "source": "itkin", "title": "Rubiaceae (Madder Family), 2: Bedstraw and Madder",
     "short": "Vol. III: Madder", "sub": "Volume III, pp. 269–277"},
    {"slug": "iii-rutaceae-1", "kind": "entry", "entry": "iii-rutaceae-1", "vol": "III",
     "pages": list(range(278, 290)), "source": "itkin", "title": "Rutaceae (Citrus Family), 1: The Etrog: History, Names, the Bible",
     "short": "Vol. III: Etrog, 1", "sub": "Volume III, pp. 278–289"},
    {"slug": "iii-rutaceae-2", "kind": "entry", "entry": "iii-rutaceae-2", "vol": "III",
     "pages": list(range(289, 301)), "source": "itkin", "title": "Rutaceae (Citrus Family), 2: The Etrog: Law, Disputes, Trade",
     "short": "Vol. III: Etrog, 2", "sub": "Volume III, pp. 289–300"},
    {"slug": "iii-rutaceae-3", "kind": "entry", "entry": "iii-rutaceae-3", "vol": "III",
     "pages": list(range(300, 312)), "source": "itkin", "title": "Rutaceae (Citrus Family), 3: The Etrog: Parts, Food, Aggadah, Kabbalah",
     "short": "Vol. III: Etrog, 3", "sub": "Volume III, pp. 300–311"},
    {"slug": "iii-rutaceae-4", "kind": "entry", "entry": "iii-rutaceae-4", "vol": "III",
     "pages": list(range(311, 322)), "source": "itkin", "title": "Rutaceae (Citrus Family), 4: Folklore, Art, Lemon, Orange; Rue",
     "short": "Vol. III: Lemon, Orange, Rue", "sub": "Volume III, pp. 311–321"},
    {"slug": "iii-salicaceae", "kind": "entry", "entry": "iii-salicaceae", "vol": "III",
     "pages": list(range(322, 341)), "source": "itkin", "title": "Salicaceae (Willow Family)",
     "short": "Vol. III: Willow Family", "sub": "Volume III, pp. 322–340"},
    {"slug": "iii-santalaceae", "kind": "entry", "entry": "iii-santalaceae", "vol": "III",
     "pages": list(range(341, 347)), "source": "itkin", "title": "Santalaceae (Sandalwood Family)",
     "short": "Vol. III: Sandalwood Family", "sub": "Volume III, pp. 341–346"},
    {"slug": "iii-sapotaceae", "kind": "entry", "entry": "iii-sapotaceae", "vol": "III",
     "pages": list(range(347, 350)), "source": "itkin", "title": "Sapotaceae (Sapodilla Family)",
     "short": "Vol. III: Sapotaceae", "sub": "Volume III, pp. 347–349"},
    {"slug": "iii-scrophulariaceae", "kind": "entry", "entry": "iii-scrophulariaceae", "vol": "III",
     "pages": list(range(350, 353)), "source": "itkin", "title": "Scrophulariaceae (Figwort Family)",
     "short": "Vol. III: Figwort Family", "sub": "Volume III, pp. 350–352"},
    {"slug": "iii-solanaceae-1", "kind": "entry", "entry": "iii-solanaceae-1", "vol": "III",
     "pages": list(range(353, 364)), "source": "itkin", "title": "Solanaceae (Nightshade Family), 1: Henbane, Pepper, Boxthorn, Tomato",
     "short": "Vol. III: Nightshade Family, 1", "sub": "Volume III, pp. 353–363"},
    {"slug": "iii-solanaceae-2", "kind": "entry", "entry": "iii-solanaceae-2", "vol": "III",
     "pages": list(range(363, 376)), "source": "itkin", "title": "Solanaceae (Nightshade Family), 2: Mandrake and Tobacco",
     "short": "Vol. III: Mandrake, Tobacco", "sub": "Volume III, pp. 363–375"},
    {"slug": "iii-solanaceae-3", "kind": "entry", "entry": "iii-solanaceae-3", "vol": "III",
     "pages": list(range(375, 385)), "source": "itkin", "title": "Solanaceae (Nightshade Family), 3: Eggplant, Black Nightshade, Potato",
     "short": "Vol. III: Eggplant, Potato", "sub": "Volume III, pp. 375–384"},
    {"slug": "iii-sterculiaceae", "kind": "entry", "entry": "iii-sterculiaceae", "vol": "III",
     "pages": list(range(385, 388)), "source": "itkin", "title": "Sterculiaceae (Cacao Family)",
     "short": "Vol. III: Cacao", "sub": "Volume III, pp. 385–387"},
    {"slug": "iii-styracaceae", "kind": "entry", "entry": "iii-styracaceae", "vol": "III",
     "pages": list(range(388, 398)), "source": "itkin", "title": "Styracaceae (Storax Family)",
     "short": "Vol. III: Storax", "sub": "Volume III, pp. 388–397"},
    {"slug": "iii-tamaricaceae", "kind": "entry", "entry": "iii-tamaricaceae", "vol": "III",
     "pages": list(range(398, 405)), "source": "itkin", "title": "Tamaricaceae (Tamarisk Family)",
     "short": "Vol. III: Tamarisk", "sub": "Volume III, pp. 398–404"},
    {"slug": "iii-ternstroemiaceae", "kind": "entry", "entry": "iii-ternstroemiaceae", "vol": "III",
     "pages": list(range(405, 408)), "source": "itkin", "title": "Ternströmiaceae (Tea Family)",
     "short": "Vol. III: Tea", "sub": "Volume III, pp. 405–407"},
    {"slug": "iii-thymelaeaceae", "kind": "entry", "entry": "iii-thymelaeaceae", "vol": "III",
     "pages": list(range(408, 416)), "source": "itkin", "title": "Thymelaeaceae (Daphne Family)",
     "short": "Vol. III: Daphne Family", "sub": "Volume III, pp. 408–415"},
    {"slug": "iii-ulmaceae", "kind": "entry", "entry": "iii-ulmaceae", "vol": "III",
     "pages": list(range(416, 420)), "source": "itkin", "title": "Ulmaceae (Elm Family)",
     "short": "Vol. III: Elm Family", "sub": "Volume III, pp. 416–419"},
    {"slug": "iii-umbelliferae-1", "kind": "entry", "entry": "iii-umbelliferae-1", "vol": "III",
     "pages": list(range(420, 436)), "source": "itkin", "title": "Umbelliferae (Carrot Family), 1: Ammi, Celery, Parsley",
     "short": "Vol. III: Celery, Parsley", "sub": "Volume III, pp. 420–435"},
    {"slug": "iii-umbelliferae-2", "kind": "entry", "entry": "iii-umbelliferae-2", "vol": "III",
     "pages": list(range(435, 448)), "source": "itkin", "title": "Umbelliferae (Carrot Family), 2: Caraway, Cumin, Hemlock, Coriander",
     "short": "Vol. III: Cumin, Coriander", "sub": "Volume III, pp. 435–447"},
    {"slug": "iii-umbelliferae-3", "kind": "entry", "entry": "iii-umbelliferae-3", "vol": "III",
     "pages": list(range(447, 461)), "source": "itkin", "title": "Umbelliferae (Carrot Family), 3: Carrot, Asafoetida, Galbanum",
     "short": "Vol. III: Carrot, Galbanum", "sub": "Volume III, pp. 447–460"},
    {"slug": "iii-umbelliferae-4", "kind": "entry", "entry": "iii-umbelliferae-4", "vol": "III",
     "pages": list(range(460, 478)), "source": "itkin", "title": "Umbelliferae (Carrot Family), 4: Fennel, Anise, Dill; the Arabic Names",
     "short": "Vol. III: Fennel, Anise", "sub": "Volume III, pp. 460–477"},
    {"slug": "iii-urticaceae", "kind": "entry", "entry": "iii-urticaceae", "vol": "III",
     "pages": list(range(478, 482)), "source": "itkin", "title": "Urticaceae (Nettle Family)",
     "short": "Vol. III: Nettle Family", "sub": "Volume III, pp. 478–481"},
    {"slug": "iii-valerianaceae", "kind": "entry", "entry": "iii-valerianaceae", "vol": "III",
     "pages": list(range(482, 489)), "source": "itkin", "title": "Valerianaceae (Valerian Family)",
     "short": "Vol. III: Nard", "sub": "Volume III, pp. 482–488"},
    {"slug": "iii-verbenaceae", "kind": "entry", "entry": "iii-verbenaceae", "vol": "III",
     "pages": list(range(489, 495)), "source": "itkin", "title": "Verbenaceae (Verbena Family)",
     "short": "Vol. III: Verbena Family", "sub": "Volume III, pp. 489–494"},
    {"slug": "iii-violaceae", "kind": "entry", "entry": "iii-violaceae", "vol": "III",
     "pages": list(range(495, 497)), "source": "itkin", "title": "Violaceae (Violet Family)",
     "short": "Vol. III: Violet", "sub": "Volume III, pp. 495–496"},
    {"slug": "iii-zingiberaceae", "kind": "entry", "entry": "iii-zingiberaceae", "vol": "III",
     "pages": list(range(497, 506)), "source": "itkin", "title": "Zingiberaceae (Ginger Family)",
     "short": "Vol. III: Ginger Family", "sub": "Volume III, pp. 497–505"},
    {"slug": "iii-zygophyllaceae", "kind": "entry", "entry": "iii-zygophyllaceae", "vol": "III",
     "pages": list(range(506, 514)), "source": "itkin", "title": "Zygophyllaceae (Caltrop Family)",
     "short": "Vol. III: Caltrop Family", "sub": "Volume III, pp. 506–513"},
    {"slug": "iii-nachtraege", "kind": "entry", "entry": "iii-nachtraege", "vol": "III",
     "pages": list(range(514, 519)), "source": "itkin", "title": "Addenda to Volume III",
     "title_de": "Nachträge", "short": "Vol. III: Addenda", "sub": "Volume III, pp. 514–518"},
    {"slug": "iii-berichtigungen", "kind": "entry", "entry": "iii-berichtigungen", "vol": "III",
     "pages": list(range(519, 520)), "source": "itkin", "title": "Corrections to Volume III",
     "title_de": "Berichtigungen", "short": "Vol. III: Corrections", "sub": "Volume III, p. 519"},
]
VOL4_DOCS = [
    {"slug": "iv-vorwort", "kind": "entry", "entry": "iv-vorwort", "vol": "IV", "pages": [],
     "source": "itkin", "title": "Preface", "title_de": "Vorwort",
     "short": "Vol. IV: Preface", "sub": "Volume IV, pp. VII–X"},
    {"slug": "iv-01-einleitung", "kind": "entry", "entry": "iv-01-einleitung", "vol": "IV",
     "pages": list(range(1, 10)), "source": "itkin", "title": "1. Introduction", "title_de": "Einleitung",
     "short": "Vol. IV, ch. 1: Introduction", "sub": "Volume IV, pp. 1–9"},
    {"slug": "iv-02-natursinn", "kind": "entry", "entry": "iv-02-natursinn", "vol": "IV",
     "pages": list(range(9, 28)), "source": "itkin", "title": "2. Sense of Nature", "title_de": "Natursinn",
     "short": "Vol. IV, ch. 2: Sense of nature", "sub": "Volume IV, pp. 9–27"},
    {"slug": "iv-03-pflanzen-der-bibel", "kind": "entry", "entry": "iv-03-pflanzen-der-bibel", "vol": "IV",
     "pages": list(range(28, 40)), "source": "itkin",
     "title": "3. Plants of the Bible", "title_de": "Pflanzen der Bibel",
     "short": "Vol. IV, ch. 3: Plants of the Bible",
     "sub": "Volume IV, pp. 28–39"},
    {"slug": "iv-04-mischnische-einteilung", "kind": "entry", "entry": "iv-04-mischnische-einteilung", "vol": "IV",
     "pages": list(range(40, 43)), "source": "itkin",
     "title": "4. Mishnaic Classification", "title_de": "Mišnische Einteilung der Pflanzen",
     "short": "Vol. IV, ch. 4: Mishnaic classification", "sub": "Volume IV, pp. 40–42"},
    {"slug": "iv-05-teile-der-pflanzen", "kind": "entry", "entry": "iv-05-teile-der-pflanzen", "vol": "IV",
     "pages": list(range(43, 52)), "source": "itkin", "title": "5. Parts of Plants", "title_de": "Teile der Pflanzen",
     "short": "Vol. IV, ch. 5: Parts of plants", "sub": "Volume IV, pp. 43–51"},
    {"slug": "iv-06-verba", "kind": "entry", "entry": "iv-06-verba", "vol": "IV",
     "pages": list(range(52, 57)), "source": "itkin", "title": "6. Verbs", "title_de": "Verba",
     "short": "Vol. IV, ch. 6: Verbs", "sub": "Volume IV, pp. 52–56"},
    {"slug": "iv-07-neues-testament", "kind": "entry", "entry": "iv-07-neues-testament", "vol": "IV",
     "pages": list(range(57, 59)), "source": "itkin", "title": "7. The New Testament", "title_de": "Neues Testament",
     "short": "Vol. IV, ch. 7: New Testament", "sub": "Volume IV, pp. 57–58"},
    {"slug": "iv-08-apokryphen", "kind": "entry", "entry": "iv-08-apokryphen", "vol": "IV",
     "pages": list(range(59, 60)), "source": "itkin", "title": "8. The Apocrypha", "title_de": "Apokryphen",
     "short": "Vol. IV, ch. 8: Apocrypha", "sub": "Volume IV, p. 59"},
    {"slug": "iv-09-josephus", "kind": "entry", "entry": "iv-09-josephus", "vol": "IV",
     "pages": list(range(60, 62)), "source": "itkin", "title": "9. Josephus", "title_de": "Josephus",
     "short": "Vol. IV, ch. 9: Josephus", "sub": "Volume IV, pp. 60–61"},
    {"slug": "iv-10-pseudepigraphen", "kind": "entry", "entry": "iv-10-pseudepigraphen", "vol": "IV",
     "pages": list(range(62, 66)), "source": "itkin", "title": "10. The Pseudepigrapha", "title_de": "Pseudepigraphen",
     "short": "Vol. IV, ch. 10: Pseudepigrapha", "sub": "Volume IV, pp. 62–65"},
    {"slug": "iv-11-koran", "kind": "entry", "entry": "iv-11-koran", "vol": "IV",
     "pages": list(range(66, 69)), "source": "itkin", "title": "11. The Koran", "title_de": "Koran",
     "short": "Vol. IV, ch. 11: Koran", "sub": "Volume IV, pp. 66–68"},
    {"slug": "iv-12-pflanzen-der-misna", "kind": "entry", "entry": "iv-12-pflanzen-der-misna", "vol": "IV",
     "pages": list(range(69, 76)), "source": "itkin", "title": "12. Plants of the Mishnah", "title_de": "Pflanzen der Mischna",
     "short": "Vol. IV, ch. 12: Plants of the Mishnah", "sub": "Volume IV, pp. 69–75"},
    {"slug": "iv-13-targume-talmud-midrasim", "kind": "entry", "entry": "iv-13-targume-talmud-midrasim", "vol": "IV",
     "pages": list(range(76, 82)), "source": "itkin",
     "title": "13. Targums, Talmud, Midrashim", "title_de": "Targume. Talmud. Midraschim",
     "short": "Vol. IV, ch. 13: Targums, Talmud, Midrashim", "sub": "Volume IV, pp. 76–81"},
    {"slug": "iv-14-gruppierung-der-pflanzen", "kind": "entry", "entry": "iv-14-gruppierung-der-pflanzen", "vol": "IV",
     "pages": list(range(82, 123)), "source": "itkin", "title": "14. Grouping of the Mishnaic-Talmudic Plants", "title_de": "Gruppierung der mischnisch-talmudischen Pflanzen",
     "short": "Vol. IV, ch. 14: Grouping of the plants", "sub": "Volume IV, pp. 82–122"},
    {"slug": "iv-15-wortwanderung", "kind": "entry", "entry": "iv-15-wortwanderung", "vol": "IV",
     "pages": list(range(123, 142)), "source": "itkin", "title": "15. Migration of Words", "title_de": "Wortwanderung",
     "short": "Vol. IV, ch. 15: Migration of words", "sub": "Volume IV, pp. 123–141"},
    {"slug": "iv-16-irrtuemliches-und-ungeloestes", "kind": "entry", "entry": "iv-16-irrtuemliches-und-ungeloestes", "vol": "IV",
     "pages": list(range(142, 148)), "source": "itkin", "title": "16. Errors and Unsolved Questions", "title_de": "Irrtümliches und Ungelöstes",
     "short": "Vol. IV, ch. 16: Errors and unsolved questions", "sub": "Volume IV, pp. 142–147"},
    {"slug": "iv-17-gaonen", "kind": "entry", "entry": "iv-17-gaonen", "vol": "IV",
     "pages": list(range(148, 167)), "source": "itkin", "title": "17. The Geonim", "title_de": "Gaonen",
     "short": "Vol. IV, ch. 17: The Geonim", "sub": "Volume IV, pp. 148–166"},
    {"slug": "iv-18-medizinische-schriftsteller", "kind": "entry", "entry": "iv-18-medizinische-schriftsteller", "vol": "IV",
     "pages": list(range(167, 178)), "source": "itkin", "title": "18. Medical Writers", "title_de": "Medizinische Schriftsteller",
     "short": "Vol. IV, ch. 18: Medical Writers", "sub": "Volume IV, pp. 167–177"},
    {"slug": "iv-19-nachgaonaeische-zeit-1", "kind": "entry", "entry": "iv-19-nachgaonaeische-zeit-1", "vol": "IV",
     "pages": list(range(178, 201)), "source": "itkin", "title": "19. The Post-Geonic Period, I", "title_de": "Nachgaonäische Zeit I",
     "short": "Vol. IV, ch. 19: The Post-Geonic Period, I", "sub": "Volume IV, pp. 178–200"},
    {"slug": "iv-20-nachgaonaeische-zeit-2", "kind": "entry", "entry": "iv-20-nachgaonaeische-zeit-2", "vol": "IV",
     "pages": list(range(201, 223)), "source": "itkin", "title": "20. The Post-Geonic Period, II", "title_de": "Nachgaonäische Zeit II",
     "short": "Vol. IV, ch. 20: The Post-Geonic Period, II", "sub": "Volume IV, pp. 201–222"},
    {"slug": "iv-21-karaeer", "kind": "entry", "entry": "iv-21-karaeer", "vol": "IV",
     "pages": list(range(223, 232)), "source": "itkin", "title": "21. The Karaites", "title_de": "Karäer",
     "short": "Vol. IV, ch. 21: The Karaites", "sub": "Volume IV, pp. 223–231"},
    {"slug": "iv-22-palaestina-hebraeisch", "kind": "entry", "entry": "iv-22-palaestina-hebraeisch", "vol": "IV",
     "pages": list(range(232, 241)), "source": "itkin", "title": "22. Palestinian Hebrew", "title_de": "Palästina-Hebräisch",
     "short": "Vol. IV, ch. 22: Palestinian Hebrew", "sub": "Volume IV, pp. 232–240"},
    {"slug": "iv-23-jargon", "kind": "entry", "entry": "iv-23-jargon", "vol": "IV",
     "pages": list(range(241, 253)), "source": "itkin", "title": "23. Yiddish", "title_de": "Jargon",
     "short": "Vol. IV, ch. 23: Yiddish", "sub": "Volume IV, pp. 241–252"},
    {"slug": "iv-24-garten-und-park", "kind": "entry", "entry": "iv-24-garten-und-park", "vol": "IV",
     "pages": list(range(253, 287)), "source": "itkin", "title": "24. Garden and Park", "title_de": "Garten und Park",
     "short": "Vol. IV, ch. 24: Garden and Park", "sub": "Volume IV, pp. 253–286"},
    {"slug": "iv-25-halacha", "kind": "entry", "entry": "iv-25-halacha", "vol": "IV",
     "pages": list(range(287, 302)), "source": "itkin", "title": "25. Halakhah", "title_de": "Halacha",
     "short": "Vol. IV, ch. 25: Halakhah", "sub": "Volume IV, pp. 287–301"},
    {"slug": "iv-26-ritus", "kind": "entry", "entry": "iv-26-ritus", "vol": "IV",
     "pages": list(range(302, 314)), "source": "itkin", "title": "26. Ritual", "title_de": "Ritus",
     "short": "Vol. IV, ch. 26: Ritual", "sub": "Volume IV, pp. 302–313"},
    {"slug": "iv-27-juedische-kueche", "kind": "entry", "entry": "iv-27-juedische-kueche", "vol": "IV",
     "pages": list(range(314, 317)), "source": "itkin", "title": "27. The Plants of the Jewish Kitchen", "title_de": "Die Pflanzen der jüdischen Küche",
     "short": "Vol. IV, ch. 27: The Plants of the Jewish Kitchen", "sub": "Volume IV, pp. 314–316"},
    {"slug": "iv-28-masse", "kind": "entry", "entry": "iv-28-masse", "vol": "IV",
     "pages": list(range(317, 319)), "source": "itkin", "title": "28. Measures", "title_de": "Maße",
     "short": "Vol. IV, ch. 28: Measures", "sub": "Volume IV, pp. 317–318"},
    {"slug": "iv-29-handel-und-anbau", "kind": "entry", "entry": "iv-29-handel-und-anbau", "vol": "IV",
     "pages": list(range(319, 332)), "source": "itkin", "title": "29. Trade and Cultivation", "title_de": "Handel und Anbau",
     "short": "Vol. IV, ch. 29: Trade and Cultivation", "sub": "Volume IV, pp. 319–331"},
    {"slug": "iv-30-folklore", "kind": "entry", "entry": "iv-30-folklore", "vol": "IV",
     "pages": list(range(332, 341)), "source": "itkin", "title": "30. Folklore", "title_de": "Folklore",
     "short": "Vol. IV, ch. 30: Folklore", "sub": "Volume IV, pp. 332–340"},
    {"slug": "iv-31-aberglaube", "kind": "entry", "entry": "iv-31-aberglaube", "vol": "IV",
     "pages": list(range(341, 350)), "source": "itkin", "title": "31. Superstition", "title_de": "Aberglaube",
     "short": "Vol. IV, ch. 31: Superstition", "sub": "Volume IV, pp. 341–349"},
    {"slug": "iv-32-agada-und-dichtung", "kind": "entry", "entry": "iv-32-agada-und-dichtung", "vol": "IV",
     "pages": list(range(350, 365)), "source": "itkin", "title": "32. Aggadah and Poetry", "title_de": "Agada und Dichtung",
     "short": "Vol. IV, ch. 32: Aggadah and Poetry", "sub": "Volume IV, pp. 350–364"},
    {"slug": "iv-33-symbolik", "kind": "entry", "entry": "iv-33-symbolik", "vol": "IV",
     "pages": list(range(365, 379)), "source": "itkin", "title": "33. Symbolism", "title_de": "Symbolik",
     "short": "Vol. IV, ch. 33: Symbolism", "sub": "Volume IV, pp. 365–378"},
    {"slug": "iv-34-kunst", "kind": "entry", "entry": "iv-34-kunst", "vol": "IV",
     "pages": list(range(379, 396)), "source": "itkin", "title": "34. Art", "title_de": "Kunst",
     "short": "Vol. IV, ch. 34: Art", "sub": "Volume IV, pp. 379–395"},
    {"slug": "iv-35-jede-pflanze-hat-ihren-stern", "kind": "entry", "entry": "iv-35-jede-pflanze-hat-ihren-stern", "vol": "IV",
     "pages": list(range(396, 400)), "source": "itkin", "title": "35. Every Plant Has Its Star", "title_de": "Jede Pflanze hat ihren Stern",
     "short": "Vol. IV, ch. 35: Every Plant Has Its Star", "sub": "Volume IV, pp. 396–399"},
    {"slug": "iv-36-kabbala-und-alchemie", "kind": "entry", "entry": "iv-36-kabbala-und-alchemie", "vol": "IV",
     "pages": list(range(400, 403)), "source": "itkin", "title": "36. Kabbalah and Alchemy", "title_de": "Kabbala und Alchemie",
     "short": "Vol. IV, ch. 36: Kabbalah and Alchemy", "sub": "Volume IV, pp. 400–402"},
    {"slug": "iv-37-juedische-beziehungen", "kind": "entry", "entry": "iv-37-juedische-beziehungen", "vol": "IV",
     "pages": list(range(403, 416)), "source": "itkin", "title": "37. Jewish Connections", "title_de": "Jüdische Beziehungen",
     "short": "Vol. IV, ch. 37: Jewish Connections", "sub": "Volume IV, pp. 403–415"},
    {"slug": "iv-38-pflanzen-als-namen", "kind": "entry", "entry": "iv-38-pflanzen-als-namen", "vol": "IV",
     "pages": list(range(416, 431)), "source": "itkin", "title": "38. Plants as Names", "title_de": "Pflanzen als Namen",
     "short": "Vol. IV, ch. 38: Plants as Names", "sub": "Volume IV, pp. 416–430"},
    {"slug": "iv-39-philosophie-und-wissenschaft", "kind": "entry", "entry": "iv-39-philosophie-und-wissenschaft", "vol": "IV",
     "pages": list(range(431, 468)), "source": "itkin", "title": "39. Philosophy and Science", "title_de": "Philosophie und Wissenschaft",
     "short": "Vol. IV, ch. 39: Philosophy and Science", "sub": "Volume IV, pp. 431–467"},
    {"slug": "iv-40-anhang", "kind": "entry", "entry": "iv-40-anhang", "vol": "IV",
     "pages": list(range(468, 483)), "source": "itkin", "title": "40. Appendix", "title_de": "Anhang",
     "short": "Vol. IV, ch. 40: Appendix", "sub": "Volume IV, pp. 468–482"},
    {"slug": "iv-nachtrag-bloom", "kind": "entry", "entry": "iv-nachtrag-bloom", "vol": "IV",
     "pages": list(range(578, 587)), "source": "itkin", "title": "Addendum to p. 323: Herbert I. Bloom on the Trade of the Jews of Amsterdam",
     "title_de": "Nachtrag zu S. 323: Herbert I. Bloom", "short": "Vol. IV: Addendum to p. 323 (Bloom)", "sub": "Volume IV, pp. 578–586"},
]
# tables of contents: page keys as in data/raw (Roman numerals, or scanNNNN for an unnumbered page)
CONTENTS = [
    {"slug": "contents-I-1", "kind": "entry", "entry": "toc-I-1", "vol": "I", "pages": ["scan0017", "XII"],
     "title": "Contents, Vol. I, first half", "sub": "Kryptogamae, Acanthaceae – Composaceae (1926)"},
    {"slug": "contents-I-2", "kind": "entry", "entry": "toc-I-2", "vol": "I", "pages": ["scan0019", "XIV"],
     "title": "Contents, Vol. I, second half", "sub": "Kryptogamae, Acanthaceae – Composaceae (1926), second half"},
    {"slug": "contents-II", "kind": "entry", "entry": "toc-II", "vol": "II", "pages": ["scan0013", "XII"],
     "title": "Contents, Vol. II", "sub": "Iridaceae – Papilionaceae (1924)"},
    {"slug": "contents-III", "kind": "entry", "entry": "toc-III", "vol": "III", "pages": ["scan0011", "X", "XI"],
     "title": "Contents, Vol. III", "sub": "Pedaliaceae – Zygophyllaceae (1924)"},
    {"slug": "contents-IV", "kind": "entry", "entry": "toc-IV", "vol": "IV",
     "pages": ["scan0011", "XII", "XIII", "XIV", "XV"],
     "title": "Contents, Vol. IV", "sub": "Summary, addenda, corrections, indexes, abbreviations (1934)"},
]
for c in CONTENTS:
    c["contents"] = True

RTL_OR_GREEK = r"[֐-׿יִ-ﭏ؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿܀-ݏͰ-Ͽἀ-῿]"
_TAIL = r"[^\s\[\]<>(){}*†,;:.?!]*"  # a run ends before Latin punctuation, braces, and footnote marks
# a run stays within one script: "קנמון Κίννάμον" is two runs (Hebrew RTL, Greek LTR), not one
# Hebrew run; before 02-Nov-2026 neighbouring words of different scripts merged (8 cases in the books)
_SCRIPTS = [r"[\u0590-\u05FF\uFB1D-\uFB4F]", r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]",
            r"[\u0700-\u074F]", r"[\u0370-\u03FF\u1F00-\u1FFF]"]
_RUNS = "|".join(rf"{c}{_TAIL}(?:\s+{c}{_TAIL})*" for c in _SCRIPTS)
RUN = re.compile(rf"((?:{_RUNS}))(\s\[(?!=)([^\]]+)\])?")
EXPANSION = re.compile(r"(\S+)\s\[=([^\]]*)\]")
PAGE_MARK = re.compile(r"\[p\. ([^\]\s]+)\]")
PARTICLES = {"el", "al", "ul", "il", "ad", "an", "as", "aš", "at", "ha", "ba", "bi", "li", "wa", "be", "le"}
NOTE_MARK = re.compile(r"(\*{1,3}|†{1,2}|<sup>\d{1,2}</sup>)\)")  # numbered notes are superscripts


def mark_key(mark: str) -> str:
    """'*)', '<sup>1</sup>)', '^{1})', '1)' -> '*', '1', '1', '1'."""
    return re.sub(r"<sup>|</sup>|\^\{|\}|\)|\s", "", mark)


def scan_ids(vol: str) -> dict[str, str]:
    """page key (printed page, or scanNNNN for an unnumbered page) -> IIIF image id.
    Also interpolates unnumbered chapter-opening Arabic pages (e.g. Vol. IV scan 17 = p. 1,
    scan 44 = p. 28, scan 56 = p. 40) from neighboring numbered canvases."""
    cs = fetch.canvases(vol)
    ids: dict[str, str] = {}
    for i, c in enumerate(cs):
        if c["printed_page"]:
            ids[c["printed_page"]] = c["image_id"]
        else:
            ids[f"scan{c['scan_index']:04d}"] = c["image_id"]
            # the numbered pages before and after the run of unnumbered ones (two in a row: Vol. IV, pp. 59-60)
            lo, hi = i - 1, i + 1
            while lo >= 0 and not cs[lo]["printed_page"]:
                lo -= 1
            while hi < len(cs) and not cs[hi]["printed_page"]:
                hi += 1
            prev_p = cs[lo]["printed_page"] if lo >= 0 else None
            next_p = cs[hi]["printed_page"] if hi < len(cs) else None
            if prev_p and next_p and prev_p.isdigit() and next_p.isdigit() and int(next_p) - int(prev_p) == hi - lo:
                ids.setdefault(str(int(prev_p) + i - lo), c["image_id"])
            elif next_p == "2" and hi == i + 1 and (not prev_p or not prev_p.isdigit()):
                ids.setdefault("1", c["image_id"])
    return ids


def page_label(key) -> str:
    key = str(key)
    return f"unnumbered (scan {int(key[4:])})" if key.startswith("scan") else f"p.&nbsp;{key}"


def is_translit(bracket: str, tr: str, cls: str) -> bool:
    """Is the bracket behind a foreign word its transliteration (and not its sense)?"""
    def plain(s: str) -> str:
        s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if c.isalpha())
        return re.sub("[aeiou]", "", s) if cls == "ara" else s
    a, b = plain(bracket), plain(tr)
    return bool(a and b) and difflib.SequenceMatcher(None, a, b).ratio() >= (0.8 if cls == "ara" else 0.9)


def script_class(run: str) -> str:
    c = ord(run[0])
    if 0x0370 <= c <= 0x03FF or 0x1F00 <= c <= 0x1FFF:
        return "grc"
    if 0x0700 <= c <= 0x074F:
        return "syc"
    if 0x0600 <= c <= 0x06FF or 0x0750 <= c <= 0x077F or c >= 0xFB50:
        return "ara"
    return "heb"


def scan_name(vol: str, page_key) -> str:
    """File name of a cropped page: IV_p148.jpg; a Roman or unnumbered page: IV_XII.jpg, IV_scan0011.jpg."""
    key = str(page_key)
    return f"{vol}_p{int(key):03d}.jpg" if key.isdigit() else f"{vol}_{key}.jpg"


def scan_img_url(vol: str, page_key: str, img_id: str) -> str:
    """Return local cropped/deskewed scan path if built in docs/scans/, else Frankfurt IIIF URL."""
    name = scan_name(vol, page_key)
    if (OUT / "scans" / name).exists():
        return f"scans/{name}"
    return f"{IIIF}/{img_id}/full/1000,/0/default.jpg"


FIGURE = re.compile(r'(?:\[p\. \d+\] )?<img src="figures/(\w+)\.png">')


def inline(text: str, page: int, ctx: dict) -> str:
    """One paragraph of text -> HTML. ctx: vol, ids (page -> image id), notes ((page, mark) -> n)."""
    s = html.escape(text, quote=False)
    for tag in ("i", "b", "small"):
        s = s.replace(f"&lt;{tag}&gt;", f"<{tag}>").replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    s = re.sub(r'&lt;a href="([\w-]+\.html)"&gt;(.*?)&lt;/a&gt;', r'<a href="\1">\2</a>', s)  # a link to another chapter
    s = s.replace("&lt;br&gt;", "<br>").replace("&lt;br/&gt;", "<br>").replace("&lt;br /&gt;", "<br>")
    s = s.replace('&lt;span class="cit"&gt;', '<span class="cit">').replace("&lt;/span&gt;", "</span>")
    if "&lt;table&gt;" in s:  # a small table of the print; spans, because a table may not stand inside a <p>
        s = re.sub(r"\s*(&lt;/?(?:table|tr|th|td)&gt;)\s*", r"\1", s)
        for tag, cls in (("table", "t-tab"), ("tr", "t-row"), ("th", "t-cell t-head"), ("td", "t-cell")):
            s = s.replace(f"&lt;{tag}&gt;", f'<span class="{cls}">').replace(f"&lt;/{tag}&gt;", "</span>")
    s = re.sub(r"\^\{(.+?)\}", r"<sup>\1</sup>", s)
    s = re.sub(r"_\{(.+?)\}", r"<sub>\1</sub>", s)
    # printed line breaks: re-join words split at a line end ("Te-\nrebinthus"), but keep the
    # hyphen after Arabic/Hebrew particles in transliterations ("el-\nanbāṭ") and before capitals
    def hyphen(m):
        return m.group(0).replace("\n", "") if m.group(1).lower() in PARTICLES else m.group(1) + m.group(2)
    s = re.sub(r"(\w+)-\n([a-zäöüßāēīōūăĕŏḥṭṣḳ])", hyphen, s)
    if ctx.get("lines"):  # a contents list: one entry per line; leader dots -> " … "
        s = re.sub(r"(?:\s*\.){3,}\s*", " … ", s).replace("\n", "<br>")
    s = s.replace("-\n", "-").replace("\n", " ")

    def run(m):
        cls = script_class(m.group(1))
        direction = "ltr" if cls == "grc" else "rtl"
        out = f'<bdi class="{cls}" dir="{direction}">{m.group(1)}</bdi>'
        br, tr = m.group(3), translit.translit(m.group(1))
        # a bracket behind the word is its sense and stays text ("ἀκανθῶν [of thorns]"); only a bracket that
        # is itself the transliteration (first pages of 2026) becomes the form that shows on pointing or a tap
        if br and is_translit(br, tr, cls):
            tr, br = re.sub(r"<[^>]+>|&lt;/?i&gt;", "", br), None
        if tr:
            out = f'<span class="nl" data-tr="{html.escape(html.unescape(tr), quote=True)}" tabindex="-1">{out}</span>'
        if br:
            out += " [" + RUN.sub(run, br) + "]"
        return out
    s = RUN.sub(run, s)
    s = EXPANSION.sub(lambda m: f'<abbr title="{html.escape(m.group(2), quote=True)}">{m.group(1)}</abbr>'
                                f'<span class="exp"> [={m.group(2)}]</span>', s)

    # Translator's note calls ({tn:a}) and uncertain-reading warning marks ({warn:1})
    seen_tn = ctx.setdefault("_seen_tn", set())
    def _tn_repl(m):
        tid = m.group(1)
        id_attr = f' id="tr-{tid}"' if tid not in seen_tn else ""
        seen_tn.add(tid)
        return f'<sup class="tn"><a href="#tn-{tid}"{id_attr} title="Translator’s note {tid}">{tid}</a></sup>'
    s = re.sub(r"\{tn:([a-zA-Z0-9]+)\}", _tn_repl, s)

    seen_wr = ctx.setdefault("_seen_wr", set())
    def _wr_repl(m):
        wid = m.group(1)
        id_attr = f' id="wr-{wid}"' if wid not in seen_wr else ""
        seen_wr.add(wid)
        return f'<a class="warn" href="#wn-{wid}"{id_attr} title="Uncertain reading or reference">⚠{wid}</a>'
    s = re.sub(r"\{warn:(\d+)\}", _wr_repl, s)
    # footnote marks and page marks, in reading order (a page mark changes the page for what follows)
    out, cur = [], str(page)
    for part in re.split(r"(\[p\. [^\]\s]+\])", s):
        m = PAGE_MARK.fullmatch(part)
        if m:
            cur = m.group(1)
            img = ctx["ids"].get(cur)
            href = f"{VIEWER}/{img}" if img else "#"
            if ctx.get("scanlink") and img:
                scan_img = scan_img_url(ctx.get("vol", "I"), cur, img)
                lbl = html.escape(f'{ctx.get("vol", "I")}, p. {cur}', quote=True)
                out.append(f'<a class="scanlink" href="{VIEWER}/{img}" data-scan-img="{scan_img}" '
                           f'data-scan-label="{lbl}" title="Scan of {lbl}">p.&nbsp;{cur}</a>')
            else:
                out.append(f'<a class="pg" href="{href}" target="_blank" rel="noopener" '
                           f'title="Scan of this page">{page_label(cur)}</a>')
            continue
        def note(n):
            num = ctx["notes"].get((cur, mark_key(n.group(1))))
            if num is None:
                return n.group(0)
            return f'<a class="fn" href="#{ctx["lang"]}-n{num}" id="{ctx["lang"]}-r{num}">{num}</a>'
        out.append(NOTE_MARK.sub(note, part))
    return "".join(out)


def common_names(doc: dict) -> dict[int, list[dict]]:
    """English line number -> plant_names.json rows, for a contents list (else empty)."""
    table = ROOT / "plant_names.json"
    if not doc.get("contents") or not table.exists():
        return {}
    out = {}
    for r in json.loads(table.read_text(encoding="utf-8")).get(doc["entry"], []):
        out.setdefault(r["line"], []).append(r)
    return out


def common_name_html(r: dict) -> str:
    text = r["english"] + ("?" if not r["sure"] else "")
    if r["modern"]:
        text += f"; now {r['modern']}"
    return f'<span class="cn"> [={html.escape(text)}]</span>'


def paragraph_page(text: str, start: str) -> str:
    marks = PAGE_MARK.findall(text)
    return marks[-1] if marks else start


def render_en_cell(text: str, start_page: str, ctx: dict, expand_fn, cite_fn) -> tuple[str, str]:
    """Render an aligned English cell for modern (v6+) prose pages.
    Supports logical subparagraphs separated by \\n\\n and compact bulleted lists
    whose consecutive lines start with '- '. Returns (html, ending_page)."""
    cur_pg = str(start_page)
    has_multi = "\n\n" in text or any(ln.lstrip().startswith("- ") for ln in text.split("\n"))
    if not has_multi:
        h = inline(text, cur_pg, ctx)
        h = expand_fn(h)
        h = cite_fn(h)
        return f'<p class="en" lang="en">{h}</p>', paragraph_page(text, cur_pg)

    chunks = [c.strip() for c in re.split(r"\n\s*\n", text.strip()) if c.strip()]
    parts: list[str] = []
    for chunk in chunks:
        lines = [ln.strip() for ln in chunk.split("\n") if ln.strip()]
        if all(ln.startswith("- ") for ln in lines):
            items: list[str] = []
            for ln in lines:
                raw_item = ln[2:].strip()
                ih = inline(raw_item, cur_pg, ctx)
                ih = expand_fn(ih)
                ih = cite_fn(ih)
                cur_pg = paragraph_page(raw_item, cur_pg)
                items.append(f"<li>{ih}</li>")
            parts.append(f'<ul class="en-list">{"".join(items)}</ul>')
        else:
            joined = "\n".join(lines)
            ph = inline(joined, cur_pg, ctx)
            ph = expand_fn(ph)
            ph = cite_fn(ph)
            cur_pg = paragraph_page(joined, cur_pg)
            parts.append(f"<p>{ph}</p>")
    return f'<div class="en" lang="en">{"".join(parts)}</div>', cur_pg


def load_doc(doc: dict) -> dict:
    """-> {"de": [blocks], "en": [blocks], "de_notes", "en_notes"}; every block has "page"."""
    if doc["kind"] == "entry":
        de = json.loads((DATA / "entries" / doc["entry"] / "de.json").read_text(encoding="utf-8"))
        en = json.loads((DATA / "entries" / doc["entry"] / "en.json").read_text(encoding="utf-8"))
        return {"de": de["main"], "en": en["main"], "de_notes": de["notes"], "en_notes": en["notes"],
                "rules": en["meta"].get("rules", "?"), "overview": en.get("overview"),
                "trans_notes": en.get("trans_notes", []), "warnings": en.get("warnings", [])}
    vol, page = doc["vol"], doc["pages"][0]
    ocr = json.loads((DATA / "ocr" / OCR_SOURCE / vol / f"{page}.json").read_text(encoding="utf-8"))
    gold = DATA / "gold" / vol / f"{page}.txt"
    src = (T.gold_page(gold, ocr) if gold.exists() else ocr)["blocks"]
    # newest rules version that exists for this page
    folder = next(f for f in sorted((DATA / "translation").glob("claude-opus-5.5@medium-v*"), reverse=True)
                  if (f / vol / f"{page}.json").exists())
    en = json.loads((folder / vol / f"{page}.json").read_text(encoding="utf-8"))["blocks"]
    assert len(src) == len(en), f"{vol}/{page}: {len(src)} source blocks, {len(en)} translated"
    pairs = [(s, e) for s, e in zip(src, en) if s["type"] != "furniture"]
    tag = lambda bs: [{**b, "page": page} for b in bs]
    main = [(s, e) for s, e in pairs if s["type"] != "footnote"]
    notes = [(s, e) for s, e in pairs if s["type"] == "footnote"]
    return {"de": tag([s for s, _ in main]), "en": tag([e for _, e in main]),
            "de_notes": tag([s for s, _ in notes]), "en_notes": tag([e for _, e in notes]),
            "rules": folder.name.rsplit("-", 1)[-1]}


FONTS = ("https://fonts.googleapis.com/css2?family=Noto+Serif:ital,wght@0,400;0,600;1,400"
         "&family=Noto+Serif+Hebrew&family=Noto+Sans+Syriac&family=Noto+Naskh+Arabic&display=swap")
FONTS_EXTRA_ONLY = ("https://fonts.googleapis.com/css2?family=Noto+Sans+Syriac&family=Noto+Naskh+Arabic&display=swap")


def reader_page_html(title: str, body: str, desc: str = "") -> str:
    """Modern Open Seforim prose reader shell (matches zunz-vortraege / arukh / geonic-glossaries)."""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc, quote=True)}">
<link rel="stylesheet" href="/assets/reader.css">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="/assets/os.css">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS_EXTRA_ONLY}">
<script src="/assets/os.js" defer></script>
</head>
<body class="">
{body}
<script src="app.js"></script>
</body>
</html>
"""


def page_html(title: str, body: str, desc: str = "") -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc, quote=True)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="/assets/os.css">
<script src="/assets/os.js" defer></script>
</head>
<body>
{body}
<script src="app.js"></script>
</body>
</html>
"""


def header(active: str) -> str:
    links = [("index.html", "Entries"), ("abbreviations.html", "Abbreviations"), (REPO, "Code and data")]
    nav = " ".join(f'<a href="{h}"{" aria-current=page" if h == active else ""}>{t}</a>' for h, t in links)
    return (f'<header class="site"><a class="brand" href="index.html">Löw, <i>Flora der Juden</i> '
            f'<span>· reading edition</span></a><nav>{nav}</nav></header>')


CN_TOGGLE = '<label><input type="checkbox" data-toggle="show-cn" checked> Common names</label>'
TOGGLES = """<div class="toggles" role="group" aria-label="Display">
<label><input type="checkbox" data-toggle="show-de" checked> German</label>
<label><input type="checkbox" data-toggle="show-exp"> Abbreviations inline</label>
<label><input type="checkbox" data-toggle="show-tr"> Transliterations inline</label>
{cn}</div>"""


def doc_html(doc: dict) -> str:
    d = load_doc(doc)
    ids = scan_ids(doc["vol"])
    # number the footnotes through the document; (page, mark) -> number
    keymap = {}
    for i, n in enumerate(d["de_notes"], 1):
        keymap[(str(n["page"]), mark_key(n.get("marker", "")))] = i
    rows = []
    pages = [str(p) for p in doc["pages"]]
    cur = {"de": pages[0] if pages else "V", "en": pages[0] if pages else "V"}
    lines = doc.get("contents", False)
    names = common_names(doc)
    en_line = 0  # line number in the English contents list, as in plant_names.json
    is_itkin = doc.get("source") == "itkin"
    seen_abbrevs: set[str] = set()
    if is_itkin:
        scripts_dir = str(ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import loew_abbrevs as _loew_abbrevs
        import loew_cite as _loew_cite
        # Modern Open Seforim 50/50 prose reader layout (zunz-vortraege / arukh contract)
        claude = d["rules"] == "v7"  # built by scripts/segments.py
        aligned = doc["slug"] == "i-apocynaceae" or claude  # the shape of the model chapter, Apocynaceae
        # these translations write abbreviations out; the expander would take "it." at a sentence end for "Italian"
        expand = (lambda s: s) if claude else (lambda s: _loew_abbrevs.expand_html(s, seen_abbrevs))
        body_parts: list[str] = []
        last_page = None
        botlist_buf: list[str] = []

        def _flush_botlist():
            if botlist_buf:
                cnt = len(botlist_buf)
                body_parts.append(
                    f'<details class="botlist"><summary>Botanical &amp; regional name list ({cnt} {"entry" if cnt == 1 else "entries"})</summary>'
                    f'<div class="blk prose">{"".join(botlist_buf)}</div></details>'
                )
                botlist_buf.clear()

        seen_tn_doc: set[str] = set()
        seen_wr_doc: set[str] = set()
        # Two levels (as in the other prose readers): a row is one of Löw's printed paragraphs ("para" in
        # de.json/en.json); inside it each aligned sentence pair is a <span class="s" data-s="N"> in both
        # columns, which os.js shows as "Rows: Paragraphs / Sentences". Blocks without "para" are one row each.
        groups: list[list[int]] = []
        for i, de in enumerate(d["de"]):
            pk = de.get("para")
            if groups and pk is not None and d["de"][groups[-1][0]].get("para") == pk:
                groups[-1].append(i)
            else:
                groups.append([i])
        for row_idx, grp in enumerate(groups, 1):
            de, en = d["de"][grp[0]], d["en"][grp[0]]
            row_pg = de.get("page") or cur["de"]
            de_parts: list[str] = []
            en_parts: list[str] = []
            for i in grp:
                b_de, b_en = d["de"][i], d["en"][i]
                seg_pg = b_de.get("page") or cur["de"]
                ctx = {"ids": ids, "notes": keymap, "lang": "de", "lines": lines,
                       "scanlink": True, "vol": doc["vol"],
                       "_seen_tn": seen_tn_doc, "_seen_wr": seen_wr_doc}
                text = inline(b_de["text"], cur["de"], ctx)
                # a scan badge on the German where a new leaf begins (once per leaf in the aligned chapters)
                if 'class="scanlink"' not in text and str(seg_pg) in ids and (
                        (not aligned and i == grp[0]) or (aligned and str(seg_pg) != last_page)):
                    img = ids[str(seg_pg)]
                    scan_img = scan_img_url(doc["vol"], str(seg_pg), img)
                    slbl = html.escape(f'{doc["vol"]}, p. {seg_pg}', quote=True)
                    text = (f'<a class="scanlink" href="{VIEWER}/{img}" data-scan-img="{scan_img}" '
                            f'data-scan-label="{slbl}" title="Scan of {slbl}">p.&nbsp;{seg_pg}</a> {text}')
                cur["de"] = paragraph_page(b_de["text"], cur["de"])
                last_page = str(cur["de"])
                de_parts.append(text)
                ctx = {**ctx, "lang": "en"}
                en_html, cur["en"] = render_en_cell(
                    b_en["text"], cur["en"], ctx,
                    expand, _loew_cite.link)
                if aligned:
                    # One marker per leaf keeps the scan viewer in print order.
                    en_html = re.sub(r'<a class="scanlink" [^>]*>[^<]*</a> *', '', en_html)
                en_parts.append(en_html)
            single = [re.fullmatch(r'<p class="en" lang="en">(.*)</p>', x, re.S) for x in en_parts]
            segd = len(grp) > 1 and all(single)
            if segd:
                de_in = " ".join(f'<span class="s" data-s="{k}">{t}</span>' for k, t in enumerate(de_parts, 1))
                en_in = " ".join(f'<span class="s" data-s="{k}">{m.group(1)}</span>' for k, m in enumerate(single, 1))
                cells = [f'<p class="he src" lang="de" dir="ltr">{de_in}</p>', f'<p class="en" lang="en">{en_in}</p>']
            else:
                if len(grp) > 1:
                    print(f'{doc["slug"]}: paragraph {row_idx} has an English list or subparagraphs; shown without sentence pairs')
                cells = [f'<p class="he src" lang="de" dir="ltr">{" ".join(de_parts)}</p>', "".join(en_parts)]
            is_head = de["type"] == "heading"
            row_cls = ("row head" if is_head else "row") + (" segd" if segd else "")
            end_pg = cur["de"]
            pages_lbl = f"p. {row_pg}" if str(end_pg) == str(row_pg) else f"pp. {row_pg}–{end_pg}"
            lbl = html.escape(f"row {row_idx}, {pages_lbl}", quote=True)
            fig = FIGURE.fullmatch(de["text"])
            if fig:  # a drawing or a plate of the print: once, over both columns; its caption is the next row
                row_cls += " fig"
                alt = html.escape(re.sub(r"<[^>]+>", "", d["en"][grp[0] + 1]["text"]), quote=True)
                if alt[:1].islower() or alt.startswith("*"):  # a small drawing inside a sentence: the next row goes on with it
                    alt = "Small drawing in the text"
                scan = re.match(r'<a class="scanlink" [^>]*>[^<]*</a>', de_parts[0])  # the page can begin with the drawing
                cells = [f'<p class="figure">{scan.group(0) + " " if scan else ""}'
                         f'<img src="figures/{fig.group(1)}.png" alt="{alt}" loading="lazy"></p>']
            row_html = f'<div class="{row_cls}" id="u{row_idx}" data-label="{lbl}"><a class="ln" href="#u{row_idx}">{row_idx}</a>{"".join(cells)}</div>'
            subhead = en.get("subhead")
            if en.get("group") == "botlist":
                botlist_buf.append(row_html)
            else:
                _flush_botlist()
                if subhead:
                    sh = html.escape(subhead, quote=False).replace("&lt;i&gt;", "<i>").replace("&lt;/i&gt;", "</i>")
                    body_parts.append(f'<h2 class="ed-subhead">{sh}</h2>')
                body_parts.append(row_html)
        _flush_botlist()

        note_rows: list[str] = []
        for i, (de, en) in enumerate(zip(d["de_notes"], d["en_notes"]), 1):
            cells = []
            for lang, b in (("de", de), ("en", en)):
                ctx = {"ids": ids, "notes": {}, "lang": lang, "scanlink": True, "vol": doc["vol"],
                       "_seen_tn": seen_tn_doc, "_seen_wr": seen_wr_doc}
                ntext = inline(b["text"], b["page"], ctx)
                if lang == "en":
                    ntext = expand(ntext)
                    ntext = _loew_cite.link(ntext)
                cls = "he src" if lang == "de" else "en"
                dir_attr = ' lang="de" dir="ltr"' if lang == "de" else ' lang="en"'
                pg_span = f'<span class="fnpage">p.&nbsp;{html.escape(str(b["page"]))}</span> '
                back = f'<a class="fnback" href="#{lang}-r{i}" title="Back to text">↩</a>'
                cells.append(f'<p class="{cls}" id="{lang}-n{i}"{dir_attr}>{pg_span}{ntext} {back}</p>')
            nlbl = html.escape(f"note {i} (p. {de['page']})", quote=True)
            note_rows.append(f'<div class="row fnrow" id="fn-{i}" data-label="{nlbl}"><a class="ln" href="#fn-{i}">{i}</a>{"".join(cells)}</div>')
        notes_html = f'<h2 class="fnhead" id="notes">Notes</h2>\n<div class="blk prose notes-blk">{"".join(note_rows)}</div>' if note_rows else ""

        tn_items: list[str] = []
        for wn in d.get("warnings", []):
            wid = html.escape(str(wn["id"]), quote=True)
            wctx = {"ids": ids, "notes": {}, "lang": "en", "scanlink": True, "vol": doc["vol"]}
            wtxt = _loew_cite.link(inline(wn["text"], pages[0] if pages else "1", wctx))
            tn_items.append(
                f'<li id="wn-{wid}"><span class="warn-lbl">⚠{wid}</span> {wtxt} '
                f'<a class="fnback" href="#wr-{wid}" title="Back to text">↩</a></li>'
            )
        for tn in d.get("trans_notes", []):
            tid = html.escape(str(tn["id"]), quote=True)
            tctx = {"ids": ids, "notes": {}, "lang": "en", "scanlink": True, "vol": doc["vol"]}
            ttxt = _loew_cite.link(inline(tn["text"], pages[0] if pages else "1", tctx))
            tn_items.append(
                f'<li id="tn-{tid}"><span class="tn-lbl">{tid}.</span> {ttxt} '
                f'<a class="fnback" href="#tr-{tid}" title="Back to text">↩</a></li>'
            )
        tn_html = (
            f'<section class="trans-notes" id="trans-notes" aria-label="Translator’s Notes">'
            f'<h2 class="fnhead">Translator’s Notes &amp; Textual Queries</h2>'
            f'<ul class="tn-list">{"".join(tn_items)}</ul></section>'
            if tn_items else ""
        )

        ov_html = ""
        ov = d.get("overview")
        if isinstance(ov, dict):
            chips = []
            if ov.get("plants"):
                chips.append(f'<div><b>Plants:</b> {html.escape(ov["plants"])}</div>')
            if ov.get("hebrew_names"):
                chips.append(f'<div><b>Hebrew / Aramaic:</b> <span class="he-inline" lang="he" dir="rtl">{html.escape(ov["hebrew_names"])}</span></div>')
            if ov.get("key_sources"):
                chips.append(f'<div><b>Key Jewish sources:</b> {html.escape(ov["key_sources"])}</div>')
            raw_sum = ov.get("summary", "")
            sum_paras = raw_sum if isinstance(raw_sum, list) else [p.strip() for p in re.split(r"\n\s*\n", raw_sum) if p.strip()]
            sum_html = "".join(f"<p>{html.escape(p)}</p>" for p in sum_paras)
            ov_html = (
                '<section class="summary-box" aria-label="Summary">'
                '<h2>Summary</h2>'
                f'{sum_html}'
                + (f'<div class="meta-grid">{"".join(chips)}</div>' if chips else "")
                + '</section>'
            )

        style_note = (
            'rules v6: modern scholarly English for a general educated readership, with expanded scholarly shorthand, subparagraphs, lists, and translator’s notes'
            if d["rules"] == "v6"
            else (
                'rules v5: readable modern English with expanded citations, editorial subheadings, and muted bibliographic parentheses'
                if d["rules"] == "v5"
                else ('rules v4: modern, readable scholarly English' if d["rules"] == "v4"
                      else f'rules {d["rules"]}')
            )
        )
        about_txt = (
            f'Left: {ITKIN_CREDIT} '
            'Right: English translation by Gemini (Antigravity), directed and reviewed by Ezra Brand '
            f'({style_note}). '
            'Hebrew-script words are not transliterated; Syriac words show Hebrew letters and Arabic/Greek words show '
            'academic transliteration when you point at them. Dotted words are abbreviations: point at them for the '
            'expansion. Click any “p. N” badge or use the <b>Scan</b> button to view the cropped, deskewed Frankfurt page scan beside the text. '
            'Numbers link to Löw’s footnotes below; letters and ⚠ marks link to translator’s notes and textual queries.'
        )
        if aligned:
            low_class = " flora-entry"
        else:
            low_class = ""
        crumb = (f'<nav class="crumb" aria-label="Parts"><span><a href="index.html">All sections</a> · '
                 f'{html.escape(doc.get("short", doc["title"]))}</span></nav>')
        low_toggles = (
            '<div class="toggles" role="group" aria-label="Reading options">'
            '<label><input type="checkbox" data-toggle="mute-cit"> Mute citations</label>'
            '<label><input type="checkbox" data-toggle="show-exp"> Abbreviations inline</label>'
            '<label><input type="checkbox" data-toggle="show-tr"> Transliterations inline</label>'
            '</div>'
        )
        # the licence of the German text (CC BY) asks for the credit: one small line at the foot of the page
        credit = (f'<p class="credit">{ITKIN_CREDIT.split("; all")[0]}. English translation: '
                  f'{"Claude (Anthropic)" if claude else "Gemini, revised by OpenAI Codex"}.</p>' if aligned else "")
        body = (
            f'<header class="chapter">{crumb}'
            f'<h1>{html.escape(doc["title"])}</h1>'
            + (f'<p class="title-he src" lang="de" dir="ltr">{html.escape(doc["title_de"])}</p>' if doc.get("title_de") else "") +
            f'<p class="sub">{html.escape(doc["sub"])}</p>'
            # an aligned chapter has no box and no switches here: its sources stand on the first page (index_html)
            + ("" if aligned else
               f'<details class="about"><summary>About this text</summary><p class="meta">{about_txt}</p></details>{low_toggles}') +
            f'</header>'
            f'<main class="prose{low_class}">'
            f'{ov_html}'
            f'<div class="blk prose">{"".join(body_parts)}</div>'
            f'{notes_html}'
            f'{tn_html}'
            f'{credit}'
            f'</main>'
        )
        return reader_page_html(f"{doc['title']} — Löw, Flora der Juden", body, doc["sub"])

    for row_idx, (de, en) in enumerate(zip(d["de"], d["en"]), 1):
        row_pg = de.get("page") or cur["de"]
        cells = []
        for lang, b in (("de", de), ("en", en)):
            ctx = {"ids": ids, "vol": doc["vol"], "notes": keymap, "lang": lang, "lines": lines}
            raw, spans = b["text"], {}
            if lang == "en" and names:
                out_lines = []
                for line in raw.split("\n"):
                    for r in names.get(en_line, []):
                        k = f"⟦cn{len(spans)}⟧"  # placeholder, replaced after inline()
                        line = line.replace(r["latin"], r["latin"] + k, 1)
                        spans[k] = common_name_html(r)
                    out_lines.append(line)
                    en_line += 1
                raw = "\n".join(out_lines)
            text = inline(raw, cur[lang], ctx)
            for k, v in spans.items():
                text = text.replace(k, v)
            cur[lang] = paragraph_page(b["text"], cur[lang])
            tag = "h3" if b["type"] == "heading" else "p"
            cells.append(f'<div class="cell {lang}" lang="{"de" if lang == "de" else "en"}"><{tag}>{text}</{tag}></div>')
        lbl = html.escape(f"row {row_idx}, p. {row_pg}", quote=True)
        rows.append(f'<div class="row" id="u{row_idx}" data-label="{lbl}">{"".join(cells)}</div>')
    notes = []
    for i, (de, en) in enumerate(zip(d["de_notes"], d["en_notes"]), 1):
        cells = []
        for lang, b in (("de", de), ("en", en)):
            ctx = {"ids": ids, "vol": doc["vol"], "notes": {}, "lang": lang}
            ntext = inline(b["text"], b["page"], ctx)
            cells.append(f'<div class="cell {lang}" id="{lang}-n{i}"><p><a class="fnback" href="#{lang}-r{i}">{i}</a> '
                         f'<span class="pgref">{page_label(b["page"])}</span> {ntext}</p></div>')
        nlbl = html.escape(f"note {i} (p. {de['page']})", quote=True)
        notes.append(f'<div class="row note fnrow" id="fn-{i}" data-label="{nlbl}">{"".join(cells)}</div>')
    thumbs = "".join(
        f'<a href="{VIEWER}/{ids[p]}" target="_blank" rel="noopener" title="Scan of this page">'
        f'<img loading="lazy" src="{scan_img_url(doc["vol"], p, ids[p])}" alt="Scan" width="160">'
        f'<span>{page_label(p)}</span></a>' for p in pages if p in ids)
    notes_html = f'<h2 id="notes">Notes</h2>\n{"".join(notes)}' if notes else ""
    about_txt = (
        "Left: Löw's German text as transcribed by Claude Opus 5.5 (Vol. I p. 194 checked by hand, the rest "
        f'not). Right: an English translation by Claude Opus 5.5 (rules {d["rules"]}). '
        'Hebrew-script words are not transliterated; Syriac, Arabic and Greek words show a transliteration when you point at them '
        '(Syriac in Hebrew letters). Dotted words are abbreviations: point at them for the expansion '
        '(from Löw\'s own list where possible; “?” = not known). “p. 194” links to the scan of that page. '
        'Numbers link to the footnotes below.'
    )
    doc_head = f'<h1>{html.escape(doc["title"])}</h1>\n<p class="sub">{html.escape(doc["sub"])}</p>'
    scans_html = f'<div class="scans" aria-label="Scans">{thumbs}</div>'
    toggles = TOGGLES.format(cn=CN_TOGGLE if names else "")
    # a switch stands only on a page that has something for it to switch
    text = "".join(rows) + notes_html
    if 'class="exp"' not in text:
        toggles = toggles.replace('<label><input type="checkbox" data-toggle="show-exp"> Abbreviations inline</label>\n', "")
    if 'class="tr"' not in text:
        toggles = toggles.replace('<label><input type="checkbox" data-toggle="show-tr"> Transliterations inline</label>\n', "")
    body = f"""{header("")}
<main class="doc">
{doc_head}
<details class="about"><summary>How to read this page</summary>
<p>{about_txt}</p></details>
{toggles}
{scans_html}
<div class="cols-head row"><div class="cell de">German (Löw)</div><div class="cell en">English</div></div>
{"".join(rows)}
{notes_html}
</main>"""
    return page_html(f"{doc['title']} · Löw, Flora der Juden", body, doc["sub"])


# Words of the German text (Itkin's edition, tags taken off), to say how much of the work is done. The whole work is
# all four volumes without the indexes and the lists of abbreviations. The addenda of volume IV (its sections 156 and 157)
# stand as notes in the chapters and are counted there. The number of a chapter is its section there.
WORK_WORDS = 899766
SECTION_WORDS = {74: 2117, 75: 574, 112: 1759, 113: 117, 1: 420, 2: 18040, 3: 833, 4: 228, 501: 12118, 502: 13139, 503: 9950, 504: 8914, 505: 13315,
                 6: 6364, 7: 2898, 8: 2690, 9: 1207, 10: 701, 1101: 13155, 1102: 10780, 12: 2346, 13: 1232, 14: 97, 15: 3314, 16: 55, 17: 6817, 18: 1701, 19: 412, 20: 74,
                 21: 4386, 22: 522, 23: 1256, 24: 101, 25: 14, 26: 22, 27: 8626, 28: 1984, 2901: 15044, 2902: 7966, 2903: 10068, 30: 5822, 31: 516, 32: 631, 3301: 14368, 3302: 9052, 34: 10835, 35: 11964,
                 36: 164, 37: 656, 38: 604, 39: 174, 40: 1008, 41: 7176, 42: 8825, 43: 6171, 44: 287, 45: 369, 46: 424, 47: 1037, 4801: 11521, 4802: 8569, 4803: 9108, 4804: 7127, 4805: 7496, 4806: 13941, 4807: 4150,
                 50: 10340, 51: 13771, 5201: 7539, 5202: 8842, 53: 6561,
                 5401: 5480, 5402: 5564, 5403: 3122, 5404: 9146, 5405: 3758, 5406: 4435, 55: 3881, 56: 258, 57: 2819, 58: 9034, 59: 321, 60: 120, 61: 1380,
                 62: 8656, 63: 89, 64: 1201, 65: 26, 66: 420, 67: 4119, 68: 874, 69: 1033, 70: 69, 7101: 6224, 7102: 6303, 7103: 8145, 7104: 3656,
                 72: 4663, 7301: 6519, 7302: 6041, 7303: 4726, 7304: 6948, 7305: 6339, 7306: 7946, 7307: 7371, 7308: 5260, 7309: 6861,
                 78: 4183, 79: 88, 8001: 5416, 8002: 5669, 8003: 3066, 81: 5430, 82: 413, 83: 726, 84: 796,
                 85: 1961, 86: 1296, 8701: 4607, 8702: 4010, 8703: 4323, 88: 4238, 89: 2531, 90: 3461,
                 9101: 5192, 9102: 3401, 9103: 4503, 9104: 6750,
                 9105: 3470, 9106: 3780, 9107: 3940, 9108: 4984, 9109: 3379, 9110: 5790,
                 9201: 4156, 9202: 3388, 9301: 4436, 9302: 4001, 9303: 4122, 9304: 4284,
                 94: 7289, 95: 2010, 96: 1062, 97: 883, 9801: 3942, 9802: 4947, 9803: 3323, 99: 968, 100: 3362, 101: 2461, 102: 702, 103: 2670, 104: 1245,
                 10501: 5405, 10502: 4826, 10503: 4850, 10504: 6099,
                 106: 1286, 107: 2588, 108: 1804, 109: 624, 110: 3296, 111: 2988,
                 115: 539, 116: 2873, 117: 6439, 118: 4247, 119: 1161, 120: 4245, 121: 2924, 122: 372, 123: 261, 124: 458, 125: 1239, 126: 888, 127: 2453, 128: 2857,
                 129: 14869, 130: 7143, 131: 2540, 132: 7281, 133: 4407, 134: 9690, 135: 9175, 136: 3706, 137: 2355,
                 138: 3407, 139: 13162, 140: 5027, 141: 4341, 142: 940, 143: 484, 144: 4986, 145: 3144, 146: 3453,
                 147: 5174, 148: 5444, 149: 5660, 150: 1187, 151: 1076, 152: 4472, 153: 5713, 154: 13321, 155: 6002, 15601: 3020}


def plain_reference_lines(page: str) -> str:
    """References are small and gray inside an English sentence (span.cit). A line or a note that is nothing but references (less
    than 15% other letters) keeps the normal font: in gray it looks like the German."""
    def letters(t: str) -> int:
        return len(re.sub(r"[\W\d_]", "", html.unescape(re.sub(r"<a class=\"scanlink\".*?</a>|<[^>]+>", "", t, flags=re.S))))

    def one(m: re.Match) -> str:
        cell = m.group(0)
        if 'class="cit"' not in cell:
            return cell
        rest = letters(re.sub(r'<span class="cit">.*?</span>', "", cell, flags=re.S))
        return cell.replace('<span class="cit">', "<span>") if rest < 0.15 * letters(cell) else cell
    return re.sub(r'<(p|div) class="en"[^>]*>.*?</\1>', one, page, flags=re.S)


def percent_done() -> int:
    """The share of the words in the chapters that are whole and aligned (the sample pages are not counted)."""
    done = 0
    for d in VOL1_DOCS + VOL2_DOCS + VOL3_DOCS + VOL4_DOCS:
        de = DATA / "entries" / d["entry"] / "de.json"
        if (de.parent / "en.json").exists():
            section = json.loads(de.read_text(encoding="utf-8"))["meta"]["section"]
            if section not in SECTION_WORDS:
                raise SystemExit(f"{d['entry']}: add the words of section {section} to SECTION_WORDS")
            done += SECTION_WORDS[section]
    return round(100 * done / WORK_WORDS)


def check_status() -> None:
    """The status in work.json (the home page shows it) must give the same percentage as the index page."""
    label = json.loads((ROOT / "docs" / "work.json").read_text(encoding="utf-8"))["status_label"]
    if percent_done() == 100:
        if not label.startswith("Complete"):
            raise SystemExit(f"docs/work.json: status_label must start with 'Complete' (it says: {label})")
    elif f"about {percent_done()}%" not in label:
        raise SystemExit(f"docs/work.json: status_label must say 'about {percent_done()}%' (it says: {label})")


def index_html() -> str:
    """Home page: the contents in the shared Open Seforim layout (oskit.toc, the build kit): the chapters
    of the four volumes (the first sample pages, DOCS, keep their addresses but are not listed); the volumes' tables of contents and the abbreviations apart; the notes folded below."""
    from oskit import toc  # the shared build kit (openseforim/kit, module oskit.toc)
    def v4_item(d):
        pg = d["sub"].split(" · ")[0]
        return {"href": f'{d["slug"]}.html', "n": "",
                "title": f'{html.escape(d["title"])} ({html.escape(pg)})'}
    def v1_item(d):
        pg = d["sub"].split(" · ")[0]
        return {"href": f'{d["slug"]}.html', "n": "",
                "title": f'{html.escape(d["title"])} ({html.escape(pg)})'}
    v1_built = [d for d in VOL1_DOCS if (DATA / "entries" / d["entry"] / "en.json").exists()]
    v2_built = [d for d in VOL2_DOCS if (DATA / "entries" / d["entry"] / "en.json").exists()]
    v3_built = [d for d in VOL3_DOCS if (DATA / "entries" / d["entry"] / "en.json").exists()]
    v4_built = [d for d in VOL4_DOCS if (DATA / "entries" / d["entry"] / "en.json").exists()]
    groups = []
    if v1_built:
        groups.append({"title": None, "sections": [{"label": "Volume I — Plant Families",
                                                    "items": [v1_item(d) for d in v1_built]}]})
    if v2_built:
        groups.append({"title": None, "sections": [{"label": "Volume II — Plant Families",
                                                    "items": [v1_item(d) for d in v2_built]}]})
    if v3_built:
        groups.append({"title": None, "sections": [{"label": "Volume III — Plant Families",
                                                    "items": [v1_item(d) for d in v3_built]}]})
    if v4_built:
        groups.append({"title": None, "sections": [{"label": "Volume IV — Summary",
                                                    "items": [v4_item(d) for d in v4_built]}]})
    extras = ("Löw's tables of contents of the four volumes, and the abbreviations",
              [(f'{d["slug"]}.html', html.escape(d["title"])) for d in CONTENTS]
              + [("abbreviations.html", "Abbreviations and short references")])
    pct = percent_done()
    contents = toc.render(groups, extras=extras, note=None if pct == 100 else f"About {pct}% of the work is done, counted in words.")
    body = f"""{header("index.html")}
<main class="index">
<h1>Immanuel Löw, <i>Die Flora der Juden</i></h1>
<p class="sub">The plants of Jewish literature (1924–34), in German with an English translation</p>
<p class="about-link"><a href="background.html">Background for the reader →</a></p>
<p class="about-link"><a href="plant-names.html">Plant names: Latin and English, with Hebrew, Aramaic, Syriac and Arabic →</a></p>
{contents}
<details class="os-edition"><summary>About this edition: the book and the method</summary>
<p class="lede">Vienna and Leipzig, 1924–34, four volumes in five: the standard reference on plants in
Jewish literature, in German, with Hebrew, Aramaic, Syriac, Arabic and Greek on every page.</p>
<h2>What this is, and what it is not</h2>
<ul class="plain">
<li><b>Volumes I to III, plant families:</b> the German text is from the same digital edition as Volume IV below; every page was compared with the scans.
There are lists of the doubtful readings (<a href="{REPO}/blob/main/data/doubts-vol-1.md">volume I</a>, <a href="{REPO}/blob/main/data/doubts-vol-2.md">volume II</a>, <a href="{REPO}/blob/main/data/doubts-vol-3.md">volume III</a>).
Translated with Claude; a second Claude instance compared the English with the German. The Apocynaceae are an exception: English draft by Gemini, revised by OpenAI Codex.
A warning mark there shows an uncertain reading. Letters lead to the translator's notes.</li>
<li><b>Volume IV, chapters 1–40:</b> {ITKIN_CREDIT.split("; all")[0]}; every page was compared with the scans.
<code>[?]</code> marks an uncertain reading, and there is
<a href="{REPO}/blob/main/data/doubts-vol-4.md">a list of the doubtful readings</a>.
Translated with Claude, aligned sentence by sentence; a second Claude instance compared the English with the German.
The German keeps Löw's spelling of Hebrew, Arabic and other words (<i>šīḥlajīm</i>); the English has a modern one (<i>shiḥlayim</i>).</li>
<li><b>Not translated:</b> the indexes at the end of volume IV. The addenda and corrections of that volume stand as notes at their places in the chapters; the longest addendum has its own page.</li>
<li>Abbreviations are expanded from Löw's own list in Vol. IV pp. 731–740 where possible
(<a href="abbreviations.html">table</a>).</li>
<li>Code, data, method and costs: <a href="{REPO}">{REPO.split("//")[1]}</a>.</li>
</ul>
</details>
<p class="sub">Each page links to the scan: please check it before citing anything.</p>
</main>"""
    return page_html("Löw, Flora der Juden · reading edition", body,
                     "German text and English translation of Immanuel Löw, Die Flora der Juden")


def abbreviations_html() -> str:
    table = json.loads((ROOT / "abbreviations.json").read_text(encoding="utf-8"))["items"]
    basis = {"Löw list": "Löw", "general knowledge": "general", "unknown": "?"}
    kinds = {"general": "General", "source": "Primary source", "bibliography": "Bibliography"}
    def raised(abbr: str) -> str:  # "Hehn^{8}" -> the number of the edition, raised
        return re.sub(r" ?\^\{(\d+)\}", r"<sup>\1</sup>", html.escape(abbr))

    rows = "".join(
        f'<tr><td>{raised(r["abbr"])}</td><td>{html.escape(r["expansion"] or "—")}</td>'
        f'<td>{kinds[r["kind"]]}</td><td>{basis[r["basis"]]}</td><td>{", ".join(r["pages"])}</td></tr>'
        for r in sorted(table.values(), key=lambda r: r["abbr"].casefold()))
    body = f"""{header("abbreviations.html")}
<main class="index">
<h1>Abbreviations and short references</h1>
<p class="lede">Every abbreviation in the chapters. <b>Löw</b> = expanded from his own list (Vol. IV
pp. 731–740); <b>general</b> = from general knowledge, not in his list; <b>?</b> = not known.</p>
<input id="filter" type="search" placeholder="Filter, e.g. BB. or Payne" aria-label="Filter">
<table class="abbr"><thead><tr><th>Abbreviation</th><th>Expansion</th><th>Kind</th><th>Basis</th><th>Pages</th></tr></thead>
<tbody>{rows}</tbody></table>
</main>"""
    return page_html("Abbreviations · Löw, Flora der Juden", body)


CSS = """:root{--bg:#fbfaf7;--fg:#22201c;--muted:#6b665d;--line:#e4e0d6;--accent:#7a4b12;--panel:#f2efe7;--mark:#efe3cf}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#17161a;--fg:#e8e4dc;--muted:#a39d92;--line:#33313a;--accent:#e0a95c;--panel:#201f25;--mark:#3a3022}}
:root[data-theme="dark"]{--bg:#17161a;--fg:#e8e4dc;--muted:#a39d92;--line:#33313a;--accent:#e0a95c;--panel:#201f25;--mark:#3a3022}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.6 "Noto Serif",Georgia,serif}
a{color:var(--accent)}
header.site{display:flex;flex-wrap:wrap;gap:.5rem 1.5rem;align-items:baseline;justify-content:space-between;padding:.8rem 1rem;border-bottom:1px solid var(--line)}
header.site .brand{color:var(--fg);text-decoration:none;font-weight:600}
header.site .brand span{color:var(--muted);font-weight:400}
header.site nav a{margin-left:1rem;text-decoration:none}
header.site nav a[aria-current]{text-decoration:underline}
main.doc{max-width:1200px;margin:0 auto;padding:1rem}
main.index{max-width:760px;margin:0 auto;padding:1rem}
h1{font-size:1.9rem;margin:.6rem 0 .2rem}
.sub,.lede{color:var(--muted)}
.lede{font-size:1.05rem}
ul.docs{list-style:none;padding:0}
ul.docs li{padding:.7rem 0;border-bottom:1px solid var(--line);display:flex;flex-direction:column}
ul.docs li span{color:var(--muted);font-size:.95rem}
ul.plain li{margin:.3rem 0}
.source-attrib{font-size:.88rem;color:var(--muted);border-left:3px solid var(--line);padding:.25rem .7rem;margin:.5rem 0}
nav.crumb{font-size:.88rem;color:var(--muted);margin-bottom:.3rem}
header.chapter h1{margin-top:.1rem}
/* Modern Open Seforim 50/50 reader rules for German-source Itkin pages (matches zunz-vortraege) */
main.prose .row p.he.src{font-family:"Noto Serif",Georgia,serif!important;direction:ltr!important;text-align:left!important;font-size:.96rem!important;line-height:1.65!important;color:var(--os-muted,var(--muted,#6b665d))}
main.prose .row p.en,main.prose .row div.en{line-height:1.65;margin:0}
main.prose .row div.en > p{margin:0}
main.prose .row div.en > p + p,main.prose .row div.en > p + ul,main.prose .row div.en > ul + p{margin-top:.7em}
main.prose .row div.en ul.en-list{margin:.45em 0 .1em;padding-left:1.3em}
main.prose .row div.en ul.en-list li{margin:.28em 0;line-height:1.58}
main.prose .row p.he.src bdi.heb,main.prose .row .en bdi.heb{font-size:1.12em;unicode-bidi:isolate}
main.prose .row.head p{font-weight:600;font-size:1.05rem}
main.prose .row{display:grid;grid-template-columns:2.4rem 1fr 1fr;column-gap:22px;align-items:start;padding-top:10px;padding-bottom:10px;border-bottom:1px solid var(--os-rule,var(--rule,var(--line)))}
p.title-he.src{font-family:"Noto Serif",Georgia,serif!important;direction:ltr;text-align:left;font-style:italic;color:var(--os-muted,var(--muted));margin:.2em 0 0;font-size:1rem}
.summary-box{background:var(--panel,var(--hl,#f2efe7));border:1px solid var(--rule,var(--line,#e4e0d6));border-left:3px solid var(--accent,#8a3b12);border-radius:4px;padding:.9rem 1.15rem;margin:.8rem 0 1.4rem;max-width:100%}
.summary-box h2{margin:0 0 .45rem;font-size:.86rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted,#6b665d);font-family:system-ui,sans-serif}
.summary-box p{margin:0 0 .55rem;font-size:.96rem;line-height:1.58}
.summary-box p:last-of-type{margin-bottom:.65rem}
.summary-box .meta-grid{display:grid;gap:.28rem;font-size:.9rem;color:var(--fg);padding-top:.45rem;border-top:1px solid var(--rule,var(--line,#e4e0d6))}
.trans-notes{margin:1.6em 0 2em;padding-top:.6em;border-top:1px solid var(--os-rule,var(--rule,var(--line)))}
.trans-notes h2.fnhead{margin-top:.4em}
.tn-list{list-style:none;padding:0;margin:.4em 0 0;font-size:.92rem;line-height:1.58}
.tn-list li{padding:.32em 0;border-bottom:1px solid var(--os-rule,var(--rule,var(--line)))}
.tn-lbl,.warn-lbl{font:600 .8rem system-ui,sans-serif;color:var(--accent,#8a3b12);margin-right:.35em}
/* the translator's note calls: the badge of the Zunz and Tzitzat readers */
main sup.tn{line-height:0;vertical-align:.45em;font-size:1em;scroll-margin-top:6rem}
main sup.tn a{font:600 .82rem/1 system-ui,sans-serif!important;font-style:normal!important;color:var(--os-accent,#7a4b12)!important;background:color-mix(in srgb,var(--os-accent,#7a4b12) 13%,transparent);border-radius:.35em;padding:.12em .32em;margin:0 .1em;text-decoration:none!important;letter-spacing:.01em}
main sup.tn a:hover,main sup.tn a:focus-visible{background:color-mix(in srgb,var(--os-accent,#7a4b12) 28%,transparent)}
main sup.tn:target a,main sup.tn a:target{outline:2px solid var(--os-accent,#7a4b12)}
.tn-list li{scroll-margin-top:6rem}
.tn-list li:target{border-inline-start:3px solid var(--os-accent,#7a4b12);padding-inline-start:.65em}
main.prose a.warn{font:600 .72rem system-ui,sans-serif;color:var(--accent,#8a3b12);text-decoration:none;vertical-align:super;margin-left:2px}
.ed-subhead{font-size:1.15rem;margin:1.8em 0 .45em;padding-bottom:.25em;border-bottom:1px solid var(--rule,var(--line));color:var(--fg)}
details.botlist{background:var(--panel,var(--hl,#f2efe7));border:1px solid var(--rule,var(--line,#e4e0d6));border-radius:4px;padding:.45rem .85rem;margin:.8rem 0 1.2rem}
details.botlist > summary{cursor:pointer;font:.88rem system-ui,sans-serif;color:var(--muted,#6b665d);font-weight:600}
details.botlist > summary:hover{color:var(--accent,#8a3b12)}
details.botlist .blk.prose{margin-top:.6rem}
body.mute-cit .cit{color:var(--os-muted,var(--muted,#77736b));font-size:.86em}
body:not(.mute-cit) .cit{color:inherit;font-size:inherit}
main.prose .row.fnrow p{font-size:.9rem!important;line-height:1.55!important}
@media (max-width:720px){main.prose .row{grid-template-columns:1fr;gap:.35rem}main.prose .row p.he.src{order:-1}}
/* Rows: Sentences (os.js puts each sentence pair of a .row.segd in div.os-pair, English first): the German stays
   at the left and the English at the right; 'dense' lets the German go back into the line of its English
   (as in zunz-vortraege) */
@media (min-width:721px){html.os-sent main.prose .row.segd{grid-auto-flow:row dense}
html.os-sent main.prose .row.segd .os-pair>p.he.src{grid-column:2}
html.os-sent main.prose .row.segd .os-pair>p.en{grid-column:3}}
/* Phone: a clear space between the German and its English, a larger one with a line before the next pair (as in
   zunz-vortraege; the shared os.css sets the margin of every pair after the first to 0, hence !important) */
@media (max-width:720px){main.prose .row>p.en,main.prose .row .os-pair>p.en{margin-top:.7em!important}
main.prose .row>p.he.src,main.prose .row .os-pair>p.he.src{margin-bottom:0!important}
html.os-sent main.prose .row.segd .os-pair+.os-pair{margin-top:1.15em!important;padding-top:1.05em!important}}
main.flora-entry .row .cit{color:var(--os-muted,var(--muted,#706b62));font-size:.83em}
main.flora-entry .row>*{min-width:0;overflow-wrap:anywhere}
.t-tab{display:table;border-collapse:collapse;margin:.3em 0;font-size:.86em;line-height:1.4}
.t-row{display:table-row}
.t-cell{display:table-cell;border:1px solid var(--rule,rgba(128,128,128,.4));padding:.2em .45em;overflow-wrap:normal}
.t-head{font-weight:600}
main.flora-entry .row.fig>p.figure{grid-column:2/-1;margin:.3em 0;text-align:center}
main.flora-entry .row.fig img{max-width:min(100%,26rem);max-height:80vh;height:auto;background:#fff;padding:.5rem;border-radius:3px}
@media (max-width:720px){main.flora-entry .row.fig>p.figure{grid-column:1/-1}}
main.flora-entry .row{scroll-margin-top:6rem}
.credit{margin:2.5rem 0 0;padding-top:.6rem;border-top:1px solid var(--line);font-size:.85rem;color:var(--muted)}
details.about{background:var(--panel);padding:.6rem .9rem;border-radius:6px;margin:.8rem 0}
details.about p{margin:.5rem 0 0;font-size:.95rem}
.toggles{display:flex;flex-wrap:wrap;gap:.4rem 1.2rem;margin:.8rem 0;font-size:.95rem}
.scans{display:flex;gap:.6rem;overflow-x:auto;padding:.4rem 0 .8rem;border-bottom:1px solid var(--line)}
.scans a{flex:0 0 auto;text-align:center;text-decoration:none;font-size:.8rem;color:var(--muted)}
.scans img{display:block;width:80px;height:auto;border:1px solid var(--line);background:#fff}
main.doc .row{display:grid;grid-template-columns:1fr 1fr;gap:2rem;border-bottom:1px solid var(--line)}
main.doc .cols-head{font-size:.85rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);padding:.6rem 0 .2rem}
main.doc .cell p,main.doc .cell h3{margin:.7rem 0}
main.doc .cell h3{font-size:1.05rem}
main.doc .cell.de{color:var(--muted)}
body:not(.show-de) main.doc .row{grid-template-columns:1fr;max-width:760px}
body:not(.show-de) main.doc .cell.de{display:none}
main.doc .row.note{font-size:.9rem}
h2#notes{margin-top:2rem}
bdi.heb{font-family:"Noto Serif Hebrew",serif;font-size:1.08em}
bdi.syc{font-family:"Noto Sans Syriac",sans-serif;font-size:1.08em}
bdi.ara{font-family:"Noto Naskh Arabic",serif;font-size:1.05em}
/*TRANSLIT*/
abbr{text-decoration:underline dotted var(--muted);cursor:help}
.exp,.tr{display:none;color:var(--muted)}
.cn{color:var(--muted);font-size:.92em}
body:not(.show-cn) .cn{display:none}
body.show-exp .exp,body.show-tr .tr{display:inline}
a.pg{font-size:.75rem;background:var(--mark);color:var(--fg);padding:0 .3rem;border-radius:3px;text-decoration:none;white-space:nowrap;vertical-align:.1em}
a.fn{font-size:.72em;vertical-align:super;line-height:0;text-decoration:none;padding:0 .1em}
a.fnback{font-weight:600;text-decoration:none}
.pgref{color:var(--muted);font-size:.85em}
input#filter{width:100%;padding:.5rem .7rem;font:inherit;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);margin:.5rem 0 1rem}
table.abbr{width:100%;border-collapse:collapse;font-size:.92rem}
table.abbr th,table.abbr td{text-align:left;vertical-align:top;padding:.35rem .5rem;border-bottom:1px solid var(--line)}
table.abbr td:first-child{white-space:nowrap;font-weight:600}
.tablewrap{overflow-x:auto}
.bgnote table.abbr td:first-child{white-space:normal}
.letters a{display:inline-block;padding:.15rem .45rem}
table.abbr.plants td:first-child{font-weight:400;color:var(--muted);font-size:.8rem}
main a.sp{color:inherit;text-decoration:underline dotted;text-decoration-thickness:1px;text-underline-offset:.2em}
main a.sp:hover,main a.sp:focus-visible{color:var(--accent);text-decoration-style:solid}
main.index.wide{max-width:1280px}table.plants{table-layout:fixed}
table.plants th:nth-child(1){width:4%}table.plants th:nth-child(2){width:17%}table.plants th:nth-child(3){width:14%}table.plants th:nth-child(4){width:23%}
.wide .tablewrap{overflow:visible}table.plants th{position:sticky;top:var(--plants-top,0px);z-index:2;background:var(--bg);box-shadow:inset 0 -1px 0 var(--line)}
table.plants tr.z td{background:color-mix(in srgb,var(--fg) 5%,transparent)}
table.plants .ws{display:inline-block;max-width:100%;text-align:left;vertical-align:top}
@media (max-width:760px){.nm td[data-l]::before{content:attr(data-l) " ";color:var(--muted);font-size:.8rem}
table.plants,table.plants tbody,table.plants tr{display:block;width:100%}table.plants thead{display:none}
table.plants tr{border-bottom:1px solid var(--line);padding:.4rem 0}
table.plants td,table.abbr.plants td:nth-child(3){display:block;border:0;padding:.08rem 0;width:auto}table.plants tr.z{background:color-mix(in srgb,var(--fg) 5%,transparent)}table.plants tr.z td{background:none}table.plants tr{box-sizing:border-box;padding-left:.4rem;padding-right:.4rem}table.abbr.plants td.no{float:right}table.plants td:empty{display:none!important}}
.bgnote table.abbr td:nth-child(3),.bgnote table.abbr th:nth-child(3){display:table-cell}
footer{max-width:1200px;margin:2rem auto;padding:1rem;color:var(--muted);font-size:.85rem;border-top:1px solid var(--line)}
@media (max-width:760px){body{font-size:16px}main.doc .row{grid-template-columns:1fr;gap:0}main.doc .cell.de{border-bottom:1px dashed var(--line)}table.abbr td:nth-child(3),table.abbr th:nth-child(3){display:none}}
"""

JS = """(function(){
  var store={get:function(k){try{return localStorage.getItem(k)}catch(e){return null}},
             set:function(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
  document.querySelectorAll('[data-toggle]').forEach(function(box){
    var cls=box.getAttribute('data-toggle'), key='lf-v6-'+cls, saved=store.get(key);
    if(saved!==null) box.checked = saved==='1';
    var apply=function(){document.body.classList.toggle(cls, box.checked); store.set(key, box.checked?'1':'0');};
    box.addEventListener('change', apply); apply();
  });
  if(document.querySelector('table.plants')){  // the column headings stay under the bars that float at the top
    var top=function(){var h=0; document.querySelectorAll('.os-strip,header').forEach(function(e){
      var p=getComputedStyle(e).position; if(p==='fixed'||p==='sticky') h=Math.max(h,(parseFloat(getComputedStyle(e).top)||0)+e.offsetHeight);});
      document.documentElement.style.setProperty('--plants-top',h+'px');};
    top(); addEventListener('load',top); addEventListener('resize',top);}
  var f=document.getElementById('filter');
  var only=document.getElementById('with-names'), bare=function(s){  // letters without points, so that a plain word finds a pointed one
    return s.normalize('NFD').replace(/[\\u0591-\\u05BD\\u05BF-\\u05C7\\u064B-\\u0652\\u0670\\u0730-\\u074A\\u0308\\u0304]/g,'').normalize('NFC').toLowerCase();};
  if(f){var run=function(){var q=bare(f.value.trim());
    document.querySelectorAll('table.abbr tbody tr').forEach(function(tr){
      if(tr.bare===undefined) tr.bare=bare(tr.textContent);
      tr.style.display = tr.bare.indexOf(q)>=0 && !(only&&only.checked&&!tr.classList.contains('nm')) ? '' : 'none';});
    document.querySelectorAll('table.plants').forEach(function(t){  // a letter with no row left is hidden with its heading
      var box=t.parentNode, on=0; [].forEach.call(t.tBodies[0].rows,function(r){if(r.style.display!=='none') r.classList.toggle('z',on++%2===1);});
      box.style.display=box.previousElementSibling.style.display=on?'':'none';});};
    f.addEventListener('input',run); if(only) only.addEventListener('change',run);}
})();
"""


def background_html() -> str:
    """docs/background.html from BACKGROUND.md (its first '# ' line is replaced by the page's h1)."""
    import markdown  # comes with the build kit
    md = re.sub(r"^# .*\n", "", (ROOT / "BACKGROUND.md").read_text(encoding="utf-8"), count=1)
    text = markdown.markdown(md, extensions=["extra", "sane_lists"])
    text = text.replace("<table>", '<div class="tablewrap"><table class="abbr">').replace("</table>", "</table></div>")
    body = f"""{header("background.html")}
<main class="index">
<nav class="crumb" aria-label="Parts"><span><a href="index.html">All sections</a> · Background</span></nav>
<h1>Background for the reader</h1>
<article class="bgnote">
{text}
</article>
</main>"""
    return page_html("Background for the reader · Löw, Flora der Juden", body,
                     "Immanuel Löw and his Flora der Juden: the author, the history of the book, its plan, and later research")


def plant_names_html(places: dict, table: dict) -> str:
    """docs/plant-names.html: the Latin plant names of the finished chapters (scripts/species.py)."""
    body = f"""{header("plant-names.html")}
<main class="index wide">
<nav class="crumb" aria-label="Parts"><span><a href="index.html">All sections</a> · Plant names</span></nav>
<h1>Plant names</h1>
<p class="lede">The {sum(" " in n for n in places):,} names of species and {sum(" " not in n for n in places):,} names of genera, as Löw writes them, in the English of the chapters.
Algae, fungi and lichens are included. A name with a short genus (<i>A. acaulis</i>) stands here under the full name (<i>Alcea acaulis</i>).
The list is made by a script.</p>
{species.names_note()}<p>The English names are our addition. A plant without an established English name has none here.</p>
<p>A name links to its page in <a href="https://species.wikimedia.org/">Wikispecies</a>, or in <a href="https://www.worldfloraonline.org/">World Flora Online</a>
where Wikispecies has none. A genus stands in the list only where Löw names it alone (<i>Alcea</i>). Many names have changed since Löw's time: such a page leads to the name used today. A chapter link goes to the first place of the name in the chapter.</p>
<input id="filter" type="search" placeholder="Filter, e.g. Crataegus, garlic, Rosaceae, שום or ثوم" aria-label="Filter">
<div class="toggles"><label><input type="checkbox" id="with-names"> Only plants with Hebrew, Aramaic, Syriac or Arabic names</label></div>
{species.body(places, table)}
</main>"""
    return page_html("Plant names · Löw, Flora der Juden", body,
                     "The plant names in Immanuel Löw's Flora der Juden: Latin and English, with Hebrew, Aramaic, Syriac and Arabic names, links to species databases and to the chapters")


def main():
    OUT.mkdir(exist_ok=True)
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    (OUT / "style.css").write_text(CSS.replace("/*TRANSLIT*/\n", translit.CSS), encoding="utf-8")
    (OUT / "app.js").write_text(JS, encoding="utf-8")
    check_status()
    (OUT / "index.html").write_text(index_html(), encoding="utf-8")
    (OUT / "abbreviations.html").write_text(abbreviations_html(), encoding="utf-8")
    (OUT / "background.html").write_text(background_html(), encoding="utf-8")
    table, short, places = species.load(), species.load_short(), {}
    for d in DOCS + VOL1_DOCS + VOL2_DOCS + VOL3_DOCS + VOL4_DOCS + CONTENTS:
        if d["kind"] == "entry" and not (DATA / "entries" / d["entry"] / "en.json").exists():
            print(f"skip docs/{d['slug']}.html (no translation yet)")
            continue
        page = plain_reference_lines(doc_html(d))
        if d not in CONTENTS:
            page, names = species.link(page, table, short.get(d["slug"], {}))
            for n in names if d not in DOCS else ():  # the sample entries are parts of chapters
                places.setdefault(n, []).append((d["slug"], d["title"]))
        (OUT / f"{d['slug']}.html").write_text(page, encoding="utf-8")
        print(f"wrote docs/{d['slug']}.html")
    (OUT / "plant-names.html").write_text(plant_names_html(places, table), encoding="utf-8")
    print(f"wrote docs/index.html, docs/abbreviations.html, docs/plant-names.html ({len(places)} names)")


if __name__ == "__main__":
    main()


# --- Open Seforim post-build: canonical and social tags, descriptions, lang, CSS/JS version stamps.
# The tool is in the build kit (oskit.postbuild, repo openseforim/kit); the build stops if it fails.
def _os_postbuild():
    import subprocess
    from pathlib import Path as _P
    docs = _P(__file__).resolve().parent / "docs"   # not by the folder's name: CI checks the repo out as "reader"
    # the shared post-build pass of the build kit (openseforim/kit: py -3.13 -m pip install -e ../openseforim-kit)
    subprocess.run([sys.executable, "-m", "oskit.postbuild", "loew", str(docs)], check=True)


if __name__ == "__main__":
    import sys
    _os_postbuild()
