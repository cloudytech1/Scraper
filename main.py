"""
Main CLI entry point for the web document scraper.
"""
import logging
import sys
import click
from pathlib import Path

from config import Config
from scraper import WebScraper

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraper.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


@click.command()
@click.option('--config', '-c', required=True, type=click.Path(exists=True),
              help='Path to configuration JSON file')
@click.option('--start-url', '-u', type=str, default=None,
              help='Starting URL (overrides config base_url)')
@click.option('--max-depth', '-d', type=int, default=10,
              help='Maximum crawl depth (default: 10)')
@click.option('--output-dir', '-o', type=str, default=None,
              help='Output directory (overrides config)')
@click.option('--no-resume', is_flag=True,
              help='Start fresh instead of resuming from previous progress')
@click.option('--verbose', '-v', is_flag=True,
              help='Enable verbose logging')
def main(config, start_url, max_depth, output_dir, no_resume, verbose):
    """
    Web Document Scraper - Download documents from menu-based websites and convert to PDF.
    
    Example:
        python main.py --config configs/example.json
    """
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    logger.info("=" * 60)
    logger.info("Web Document Scraper")
    logger.info("=" * 60)
    
    # Load configuration
    logger.info(f"Loading configuration from: {config}")
    config_obj = Config(config)
    
    if not config_obj.validate():
        logger.error("Configuration validation failed")
        sys.exit(1)
    
    # Override output directory if specified
    if output_dir:
        config_obj.set('output_dir', output_dir)
        logger.info(f"Using output directory: {output_dir}")
    
    # Create scraper
    try:
        scraper = WebScraper(config_obj)
        
        # Run scraper
        downloaded_count = scraper.scrape(
            start_url=start_url, 
            max_depth=max_depth, 
            resume=not no_resume
        )
        
        if downloaded_count > 0:
            logger.info(f"Successfully processed {downloaded_count} documents")
            logger.info(f"PDFs saved to: {config_obj.get_output_dir()}")
        else:
            logger.warning("No documents were downloaded")
        
        # Cleanup
        scraper.cleanup()
        
    except KeyboardInterrupt:
        logger.info("\nScraping interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Error during scraping: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()

