import pytest

from search.ingest import ingest_bytes

HANDBOOK = {
    "lockers.md": (
        "# Storage Lockers\n\n"
        "Members can rent a locker for $12 a month. Lockers are in the back hallway. "
        "Unclaimed items on the project shelves are cleared after 14 days with a red tag."
    ),
    "laser.md": (
        "# Laser Cutter Safety\n\n"
        "The Kestrel laser cutter is a 60 watt CO2 machine. Never cut PVC or vinyl, "
        "because the fumes are toxic. Acrylic, plywood and cardboard are fine to engrave."
    ),
    "billing.md": (
        "# Membership and Billing\n\n"
        "You can pause your membership for up to three months a year. "
        "Ask the front desk for Form MP-2 to set a pause date."
    ),
}


@pytest.fixture
def handbook(db):
    """Three small documents, indexed with the test settings' hashing embedder."""
    return {name: ingest_bytes(text.encode(), name) for name, text in HANDBOOK.items()}


def minimal_pdf(text: str) -> bytes:
    """A valid one-page PDF with ``text`` on it, built by hand so tests need no fixtures."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)
