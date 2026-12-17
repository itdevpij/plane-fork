"""Plane MCP (resmi, plane-mcp-server==0.3.7) + tool `image_upload` untuk gambar di deskripsi/komentar.

MCP resmi hanya menerima HTML untuk deskripsi dan komentar, tanpa cara mengunggah gambar.
Tool ini mengunggah gambar (file lokal atau URL) lewat API aset v1, lalu mengembalikan tag
<image-component> yang dirender editor Plane, untuk ditaruh di description_html / comment_html.

Jalankan: uvx --from plane-mcp-server==0.3.7 python -I plane_mcp_pesonna.py
Env: PLANE_API_KEY, PLANE_WORKSPACE_SLUG, PLANE_BASE_URL (sama dengan MCP resmi).
"""

import mimetypes
import os
from pathlib import Path

import httpx
from plane_mcp.server import get_stdio_mcp

IMAGE_TYPES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"GIF87a": "image/gif",
    b"GIF89a": "image/gif",
}
MAX_BYTES = 5 * 1024 * 1024  # batas default FILE_SIZE_LIMIT Plane


def sniff_image(data: bytes) -> str | None:
    """Tipe gambar dari isi file (bukan nama/ekstensi), supaya file lain tidak ikut terunggah."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((t for magic, t in IMAGE_TYPES.items() if data.startswith(magic)), None)


def upload_image(project_id: str, path: str = "", url: str = "", name: str = "") -> dict:
    base = os.environ.get("PLANE_BASE_URL", "https://api.plane.so").rstrip("/")
    slug = os.environ["PLANE_WORKSPACE_SLUG"]
    if bool(path) == bool(url):
        raise ValueError("Isi tepat salah satu: path (file lokal) atau url.")
    if path:
        file = Path(path).expanduser()
        data = file.read_bytes()
        name = name or file.name
    else:
        r = httpx.get(url, follow_redirects=True, timeout=30)
        r.raise_for_status()
        data = r.content
        name = name or Path(httpx.URL(url).path).name or "image"
    if len(data) > MAX_BYTES:
        raise ValueError(f"Gambar {len(data)} byte, maksimal {MAX_BYTES} byte.")
    mime = sniff_image(data)
    if not mime:
        raise ValueError("Bukan gambar PNG/JPEG/GIF/WEBP.")
    if not Path(name).suffix:
        name += mimetypes.guess_extension(mime) or ""

    api = httpx.Client(
        base_url=f"{base}/api/v1/workspaces/{slug}",
        headers={"X-Api-Key": os.environ["PLANE_API_KEY"]},
        timeout=30,
    )
    r = api.post("/assets/", json={"name": name, "type": mime, "size": len(data), "project_id": project_id})
    r.raise_for_status()
    meta = r.json()
    up = meta["upload_data"]
    httpx.post(up["url"], data=up["fields"], files={"file": (name, data, mime)}, timeout=60).raise_for_status()
    api.patch(f"/assets/{meta['asset_id']}/", json={"is_uploaded": True}).raise_for_status()

    asset_id = meta["asset_id"]
    return {
        "asset_id": asset_id,
        "html": f'<image-component src="{asset_id}" width="35%" alignment="left" status="uploaded"></image-component>',
    }


mcp = get_stdio_mcp()


@mcp.tool(name="image_upload")
def image_upload(project_id: str, path: str = "", url: str = "", name: str = "") -> dict:
    """Unggah gambar untuk ditampilkan di deskripsi atau komentar work item.

    Isi salah satu: `path` (file gambar lokal, mis. screenshot) atau `url` (gambar yang bisa diunduh dari komputer ini).
    PNG/JPEG/GIF/WEBP, maks 5 MB. project_id = project tempat work item berada.
    Kembali: `html` -- sisipkan apa adanya ke `description_html` (tool workitem create/update)
    atau `comment_html` (tool workitem_comment create/update), di antara elemen <p>.
    Gambar hanya tampil di work item dalam project yang sama.
    """
    return upload_image(project_id=project_id, path=path, url=url, name=name)


if __name__ == "__main__":
    assert sniff_image(b"\x89PNG\r\n\x1a\nxxxx") == "image/png"
    assert sniff_image(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "image/webp"
    assert sniff_image(b"%PDF-1.7") is None
    mcp.run()
