import io
import os
import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

PUBLIC_SITE_URL = os.getenv("PUBLIC_SITE_URL", "https://onrender.com")

NAVY = colors.HexColor("#0B1F3A")
GOLD = colors.HexColor("#E5A93C")
TEAL = colors.HexColor("#1B4D3E")
LIGHT_BG = colors.HexColor("#F8FAFC")
WHITE = colors.white

# Standard CR80 PVC ID Card dimensions (85.6mm x 54.0mm)
CR80_W = 85.6 * mm
CR80_H = 54.0 * mm


def make_qr(reg_number: str) -> ImageReader:
    qr = qrcode.QRCode(version=1, box_size=8, border=1)
    qr.add_data(f"{PUBLIC_SITE_URL}/?verify={reg_number}")
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="#0B1F3A", back_color="white").convert("RGB").save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def draw_afa_logo(c, x: float, y: float, size: float, alpha: float = 1.0):
    c.saveState()
    c.setFillAlpha(alpha)
    logo_candidates = [
        "static/assets/afa_logo.png",
        "static/assets/afa_crest.png",
        "static/assets/website_logo.png",
    ]
    found = next((p for p in logo_candidates if os.path.exists(p)), None)
    if found:
        c.drawImage(found, x, y, width=size, height=size, mask="auto", preserveAspectRatio=True)
    else:
        cx, cy, r = x + size / 2, y + size / 2, size / 2
        c.setFillColor(TEAL)
        c.circle(cx, cy, r, fill=1, stroke=0)
        c.setStrokeColor(GOLD)
        c.setLineWidth(1.2)
        c.circle(cx, cy, r * 0.85, fill=0, stroke=1)
        c.setFillColor(WHITE)
        c.circle(cx, cy, r * 0.62, fill=1, stroke=0)
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", max(6, int(size * 0.25)))
        c.drawCentredString(cx, cy - (size * 0.09), "AFA")
    c.restoreState()


