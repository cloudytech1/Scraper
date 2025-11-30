# Web Document Scraper Tool

A general-purpose web scraper that downloads documents from menu-based websites and converts all content to PDF format for offline access.

## Features

- **Multiple Navigation Methods**: Supports both static HTML and JavaScript-based dynamic menus
- **Universal PDF Conversion**: Handles multiple document types (PDFs, HTML pages, images, text)
- **Authentication Support**: Optional login via forms or cookies
- **Resume Capability**: Automatically saves progress and can resume interrupted scraping
- **Parallel Downloads**: Configurable concurrent downloads for faster scraping
- **Rate Limiting**: Polite scraping with configurable delays
- **Progress Tracking**: Visual progress bars (requires tqdm)
- **Retry Logic**: Automatic retry with exponential backoff for failed requests
- **Metadata Preservation**: Generates manifest file with download metadata
- **Flat Directory Output**: All files saved as PDFs in a single directory

## Installation

1. Install Python 3.8 or higher
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Install Playwright browsers:
   ```bash
   playwright install chromium
   ```

## Usage

### Basic Usage

```bash
python main.py --config configs/example.json
```

### Advanced Options

```bash
# Start from a specific URL
python main.py --config configs/mysite.json --start-url https://example.com/docs/section1

# Limit crawl depth
python main.py --config configs/mysite.json --max-depth 5

# Custom output directory
python main.py --config configs/mysite.json --output-dir /path/to/output

# Start fresh (don't resume)
python main.py --config configs/mysite.json --no-resume

# Verbose logging
python main.py --config configs/mysite.json --verbose
```

## Configuration

Website-specific configurations are stored in JSON files in the `configs/` directory. Each configuration includes:

### Required Fields

- `base_url`: The starting URL for scraping

### Optional Fields

- `output_dir`: Directory to save PDFs (default: "downloads")
- `use_browser`: Use browser automation vs. requests (default: true)
- `browser_type`: "playwright" or "selenium" (default: "playwright")
- `max_parallel_downloads`: Number of concurrent downloads (default: 3)
- `rate_limit`: Rate limiting settings
  - `delay_between_downloads`: Delay in seconds (default: 0.5)

### Authentication Configuration

```json
"auth": {
  "required": true,
  "method": "playwright",
  "login_url": "https://example.com/login",
  "username": "your_username",
  "password": "your_password",
  "username_selector": "input[name='username']",
  "password_selector": "input[name='password']",
  "submit_selector": "button[type='submit']"
}
```

### Selector Configuration

```json
"document_selectors": {
  "links": "a[href]",
  "documents": "a[href*='.pdf']"
},
"download_patterns": [".pdf", ".html", ".jpg", ".png"]
```

## Security Best Practices

⚠️ **Important Security Notes:**

- **Never commit credentials to version control**
- Store usernames/passwords in environment variables, not config files
- Add actual config files to `.gitignore` (only `example.json` should be committed)
- Consider using system keyring or password managers for credential storage
- Use `.env` files with `python-dotenv` for sensitive configuration

### Using Environment Variables

```python
import os
from dotenv import load_dotenv

load_dotenv()

config['auth']['username'] = os.getenv('SCRAPER_USERNAME')
config['auth']['password'] = os.getenv('SCRAPER_PASSWORD')
```

## Output

All scraped documents are saved to the output directory with the following structure:

```
downloads/
├── document1.pdf
├── document2.pdf
├── manifest.json           # Metadata about all downloads
└── scraper_progress.json   # Progress tracking (for resume)
```

### Manifest File

The `manifest.json` file contains:
- Timestamp of scraping session
- Source URL
- List of all downloaded documents with:
  - Original source URL
  - PDF filename
  - Download timestamp

## Resume Capability

The scraper automatically saves progress after each page crawled. If interrupted:

1. Run the same command again - it will resume automatically
2. Use `--no-resume` flag to start fresh

## Performance Tips

1. **Adjust parallel downloads**: Increase `max_parallel_downloads` for faster scraping (but be respectful to servers)
2. **Tune rate limiting**: Adjust `delay_between_downloads` based on server tolerance
3. **Use requests mode**: Set `use_browser: false` for static sites (faster)
4. **Limit depth**: Use `--max-depth` to avoid deep recursion

## Troubleshooting

### Common Issues

**WeasyPrint installation errors:**
- Install system dependencies: `sudo apt-get install libpango-1.0-0 libpangoft2-1.0-0` (Linux)
- On Mac: `brew install pango`

**Playwright browser not found:**
- Run `playwright install chromium`

**Authentication fails:**
- Check selectors in browser DevTools
- Try different auth methods (playwright/selenium/requests)
- Enable verbose logging with `--verbose`

**Rate limited by server:**
- Increase `delay_between_downloads`
- Reduce `max_parallel_downloads`

## License

This tool is for educational and personal use. Always respect website terms of service and robots.txt files.

