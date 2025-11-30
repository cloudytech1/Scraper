"""
Main web scraper for menu-based document websites.
"""
import logging
import time
import json
from datetime import datetime
from typing import Set, List, Optional, Dict, Any
from urllib.parse import urljoin, urlparse
from pathlib import Path
from functools import wraps
from concurrent.futures import ThreadPoolExecutor, as_completed

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, Browser
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.common.exceptions import TimeoutException

try:
    from tqdm import tqdm
    TQDM_AVAILABLE = True
except ImportError:
    TQDM_AVAILABLE = False

from config import Config
from auth import AuthenticationHandler
from downloader import FileDownloader
from pdf_converter import PDFConverter

logger = logging.getLogger(__name__)


def retry_on_failure(max_attempts: int = 3, delay: float = 1.0):
    """
    Decorator to retry a function on failure with exponential backoff.
    
    Args:
        max_attempts: Maximum number of retry attempts
        delay: Initial delay between retries in seconds
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt == max_attempts - 1:
                        logger.error(f"Failed after {max_attempts} attempts: {e}")
                        raise
                    wait_time = delay * (2 ** attempt)
                    logger.warning(f"Attempt {attempt + 1} failed, retrying in {wait_time}s: {e}")
                    time.sleep(wait_time)
            return None
        return wrapper
    return decorator


class WebScraper:
    """Main scraper class for extracting documents from menu-based websites."""
    
    def __init__(self, config: Config):
        """
        Initialize the web scraper.
        
        Args:
            config: Configuration object
        """
        self.config = config
        self.base_url = config.get_base_url()
        self.visited_urls: Set[str] = set()
        self.document_urls: Set[str] = set()
        self.downloaded_items: List[Dict[str, Any]] = []
        
        # Initialize components
        self.auth_handler = AuthenticationHandler()
        self.downloader = FileDownloader(config.get_output_dir())
        self.pdf_converter = PDFConverter(config.get_output_dir())
        
        # Browser instances
        self.playwright_browser: Optional[Browser] = None
        self.playwright_context = None
        self.selenium_driver = None
        
        # Determine if we need browser automation
        self.use_browser = config.get('use_browser', True)
        self.browser_type = config.get('browser_type', 'playwright')
        
        # Rate limiting settings
        self.rate_limit = config.get('rate_limit', {})
        self.delay_between_downloads = self.rate_limit.get('delay_between_downloads', 0.5)
        
        # Progress tracking file
        self.progress_file = Path(config.get_output_dir()) / 'scraper_progress.json'
    
    def _init_playwright(self):
        """Initialize Playwright browser."""
        if self.playwright_browser is None:
            self.playwright_context = sync_playwright().start()
            browser_settings = self.config.get_browser_settings()
            headless = browser_settings.get('headless', True)
            self.playwright_browser = self.playwright_context.chromium.launch(headless=headless)
    
    def _init_selenium(self):
        """Initialize Selenium WebDriver."""
        if self.selenium_driver is None:
            chrome_options = ChromeOptions()
            chrome_options.add_argument('--headless')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            self.selenium_driver = webdriver.Chrome(options=chrome_options)
    
    def _close_browsers(self):
        """Close all browser instances."""
        if self.playwright_browser:
            self.playwright_browser.close()
            self.playwright_browser = None
        if self.playwright_context:
            self.playwright_context.stop()
            self.playwright_context = None
        if self.selenium_driver:
            self.selenium_driver.quit()
            self.selenium_driver = None
    
    def authenticate(self) -> bool:
        """
        Perform authentication if required.
        
        Returns:
            True if authentication successful or not required, False otherwise
        """
        if not self.config.requires_auth():
            logger.info("No authentication required")
            return True
        
        auth_config = self.config.get_auth_config()
        method = auth_config.get('method', 'playwright')
        login_url = auth_config.get('login_url', self.base_url)
        username = auth_config.get('username')
        password = auth_config.get('password')
        
        if not username or not password:
            logger.error("Username and password required for authentication")
            return False
        
        logger.info(f"Authenticating using {method} method...")
        
        if method == 'playwright':
            username_selector = auth_config.get('username_selector', 'input[name="username"], input[name="email"], input[type="email"]')
            password_selector = auth_config.get('password_selector', 'input[name="password"], input[type="password"]')
            submit_selector = auth_config.get('submit_selector', 'button[type="submit"], input[type="submit"]')
            
            success = self.auth_handler.login_with_playwright(
                login_url, username, password,
                username_selector, password_selector, submit_selector
            )
        elif method == 'selenium':
            username_selector = auth_config.get('username_selector', 'name=username')
            password_selector = auth_config.get('password_selector', 'name=password')
            submit_selector = auth_config.get('submit_selector', 'css=button[type="submit"]')
            
            success = self.auth_handler.login_with_selenium(
                login_url, username, password,
                username_selector, password_selector, submit_selector
            )
        elif method == 'requests':
            username_field = auth_config.get('username_field', 'username')
            password_field = auth_config.get('password_field', 'password')
            additional_data = auth_config.get('additional_data', {})
            
            success = self.auth_handler.login_with_requests(
                login_url, username, password,
                username_field, password_field, additional_data
            )
        else:
            logger.error(f"Unknown authentication method: {method}")
            return False
        
        if success:
            # Update downloader session with authenticated session
            self.downloader.set_session(self.auth_handler.get_session())
        
        return success
    
    @retry_on_failure(max_attempts=3, delay=2.0)
    def _get_page_content_playwright(self, url: str) -> Optional[str]:
        """Get page content using Playwright with cookie transfer."""
        try:
            if self.playwright_browser is None:
                self._init_playwright()
            
            # Create context with cookies from authentication
            context = self.playwright_browser.new_context()
            
            # Transfer cookies from auth handler
            if self.auth_handler.cookies:
                cookies_list = [
                    {"name": k, "value": v, "url": self.base_url}
                    for k, v in self.auth_handler.cookies.items()
                ]
                context.add_cookies(cookies_list)
            
            page = context.new_page()
            page.goto(url, wait_until='networkidle', timeout=30000)
            content = page.content()
            page.close()
            context.close()
            return content
        except Exception as e:
            logger.error(f"Error getting page content with Playwright: {e}")
            raise
    
    @retry_on_failure(max_attempts=3, delay=2.0)
    def _get_page_content_selenium(self, url: str) -> Optional[str]:
        """Get page content using Selenium."""
        try:
            if self.selenium_driver is None:
                self._init_selenium()
            
            self.selenium_driver.get(url)
            WebDriverWait(self.selenium_driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            return self.selenium_driver.page_source
        except TimeoutException:
            logger.error(f"Timeout loading page: {url}")
            raise
        except Exception as e:
            logger.error(f"Error getting page content with Selenium: {e}")
            raise
    
    @retry_on_failure(max_attempts=3, delay=2.0)
    def _get_page_content_requests(self, url: str) -> Optional[str]:
        """Get page content using requests."""
        try:
            session = self.auth_handler.get_session()
            response = session.get(url, timeout=30)
            response.raise_for_status()
            return response.text
        except Exception as e:
            logger.error(f"Error getting page content with requests: {e}")
            raise
    
    def _get_page_content(self, url: str) -> Optional[str]:
        """Get page content using appropriate method."""
        if self.use_browser:
            if self.browser_type == 'playwright':
                return self._get_page_content_playwright(url)
            else:
                return self._get_page_content_selenium(url)
        else:
            return self._get_page_content_requests(url)
    
    def _extract_links(self, html_content: str, base_url: str) -> List[tuple]:
        """
        Extract links from HTML content.
        
        Args:
            html_content: HTML content as string
            base_url: Base URL for resolving relative links
            
        Returns:
            List of (url, text) tuples
        """
        links = []
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Get document selectors from config
            doc_selectors = self.config.get_document_selectors()
            link_selector = doc_selectors.get('links', 'a[href]')
            
            # Find all links
            for link in soup.select(link_selector):
                href = link.get('href')
                if not href:
                    continue
                
                # Resolve relative URLs
                full_url = urljoin(base_url, href)
                
                # Get link text
                text = link.get_text(strip=True) or href
                
                links.append((full_url, text))
            
            return links
        except Exception as e:
            logger.error(f"Error extracting links: {e}")
            return []
    
    def _is_document_url(self, url: str) -> bool:
        """
        Check if URL points to a document file.
        
        Args:
            url: URL to check
            
        Returns:
            True if URL is a document, False otherwise
        """
        parsed = urlparse(url)
        path = parsed.path.lower()
        
        # Get download patterns from config
        patterns = self.config.get_download_patterns()
        
        # Check file extension
        for pattern in patterns:
            if path.endswith(pattern.lower()):
                return True
        
        # Check if it's a direct file (no query params, has extension)
        if '.' in path.split('/')[-1] and '?' not in url:
            return True
        
        return False
    
    def _is_menu_url(self, url: str, base_url: str) -> bool:
        """
        Check if URL is likely a menu/navigation page.
        
        Args:
            url: URL to check
            base_url: Base URL of the site
            
        Returns:
            True if likely a menu page, False otherwise
        """
        # Same domain check
        parsed_url = urlparse(url)
        parsed_base = urlparse(base_url)
        
        if parsed_url.netloc != parsed_base.netloc:
            return False
        
        # Not a document URL
        if self._is_document_url(url):
            return False
        
        # Common menu indicators
        menu_indicators = ['index', 'menu', 'nav', 'list', 'category', 'section']
        path_lower = parsed_url.path.lower()
        
        return any(indicator in path_lower for indicator in menu_indicators) or \
               path_lower == '/' or \
               path_lower.endswith('/')
    
    def _crawl_menu(self, url: str, max_depth: int = 10, current_depth: int = 0):
        """
        Recursively crawl menu pages to find document links.
        
        Args:
            url: URL to crawl
            max_depth: Maximum depth to crawl
            current_depth: Current depth level
        """
        if current_depth >= max_depth:
            logger.warning(f"Maximum depth reached for: {url}")
            return
        
        if url in self.visited_urls:
            return
        
        self.visited_urls.add(url)
        logger.info(f"Crawling (depth {current_depth}): {url}")
        
        # Get page content
        html_content = self._get_page_content(url)
        if not html_content:
            return
        
        # Extract links
        links = self._extract_links(html_content, url)
        
        for link_url, link_text in links:
            # Normalize URL - remove fragments
            link_url = link_url.split('#')[0]
            
            # Remove query params only for non-document URLs
            if '?' in link_url and not self._is_document_url(link_url):
                link_url = link_url.split('?')[0]
            
            if link_url in self.visited_urls or link_url in self.document_urls:
                continue
            
            if self._is_document_url(link_url):
                # Found a document
                self.document_urls.add(link_url)
                logger.info(f"Found document: {link_url}")
            elif self._is_menu_url(link_url, self.base_url):
                # Found a menu page, crawl it
                time.sleep(self.delay_between_downloads)  # Rate limiting
                self._crawl_menu(link_url, max_depth, current_depth + 1)
        
        # Save progress after each page
        self.save_progress()
    
    @retry_on_failure(max_attempts=3, delay=2.0)
    def _download_and_convert(self, url: str) -> Optional[str]:
        """
        Download document and convert to PDF if needed.
        
        Args:
            url: URL of the document
            
        Returns:
            Path to PDF file, or None if failed
        """
        try:
            url_lower = url.lower()
            
            # Check if it's already a PDF
            if url_lower.endswith('.pdf'):
                # Download PDF directly
                filename = self.downloader.get_filename_from_url(url)
                if not filename.endswith('.pdf'):
                    filename = f"{filename}.pdf"
                file_path = self.downloader.download_file(url, filename)
                return file_path
            
            # For HTML pages, convert directly from URL (more efficient)
            if url_lower.endswith(('.html', '.htm')) or '?' not in url or not url_lower.endswith(('.pdf', '.doc', '.docx', '.jpg', '.png', '.gif')):
                # Try to convert HTML page directly to PDF
                filename = self.downloader.get_filename_from_url(url, default_name="page")
                if not filename.endswith('.pdf'):
                    # Remove existing extension and add .pdf
                    base_name = Path(filename).stem
                    filename = f"{base_name}.pdf"
                
                pdf_path = self.downloader.get_output_dir() / filename
                
                if self.pdf_converter.url_to_pdf(url, str(pdf_path)):
                    return str(pdf_path)
                else:
                    # Fallback to download then convert
                    logger.info(f"Direct conversion failed, downloading first: {url}")
            
            # For other file types, download first then convert
            file_path = self.downloader.download_file(url)
            if not file_path:
                return None
            
            # Convert to PDF
            pdf_path = self.pdf_converter.convert_file_to_pdf(file_path)
            
            # Remove original file if conversion successful
            if pdf_path and pdf_path != file_path:
                try:
                    Path(file_path).unlink()
                except (OSError, PermissionError) as e:
                    logger.warning(f"Could not delete temp file {file_path}: {e}")
            
            return pdf_path
            
        except Exception as e:
            logger.error(f"Error downloading/converting {url}: {e}")
            raise
    
    def save_progress(self):
        """Save scraping progress to JSON file."""
        try:
            progress = {
                'timestamp': datetime.now().isoformat(),
                'visited_urls': list(self.visited_urls),
                'document_urls': list(self.document_urls),
                'downloaded_files': list(self.downloader.downloaded_files)
            }
            with open(self.progress_file, 'w') as f:
                json.dump(progress, f, indent=2)
        except Exception as e:
            logger.warning(f"Failed to save progress: {e}")
    
    def load_progress(self) -> bool:
        """
        Load scraping progress from JSON file.
        
        Returns:
            True if progress loaded, False otherwise
        """
        try:
            if not self.progress_file.exists():
                return False
            
            with open(self.progress_file, 'r') as f:
                progress = json.load(f)
            
            self.visited_urls = set(progress.get('visited_urls', []))
            self.document_urls = set(progress.get('document_urls', []))
            self.downloader.downloaded_files = set(progress.get('downloaded_files', []))
            
            logger.info(f"Loaded progress: {len(self.visited_urls)} visited, "
                       f"{len(self.document_urls)} documents found, "
                       f"{len(self.downloader.downloaded_files)} already downloaded")
            return True
        except Exception as e:
            logger.warning(f"Failed to load progress: {e}")
            return False
    
    def save_manifest(self):
        """Save download manifest with metadata."""
        try:
            manifest_path = self.downloader.get_output_dir() / 'manifest.json'
            manifest = {
                'timestamp': datetime.now().isoformat(),
                'source_url': self.base_url,
                'total_documents': len(self.downloaded_items),
                'documents': self.downloaded_items
            }
            with open(manifest_path, 'w') as f:
                json.dump(manifest, f, indent=2)
            logger.info(f"Saved manifest to: {manifest_path}")
        except Exception as e:
            logger.warning(f"Failed to save manifest: {e}")
    
    def scrape(self, start_url: str = None, max_depth: int = 10, resume: bool = True) -> int:
        """
        Main scraping method.
        
        Args:
            start_url: Starting URL (uses base_url from config if not provided)
            max_depth: Maximum depth to crawl
            resume: Whether to resume from previous progress
            
        Returns:
            Number of documents downloaded
        """
        if not start_url:
            start_url = self.base_url
        
        logger.info(f"Starting scrape from: {start_url}")
        
        # Load progress if resuming
        if resume:
            self.load_progress()
        
        # Authenticate if needed
        if not self.authenticate():
            logger.error("Authentication failed, aborting")
            return 0
        
        # Crawl menu structure
        self._crawl_menu(start_url, max_depth)
        
        logger.info(f"Found {len(self.document_urls)} documents")
        
        # Get documents to download (exclude already downloaded)
        documents_to_download = self.document_urls - self.downloader.downloaded_files
        logger.info(f"Need to download {len(documents_to_download)} documents")
        
        if not documents_to_download:
            logger.info("All documents already downloaded")
            return len(self.document_urls)
        
        # Download and convert documents
        downloaded_count = 0
        max_workers = self.config.get('max_parallel_downloads', 3)
        
        if max_workers > 1:
            # Parallel downloads
            logger.info(f"Using {max_workers} parallel workers")
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {executor.submit(self._download_and_convert, url): url 
                          for url in documents_to_download}
                
                # Progress bar if available
                iterator = as_completed(futures)
                if TQDM_AVAILABLE:
                    iterator = tqdm(iterator, total=len(futures), desc="Downloading")
                
                for future in iterator:
                    url = futures[future]
                    try:
                        pdf_path = future.result()
                        if pdf_path:
                            downloaded_count += 1
                            self.downloaded_items.append({
                                'source_url': url,
                                'pdf_filename': Path(pdf_path).name,
                                'downloaded_at': datetime.now().isoformat()
                            })
                            logger.info(f"Downloaded {downloaded_count}/{len(documents_to_download)}: {url}")
                        time.sleep(self.delay_between_downloads)  # Rate limiting
                    except Exception as e:
                        logger.error(f"Failed to download {url}: {e}")
        else:
            # Sequential downloads
            iterator = documents_to_download
            if TQDM_AVAILABLE:
                iterator = tqdm(iterator, desc="Downloading")
            
            for url in iterator:
                try:
                    logger.info(f"Processing document {downloaded_count + 1}/{len(documents_to_download)}: {url}")
                    pdf_path = self._download_and_convert(url)
                    if pdf_path:
                        downloaded_count += 1
                        self.downloaded_items.append({
                            'source_url': url,
                            'pdf_filename': Path(pdf_path).name,
                            'downloaded_at': datetime.now().isoformat()
                        })
                    time.sleep(self.delay_between_downloads)  # Rate limiting
                except Exception as e:
                    logger.error(f"Failed to download {url}: {e}")
        
        logger.info(f"Successfully downloaded and converted {downloaded_count} documents")
        
        # Save final manifest
        self.save_manifest()
        
        return downloaded_count
    
    def cleanup(self):
        """Clean up resources."""
        try:
            self._close_browsers()
            self.pdf_converter.cleanup()
            self.auth_handler.cleanup()
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
    
    def __del__(self):
        """Destructor to ensure cleanup."""
        try:
            self.cleanup()
        except Exception:
            pass  # Silently fail in destructor
