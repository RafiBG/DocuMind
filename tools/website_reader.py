
"""
Fetches publicly accessible web pages and extracts their main text content.
"""
import ipaddress
import logging
import socket
from typing import Any
from urllib.parse import urljoin, urlsplit
import httpx
from bs4 import BeautifulSoup, Tag
from langchain_core.tools import tool

try:
    from readability import Document
except ImportError:
    Document = None


logger = logging.getLogger(__name__)


CONTENT_SELECTORS = [
    "article",
    "main",
    '[role="main"]',
    ".post-content",
    ".article-content",
    ".entry-content",
    ".article-body",
    ".blog-post",
    ".story-body",
    ".post-body",
    ".content-body",
    "#content",
    "#main-content",
    ".main-content",
    ".page-content",
]

NOISE_SELECTORS = [
    "script",
    "style",
    "nav",
    "footer",
    "header",
    "noscript",
    "svg",
    "form",
    "aside",
    "iframe",
    "figure",
    "figcaption",
    "button",
    "input",
    "select",
    "textarea",
    "label",
    "[class*='cookie']",
    "[class*='banner']",
    "[class*='popup']",
    "[class*='newsletter']",
    "[class*='subscribe']",
    "[id*='cookie']",
]


def _validate_public_url(url: str) -> str:
    """Validates that a URL points to a public HTTP or HTTPS destination."""

    try:
        parsed = urlsplit(url)

        if parsed.scheme not in ("http", "https"):
            raise ValueError("Only HTTP and HTTPS URLs are allowed.")

        if not parsed.hostname:
            raise ValueError("The URL must contain a hostname.")

        if parsed.username or parsed.password:
            raise ValueError("URLs containing credentials are not allowed.")

        if parsed.port not in (None, 80, 443):
            raise ValueError("Non-standard ports are not allowed.")

        hostname = parsed.hostname.rstrip(".").lower()

        if hostname == "localhost" or hostname.endswith(".localhost"):
            raise ValueError("Localhost URLs are not allowed.")

        if hostname.endswith(".local"):
            raise ValueError("Local network hostnames are not allowed.")

        try:
            addresses = [ipaddress.ip_address(hostname)]
        except ValueError:
            addresses = [
                ipaddress.ip_address(result[4][0])
                for result in socket.getaddrinfo(
                    hostname,
                    None,
                    type=socket.SOCK_STREAM
                )
            ]

        if not addresses:
            raise ValueError(
                "The hostname did not resolve to an IP address."
            )

        if any(not address.is_global for address in addresses):
            raise ValueError(
                "Private or non-public IP addresses are not allowed."
            )

        return url

    except ValueError:
        raise

    except (socket.gaierror, OSError) as exc:
        raise ValueError(
            "Could not resolve the website hostname."
        ) from exc


def _clean_soup(soup: BeautifulSoup) -> BeautifulSoup:
    """Removes common navigation and non-content elements."""

    for selector in NOISE_SELECTORS:
        for element in soup.select(selector):
            element.decompose()

    return soup


def _text_density_extract(soup: BeautifulSoup) -> Tag | None:
    """Finds a block with a high ratio of text to HTML elements."""

    best_tag = None
    best_score = 0.0

    for tag in soup.find_all(["div", "section", "td"]):
        text = tag.get_text(separator=" ", strip=True)

        if len(text) < 200:
            continue

        child_count = len(tag.find_all(True))

        if child_count == 0:
            continue

        score = len(text) / (child_count + 1)

        classes = " ".join(tag.get("class", []))
        tag_id = tag.get("id", "")

        noise_words = (
            "nav", "menu", "sidebar", "footer", "header",
            "comment", "widget", "ad", "promo", "cookie"
        )

        if any(
            word in classes.lower() or word in tag_id.lower()
            for word in noise_words
        ):
            score *= 0.2

        if score > best_score:
            best_score = score
            best_tag = tag

    return best_tag


def _extract_text(html: str) -> str:
    """Extracts the main readable text from an HTML document."""

    if Document:
        try:
            document = Document(html)
            summary = document.summary()

            if len(summary) > 300:
                soup = BeautifulSoup(summary, "html.parser")
                _clean_soup(soup)

                text = " ".join(soup.get_text(separator=" ").split())

                if len(text) > 300:
                    return text

        except Exception:
            logger.debug(
                "Readability extraction failed.",
                exc_info=True
            )

    soup = BeautifulSoup(html, "html.parser")
    _clean_soup(soup)

    # Try semantic HTML elements first.
    for selector in CONTENT_SELECTORS:
        element = soup.select_one(selector)

        if element:
            text = " ".join(element.get_text(separator=" ").split())

            if len(text) > 300:
                return text

    # Try text-density extraction.
    best_element = _text_density_extract(soup)

    if best_element:
        text = " ".join(
            best_element.get_text(separator=" ").split()
        )

        if len(text) > 300:
            return text

    # Fall back to the cleaned body.
    body = soup.find("body")

    if body:
        text = " ".join(body.get_text(separator=" ").split())

        if len(text) > 100:
            return text

    return ""


def _extract_title(html: str) -> str:
    """Extracts the HTML page title."""

    soup = BeautifulSoup(html, "html.parser")
    title = soup.find("title")

    if title:
        return title.get_text(strip=True)

    return "Untitled page"


