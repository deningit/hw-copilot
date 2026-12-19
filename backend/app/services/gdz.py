import asyncio
import base64
import hashlib
import re
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, TypeAdapter

from app.config import Settings
from app.schemas import GdzItemSolution, GdzLookupRequest, GdzLookupResponse
from app.services.gdz_presets import PRESETS


class Entry(BaseModel):
    path: list[str]
    item: str
    url: str


INDEX = TypeAdapter(list[Entry])
NUMBER = r"\d{1,5}(?:\s*[-–—]\s*\d{1,5})?"


def exercise_numbers(text: str, items: list[str] | None) -> list[str]:
    groups = (
        items
        if items is not None
        else re.findall(
            rf"(?:№|(?<!\w)(?:упр|ex|в|v)\.?)\s*({NUMBER}(?:\s*,\s*{NUMBER})*)",
            text,
            re.IGNORECASE,
        )
    )
    numbers = []
    for group in groups:
        for token in group.split(","):
            if not re.fullmatch(NUMBER, token.strip()):
                continue
            bounds = re.findall(r"\d+", token)
            for n in range(int(bounds[0]), int(bounds[-1]) + 1):
                if str(n) not in numbers:
                    numbers.append(str(n))
                if len(numbers) == 6:
                    return numbers
    return numbers


def parse_index(html: str, book: str) -> list[Entry]:
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one(".task__list") or soup
    headings = {}
    entries = []
    for node in root.find_all(["h2", "h3", "h4", "h5", "h6", "a"]):
        label = node.get_text(" ", strip=True)
        if node.name != "a":
            level = int(node.name[1])
            headings = {n: title for n, title in headings.items() if n < level}
            headings[level] = label
            continue
        url = urljoin(book, node.get("href", ""))
        if url.startswith(book) and urlsplit(url).path != urlsplit(book).path and label:
            entries.append(Entry(path=list(headings.values()), item=label, url=url))
    return entries


async def get_index(
    client: httpx.AsyncClient, book: str, settings: Settings
) -> list[Entry]:
    path = settings.gdz_cache_dir / (
        hashlib.sha256(book.encode()).hexdigest() + ".json"
    )
    try:
        if time.time() - path.stat().st_mtime < settings.gdz_cache_days * 86400:
            return INDEX.validate_json(path.read_bytes())
    except (OSError, ValueError):
        pass
    response = await client.get(book)
    response.raise_for_status()
    entries = parse_index(response.text, book)
    if entries:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(INDEX.dump_json(entries))
        Path(tmp.name).replace(path)
    return entries


async def solution(
    client: httpx.AsyncClient, item: str, url: str | None
) -> GdzItemSolution:
    result = GdzItemSolution(item=item, source_url=url)
    if not url:
        result.error = "Номер не найден в выбранном разделе."
        return result
    try:
        page = await client.get(url)
        page.raise_for_status()
        soup = BeautifulSoup(page.text, "html.parser")
        blocks = soup.select(
            ".solution-card, .solution, .answer, [itemprop=acceptedAnswer]"
        ) or soup.select(".task-container")
        editions = {}
        for block in blocks:
            caption = block.select_one(".task-crumbs")
            if caption:
                title = caption.get_text(" ", strip=True).partition("/")[0]
                years = re.findall(r"\b(?:19|20)\d{2}\b", title)
                if years:
                    editions.setdefault(max(years), []).append(block)
        if editions:
            blocks = editions[max(editions)]
        seen = set()
        for block in blocks:
            images = block.select(
                'img[src*="/images/tasks/"], img[data-src*="/images/tasks/"]'
            )
            for img in images or block.select("img"):
                src = urljoin(url, img.get("data-src") or img.get("src") or "")
                parts = urlsplit(src)
                if (
                    parts.scheme != "https"
                    or parts.netloc not in {"gdz.ru", "www.gdz.ru"}
                    or src in seen
                ):
                    continue
                if re.search(
                    r"logo|icon|banner|/covers/|\.svg$", parts.path, re.IGNORECASE
                ):
                    continue
                if any(
                    str(img.get(dim, "")).isdigit() and int(img[dim]) <= 32
                    for dim in ("width", "height")
                ):
                    continue
                seen.add(src)
                image = await client.get(src, headers={"Referer": "https://gdz.ru/"})
                image.raise_for_status()
                mime = image.headers.get("content-type", "").split(";")[0]
                if (
                    mime
                    in {
                        "image/jpeg",
                        "image/png",
                        "image/webp",
                        "image/gif",
                        "image/avif",
                    }
                    and image.content
                ):
                    result.images.append(
                        f"data:{mime};base64,"
                        + base64.b64encode(image.content).decode()
                    )
        if not result.images:
            result.text = (
                "\n".join(b.get_text("\n", strip=True) for b in blocks).strip() or None
            )
            if not result.text:
                result.error = "Решение на странице не найдено."
    except httpx.HTTPError as exc:
        result.error = f"Не удалось загрузить решение ({type(exc).__name__})."
    return result


