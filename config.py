"""
Configuration management for website-specific settings.
"""
import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class Config:
    """Manages website-specific configuration settings."""
    
    def __init__(self, config_path: str = None):
        """
        Initialize configuration.
        
        Args:
            config_path: Path to configuration JSON file
        """
        self.config_path = config_path
        self.config: Dict[str, Any] = {}
        
        if config_path:
            self.load(config_path)
    
    def load(self, config_path: str) -> bool:
        """
        Load configuration from JSON file.
        
        Args:
            config_path: Path to configuration file
            
        Returns:
            True if loaded successfully, False otherwise
        """
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                self.config = json.load(f)
            self.config_path = config_path
            logger.info(f"Loaded configuration from: {config_path}")
            return True
        except FileNotFoundError:
            logger.error(f"Configuration file not found: {config_path}")
            return False
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in configuration file: {e}")
            return False
        except Exception as e:
            logger.error(f"Error loading configuration: {e}")
            return False
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        Get configuration value.
        
        Args:
            key: Configuration key (supports dot notation, e.g., 'auth.username')
            default: Default value if key not found
            
        Returns:
            Configuration value or default
        """
        keys = key.split('.')
        value = self.config
        
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
                if value is None:
                    return default
            else:
                return default
        
        return value if value is not None else default
    
    def set(self, key: str, value: Any):
        """
        Set configuration value.
        
        Args:
            key: Configuration key (supports dot notation)
            value: Value to set
        """
        keys = key.split('.')
        config = self.config
        
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        
        config[keys[-1]] = value
    
    def get_base_url(self) -> Optional[str]:
        """Get base URL from configuration."""
        return self.get('base_url')
    
    def get_auth_config(self) -> Dict[str, Any]:
        """Get authentication configuration."""
        return self.get('auth', {})
    
    def requires_auth(self) -> bool:
        """Check if authentication is required."""
        return self.get('auth.required', False)
    
    def get_menu_selectors(self) -> Dict[str, str]:
        """Get CSS selectors for menu navigation."""
        return self.get('menu_selectors', {})
    
    def get_document_selectors(self) -> Dict[str, str]:
        """Get CSS selectors for document links."""
        return self.get('document_selectors', {})
    
    def get_output_dir(self) -> str:
        """Get output directory from configuration."""
        return self.get('output_dir', 'downloads')
    
    def get_browser_settings(self) -> Dict[str, Any]:
        """Get browser automation settings."""
        return self.get('browser', {})
    
    def get_download_patterns(self) -> list:
        """Get file extension patterns to download."""
        return self.get('download_patterns', ['.pdf', '.html', '.htm', '.jpg', '.png', '.gif', '.doc', '.docx'])
    
    def validate(self) -> bool:
        """
        Validate configuration.
        
        Returns:
            True if configuration is valid, False otherwise
        """
        if not self.config:
            logger.error("Configuration is empty")
            return False
        
        if not self.get_base_url():
            logger.error("base_url is required in configuration")
            return False
        
        if self.requires_auth():
            auth_config = self.get_auth_config()
            if not auth_config.get('login_url') and not auth_config.get('method'):
                logger.warning("Authentication required but login configuration incomplete")
        
        return True
    
    def to_dict(self) -> Dict[str, Any]:
        """Get configuration as dictionary."""
        return self.config.copy()
    
    def save(self, config_path: str = None):
        """
        Save configuration to JSON file.
        
        Args:
            config_path: Path to save configuration (uses current path if not provided)
        """
        save_path = config_path or self.config_path
        if not save_path:
            logger.error("No path specified for saving configuration")
            return
        
        try:
            with open(save_path, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved configuration to: {save_path}")
        except Exception as e:
            logger.error(f"Error saving configuration: {e}")

