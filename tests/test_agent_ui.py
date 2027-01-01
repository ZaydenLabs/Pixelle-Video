import tempfile
import unittest
from pathlib import Path
from pixelle_video.services.llm_providers.compatibility import Compatibility
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from pixelle_video.config import config_manager
from pixelle_video.config.schema import PixelleVideoConfig


class TestSettings(unittest.TestCase):
    def test_home_with_codex(self):
        with patch.object(config_manager, "config", PixelleVideoConfig(llm={"provider": "codex"})), patch(
            "pixelle_video.services.llm_providers.codex.run_cli"
        ) as cli:
            self.enterContext(patch("web.components.cli_status._status", return_value=Compatibility("1.2.3", False)))
            app = AppTest.from_string("""
from unittest.mock import patch
import streamlit as st
import runpy
from pathlib import Path
original = st.get_option
with patch.object(st, "get_option", lambda k: "127.0.0.1" if k == "server.address" else original(k)):
    runpy.run_path(str(next(Path("web/pages").glob("*Home.py"))), run_name="__main__")
""")
            app.run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="llm_provider").value, "codex")
            cli.assert_not_called()

    def test_switch_save_reload(self):
        with tempfile.TemporaryDirectory() as folder, (
            patch.object(config_manager, "config_path", Path(folder) / "config.yaml")
        ), patch.object(config_manager, "config", PixelleVideoConfig()), patch(
            "pixelle_video.services.llm_providers.codex.run_cli"
        ) as cli:
            self.enterContext(patch("web.components.cli_status._status", return_value=Compatibility("1.2.3", False)))
            app = AppTest.from_string("""
from unittest.mock import patch
import streamlit as st
from web.components.settings import render_advanced_settings
original = st.get_option
with patch.object(st, "get_option", lambda k: "127.0.0.1" if k == "server.address" else original(k)):
    render_advanced_settings()
""")
            app.run(timeout=20)
            self.assertFalse(app.exception)
            app.selectbox(key="llm_provider").select("codex").run()
            self.assertFalse(app.exception)
            self.assertTrue(any("1.2.3" in warning.value for warning in app.warning))
            self.assertFalse(any((i.key or "").startswith("llm_api_key") for i in app.text_input))
            app.button(key="save_config_btn").click().run()
            self.assertFalse(app.exception)
            config_manager.reload()
            self.assertEqual(config_manager.config.llm.provider, "codex")
            self.assertFalse(config_manager.config.llm.api_key)
            cli.assert_not_called()