async def lookup(
    req: GdzLookupRequest, client: httpx.AsyncClient, settings: Settings
) -> GdzLookupResponse:
    book = req.textbook_url or next(
        (
            url
            for url, p in PRESETS.items()
            if any(s in req.subject_name.casefold() for s in p["subjects"])
        ),
        "",
    )
    if not re.fullmatch(r"https://(?:www\.)?gdz\.ru/(?:[\w-]+/)*[\w-]+/?", book):
        raise ValueError("Укажите ссылку на учебник https://gdz.ru/.")
    book = book.replace("https://www.", "https://").rstrip("/") + "/"
    index = await get_index(client, book, settings)
    paths = [list(p) for p in dict.fromkeys(tuple(e.path) for e in index)]
    result = GdzLookupResponse(textbook_url=book, available_sections=paths)
    numbers = exercise_numbers(req.description, req.items)
    section = req.section_path
    if section is None:
        explicit = [
            f"{kind.title()} {num}"
            for kind, num in re.findall(
                r"\b(unit|step)\s*(\d+)", req.description, re.IGNORECASE
            )
        ]
        page = re.search(
            r"(?<!\w)(?:стр|с|page|p)\.?\s*(\d+)", req.description, re.IGNORECASE
        )
        mapped = None
        if page:
            for entry in PRESETS.get(book, {}).get("page_map", []):
                if entry["start_page"] <= int(page[1]) + req.page_offset:
                    mapped = entry["path"]
        matches = [
            p
            for p in paths
            if all(x.casefold() in [s.casefold() for s in p] for x in explicit)
        ]
        grade = re.search(
            r"\b(\d{1,2})(?:-й|-го)?\s+класс(?:а|е)?\b", req.description, re.IGNORECASE
        )
        if grade:
            label = f"{grade[1]} класс"
            by_grade = [p for p in matches if label in [s.casefold() for s in p]]
            if by_grade:
                matches = by_grade
        if mapped in matches:
            section = mapped
        elif len(matches) == 1:
            section = matches[0]
        elif numbers and matches:
            wanted = set(numbers)
            found = {tuple(path): set() for path in matches}
            for entry in index:
                path = tuple(entry.path)
                if path in found and entry.item in wanted:
                    found[path].add(entry.item)
            candidates = [
                list(path) for path, items in found.items() if items == wanted
            ]
            partial = [list(path) for path, items in found.items() if items]
            choices = candidates or partial
            if len(choices) == 1:
                section = choices[0]
            else:
                result.available_sections = choices or matches
                if candidates:
                    result.warning = (
                        "Номера есть в нескольких разделах. Уточните раздел."
                    )
                elif partial:
                    result.warning = (
                        "В этих разделах найдена только часть номеров. Выберите раздел."
                    )
                else:
                    result.warning = "Запрошенные номера в оглавлении не найдены."
                return result
    if section not in paths:
        result.warning = (
            "Выберите раздел оглавления." if paths else "Оглавление не найдено."
        )
        return result
    i = paths.index(section)
    result.resolved_section = section
    result.prev_section = paths[i - 1] if i else None
    result.next_section = paths[i + 1] if i + 1 < len(paths) else None
    urls = {e.item: e.url for e in index if e.path == section}
    result.solutions = list(
        await asyncio.gather(*(solution(client, n, urls.get(n)) for n in numbers))
    )
    if not numbers:
        result.warning = "В задании не найдены номера упражнений."
    return result