def build_afa_id_pdf(players: list[dict]) -> io.BytesIO:
    """
    Generates official Aliero Football Association (AFA) Front & Back Player ID Cards.
    Strictly AFA-branded (zero WorldclassQwallo branding on the ID card).
    """
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    _, page_h = A4

    for idx, p in enumerate(players):
        if idx > 0 and idx % 4 == 0:
            c.showPage()

        y = (page_h - 68 * mm) - ((idx % 4) * 62 * mm)
        fx = 15 * mm   # Front card X
        bx = 108 * mm  # Back card X

        # ================= FRONT OF AFA ID CARD =================
        c.setFillColor(WHITE)
        c.setStrokeColor(NAVY)
        c.setLineWidth(1)
        c.roundRect(fx, y, CR80_W, CR80_H, 3 * mm, fill=1, stroke=1)

        # Top AFA Header Bar
        c.setFillColor(NAVY)
        c.rect(fx, y + CR80_H - 10.5 * mm, CR80_W, 10.5 * mm, fill=1, stroke=0)
        c.setFillColor(GOLD)
        c.rect(fx, y + CR80_H - 11.5 * mm, CR80_W, 1.0 * mm, fill=1, stroke=0)

        # Official AFA Logo (Header + Subtle Security Watermark)
        draw_afa_logo(c, fx + 2.5 * mm, y + CR80_H - 9.8 * mm, 8.5 * mm, alpha=1.0)
        draw_afa_logo(c, fx + 48 * mm, y + 7 * mm, 28 * mm, alpha=0.09)

        c.setFillColor(WHITE)
        c.setFont("Helvetica-Bold", 7.3)
        c.drawString(fx + 12.5 * mm, y + CR80_H - 4.8 * mm, "ALIERO FOOTBALL ASSOCIATION")
        c.setFillColor(GOLD)
        c.setFont("Helvetica-Bold", 5.8)
        c.drawString(fx + 12.5 * mm, y + CR80_H - 8.6 * mm, "OFFICIAL PLAYER IDENTIFICATION CARD")

        # 1. Passport Photograph (Left Column)
        photo_path = (p.get("photo_path") or "").lstrip("/")
        c.setFillColor(LIGHT_BG)
        c.setStrokeColor(NAVY)
        c.rect(fx + 3.5 * mm, y + 11.5 * mm, 21 * mm, 27 * mm, fill=1, stroke=1)
        if photo_path and os.path.exists(photo_path):
            c.drawImage(
                photo_path,
                fx + 3.5 * mm,
                y + 11.5 * mm,
                width=21 * mm,
                height=27 * mm,
                preserveAspectRatio=True,
            )
        else:
            c.setFillColor(NAVY)
            c.setFont("Helvetica", 6)
            c.drawCentredString(fx + 14 * mm, y + 24 * mm, "PHOTO")

        # 5. Registration Number Badge under Photo
        c.setFillColor(NAVY)
        c.rect(fx + 3.5 * mm, y + 4.5 * mm, 21 * mm, 5.5 * mm, fill=1, stroke=0)
        c.setFillColor(GOLD)
        c.setFont("Helvetica-Bold", 6.5)
        c.drawCentredString(fx + 14 * mm, y + 6.3 * mm, str(p["registration_number"]).upper())

        # Right Column: Exact Required Front Fields
        dx = fx + 27 * mm

        # 2. Player's Full Name
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 8.2)
        c.drawString(dx, y + 35.5 * mm, str(p["full_name"]).upper()[:24])

        c.setFont("Helvetica", 6.6)
        # 7. Club Name
        c.drawString(dx, y + 30.2 * mm, f"Club: {str(p['club_name'])[:24]}")
        # 6. Category & 9. Playing Position
        c.drawString(dx, y + 25.2 * mm, f"Category: {p['category']}   |   Pos: {p['position']}")
        # 3. Age (in years) & 8. Indigene (LGA)
        c.drawString(dx, y + 20.2 * mm, f"Age: {p['age']} years")
        c.drawString(dx, y + 15.2 * mm, f"Indigene (LGA): {str(p.get('indigene_lga', 'Aliero'))[:20]}")

        # 4. Expiry Date Highlight Strip
        c.setFillColor(LIGHT_BG)
        c.rect(dx, y + 4.5 * mm, 55 * mm, 8.0 * mm, fill=1, stroke=0)
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 6.4)
        c.drawString(dx + 1.5 * mm, y + 9.2 * mm, f"Reg. No: {p['registration_number']}")
        c.setFillColor(colors.HexColor("#9B2C2C"))
        c.drawString(dx + 1.5 * mm, y + 5.6 * mm, f"Valid Until (Expiry): {p['expiry_date']}")

        # ================= BACK OF AFA ID CARD =================
        c.setFillColor(WHITE)
        c.setStrokeColor(NAVY)
        c.roundRect(bx, y, CR80_W, CR80_H, 3 * mm, fill=1, stroke=1)

        # Top Header
        c.setFillColor(NAVY)
        c.rect(bx, y + CR80_H - 9.5 * mm, CR80_W, 9.5 * mm, fill=1, stroke=0)
        c.setFillColor(GOLD)
        c.setFont("Helvetica-Bold", 6.8)
        c.drawCentredString(bx + CR80_W / 2, y + CR80_H - 6.3 * mm, "ALIERO FOOTBALL ASSOCIATION (AFA)")

        # 1. QR Code on Back
        c.drawImage(
            make_qr(p["registration_number"]),
            bx + 4.5 * mm,
            y + 13.5 * mm,
            width=26 * mm,
            height=26 * mm,
        )

        # 3. Official AFA Logo on Back
        draw_afa_logo(c, bx + CR80_W - 16 * mm, y + 28 * mm, 11.5 * mm, alpha=1.0)

        # 2. Required Lost-Card Notice
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 6.0)
        c.drawString(bx + 33 * mm, y + 36 * mm, "OFFICIAL NOTICE:")
        c.setFont("Helvetica", 5.6)
        notice_lines = [
            "If this card is found, kindly return",
            "it to the Aliero Football Association",
            "or contact AFA through its official",
            "contact details. This card remains",
            "the property of AFA.",
        ]
        ny = y + 31.5 * mm
        for line in notice_lines:
            c.drawString(bx + 33 * mm, ny, line)
            ny -= 3.6 * mm

        # Bottom Security Footer Bar (Strictly AFA)
        c.setFillColor(NAVY)
        c.rect(bx, y, CR80_W, 8.5 * mm, fill=1, stroke=0)
        c.setFillColor(WHITE)
        c.setFont("Helvetica-Bold", 5.6)
        c.drawCentredString(
            bx + CR80_W / 2,
            y + 3.2 * mm,
            "Scan QR Code to Verify Official AFA Registration Status",
        )

    c.save()
    buf.seek(0)
    return buf
