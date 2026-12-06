ROLES = ("technician", "supervisor")
EVERYONE = list(ROLES)
FIRST_WORK_ORDER = 109
FIRST_DRAFT = 42

DOCUMENTS = [
    ("SOP-M14", "OEM SOP",
     "Hydraulic Press 4B fault ERR-402 (pressure drop): apply Lockout-Tagout (LOTO) first, then inspect "
     "the hydraulic seal kit. Primary replacement seal kit is SKU-204.",
     EVERYONE),
    ("Ticket #418", "CMMS ticket",
     "Press-4B ERR-402 recurring seal wear under high-temp shift. Fixed by replacing the seal kit; downtime 3h.",
     EVERYONE),
    ("Advisory-2026-09", "Engineering advisory",
     "Approved alternate for Press-4B seal kit SKU-204 is the Viton seal kit SKU-209.",
     EVERYONE),
    ("Shift-A Log 06:15", "Shift chat",
     "Minor hydraulic seepage observed on Press-4B at 06:15.",
     EVERYONE),
    ("Cost-Report-2026-Q3", "Finance report",
     "Press-4B unplanned downtime costs 1.8 lakh rupees per hour. Seal-related stoppages exceeded budget by 22 percent.",
     ["supervisor"]),
]

STOCK = [
    ("SKU-204", "Bay A", 0),
    ("SKU-209", "Bay C", 3),
]

ASSETS = [
    ("Press-4B", "Hydraulic Press 4B", "HALTED - ERR-402"),
    ("Line-2", "Packaging Line 2", "STOPPED"),
    ("Press-3A", "Hydraulic Press 3A", "RUNNING"),
]
