import re
from urllib.parse import urlparse, urlunparse


NOISE_LINE_PATTERNS = [
    re.compile(r"存下口令.*小红书.*发现惊喜", re.IGNORECASE),
    re.compile(r"复制这条信息.*小红书", re.IGNORECASE),
    re.compile(r"复制后打开.*小红书", re.IGNORECASE),
    re.compile(r"复制文字后.*小红书", re.IGNORECASE),
    re.compile(r"打开.?小红书.*查看精彩内容", re.IGNORECASE),
    re.compile(r"前往.?小红书", re.IGNORECASE),
    re.compile(r"点击链接直接打开", re.IGNORECASE),
    re.compile(r"打开看看", re.IGNORECASE),
    re.compile(r"哔哩哔哩", re.IGNORECASE),
    re.compile(r"\bbilibili\b", re.IGNORECASE),
]

URL_PATTERN = re.compile(r"https?://[^\s]+", re.IGNORECASE)


def clean_link_message_text(text: str) -> str:
    raw_lines = text.replace("\r\n", "\n").split("\n")
    lines = [normalize_line(URL_PATTERN.sub(" ", line)) for line in raw_lines]
    useful_lines = [line for line in lines if line and not is_noise_line(line)]

    if not useful_lines:
        return ""

    deduped_lines = []
    for line in useful_lines:
        if line not in deduped_lines:
            deduped_lines.append(line)

    return " / ".join(deduped_lines)


def normalize_line(text: str) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return compact.strip(" \t-")


def is_noise_line(line: str) -> bool:
    return any(pattern.search(line) for pattern in NOISE_LINE_PATTERNS)


def select_primary_url(text: str) -> str:
    candidates = [normalize_url(candidate) for candidate in URL_PATTERN.findall(text)]
    candidates = [candidate for candidate in candidates if candidate]
    if not candidates:
        return ""
    ranked = sorted(candidates, key=url_rank)
    return ranked[0]


def normalize_url(url: str) -> str:
    candidate = url.strip().rstrip("，。；、）)]}")
    parsed = urlparse(candidate)
    if not parsed.scheme or not parsed.netloc:
        return candidate

    hostname = parsed.netloc.lower()
    path = parsed.path or "/"

    if hostname in {"xhslink.com", "www.xhslink.com"}:
        match = re.match(r"^/o/([A-Za-z0-9]{8,16})", path)
        if match:
            path = f"/o/{match.group(1)}"
        return urlunparse((parsed.scheme, parsed.netloc, path, "", "", ""))

    if hostname in {"b23.tv", "www.b23.tv"}:
        parts = [segment for segment in path.split("/") if segment]
        if parts:
            path = f"/{parts[0]}"
        return urlunparse((parsed.scheme, parsed.netloc, path, "", "", ""))

    return urlunparse(
        (parsed.scheme, parsed.netloc, parsed.path or "/", parsed.params, parsed.query, "")
    )


def url_rank(url: str) -> tuple[int, int]:
    hostname = urlparse(url).netloc.lower()
    preferred_hosts = {
        "xhslink.com": 0,
        "www.xhslink.com": 0,
        "b23.tv": 0,
        "www.b23.tv": 0,
    }
    return (preferred_hosts.get(hostname, 1), len(url))
