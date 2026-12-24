from __future__ import annotations

import re
from typing import Tuple


def get_app_names(version_data: dict, override_app: str | None = None, override_company: str | None = None) -> Tuple[str, str]:
    """Return sanitized (app_name, company_name) with overrides."""
    app_name = override_app or version_data.get("product") or "AndroidApp"
    company_name = override_company or version_data.get("company") or "Your Company"
    app_name = re.sub(r"[^A-Za-z0-9_.-]", "_", app_name)
    company_name = re.sub(r"[^A-Za-z0-9_.-]", "_", company_name)
    return app_name, company_name