def create_website_reader_tool(
    timeout: int = 20,
    max_characters: int = 8000,
    max_bytes: int = 2_000_000,
    max_redirects: int = 5
):
    """Creates a website reader tool with configurable security limits."""

    timeout = max(1, timeout)
    max_characters = max(1, max_characters)
    max_bytes = max(1, max_bytes)
    max_redirects = max(0, max_redirects)

    def fetch(
        url: str
    ) -> tuple[str | None, str, str | None]:
        """
        Fetches HTML while validating every redirect destination.

        Returns:
            A tuple containing HTML, final URL, and an optional error.
        """

        current_url = url

        headers = {
            "User-Agent": (
                "DocuMind/1.0 "
                "(Technical Documentation Assistant)"
            ),
            "Accept": "text/html,application/xhtml+xml"
        }

        try:
            with httpx.Client(
                headers=headers,
                timeout=timeout,
                follow_redirects=False
            ) as client:

                for redirect_count in range(max_redirects + 1):
                    _validate_public_url(current_url)

                    with client.stream("GET", current_url) as response:

                        if response.status_code in (
                            301, 302, 303, 307, 308
                        ):
                            location = response.headers.get("location")

                            if not location:
                                return (
                                    None,
                                    current_url,
                                    "Redirect without a destination."
                                )

                            if redirect_count >= max_redirects:
                                return (
                                    None,
                                    current_url,
                                    "Too many redirects."
                                )

                            current_url = urljoin(
                                current_url,
                                location
                            )
                            continue

                        response.raise_for_status()

                        content_type = response.headers.get(
                            "content-type", ""
                        ).lower()

                        if not (
                            "text/html" in content_type
                            or "application/xhtml+xml" in content_type
                        ):
                            return (
                                None,
                                current_url,
                                "The URL did not return an HTML page."
                            )

                        content_length = response.headers.get(
                            "content-length"
                        )

                        if content_length:
                            try:
                                if int(content_length) > max_bytes:
                                    return (
                                        None,
                                        current_url,
                                        "The page is too large."
                                    )
                            except ValueError:
                                pass

                        content = bytearray()

                        for chunk in response.iter_bytes():
                            content.extend(chunk)

                            if len(content) > max_bytes:
                                return (
                                    None,
                                    current_url,
                                    "The page is too large."
                                )

                        encoding = response.encoding or "utf-8"

                        try:
                            html = content.decode(
                                encoding,
                                errors="replace"
                            )
                        except LookupError:
                            html = content.decode(
                                "utf-8",
                                errors="replace"
                            )

                        return html, current_url, None

        except httpx.TimeoutException:
            return (
                None,
                current_url,
                "The website request timed out."
            )

        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Website returned HTTP status %s: %s",
                exc.response.status_code,
                current_url
            )

            return (
                None,
                current_url,
                f"Website returned HTTP {exc.response.status_code}."
            )

        except httpx.RequestError:
            logger.exception(
                "Website request failed: %s",
                current_url
            )

            return (
                None,
                current_url,
                "Could not retrieve the website."
            )

        except ValueError as exc:
            return None, current_url, str(exc)

        return (
            None,
            current_url,
            "Could not retrieve the website."
        )

    @tool(response_format="content_and_artifact")
    def read_website(url: str) -> tuple[str, dict[str, Any]]:
        """Reads and extracts the main content of a public website.

        Use this after web search when a search result snippet does not
        provide enough information. Prefer official documentation,
        original articles, and relevant technical pages.

        Do not attempt to access private, login-protected,
        or restricted content.

        Args:
            url: The complete HTTP or HTTPS URL of the page to read.
        """

        url = url.strip()

        print(f"[WEBSITE READER] URL: {url}", flush=True)

        if not url:
            return (
                "A valid website URL is required.",
                {
                    "success": False,
                    "sources": []
                }
            )

        html, final_url, error = fetch(url)

        if html is None:
            logger.info(
                "Website could not be read: %s",
                final_url
            )

            return (
                f"Could not read the website: {error}",
                {
                    "success": False,
                    "url": final_url,
                    "error": error,
                    "sources": []
                }
            )

        extracted_text = _extract_text(html)

        if len(extracted_text) < 250:
            error = (
                "The page was retrieved, but meaningful text could not "
                "be extracted. It may require JavaScript or authentication."
            )

            return (
                error,
                {
                    "success": False,
                    "url": final_url,
                    "error": error,
                    "sources": []
                }
            )

        title = _extract_title(html)
        domain = urlsplit(final_url).hostname

        source = {
            "source_type": "web",
            "title": title,
            "url": final_url,
            "domain": domain
        }

        logger.info(
            "Website read successfully: %s (%d characters)",
            final_url,
            len(extracted_text)
        )

        # Text sent to the LLM.
        content = (
            f"Website title: {title}\n"
            f"Website URL: {final_url}\n\n"
            f"{extracted_text[:max_characters]}"
        )

        # Structured data retained by the application.
        artifact = {
            "success": True,
            "title": title,
            "url": final_url,
            "content": extracted_text[:max_characters],
            "sources": [source]
        }

        return content, artifact

    return read_website
