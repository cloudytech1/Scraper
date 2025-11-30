"""
Authentication handler for login forms and session management.
"""
import logging
import requests
from typing import Optional, Dict, Any
from playwright.sync_api import sync_playwright, Browser, Page
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.common.exceptions import TimeoutException, NoSuchElementException

logger = logging.getLogger(__name__)


class AuthenticationHandler:
    """Handles authentication for websites requiring login."""
    
    def __init__(self):
        """Initialize the authentication handler."""
        self.session = requests.Session()
        self.cookies = {}
        self.playwright_browser: Optional[Browser] = None
        self.playwright_context = None
        
    def _init_playwright(self):
        """Initialize Playwright browser."""
        if self.playwright_browser is None:
            self.playwright_context = sync_playwright().start()
            self.playwright_browser = self.playwright_context.chromium.launch(headless=True)
    
    def _close_playwright(self):
        """Close Playwright browser."""
        if self.playwright_browser:
            self.playwright_browser.close()
            self.playwright_browser = None
        if self.playwright_context:
            self.playwright_context.stop()
            self.playwright_context = None
    
    def login_with_playwright(self, login_url: str, username: str, password: str,
                             username_selector: str = 'input[name="username"], input[name="email"], input[type="email"]',
                             password_selector: str = 'input[name="password"], input[type="password"]',
                             submit_selector: str = 'button[type="submit"], input[type="submit"]',
                             wait_after_login: int = 2) -> bool:
        """
        Login using Playwright (for JavaScript-heavy sites).
        
        Args:
            login_url: URL of the login page
            username: Username or email
            password: Password
            username_selector: CSS selector for username field
            password_selector: CSS selector for password field
            submit_selector: CSS selector for submit button
            wait_after_login: Seconds to wait after login
            
        Returns:
            True if login successful, False otherwise
        """
        try:
            self._init_playwright()
            page = self.playwright_browser.new_page()
            
            logger.info(f"Navigating to login page: {login_url}")
            page.goto(login_url, wait_until='networkidle')
            
            # Fill in username
            try:
                username_field = page.wait_for_selector(username_selector, timeout=5000)
                username_field.fill(username)
                logger.info("Filled username field")
            except Exception as e:
                logger.error(f"Could not find username field: {e}")
                page.close()
                return False
            
            # Fill in password
            try:
                password_field = page.wait_for_selector(password_selector, timeout=5000)
                password_field.fill(password)
                logger.info("Filled password field")
            except Exception as e:
                logger.error(f"Could not find password field: {e}")
                page.close()
                return False
            
            # Submit form
            try:
                submit_button = page.wait_for_selector(submit_selector, timeout=5000)
                submit_button.click()
                logger.info("Clicked submit button")
            except Exception as e:
                logger.error(f"Could not find submit button: {e}")
                page.close()
                return False
            
            # Wait for navigation/redirect
            page.wait_for_timeout(wait_after_login * 1000)
            
            # Get cookies
            cookies = page.context.cookies()
            for cookie in cookies:
                self.cookies[cookie['name']] = cookie['value']
                self.session.cookies.set(cookie['name'], cookie['value'])
            
            logger.info("Login successful, cookies saved")
            page.close()
            return True
            
        except Exception as e:
            logger.error(f"Login failed: {e}")
            return False
    
    def login_with_selenium(self, login_url: str, username: str, password: str,
                           username_selector: str = 'name',
                           password_selector: str = 'name',
                           submit_selector: str = 'css',
                           wait_after_login: int = 2) -> bool:
        """
        Login using Selenium (alternative method).
        
        Args:
            login_url: URL of the login page
            username: Username or email
            password: Password
            username_selector: Selector type and value (e.g., 'name=username')
            password_selector: Selector type and value (e.g., 'name=password')
            submit_selector: Selector type and value (e.g., 'css=button[type="submit"]')
            wait_after_login: Seconds to wait after login
            
        Returns:
            True if login successful, False otherwise
        """
        driver = None
        try:
            # Setup Chrome options
            chrome_options = ChromeOptions()
            chrome_options.add_argument('--headless')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            
            driver = webdriver.Chrome(options=chrome_options)
            logger.info(f"Navigating to login page: {login_url}")
            driver.get(login_url)
            
            # Parse selectors
            def parse_selector(selector_str):
                if '=' in selector_str:
                    method, value = selector_str.split('=', 1)
                    return method.strip(), value.strip()
                return 'name', selector_str
            
            # Fill username
            method, value = parse_selector(username_selector)
            if method == 'name':
                username_field = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.NAME, value))
                )
            elif method == 'id':
                username_field = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.ID, value))
                )
            elif method == 'css':
                username_field = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, value))
                )
            else:
                username_field = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.NAME, value))
                )
            
            username_field.send_keys(username)
            logger.info("Filled username field")
            
            # Fill password
            method, value = parse_selector(password_selector)
            if method == 'name':
                password_field = driver.find_element(By.NAME, value)
            elif method == 'id':
                password_field = driver.find_element(By.ID, value)
            elif method == 'css':
                password_field = driver.find_element(By.CSS_SELECTOR, value)
            else:
                password_field = driver.find_element(By.NAME, value)
            
            password_field.send_keys(password)
            logger.info("Filled password field")
            
            # Submit
            method, value = parse_selector(submit_selector)
            if method == 'name':
                submit_button = driver.find_element(By.NAME, value)
            elif method == 'id':
                submit_button = driver.find_element(By.ID, value)
            elif method == 'css':
                submit_button = driver.find_element(By.CSS_SELECTOR, value)
            else:
                submit_button = driver.find_element(By.CSS_SELECTOR, 'button[type="submit"]')
            
            submit_button.click()
            logger.info("Clicked submit button")
            
            # Wait
            import time
            time.sleep(wait_after_login)
            
            # Get cookies
            selenium_cookies = driver.get_cookies()
            for cookie in selenium_cookies:
                self.cookies[cookie['name']] = cookie['value']
                self.session.cookies.set(cookie['name'], cookie['value'])
            
            logger.info("Login successful, cookies saved")
            return True
            
        except (TimeoutException, NoSuchElementException) as e:
            logger.error(f"Login failed - element not found: {e}")
            return False
        except Exception as e:
            logger.error(f"Login failed: {e}")
            return False
        finally:
            if driver:
                driver.quit()
    
    def login_with_requests(self, login_url: str, username: str, password: str,
                           username_field: str = 'username',
                           password_field: str = 'password',
                           additional_data: Dict[str, Any] = None) -> bool:
        """
        Login using requests (for simple form submissions).
        
        Args:
            login_url: URL of the login endpoint
            username: Username or email
            password: Password
            username_field: Name of username form field
            password_field: Name of password form field
            additional_data: Additional form data to submit
            
        Returns:
            True if login successful, False otherwise
        """
        try:
            data = {
                username_field: username,
                password_field: password
            }
            
            if additional_data:
                data.update(additional_data)
            
            logger.info(f"Submitting login form to: {login_url}")
            response = self.session.post(login_url, data=data, allow_redirects=True)
            
            # Check if login was successful (you may need to customize this)
            if response.status_code == 200 or response.status_code == 302:
                # Save cookies
                for cookie in self.session.cookies:
                    self.cookies[cookie.name] = cookie.value
                
                logger.info("Login successful")
                return True
            else:
                logger.error(f"Login failed with status code: {response.status_code}")
                return False
                
        except Exception as e:
            logger.error(f"Login failed: {e}")
            return False
    
    def set_cookies(self, cookies: Dict[str, str]):
        """
        Manually set cookies.
        
        Args:
            cookies: Dictionary of cookie name-value pairs
        """
        self.cookies.update(cookies)
        for name, value in cookies.items():
            self.session.cookies.set(name, value)
        logger.info(f"Set {len(cookies)} cookies")
    
    def get_session(self) -> requests.Session:
        """Get the authenticated session."""
        return self.session
    
    def get_cookies(self) -> Dict[str, str]:
        """Get current cookies."""
        return self.cookies.copy()
    
    def cleanup(self):
        """Clean up resources."""
        self._close_playwright()
    
    def __del__(self):
        """Destructor to ensure resources are cleaned up."""
        try:
            self.cleanup()
        except Exception:
            pass  # Silently fail in destructor

