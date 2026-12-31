import os
import re
import time
import httpx
import httpx2
import requests
from google import genai
from google.genai import errors as genai_errors
from PIL import Image
from io import BytesIO
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())

JINA_API_KEY = os.getenv("JINA_API_KEY")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

# Index URLs
INDEX_URLS = [
    "https://www.patreon.com/posts/frequently-asked-43097481",
    "https://www.patreon.com/posts/41551479"
]

OUTPUT_FILE = "../database/knowledge_base.txt"

# Gemini model that describes article images
VISION_MODEL = os.getenv("VISION_MODEL") or "gemini-3.1-flash-lite"

# With these codes (bad request or key, no access, unknown model) every image would
# fail the same way, so stop instead of saving a whole run without image descriptions.
FATAL_GEMINI_CODES = {400, 401, 403, 404}

def get_markdown_from_jina(url):
    """Fetches clean Markdown from a URL using Jina Reader."""
    print(f"Fetching: {url}")

    jina_url = f"https://r.jina.ai/{url}"
    
    headers = {
        "Authorization": f"Bearer {JINA_API_KEY}",
        "X-Return-Format": "markdown"
    }
    
    try:
        response = requests.get(jina_url, headers=headers, timeout=20)
        response.raise_for_status()
        return response.text
    except Exception as e:
        print(f"Error fetching {url}: {e}")
        return None

def harvest_links(index_urls):
    """
    Visits the main index pages and extracts all relevant article links.
    """
    print("\nSTARTING HARVESTER...")
    found_links = set() 

    for index_url in index_urls:
        markdown = get_markdown_from_jina(index_url)
        if not markdown:
            continue
        links = re.findall(r'\[.*?\]\((https?://.*?)\)', markdown)
        
        for link in links:
            # Only capture article links
            if "patreon.com/posts" not in link and "medium.com" not in link:
                continue
            
            if link in index_urls:
                continue
                
            found_links.add(link)

    print(f"Harvested {len(found_links)} unique article links.")
    return list(found_links)

def analyze_image_with_gemini(client, img_url):
    """Downloads image and asks Gemini to describe it. Returns None if that fails."""
    try:
        img_response = requests.get(img_url, timeout=10)
        img_response.raise_for_status()
        # Convert so that Gemini always gets a format it accepts
        img_data = Image.open(BytesIO(img_response.content)).convert("RGB")
    except (requests.RequestException, OSError, Image.DecompressionBombError) as e:
        print(f"   ! Could not download or open image {img_url}: {e}")
        return None

    prompt = (
        "Analyze this image from a fitness article. "
        "If it's a data graph, extract axes and trends. "
        "If it's an anatomy diagram, name the muscles. "
        "Keep it concise."
    )

    try:
        response = client.models.generate_content(
            model=VISION_MODEL, contents=[prompt, img_data]
        )
    except genai_errors.APIError as e:
        if e.code in FATAL_GEMINI_CODES:
            raise
        print(f"   ! Gemini could not analyze {img_url}: {e}")
        return None
    except (httpx.HTTPError, httpx2.HTTPError) as e:
        print(f"   ! Could not reach Gemini for {img_url}: {e}")
        return None

    if not response.text:
        print(f"   ! Gemini returned no description for {img_url}")
        return None
    return response.text.strip()

def process_articles(client, urls):
    """Main loop to scrape and enrich extracted links. Returns (images tried, images failed)."""
    print(f"\n STARTING SCRAPING OF {len(urls)} ARTICLES...\n")
    
    images_tried = 0
    images_failed = 0

    # Check if file exists to avoid overwriting if restart
    mode = "a" if os.path.exists(OUTPUT_FILE) else "w"

    with open(OUTPUT_FILE, mode, encoding="utf-8") as f:
        for i, url in enumerate(urls):
            print(f"[{i+1}/{len(urls)}] Processing...")
            
            content = get_markdown_from_jina(url)
            if not content: continue

            images = re.findall(r'!\[(.*?)\]\((.*?)\)', content)
            
            # Only process first 3 images per article
            for alt, img_url in images[:3]: 
                if not img_url.startswith("http"): continue
                
                print(f"   > Analyzing image...")
                images_tried += 1
                desc = analyze_image_with_gemini(client, img_url)
                time.sleep(1)
                if desc is None:
                    # Keep the original image link so the gap stays visible
                    images_failed += 1
                    continue

                replacement = f"\n> **[IMAGE ANALYSIS]** {desc}\n"
                content = content.replace(f"![{alt}]({img_url})", replacement)

            # Save to file
            entry = f"\n\n{'='*50}\nSOURCE: {url}\n{'='*50}\n\n{content}"
            f.write(entry)
            f.flush()
            
            print(f"   > Saved.")
            time.sleep(2) 

    return images_tried, images_failed

if __name__ == "__main__":
    missing = [n for n in ("JINA_API_KEY", "GOOGLE_API_KEY") if not os.getenv(n)]
    if missing:
        raise SystemExit(f"Missing environment variables: {', '.join(missing)}")

    article_links = harvest_links(INDEX_URLS)
    
    if article_links:
        gemini = genai.Client(api_key=GOOGLE_API_KEY)
        tried, failed = process_articles(gemini, article_links)
        print(f"\nDONE! Knowledge base saved to {OUTPUT_FILE}")
        if failed:
            print(f"WARNING: {failed} of {tried} images have no description. See the errors above.")
    else:
        print("No links found. Check your filter logic.")
