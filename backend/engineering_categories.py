import re

ENGINEERING_CATEGORIES: list[str] = [
    "Applicability",
    "Design Inputs",
    "Equipment Requirements",
    "Layout Requirements",
    "Electrical Requirements",
    "Fire Protection Requirements",
    "Ventilation Requirements",
    "Monitoring & Controls",
    "Documentation & Submittals",
    "Commissioning",
    "Operations & Maintenance",
    "AHJ Approval Requirements",
    "Referenced Standards",
]

CATEGORY_RULES: list[tuple[str, re.Pattern]] = [
    ("Applicability", re.compile(r"applicab|scope|general|purpose|introduction|who|where", re.I)),
    ("Design Inputs", re.compile(r"design input|battery chem|energy capacity|occupancy|indoor|outdoor|technology", re.I)),
    ("Equipment Requirements", re.compile(r"list|certif|UL \d|9540|1741|equipment|component|rated|approved", re.I)),
    ("Layout Requirements", re.compile(r"separat|clearance|distance|spacing|setback|room|layout|access|egress|siting", re.I)),
    ("Electrical Requirements", re.compile(r"electrical|conductor|voltage|ground|bond|arc.?flash|disconnect|NEC|NFPA 70", re.I)),
    ("Fire Protection Requirements", re.compile(r"fire|suppression|sprinkler|smoke|thermal runaway|9540A|detection|hazard", re.I)),
    ("Ventilation Requirements", re.compile(r"ventil|airflow|exhaust|cfm|air.?change|deflagration", re.I)),
    ("Monitoring & Controls", re.compile(r"monitor|control|alarm|sensor|BMS|SCADA|shutdown", re.I)),
    ("Documentation & Submittals", re.compile(r"document|submittal|plan|diagram|schedule|record|one.?line|site plan|drawing", re.I)),
    ("Commissioning", re.compile(r"commission|startup|acceptance|functional test", re.I)),
    ("Operations & Maintenance", re.compile(r"operat|maintain|inspection|service|emergency procedure", re.I)),
    ("AHJ Approval Requirements", re.compile(r"AHJ|authority having jurisdiction|permit|approval|inspect", re.I)),
    ("Referenced Standards", re.compile(r"reference|normative|NFPA \d|UL \d|ANSI|IEEE|NEC", re.I)),
]


def classify_category(text: str, section: str = "") -> str:
    combined = f"{section} {text}"
    for name, pattern in CATEGORY_RULES:
        if pattern.search(combined):
            return name
    return "Applicability"


def category_sort_key(category: str) -> tuple[int, str]:
    try:
        return (ENGINEERING_CATEGORIES.index(category), category)
    except ValueError:
        return (len(ENGINEERING_CATEGORIES), category)
