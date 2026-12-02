"""Made-up names for the demo world."""

FIRST = [
    "Ada", "Ben", "Chen", "Dana", "Eli", "Fatima", "Gabe", "Hana", "Ivan", "Jade",
    "Kofi", "Lena", "Marco", "Nia", "Omar", "Priya", "Quinn", "Rosa", "Sven", "Tara",
    "Uma", "Victor", "Wen", "Xavier", "Yara", "Zane", "Ines", "Leo", "Maya", "Noah",
]

LAST = [
    "Adams", "Bello", "Costa", "Diaz", "Evans", "Fischer", "Garcia", "Hughes", "Ito",
    "Johnson", "Khan", "Lopez", "Mensah", "Novak", "Okafor", "Patel", "Reyes", "Silva",
    "Tanaka", "Usman", "Varga", "Walker", "Young", "Zhou", "Moreau", "Kowalski",
]

COMPANY_A = [
    "Blue", "North", "Bright", "Prime", "Green", "Silver", "Urban", "Summit", "Clear",
    "Golden", "Rapid", "Metro", "Coastal", "Iron", "Maple", "Atlas", "Nova", "Cedar",
]

COMPANY_B = [
    "Supplies", "Logistics", "Traders", "Packaging", "Print Co", "Textiles", "Foods",
    "Electronics", "Studio", "Imports", "Wholesale", "Media", "Freight", "Labs",
    "Hardware", "Office Ltd", "Crafts", "Solutions",
]

COMPANY_SUFFIX = ["", " Ltd", " Inc", " LLC", " & Co"]

# Suppliers whose bills are the same every month (hard negatives for the
# double-payment guard: same amount, same supplier, but NOT a duplicate).
FIXED_FEE_SUPPLIERS = [
    "Harborview Properties (Rent)",
    "CloudDesk Software",
    "SecureNet Hosting",
    "BrightLine Internet",
    "Atlas Insurance",
]
