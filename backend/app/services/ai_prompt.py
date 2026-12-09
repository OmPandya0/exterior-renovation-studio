from collections.abc import Iterable


BASE_REFINEMENT_PROMPT = (
    "Create a realistic renovation preview of the supplied house photograph. "
    "The first image is the original photograph and is authoritative for geometry, "
    "perspective, openings, structure, lighting and surrounding objects. The second "
    "image is a deterministic material overlay and is only a placement and colour guide. "
    "Preserve the exact building geometry and camera viewpoint. Modify only the saved "
    "surfaces that have an assigned material. Do not add, remove, move, resize or invent "
    "architectural elements. Leave unassigned regions, windows, doors, landscaping and "
    "the surrounding scene unchanged. Make the assigned materials look physically plausible "
    "with natural texture, seams, reflections and lighting."
)


def build_refinement_prompt(regions: Iterable[object], extra_instructions: str = "") -> str:
    assignments: list[str] = []
    for region in regions:
        for assignment in getattr(region, "material_assignments", []):
            material = getattr(assignment, "material", None)
            if material is None or not getattr(material, "active", True):
                continue
            assignments.append(
                f"- {region.name} ({region.region_type}): apply {material.name} "
                f"({material.category}) only inside this saved region."
            )
    lines = [BASE_REFINEMENT_PROMPT]
    lines.append("Saved material assignments:")
    lines.extend(assignments or ["- There are no active material assignments; do not alter the image."])
    if extra_instructions.strip():
        lines.append("Additional user instructions (follow only when consistent with the constraints above):")
        lines.append(extra_instructions.strip())
    return "\n".join(lines)
