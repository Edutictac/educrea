"""Compose must pass every included AI setting of .env.example, with the same default as the API."""
import re
from pathlib import Path

import pytest

from educrea_api.config import Settings

ROOT = Path(__file__).resolve().parents[3]
COMPOSE = (ROOT / "infra/compose.yaml").read_text()
DOCUMENTED = re.findall(r"^(EDUCREA_FREE_AI_\w+)=", (ROOT / ".env.example").read_text(), re.MULTILINE)


@pytest.mark.parametrize("name", DOCUMENTED)
def test_every_documented_included_ai_setting_reaches_the_api(name):
    assert f"{name}: ${{{name}:-" in COMPOSE


@pytest.mark.parametrize("field", ["free_ai_max_input_tokens", "free_ai_max_context_tokens", "free_ai_max_output_tokens",
                                   "free_ai_request_timeout_seconds", "free_ai_reservation_ttl_seconds", "free_ai_proofread"])
def test_compose_and_the_api_share_the_same_defaults(field):
    name = f"EDUCREA_{field.upper()}"
    default = re.search(rf"\$\{{{name}:-(\w+)\}}", COMPOSE).group(1)
    assert default == str(Settings.model_fields[field].default).lower()
