from io import BytesIO
from types import SimpleNamespace as NS

import pytest
import requests
from google.genai import errors
from PIL import Image

import scraper


def client_that(result):
    def generate_content(**kwargs):
        if isinstance(result, Exception):
            raise result
        return NS(text=result)

    return NS(models=NS(generate_content=generate_content))


@pytest.fixture
def image(monkeypatch):
    buffer = BytesIO()
    Image.new("RGBA", (2, 2)).save(buffer, "PNG")
    response = NS(content=buffer.getvalue(), raise_for_status=lambda: None)
    monkeypatch.setattr(scraper.requests, "get", lambda *a, **k: response)


def test_describes_an_image(image):
    assert scraper.analyze_image_with_gemini(client_that(" A graph "), "http://i") == "A graph"


def test_failures_are_printed(image, capsys):
    error = errors.ServerError(503, {"error": {"message": "overloaded"}})
    assert scraper.analyze_image_with_gemini(client_that(error), "http://i") is None
    assert "overloaded" in capsys.readouterr().out


def test_bad_key_or_model_stops_the_run(image):
    error = errors.ClientError(404, {"error": {"message": "no such model"}})
    with pytest.raises(errors.ClientError):
        scraper.analyze_image_with_gemini(client_that(error), "http://i")


def test_download_failure_keeps_the_image_link(tmp_path, monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise requests.ConnectionError("offline")

    out = tmp_path / "kb.txt"
    monkeypatch.setattr(scraper.requests, "get", fail)
    monkeypatch.setattr(scraper.time, "sleep", lambda s: None)
    monkeypatch.setattr(scraper, "OUTPUT_FILE", str(out))
    monkeypatch.setattr(scraper, "get_markdown_from_jina", lambda url: "![g](http://i)")
    assert scraper.process_articles(client_that("x"), ["http://a"]) == (1, 1)
    assert "![g](http://i)" in out.read_text()
    assert "offline" in capsys.readouterr().out
