from types import SimpleNamespace

from app.services.ai_prompt import build_refinement_prompt


def test_refinement_prompt_contains_only_active_assignments_and_constraints() -> None:
    active = SimpleNamespace(name="Exterior Paint", category="exterior_paint", active=True)
    inactive = SimpleNamespace(name="Old Finish", category="texture_finish", active=False)
    regions = [
        SimpleNamespace(name="Front wall", region_type="exterior_wall", material_assignments=[SimpleNamespace(material=active)]),
        SimpleNamespace(name="Window", region_type="window", material_assignments=[SimpleNamespace(material=inactive)]),
    ]

    prompt = build_refinement_prompt(regions, "Keep the evening lighting.")

    assert "Front wall (exterior_wall): apply Exterior Paint" in prompt
    assert "Old Finish" not in prompt
    assert "preserve the exact building geometry" in prompt.lower()
    assert "Keep the evening lighting." in prompt
