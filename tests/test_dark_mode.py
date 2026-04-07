"""Tests for dark mode implementation in index.html.

Validates Requirements 13.1, 13.2, 13.3, 13.4.
"""

import re
from pathlib import Path

import pytest

HTML_PATH = Path("olt_perf_tester/web/static/index.html")


@pytest.fixture
def html_content():
    return HTML_PATH.read_text(encoding="utf-8")


class TestDarkModeCSS:
    """Req 13.2: CSS custom properties for dark palette."""

    def test_dark_root_selector_exists(self, html_content):
        assert ":root.dark" in html_content

    def test_dark_overrides_core_variables(self, html_content):
        """All core CSS variables must be overridden in :root.dark."""
        required_vars = ["--bg", "--card", "--border", "--text", "--text-muted"]
        # Extract the :root.dark block
        match = re.search(r":root\.dark\s*\{([^}]+)\}", html_content)
        assert match, ":root.dark block not found"
        dark_block = match.group(1)
        for var in required_vars:
            assert var in dark_block, f"{var} not overridden in dark mode"

    def test_dark_form_inputs_styled(self, html_content):
        """Form inputs must have dark background in dark mode."""
        assert ":root.dark .form-group input" in html_content

    def test_transition_under_100ms(self, html_content):
        """Req 13.2: Transition must be under 100ms."""
        # Find transition on body
        transitions = re.findall(r"transition:\s*background-color\s+([\d.]+)s", html_content)
        assert len(transitions) > 0, "No background-color transition found"
        for t in transitions:
            assert float(t) < 0.1, f"Transition {t}s exceeds 100ms"


class TestDarkModeToggle:
    """Req 13.1: Toggle button in sidebar."""

    def test_toggle_button_exists(self, html_content):
        assert "toggleDarkMode" in html_content

    def test_toggle_in_sidebar(self, html_content):
        """Toggle must be inside sidebar-footer."""
        sidebar_footer_match = re.search(
            r'class="sidebar-footer".*?</div>\s*</aside>',
            html_content,
            re.DOTALL,
        )
        assert sidebar_footer_match, "sidebar-footer not found"
        footer_html = sidebar_footer_match.group(0)
        assert "toggleDarkMode" in footer_html

    def test_toggle_shows_icon(self, html_content):
        """Toggle shows sun/moon icon based on state."""
        assert "☀️" in html_content
        assert "🌙" in html_content


class TestDarkModePersistence:
    """Req 13.3, 13.4: localStorage persistence and restore."""

    def test_saves_to_localstorage(self, html_content):
        assert "localStorage.setItem('darkMode'" in html_content

    def test_reads_from_localstorage(self, html_content):
        assert "localStorage.getItem('darkMode')" in html_content

    def test_restores_on_load(self, html_content):
        """applyDarkMode must be called during setup (not just on toggle)."""
        # The pattern: applyDarkMode is called outside of toggleDarkMode
        # Find the setup section and verify applyDarkMode is called after definition
        setup_match = re.search(
            r"function applyDarkMode.*?// --- Navigation ---",
            html_content,
            re.DOTALL,
        )
        assert setup_match, "applyDarkMode section not found"
        section = setup_match.group(0)
        # Must have a standalone call to applyDarkMode (not inside toggleDarkMode)
        assert "// Restore dark mode preference on load" in section
        assert "applyDarkMode(darkMode.value)" in section

    def test_toggle_function_persists(self, html_content):
        """toggleDarkMode must save to localStorage."""
        toggle_match = re.search(
            r"function toggleDarkMode\(\).*?\}",
            html_content,
            re.DOTALL,
        )
        assert toggle_match, "toggleDarkMode function not found"
        body = toggle_match.group(0)
        assert "localStorage.setItem" in body


class TestDarkModeVueIntegration:
    """Dark mode state exposed in Vue return."""

    def test_darkmode_in_return(self, html_content):
        assert "darkMode, toggleDarkMode" in html_content
