"""CLI for capturing notes, URLs, and files into raw/ with timestamp + UUID."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx

import config
from models import Capture

# ISO8601 compact format: YYYYMMDDTHHmmssZ
def iso8601_compact() -> str:
    """Return current datetime in compact ISO8601 format."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def uuid_short() -> str:
    """Return first 8 chars of a UUID."""
    return str(uuid4())[:8]


def slugify(text: str, max_len: int = 40) -> str:
    """Simple slug: lowercase, replace spaces/underscores with hyphens, keep alphanumeric."""
    slug = text.lower().strip()
    slug = "".join(c if c.isalnum() else "-" for c in slug)
    slug = "-".join(p for p in slug.split("-") if p)  # remove empty parts
    return slug[:max_len]


def fetch_url_metadata(url: str, timeout: float = 3.0) -> dict[str, str | None]:
    """
    Best-effort fetch of title and snippet from URL.
    Returns {title, snippet, url}. If fetch fails, returns only url.
    Never raises; captures succeed even if metadata fetch fails.
    """
    result = {"url": url, "title": None, "snippet": None}
    try:
        response = httpx.get(url, follow_redirects=True, timeout=timeout)
        response.raise_for_status()
        html = response.text
        
        # Simple title extraction
        if "<title>" in html:
            start = html.find("<title>") + 7
            end = html.find("</title>", start)
            if end > start:
                result["title"] = html[start:end].strip()[:200]
        
        # Simple meta description extraction
        if 'meta name="description"' in html or 'property="og:description"' in html:
            # Look for og:description first (more reliable)
            if 'property="og:description"' in html:
                idx = html.find('property="og:description"')
                snippet_start = html.find('content="', idx)
                if snippet_start > idx:
                    snippet_start += 9
                    snippet_end = html.find('"', snippet_start)
                    if snippet_end > snippet_start:
                        result["snippet"] = html[snippet_start:snippet_end].strip()[:300]
            # Fall back to regular meta description
            elif result["snippet"] is None:
                idx = html.find('meta name="description"')
                snippet_start = html.find('content="', idx)
                if snippet_start > idx:
                    snippet_start += 9
                    snippet_end = html.find('"', snippet_start)
                    if snippet_end > snippet_start:
                        result["snippet"] = html[snippet_start:snippet_end].strip()[:300]
    except Exception as e:
        print(f"  ⚠ Warning: could not fetch metadata from {url}: {e}", file=sys.stderr)
    return result


def extract_text_from_file(path: Path) -> str:
    """Extract text from common file types. Returns empty string if extraction fails."""
    try:
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
                reader = PdfReader(path)
                text_parts = []
                for page in reader.pages[:10]:  # First 10 pages max
                    text = page.extract_text()
                    if text:
                        text_parts.append(text)
                return "\n\n".join(text_parts)
            except Exception as e:
                print(f"  ⚠ Warning: PDF extraction failed: {e}", file=sys.stderr)
                return ""
        elif suffix in (".txt", ".md"):
            try:
                return path.read_text(encoding="utf-8", errors="replace")
            except Exception as e:
                print(f"  ⚠ Warning: text extraction failed: {e}", file=sys.stderr)
                return ""
    except Exception:
        pass
    return ""


def capture_note(text: str) -> Path:
    """Capture a free-form note into raw/."""
    capture_id = uuid4()
    now = datetime.now(timezone.utc)
    
    # Filename: {ISO8601_compact}_{uuid8}.md
    filename = f"{iso8601_compact()}_{uuid_short()}.md"
    filepath = config.RAW_DIR / filename
    
    capture = Capture(
        id=capture_id,
        captured_at=now,
        type="note",
        body=text,
        source="cli",
    )
    
    capture.write(filepath)
    return filepath


def capture_url(url: str) -> Path:
    """Capture a URL into raw/."""
    capture_id = uuid4()
    now = datetime.now(timezone.utc)
    
    # Fetch metadata
    metadata = fetch_url_metadata(url)
    title = metadata.get("title") or ""
    snippet = metadata.get("snippet") or ""
    
    body = ""
    if title:
        body += f"# {title}\n\n"
    if snippet:
        body += f"{snippet}\n\n"
    body += f"**URL:** {url}"
    
    # Filename: {ISO8601_compact}_{uuid8}.md
    filename = f"{iso8601_compact()}_{uuid_short()}.md"
    filepath = config.RAW_DIR / filename
    
    capture = Capture(
        id=capture_id,
        captured_at=now,
        type="link",
        body=body,
        source="cli",
        url=url,
    )
    
    capture.write(filepath)
    return filepath


