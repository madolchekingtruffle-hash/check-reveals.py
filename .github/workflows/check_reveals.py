def is_current_standard_card(title, wikitext):
    # Skip gallery, trivia, ruling, and lore subpages
    if title.startswith(("Card Gallery:", "Card Trivia:", "Card Rulings:", "Card Lore:")):
        return False

    # Match {{Card, {{Card Infobox, {{Card_Infobox, etc. (but not {{Card Gallery)
    if re.search(r"\{\{\s*Card\s*(?:Gallery|Trivia|Rulings|Lore)", wikitext, re.IGNORECASE):
        return False
    if not re.search(r"\{\{\s*Card", wikitext, re.IGNORECASE):
        return False

    nation = extract_field(wikitext, "nation")
    upper_text = wikitext.upper()

    # Standard/D-series/Veil Lift cards use Nations instead of Clans
    if nation:
        return True
    if "CATEGORY:STANDARD" in upper_text or "FORMAT = STANDARD" in upper_text or "FORMAT=STANDARD" in upper_text:
        return True
    if any(prefix in upper_text for prefix in ["DZ-", "D-", "VL-"]):
        return True
    return False
