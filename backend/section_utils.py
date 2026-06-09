MAX_CHAPTER = 30


def is_plausible_section(section_ref: str) -> bool:
    if not section_ref:
        return False
    parts = section_ref.split(".")
    try:
        first = int(parts[0])
    except ValueError:
        return False
    if first > MAX_CHAPTER:
        return False
    if len(parts) > 6:
        return False
    return True


def section_prefixes(section_ref: str) -> list[str]:
    parts = section_ref.split(".")
    prefixes: list[str] = []
    for i in range(len(parts), 0, -1):
        prefixes.append(".".join(parts[:i]))
    return prefixes
