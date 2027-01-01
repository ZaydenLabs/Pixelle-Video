"""Short-lived display cache only. Every operation runs its own security checks."""
import streamlit as st

from pixelle_video.services.llm_providers import compatibility
from pixelle_video.services.llm_providers.base import ProviderError
from web.i18n import tr
from web.utils.async_helpers import run_async


@st.cache_data(ttl=60, show_spinner=False)
def _status(provider, transport):
    return run_async(compatibility.inspect_cli(provider, transport))


def show_cli_status(provider, transport=None):
    try:
        status = _status(provider, transport)
    except ProviderError as exc:
        st.warning(str(exc))
        return False
    key = "settings.llm.cli_tested" if status.tested else "settings.llm.cli_unverified"
    (st.success if status.tested else st.warning)(tr(key, version=status.version))
    return True
