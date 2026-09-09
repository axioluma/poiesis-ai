"""
Unit tests for Poiesis configuration and settings validation.
"""
import pytest
from pydantic import ValidationError
from poiesis.config import Settings, PrivacyMode, LLMProvider
    
    
def test_default_settings():
        """Verify default settings initialize cleanly with expected fallback values."""
        s = Settings(_env_file=None)
        assert s.PRIVACY_MODE == PrivacyMode.BALANCED
        assert s.ACTIVE_MANAGER_SKIN == "kairo"
        assert s.ACTIVE_ORGANIZER_SKIN == "kooki"
        assert s.USER_TIMEZONE == "Asia/Kolkata"
        assert s.LLM_PROVIDER == LLMProvider.CLOUDFLARE
    
    
def test_invalid_privacy_mode():
        """Verify that an invalid privacy mode raises a validation error on startup."""
        with pytest.raises(ValidationError):
            Settings(PRIVACY_MODE="ultra_private", _env_file=None)
    
    
def test_secret_masking():
        """Verify that sensitive API tokens are masked and not printed as plain text."""
        s = Settings(DEEPGRAM_API_KEY="super_secret_key_123", _env_file=None)
        assert s.DEEPGRAM_API_KEY is not None
        # Printing or str(SecretStr) should mask the key
        assert str(s.DEEPGRAM_API_KEY) == "**********"
        # The raw value is only accessible via get_secret_value()
        assert s.DEEPGRAM_API_KEY.get_secret_value() == "super_secret_key_123"
    
    
def test_ensure_directories(tmp_path):
        """Verify that ensure_directories creates the required parent directories."""
        sqlite_file = tmp_path / "subdir" / "test.db"
        chroma_dir = tmp_path / "chroma_dir"
        
        s = Settings(
            SQLITE_PATH=sqlite_file,
            CHROMA_PATH=chroma_dir,
            _env_file=None,
        )
        s.ensure_directories()
        
        assert sqlite_file.parent.exists()
        assert chroma_dir.exists()