"""Mots-clés de classification. Tout est comparé APRÈS normalisation (minuscules, sans accents),
donc on écrit « embarque » et pas « embarqué ». Modifie ces listes pour affiner la détection.
"""

# --- 1. Est-ce un stage / un PFE ? -------------------------------------------------------------
# Motifs "forts" : suffisent même s'ils n'apparaissent que dans la description.
INTERN_STRONG = [
    r"\bpfe\b",
    r"\btfe\b",
    r"stage de fin d'?etudes?",
    r"stage fin d'?etudes?",
    r"fin d'?etudes?",
    r"end[- ]of[- ]studies",
    r"\bstagiaires?\b",
    r"\binternships?\b",
]
# Motifs "faibles" : comptent seulement dans le titre ou le type de contrat
# (dans une description, « multi-stage » ou « stage » au sens d'étape créeraient du bruit).
INTERN_WEAK = [r"\bstages?\b", r"\binterns?\b", r"\bcesure\b", r"\bstage\b"]
# Si le titre dit seulement alternance/apprentissage (sans stage/PFE), on écarte.
ALTERNANCE = [r"\balternance\b", r"\balternant", r"\bapprenti", r"\bapprentissage\b", r"contrat de professionnalisation"]

# --- 2. Domaine : embarqué / firmware / hardware ... -------------------------------------------
# tag -> motifs. Un tag est "touché" si un de ses motifs apparaît.
DOMAINS = {
    "firmware": [
        r"firmware", r"bare[- ]?metal", r"bootloader", r"\brtos\b", r"freertos", r"zephyr", r"\bbsp\b",
        r"microcontr", r"\bmcu\b", r"stm32", r"esp32", r"cortex[- ]?m", r"nordic semiconductor", r"\bnrf5\d", r"\bnrf9\d", r"device driver",
        r"drivers? (?:bas niveau|linux|noyau)", r"low[- ]level", r"bas niveau", r"temps reel", r"real[- ]time",
    ],
    "embarqué": [
        r"embarque", r"embedded", r"yocto", r"buildroot", r"autosar", r"linux embarque", r"embedded linux",
        r"systemes? embarques?", r"\bsdv\b", r"\bdsp\b",
    ],
    "hardware": [
        r"hardware", r"electroniq", r"electronic", r"\bpcb\b", r"carte electronique", r"schematic", r"schema electrique",
        r"conception de cartes", r"analogique", r"analog", r"radiofrequence", r"\brf\b", r"signal integrity",
        r"\bcem\b", r"\bemc\b", r"bring[- ]?up", r"banc de test", r"instrumentation", r"capteurs?",
    ],
    "fpga-asic": [
        r"fpga", r"vhdl", r"verilog", r"systemverilog", r"\basic\b", r"\brtl\b", r"\bsoc\b", r"\bhls\b",
        r"vivado", r"risc[- ]?v", r"\buvm\b", r"microelectronique", r"circuits? integres?", r"\bvlsi\b",
        r"conception numerique", r"verification (?:fonctionnelle|de circuits)", r"design verification",
    ],
    "iot": [
        r"\biot\b", r"objets? connectes?", r"lorawan", r"\blora\b", r"\bble\b", r"bluetooth", r"zigbee",
        r"\bmqtt\b", r"nb[- ]?iot", r"sigfox", r"smart ?home", r"maison connectee", r"\bcan(?:[- ]?fd| bus)\b", r"canopen",
        r"\bnfc\b", r"\brfid\b",
    ],
    "ia-embarquée": [
        r"edge ?ai", r"tiny ?ml", r"ia embarquee", r"ai embarquee", r"embedded ai", r"tflite", r"tensorflow lite",
        r"\bonnx\b", r"\bnpu\b", r"vision embarquee", r"intelligence artificielle embarquee",
    ],
    "robotique": [
        r"robot", r"\bros ?2?\b", r"moveit", r"\bcobot", r"\bdrone", r"\buav\b", r"\bslam\b", r"mecatronique",
        r"mechatronic", r"autopilot",
    ],
    "sécurité-embarquée": [
        r"secure boot", r"mcuboot", r"trustzone", r"\bhsm\b", r"\btpm\b", r"secure element", r"cybersecurite embarquee",
        r"embedded security", r"\bpuf\b", r"side[- ]channel",
    ],
}

