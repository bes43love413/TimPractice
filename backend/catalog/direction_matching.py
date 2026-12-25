"""Exact, deliberately limited associations for narrower catalogue topics."""

from .preferences import canonical, display_text

# Official 2026/27 programme profiles:
# https://www.timacad.ru/uploads/files/20260120/1768926473_kcp_bak-2026.pdf
# The shorter catalogue labels describe the corresponding agricultural topics,
# not a new official programme or evidence that the employer accepts students.
TOPIC_TO_DIRECTION = {
    canonical("Защита растений"): canonical("Агрономия"),
    canonical("Защита растений и фитосанитарный контроль"): canonical("Агрономия"),
    canonical("Селекция и семеноводство"): canonical("Агрономия"),
    canonical("Селекция и генетика сельскохозяйственных культур"): canonical("Агрономия"),
    canonical("Овощеводство"): canonical("Садоводство"),
    canonical("Производство продукции овощных и лекарственных растений"): canonical("Садоводство"),
}


def related_direction(preference, catalogue_direction):
    """Match an official parent to a known narrower topic, never fuzzily."""
    return TOPIC_TO_DIRECTION.get(canonical(catalogue_direction)) == canonical(preference)

def catalogue_direction_terms(preference):
    # Preserve the exact old label filter. Only an official parent expands
    # to the explicitly associated narrower labels.
    requested = canonical(preference)
    return [display_text(preference), *[
        topic for topic, programme in TOPIC_TO_DIRECTION.items() if programme == requested
    ]]