def capture_file(file_path: str) -> tuple[Path, Path | None]:
    """
    Capture a file into raw/. Returns (file_path, meta_path).
    meta_path is None if no extractable text.
    """
    file_obj = Path(file_path)
    if not file_obj.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    
    capture_id = uuid4()
    now = datetime.now(timezone.utc)
    
    original_name = file_obj.name
    suffix = file_obj.suffix.lower()
    
    # Filename: {ISO8601_compact}_{uuid8}{ext}
    filename = f"{iso8601_compact()}_{uuid_short()}{suffix}"
    filepath = config.RAW_DIR / filename
    
    # Copy file to raw/
    filepath.parent.mkdir(parents=True, exist_ok=True)
    filepath.write_bytes(file_obj.read_bytes())
    
    # Extract text and create .meta.md sidecar
    extracted_text = extract_text_from_file(file_obj)
    
    meta_body = f"**Original filename:** {original_name}\n"
    meta_body += f"**File type:** {suffix or 'unknown'}\n"
    meta_body += f"**File size:** {file_obj.stat().st_size} bytes\n"
    if extracted_text:
        meta_body += f"\n## Extracted text\n\n{extracted_text}"
    
    meta_filename = f"{iso8601_compact()}_{uuid_short()}.meta.md"
    meta_filepath = config.RAW_DIR / meta_filename
    
    meta_capture = Capture(
        id=capture_id,
        captured_at=now,
        type="file",
        body=meta_body,
        source="cli",
        original_filename=original_name,
        url=str(file_obj),
    )
    
    meta_capture.write(meta_filepath)
    
    return filepath, meta_filepath


def main():
    parser = argparse.ArgumentParser(
        description="Capture notes, URLs, or files into raw/ with timestamp + UUID."
    )
    
    # Positional: free-form note text (optional if --url or --file provided)
    parser.add_argument(
        "text",
        nargs="?",
        default=None,
        help="Free-form note text to capture",
    )
    
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="URL to capture (with best-effort metadata fetch)",
    )
    
    parser.add_argument(
        "--file",
        type=str,
        default=None,
        help="File path to capture (copied to raw/ + .meta.md sidecar)",
    )
    
    args = parser.parse_args()
    
    # Exactly one mode required
    modes_provided = sum([
        args.text is not None,
        args.url is not None,
        args.file is not None,
    ])
    
    if modes_provided == 0:
        parser.print_help()
        print("\nError: provide one of: TEXT, --url, or --file", file=sys.stderr)
        sys.exit(1)
    elif modes_provided > 1:
        print("Error: provide exactly one of: TEXT, --url, or --file", file=sys.stderr)
        sys.exit(1)
    
    try:
        if args.text is not None:
            filepath = capture_note(args.text)
            capture = Capture.read(filepath)
            print(f"✓ Captured note")
            print(f"  ID: {capture.id}")
            print(f"  Path: {filepath.relative_to(config.ROOT_DIR)}")
        
        elif args.url is not None:
            filepath = capture_url(args.url)
            capture = Capture.read(filepath)
            print(f"✓ Captured URL")
            print(f"  ID: {capture.id}")
            print(f"  URL: {args.url}")
            print(f"  Path: {filepath.relative_to(config.ROOT_DIR)}")
        
        elif args.file is not None:
            filepath, meta_filepath = capture_file(args.file)
            if meta_filepath:
                file_capture = Capture.read(meta_filepath)
                print(f"✓ Captured file")
                print(f"  ID: {file_capture.id}")
                print(f"  File: {filepath.relative_to(config.ROOT_DIR)}")
                print(f"  Metadata: {meta_filepath.relative_to(config.ROOT_DIR)}")
            else:
                print(f"✓ Captured file (binary only, no extractable text)")
                print(f"  File: {filepath.relative_to(config.ROOT_DIR)}")
    
    except Exception as e:
        print(f"✗ Capture failed: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