# Faux amis : « finance embarquée », etc. On les retire du texte avant de chercher les mots-clés.
NEGATIVE = [
    r"finance embarquee", r"embedded finance", r"embedded insurance", r"assurance embarquee", r"banque embarquee",
    r"paiement embarque", r"embedded payments?", r"robotic process", r"\brpa\b", r"embedded analytics", r"embedded bi\b", r"embarque dans (?:une|un) offre",
]

# --- 3. Défense ----------------------------------------------------------------------------------
DEFENSE = [
    r"\bdefen[cs]e\b", r"\bdefense\b", r"militaires?\b", r"\bmilitary\b", r"\barmees?\b", r"\bdga\b", r"missiles?\b",
    r"systemes? de combat", r"secret[- ]defense", r"habilitation (?:de securite|defense|secret)", r"armements?\b",
    r"sous[- ]marins?", r"munitions?\b", r"\bdefence & space\b", r"\bdefence and space\b", r"\bnaval group\b",
    r"\bthales\b", r"\bmbda\b", r"\bknds\b", r"\bnexter\b", r"\barquus\b", r"\bsafran electronics (?:&|and) defen[cs]e\b",
    r"\bsonar\b", r"\bradar (?:militaire|de surveillance)", r"\bfrappe\b", r"force(?:s)? armee",
]

# --- 4. Géographie -------------------------------------------------------------------------------
FR_CITIES = [
    "paris", "lyon", "marseille", "toulouse", "nice", "nantes", "montpellier", "strasbourg", "bordeaux", "lille",
    "rennes", "reims", "grenoble", "dijon", "angers", "toulon", "brest", "le mans", "clermont", "rouen", "caen",
    "nancy", "metz", "orleans", "tours", "limoges", "poitiers", "la rochelle", "pau", "tarbes", "annecy", "chambery",
    "valence", "avignon", "nimes", "perpignan", "besancon", "mulhouse", "amiens", "lorient", "vannes", "quimper",
    "lannion", "saint-malo", "cherbourg", "le havre", "saint-etienne", "villeurbanne", "vaulx-en-velin", "saint-priest",
    "meylan", "crolles", "eybens", "rousset", "gemenos", "aix-en-provence", "sophia antipolis", "valbonne", "biot",
    "antibes", "cannes", "grabels", "labege", "blagnac", "colomiers", "merignac", "saint-herblain", "cesson",
    "saclay", "palaiseau", "massy", "orsay", "gif-sur-yvette", "velizy", "guyancourt", "elancourt", "montigny",
    "courbevoie", "puteaux", "la defense", "nanterre", "boulogne", "issy", "meudon", "clichy", "levallois",
    "suresnes", "rueil", "antony", "evry", "cergy", "saint-quentin", "versailles", "limeil", "gennevilliers",
    "aubagne", "gardanne", "douai", "villebon", "gien", "beaune", "vierzon", "angouleme", "ayguesvives", "venissieux",
    "toulouse", "clermont-ferrand", "ile-de-france", "occitanie", "auvergne-rhone-alpes", "bretagne", "normandie",
    "nouvelle-aquitaine", "hauts-de-france", "grand est", "pays de la loire", "bourgogne", "centre-val de loire",
    "provence-alpes", "corse",
]
NOT_FRANCE_HINTS = [
    "maroc", "morocco", "rabat", "casablanca", "tunisie", "tunisia", "tunis", "algerie", "senegal", "dakar",
    "germany", "allemagne", "united states", "usa", "united kingdom", "london", "munich", "berlin", "netherlands",
    "eindhoven", "india", "bangalore", "singapore", "china", "shanghai", "japan", "tokyo", "poland", "warsaw",
    "romania", "bucharest", "spain", "madrid", "barcelona", "italy", "milan", "belgium", "brussels", "bruxelles",
    "switzerland", "suisse", "zurich", "geneva", "geneve", "canada", "montreal", "ireland", "dublin", "portugal",
    "lisbon", "sweden", "stockholm", "norway", "oslo", "denmark", "copenhagen", "finland", "helsinki", "austria",
    "vienna", "czech", "prague", "hungary", "budapest",
]
