"""Exercise the embedded authentication route without a Streamlit server."""
import importlib
import sys
import unittest
from unittest.mock import MagicMock, patch


class EmbeddedTests(unittest.TestCase):
    def run_view(self, supplied, secrets, env=None):
        st=MagicMock()
        st.secrets=secrets
        st.text_input.return_value=supplied
        st.radio.return_value="歷史作品"
        with patch.dict(sys.modules,{"streamlit":st}),patch.dict("os.environ",env or {},clear=True):
            sys.modules.pop("agent_dashboard",None)
            try:
                module=importlib.import_module("agent_dashboard")
                with patch.object(module,"inventory",return_value={"runs":[],"packages":[],"outputs":[],"errors":[]}) as inv:
                    module.render_dashboard(embedded=True,existing_registry=object())
                    return st,inv.called
            finally:
                sys.modules.pop("agent_dashboard",None)

    def test_existing_password_unlocks_without_new_flag(self):
        st,read=self.run_view("test-password",{"NEW_NEIGHBOR_ADMIN_PASSWORD":"test-password","OPENAI_API_KEY":"fixture"})
        self.assertTrue(read)
        st.set_page_config.assert_not_called()

    def test_wrong_or_missing_password_never_reads_local_records(self):
        for supplied,secrets in [("wrong",{"NEW_NEIGHBOR_ADMIN_PASSWORD":"test-password"}),("",{})]:
            _,read=self.run_view(supplied,secrets)
            self.assertFalse(read)

    def test_explicit_disable(self):
        _,read=self.run_view("test-password",{"NEW_NEIGHBOR_ADMIN_PASSWORD":"test-password"},
                             {"NEW_NEIGHBOR_ENABLE_LIVE_DASHBOARD":"0"})
        self.assertFalse(read)


if __name__=="__main__":
    unittest.main()
