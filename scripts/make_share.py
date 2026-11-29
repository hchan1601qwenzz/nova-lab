"""Verify public NOVA LAB access before generating a QR code and share poster."""

import argparse
import asyncio
import ipaddress
import socket
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, build_opener, urlopen

import qrcode
from load_test import ROOT, receive_run, rerun, ws_details
from matplotlib.font_manager import FontProperties, findfont
from PIL import Image, ImageDraw, ImageFont
from qrcode.image.svg import SvgPathFillImage


async def verify_dashboard(url):
    from websockets.asyncio.client import connect

    websocket, origin = ws_details(url)
    async with connect(websocket, origin=origin, subprotocols=["streamlit"], open_timeout=25) as stream:
        await stream.send(rerun("dashboard"))
        details = await asyncio.wait_for(receive_run(stream), 30)
        if details["errors"] or "Business Dashboard" not in details["headings"]:
            raise RuntimeError("The anonymous WebSocket did not return the NOVA LAB dashboard.")


def verify(url, server_url):
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.query or parts.fragment or parts.username or parts.password:
        raise ValueError("Enter a public HTTPS deployment URL without query parameters or credentials.")
    probe = urlsplit(server_url)
    if (probe.scheme, probe.netloc) != (parts.scheme, parts.netloc) or probe.query or probe.fragment:
        raise ValueError("The Streamlit server endpoint must share the public HTTPS URL's origin.")
    addresses = {item[4][0] for item in socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)}
    if not addresses or not all(ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("Public DNS is required for sharing.")
    guest = build_opener(HTTPCookieProcessor())
    with guest.open(f"{url}/", timeout=20) as page:
        if page.status != 200 or page.geturl().rstrip("/") != url:
            raise RuntimeError("The public landing URL did not return to the app in a fresh HTTP session.")
    health = f"{server_url}/_stcore/health"
    with urlopen(health, timeout=20) as response:
        if response.geturl() != health or response.read(30) != b"ok":
            raise RuntimeError("The HTTPS health check did not return Streamlit's success response.")
    asyncio.run(verify_dashboard(server_url))


def poster(url, qr_png, qr_module_count, destination):
    canvas = Image.new("RGB", (1920, 1080), "#0c2328")
    draw = ImageDraw.Draw(canvas)
    mint, white, soft = "#a9efcc", "#f3faf7", "#bfd2d1"
    font_paths = {style: findfont(FontProperties(family="DejaVu Sans", weight=style)) for style in ("normal", "bold")}

    def font(size, style="normal"):
        return ImageFont.truetype(font_paths[style], size)

    with Image.open(ROOT / "assets" / "branding" / "nova-icon.png") as logo:
        mark = logo.resize((76, 76), Image.Resampling.LANCZOS)
        canvas.paste(mark, (120, 121), mark)
    draw.text((225, 137), "NOVA LAB", fill=mint, font=font(38, "bold"))
    draw.multiline_text((118, 298), "Python Business\nIntelligence &", fill=white, font=font(90, "bold"), spacing=10)
    draw.text((118, 518), "Simulation Platform", fill=mint, font=font(76, "bold"))
    draw.text((122, 654), "From Raw Data to Intelligent Business Decisions.", fill=white, font=font(34, "bold"))
    draw.text((122, 716), "Explore. Analyze. Simulate. Decide.", fill=mint, font=font(31))
    draw.line((122, 786, 1170, 786), width=2, fill="#497a6d")
    link_size = next((size for size in range(30, 14, -1) if draw.textlength(url, font=font(size)) <= 1010), 14)
    draw.text((122, 829), url, fill=mint, font=font(link_size))
    draw.text((122, 918), "Dữ liệu giả lập phục vụ học thuật", fill=soft, font=font(22))
    draw.rounded_rectangle((1228, 203, 1812, 888), radius=30, fill="#132f33", outline="#427064", width=3)
    edge = (500 // qr_module_count) * qr_module_count
    with Image.open(qr_png) as original:
        qr = original.convert("RGB").resize((edge, edge), Image.Resampling.NEAREST)
    canvas.paste(qr, (1520 - edge // 2, 253))
    draw.text((1520, 811), "Scan to experience NOVA LAB.", fill=white, font=font(27, "bold"), anchor="mm")
    canvas.save(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--server-url", help="Direct Streamlit endpoint, if the public URL uses a hosting wrapper.")
    parser.add_argument("--out", type=Path, default=ROOT / "share")
    args = parser.parse_args()
    url = args.url.rstrip("/")
    server_url = (args.server_url or url).rstrip("/")
    verify(url, server_url)
    args.out.mkdir(parents=True, exist_ok=True)
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=16, border=4)
    qr.add_data(url)
    qr.make(fit=True)
    png = args.out / "NOVA-LAB-QR.png"
    qr.make_image(fill_color="black", back_color="white").save(png)
    qr.make_image(image_factory=SvgPathFillImage).save(args.out / "NOVA-LAB-QR.svg")
    poster(url, png, qr.modules_count + 2 * qr.border, args.out / "NOVA-LAB-Poster-16x9.png")
    (args.out / "NOVA-LAB-access.txt").write_text(
        "NOVA LAB — Python Business Intelligence & Simulation Platform\n"
        "From Raw Data to Intelligent Business Decisions.\n"
        f"{url}\nKiểm tra HTTPS và phiên khách: {datetime.now(timezone.utc).isoformat()}\n",
        encoding="utf-8",
    )
    print(f"Verified anonymous access and created four files in {args.out}.")


if __name__ == "__main__":
    main()
