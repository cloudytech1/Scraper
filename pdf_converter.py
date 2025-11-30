"""
PDF conversion module for converting various content types to PDF.
"""
import os
import logging
import html
from pathlib import Path
from typing import Optional
from PIL import Image
from weasyprint import HTML
from playwright.sync_api import sync_playwright, Browser

logger = logging.getLogger(__name__)


class PDFConverter:
    """Converts HTML pages, images, and text content to PDF format."""
    
    def __init__(self, output_dir: str = "downloads"):
        """
        Initialize the PDF converter.
        
        Args:
            output_dir: Directory to save PDF files
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.browser: Optional[Browser] = None
        self.playwright_context = None
        
    def _init_browser(self):
        """Initialize Playwright browser for HTML to PDF conversion."""
        if self.browser is None:
            self.playwright_context = sync_playwright().start()
            self.browser = self.playwright_context.chromium.launch(headless=True)
    
    def _close_browser(self):
        """Close Playwright browser."""
        if self.browser:
            self.browser.close()
            self.browser = None
        if self.playwright_context:
            self.playwright_context.stop()
            self.playwright_context = None
    
    def html_to_pdf(self, html_content: str, output_path: str, url: str = None) -> bool:
        """
        Convert HTML content to PDF.
        
        Args:
            html_content: HTML content as string
            output_path: Path to save PDF file
            url: Optional base URL for resolving relative links
            
        Returns:
            True if conversion successful, False otherwise
        """
        try:
            # Try WeasyPrint first (better CSS support)
            try:
                html_obj = HTML(string=html_content, base_url=url)
                html_obj.write_pdf(output_path)
                logger.info(f"Converted HTML to PDF: {output_path}")
                return True
            except Exception as e:
                logger.warning(f"WeasyPrint conversion failed, trying Playwright: {e}")
                
                # Fallback to Playwright for better JavaScript rendering
                self._init_browser()
                page = self.browser.new_page()
                
                if url:
                    page.goto(url)
                    page.set_content(html_content)
                else:
                    page.set_content(html_content)
                
                page.pdf(path=output_path, format='A4', print_background=True)
                page.close()
                logger.info(f"Converted HTML to PDF using Playwright: {output_path}")
                return True
                
        except Exception as e:
            logger.error(f"Failed to convert HTML to PDF: {e}")
            return False
    
    def html_file_to_pdf(self, html_file_path: str, output_path: str) -> bool:
        """
        Convert HTML file to PDF.
        
        Args:
            html_file_path: Path to HTML file
            output_path: Path to save PDF file
            
        Returns:
            True if conversion successful, False otherwise
        """
        try:
            with open(html_file_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            # Get base URL from file path
            base_url = f"file://{os.path.abspath(html_file_path)}"
            return self.html_to_pdf(html_content, output_path, base_url)
        except Exception as e:
            logger.error(f"Failed to read HTML file {html_file_path}: {e}")
            return False
    
    def image_to_pdf(self, image_path: str, output_path: str) -> bool:
        """
        Convert image to PDF.
        
        Args:
            image_path: Path to image file
            output_path: Path to save PDF file
            
        Returns:
            True if conversion successful, False otherwise
        """
        try:
            img = Image.open(image_path)
            
            # Convert RGBA to RGB if necessary
            if img.mode == 'RGBA':
                rgb_img = Image.new('RGB', img.size, (255, 255, 255))
                rgb_img.paste(img, mask=img.split()[3])
                img = rgb_img
            elif img.mode != 'RGB':
                img = img.convert('RGB')
            
            # Save as PDF
            img.save(output_path, 'PDF', resolution=100.0)
            logger.info(f"Converted image to PDF: {output_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to convert image to PDF: {e}")
            return False
    
    def text_to_pdf(self, text_content: str, output_path: str, title: str = "Document") -> bool:
        """
        Convert text content to PDF.
        
        Args:
            text_content: Text content as string
            output_path: Path to save PDF file
            title: Title for the PDF document
            
        Returns:
            True if conversion successful, False otherwise
        """
        try:
            # Create simple HTML from text with proper escaping
            escaped_title = html.escape(title)
            escaped_content = html.escape(text_content)
            
            html_content = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="UTF-8">
                <title>{escaped_title}</title>
                <style>
                    body {{
                        font-family: Arial, sans-serif;
                        margin: 40px;
                        line-height: 1.6;
                    }}
                    pre {{
                        white-space: pre-wrap;
                        word-wrap: break-word;
                    }}
                </style>
            </head>
            <body>
                <h1>{escaped_title}</h1>
                <pre>{escaped_content}</pre>
            </body>
            </html>
            """
            
            return self.html_to_pdf(html_content, output_path)
        except Exception as e:
            logger.error(f"Failed to convert text to PDF: {e}")
            return False
    
    def url_to_pdf(self, url: str, output_path: str) -> bool:
        """
        Convert a web page URL directly to PDF.
        
        Args:
            url: URL of the web page
            output_path: Path to save PDF file
            
        Returns:
            True if conversion successful, False otherwise
        """
        try:
            self._init_browser()
            page = self.browser.new_page()
            page.goto(url, wait_until='networkidle')
            page.pdf(path=output_path, format='A4', print_background=True)
            page.close()
            logger.info(f"Converted URL to PDF: {output_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to convert URL to PDF: {e}")
            return False
    
    def convert_file_to_pdf(self, file_path: str, output_path: str = None) -> Optional[str]:
        """
        Convert any supported file to PDF.
        
        Args:
            file_path: Path to input file
            output_path: Optional output path (defaults to same name with .pdf extension)
            
        Returns:
            Path to converted PDF file, or None if conversion failed
        """
        file_path = Path(file_path)
        
        if not file_path.exists():
            logger.error(f"File not found: {file_path}")
            return None
        
        # Determine output path
        if output_path is None:
            output_path = self.output_dir / f"{file_path.stem}.pdf"
        else:
            output_path = Path(output_path)
        
        # Get file extension
        ext = file_path.suffix.lower()
        
        try:
            if ext == '.pdf':
                # Already a PDF, just copy it
                import shutil
                shutil.copy2(file_path, output_path)
                logger.info(f"Copied PDF: {output_path}")
                return str(output_path)
            elif ext in ['.html', '.htm']:
                # HTML file
                if self.html_file_to_pdf(str(file_path), str(output_path)):
                    return str(output_path)
            elif ext in ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp']:
                # Image file
                if self.image_to_pdf(str(file_path), str(output_path)):
                    return str(output_path)
            elif ext in ['.txt', '.md']:
                # Text file
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                if self.text_to_pdf(content, str(output_path), title=file_path.stem):
                    return str(output_path)
            else:
                logger.warning(f"Unsupported file type for conversion: {ext}")
                return None
        except Exception as e:
            logger.error(f"Error converting file {file_path}: {e}")
            return None
        
        return None
    
    def cleanup(self):
        """Clean up resources (close browser, etc.)."""
        self._close_browser()
    
    def __del__(self):
        """Destructor to ensure browser is closed."""
        try:
            self.cleanup()
        except Exception:
            pass  # Silently fail in destructor

