import asyncio

import httpx
import pytest

from app.config import Settings
from app.schemas import GdzLookupRequest
from app.services.gdz import exercise_numbers, lookup
from app.services.gdz_presets import RAINBOW

INDEX = """<section><h3>Unit 2</h3>
<h4>Step 7</h4><a href="7-4/">4</a>
<h4>Step 8</h4><a href="8-4/">4</a><a href="8-5/">5</a>
<h4>Step 9</h4><a href="9-4/">4</a></section>"""


def test_lookup(tmp_path):
    seen = []

    def handle(request):
        url = str(request.url)
        seen.append(url)
        if url == RAINBOW:
            return httpx.Response(200, text=INDEX)
        if url.endswith("/image.jpg"):
            assert request.headers["referer"] == "https://gdz.ru/"
            return httpx.Response(
                200, content=b"img", headers={"content-type": "image/jpeg"}
            )
        if url.endswith("8-4/"):
            return httpx.Response(
                200,
                text="""<div class="solution-card"><figcaption class="task-crumbs">Решебник 2023 / 4</figcaption><img src="/old.jpg"></div>
                <div class="solution-card"><figcaption class="task-crumbs">Решебник 2026 / 4</figcaption><img src="/image.jpg"><img src="/logo.png"></div>
                <div class="solution-card"><figcaption class="task-crumbs">Решебник 2015 / 4</figcaption><img src="/older.jpg"></div>""",
            )
        return httpx.Response(200, text='<div class="solution">Answer five</div>')

    async def run():
        settings = Settings(gdz_cache_dir=tmp_path)
        req = GdzLookupRequest(subject_name="ENGLISH", description="стр. 87 упр. 4, 5")
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await lookup(req, client, settings)
            assert result.resolved_section == ["Unit 2", "Step 8"]
            assert result.available_sections == [
                result.prev_section,
                result.resolved_section,
                result.next_section,
            ]
            assert result.solutions[0].images == ["data:image/jpeg;base64,aW1n"]
            assert result.solutions[1].text == "Answer five"
            req.section_path = result.prev_section
            req.items = ["4", "99"]
            result = await lookup(req, client, settings)
            assert result.solutions[0].source_url == RAINBOW + "7-4/"
            assert result.solutions[1].error
            assert seen.count(RAINBOW) == 1
            assert not any(url.endswith(("old.jpg", "older.jpg")) for url in seen)

    asyncio.run(run())


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("page 87 ex. 4-6", ["4", "5", "6"]),
        ("Unit 2 Step 8 № 1–9000", ["1", "2", "3", "4", "5", "6"]),
        ("с.87 v.1, 7", ["1", "7"]),
    ],
)
def test_numbers(description, expected):
    assert exercise_numbers(description, None) == expected
