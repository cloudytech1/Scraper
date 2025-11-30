"""
File downloader module for handling document downloads.
"""
import os
import re
import requests
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse
import logging

logger = logging.getLogger(__name__)


class FileDownloader:
    """Handles downloading files from URLs with proper naming and organization."""
    
    def __init__(self, output_dir: str = "downloads"):
        """
        Initialize the file downloader.
        
        Args:
            output_dir: Directory to save downloaded files (flat structure)
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
        self.downloaded_files = set()  # Track downloaded files to avoid duplicates
        
    def sanitize_filename(self, filename: str, max_length: int = 200) -> str:
        """
        Sanitize filename to be filesystem-safe.
        
        Args:
            filename: Original filename
            max_length: Maximum length for filename
            
        Returns:
            Sanitized filename
        """
        # Remove or replace invalid characters
        filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
        # Remove leading/trailing spaces and dots
        filename = filename.strip(' .')
        # Replace multiple underscores with single one
        filename = re.sub(r'_+', '_', filename)
        # Truncate if too long
        if len(filename) > max_length:
            name, ext = os.path.splitext(filename)
            filename = name[:max_length - len(ext)] + ext
        # Ensure filename is not empty
        if not filename:
            filename = "unnamed_file"
        return filename
    
    def get_filename_from_url(self, url: str, default_name: str = "document") -> str:
        """
        Extract filename from URL.
        
        Args:
            url: URL to extract filename from
            default_name: Default name if extraction fails
            
        Returns:
            Filename
        """
        parsed = urlparse(url)
        path = parsed.path
        filename = os.path.basename(path)
        
        if not filename or '.' not in filename:
            # Try to get from query parameters or use default
            filename = default_name
        
        return self.sanitize_filename(filename)
    
    def download_file(self, url: str, filename: str = None, headers: dict = None) -> Optional[str]:
        """
        Download a file from URL.
        
        Args:
            url: URL to download from
            filename: Optional custom filename (will be extracted from URL if not provided)
            headers: Optional HTTP headers
            
        Returns:
            Path to downloaded file, or None if download failed
        """
        try:
            # Get filename if not provided
            if not filename:
                filename = self.get_filename_from_url(url)
            
            # Handle filename collisions
            file_path = self.output_dir / filename
            counter = 1
            original_filename = filename
            
            while file_path.exists() and url not in self.downloaded_files:
                stem = Path(original_filename).stem
                ext = Path(original_filename).suffix
                filename = f"{stem}_{counter}{ext}"
                file_path = self.output_dir / filename
                counter += 1
            
            if url in self.downloaded_files:
                logger.info(f"File already downloaded: {filename}")
                return str(file_path)
            
            # Download the file
            logger.info(f"Downloading: {url}")
            response = self.session.get(url, headers=headers, stream=True, timeout=30)
            response.raise_for_status()
            
            # Save file
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            self.downloaded_files.add(url)
            logger.info(f"Downloaded: {filename}")
            return str(file_path)
            
        except requests.RequestException as e:
            logger.error(f"Failed to download {url}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error downloading {url}: {e}")
            return None
    
    def download_content(self, content: bytes, filename: str) -> Optional[str]:
        """
        Save content directly to file.
        
        Args:
            content: File content as bytes
            filename: Filename to save as
            
        Returns:
            Path to saved file, or None if failed
        """
        filename = self.sanitize_filename(filename)
        file_path = self.output_dir / filename
        
        try:
            with open(file_path, 'wb') as f:
                f.write(content)
            logger.info(f"Saved content to: {filename}")
            return str(file_path)
        except Exception as e:
            logger.error(f"Failed to save content to {filename}: {e}")
            return None
    
    def set_session(self, session: requests.Session):
        """
        Set a custom requests session (e.g., with authentication cookies).
        
        Args:
            session: requests.Session object
        """
        self.session = session
    
    def get_output_dir(self) -> Path:
        """Get the output directory path."""
        return self.output_dir

