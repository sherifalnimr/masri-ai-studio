import io
import json

import pytest
from PIL import Image

from masri.pictures import commons

# Shape copied from a real answer of the Commons service.
def page(n, license_name, artist="<a href='x'>Mona <b>Ali</b></a>"):
    return {"pageid": n, "title": f"File:Old book {n}.jpg", "index": n, "imageinfo": [{
        "thumburl": f"https://thumb.wikimedia.org/{n}/500px.jpg?utm=1", "url": f"https://upload.wikimedia.org/{n}.jpg",
        "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{n}.jpg", "mime": "image/jpeg",
        "extmetadata": {"LicenseShortName": {"value": license_name}, "Artist": {"value": artist},
                        "ObjectName": {"value": f"Old book / {n}"}}}]}


@pytest.fixture
def web(ready, tmp_path, monkeypatch):
    monkeypatch.setattr(commons, "folder", lambda: tmp_path / "Pictures")
    asked = []
    picture = io.BytesIO()
    Image.new("RGB", (1920, 1200), "navy").save(picture, "JPEG")

    def fetch(url):
        asked.append(url)
        if url.startswith(commons.API):
            names = ["CC BY 4.0", "CC BY-SA 4.0", "Public domain", "CC0", "GFDL", "CC BY-NC 2.0"]
            return json.dumps({"query": {"pages": [page(n, name) for n, name in enumerate(names, 1)]}}).encode()
        return picture.getvalue()
    monkeypatch.setattr(commons, "_fetch", fetch)
    return asked


def test_only_freely_usable_pictures_are_offered(web):
    assert [p.license for p in commons.search("old book")] == ["CC BY 4.0", "Public domain", "CC0"]
    assert commons.search("كتاب قديم")[0].author == "Mona Ali"


def test_download_is_saved_and_credited_even_when_copied(web, tmp_path):
    saved = commons.download(commons.search("old book")[0])
    assert saved.parent == tmp_path / "Pictures" and Image.open(saved).size == (1920, 1200)
    copy = tmp_path / "copy.jpg"
    copy.write_bytes(saved.read_bytes())
    mine = tmp_path / "mine.jpg"
    Image.new("RGB", (9, 9)).save(mine)
    lines = commons.credit_lines([copy, mine])
    assert len(lines) == 1 and "Mona Ali, CC BY 4.0, https://commons" in lines[0]
    count = len(web)
    commons.download(commons.search("old book")[0])
    assert len(web) == count + 1  # searched again, but not downloaded again


def test_other_sites_are_refused(ready):
    for url in ("https://example.org/a.jpg", "http://upload.wikimedia.org/a.jpg", "file:///etc/passwd"):
        with pytest.raises(commons.PictureError):
            commons._fetch(url)


def test_empty_search_is_explained(ready):
    with pytest.raises(commons.PictureError):
        commons.search("  ؟ ")
