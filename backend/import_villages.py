import re
import requests
import mysql.connector
from pypdf import PdfReader

PDF_URL = "https://cdnbbsr.s3waas.gov.in/s3f1e2b2c9255d552500a833ac828cd635/uploads/2025/11/20251120496479751.pdf"

PDF_FILE = "maharashtra_villages.pdf"

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "Omdongare@2121",
    "database": "daily_basket"
}

# District names changed in your database
DISTRICT_MAP = {
    "AHMEDNAGAR": "Ahilyanagar",
    "AURANGABAD": "Chhatrapati Sambhajinagar",
    "OSMANABAD": "Dharashiv",
    "BID": "Beed",
}

def clean(text):
    return re.sub(r"[^A-Z0-9]", "", text.upper())


print("Downloading Maharashtra village data...")

r = requests.get(PDF_URL, timeout=60)
r.raise_for_status()

with open(PDF_FILE, "wb") as f:
    f.write(r.content)

print("PDF downloaded.")

print("Reading village data...")

reader = PdfReader(PDF_FILE)

all_text = ""

for page in reader.pages:
    text = page.extract_text() or ""
    all_text += "\n" + text

print("PDF text extracted.")


# ---------------------------------------------------------
# Read existing talukas from YOUR database
# ---------------------------------------------------------

db = mysql.connector.connect(**DB_CONFIG)
cursor = db.cursor(dictionary=True)

cursor.execute("""
    SELECT
        t.taluka_id,
        t.taluka_name,
        d.district_id,
        d.district_name
    FROM talukas t
    JOIN districts d
        ON t.district_id = d.district_id
    ORDER BY d.district_name, t.taluka_name
""")

db_talukas = cursor.fetchall()

print("Talukas found in database:", len(db_talukas))


# ---------------------------------------------------------
# Parse PDF
# ---------------------------------------------------------

lines = all_text.splitlines()

current_district = None
current_taluka = None

village_data = {}

for line in lines:

    line = line.strip()

    if not line:
        continue

    # Detect district / block rows.
    #
    # PDF rows generally contain:
    # district code + district name + block code + block name ...
    #
    # We use known district names from Maharashtra DB.

    upper = line.upper()

    possible_districts = [
        "NANDURBAR", "DHULE", "JALGAON", "BULDHANA",
        "AKOLA", "WASHIM", "AMRAVATI", "YAVATMAL",
        "WARDHA", "NAGPUR", "BHANDARA", "GONDIA",
        "CHANDRAPUR", "GADCHIROLI", "NASHIK", "PALGHAR",
        "THANE", "MUMBAI", "RAIGAD", "PUNE", "AHMEDNAGAR",
        "AHILYANAGAR", "BEED", "BID", "LATUR", "OSMANABAD",
        "DHARASHIV", "NANDED", "HINGOLI", "PARBHANI",
        "JALNA", "AURANGABAD", "CHHATRAPATI SAMBHAJINAGAR",
        "SATARA", "SANGLI", "KOLHAPUR", "SOLAPUR",
        "RATNAGIRI", "SINDHUDURG", "DHARASHIV"
    ]

    for d in possible_districts:
        if re.search(r"\b" + re.escape(d) + r"\b", upper):
            current_district = DISTRICT_MAP.get(d, d)
            break

    # -----------------------------------------------------
    # Try to identify village names from PDF rows.
    #
    # We keep only rows belonging to an existing DB taluka.
    # -----------------------------------------------------

    for t in db_talukas:

        district_name = t["district_name"]
        taluka_name = t["taluka_name"]

        district_key = clean(district_name)
        taluka_key = clean(taluka_name)

        # Handle district aliases
        aliases = {
            "AHILYANAGAR": ["AHMEDNAGAR"],
            "CHHATRAPATISAMBHAJINAGAR": ["AURANGABAD"],
            "DHARASHIV": ["OSMANABAD"],
            "BEED": ["BID"]
        }

        district_matches = [district_key]

        if district_key in aliases:
            district_matches += [
                clean(x) for x in aliases[district_key]
            ]

        # Only process lines that contain the taluka name
        if not any(x in clean(upper) for x in [taluka_key]):
            continue

        # Remove obvious header-like lines
        if "VILLAGE_NAME" in upper:
            continue

        # Split PDF row into chunks
        parts = re.split(r"\s{2,}|\t+", line)

        if len(parts) < 2:
            continue

        # Candidate village = last meaningful text before numeric data
        candidate = None

        for part in reversed(parts):
            part = part.strip()

            if not part:
                continue

            if re.fullmatch(r"\d+(\.\d+)?", part):
                continue

            if len(part) < 2:
                continue

            if re.search(r"[A-Za-z]", part):
                candidate = part
                break

        if not candidate:
            continue

        # Remove some PDF artifacts
        candidate = re.sub(r"[^A-Za-z0-9 .()'-]", "", candidate).strip()

        if not candidate:
            continue

        key = (t["taluka_id"])

        if key not in village_data:
            village_data[key] = []

        if candidate.lower() not in [
            x["village_name"].lower()
            for x in village_data[key]
        ]:
            village_data[key].append({
                "village_name": candidate,
                "pincode": None
            })


# ---------------------------------------------------------
# Insert maximum 10 villages per taluka
# ---------------------------------------------------------

inserted = 0

for t in db_talukas:

    tid = t["taluka_id"]

    villages = village_data.get(tid, [])

    # Only first 10
    villages = villages[:10]

    for village in villages:

        cursor.execute("""
            INSERT IGNORE INTO villages
                (taluka_id, village_name, pincode)
            VALUES
                (%s, %s, %s)
        """, (
            tid,
            village["village_name"],
            village["pincode"]
        ))

        if cursor.rowcount:
            inserted += 1

    print(
        t["district_name"],
        "->",
        t["taluka_name"],
        "->",
        len(villages),
        "villages"
    )


db.commit()

print()
print("====================================")
print("IMPORT COMPLETE")
print("New villages inserted:", inserted)
print("====================================")

cursor.close()
db.close()