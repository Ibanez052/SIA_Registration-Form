"""
Event content shown on the pages. Edit this file to change the event details,
program schedule, or FAQ answers - no HTML changes needed.
"""

EVENT = {
    "name": "NINE Tech Group Seminar",
    "short": "9T",
    "tagline": "Project No. 3 • Annual Tech & Engineering Symposium",
    "date": "November 24, 2026",
    "date_short": "Nov 24, 2026",
    "time": "9:00 AM – 4:00 PM",
    "venue": "Main Auditorium",
    "gate": "Gate A",
    "pass_prefix": "NTG-2026-",
    "support_email": "support@ninetech.io",
    "help_desk_opens": "8:30 AM",
}

# Shown on the Welcome page roster
ROSTER = [
    "Ivan Josh Maguillo",
    "Albrecht Jhon Tan",
    "Arvin Rovic Gorgonio",
    "Danly Reyes",
    "Ian Paulo Gilera",
]

PROGRAM_DESCRIPTION = [
    "The NINE Tech Group Seminar is a one-day symposium that brings students, "
    "developers and industry practitioners together to explore how modern "
    "technology is designed, built and put to work. Sessions move from big-picture "
    "trends to hands-on practice, so attendees leave with ideas they can apply to "
    "their own projects and careers.",
    "The day opens with a keynote on the state of the tech and engineering field, "
    "followed by two focused sessions and an afternoon workshop in Hall B where "
    "participants build alongside the speakers. Breaks are scheduled for "
    "networking with fellow delegates, organizers and guests.",
]

PROGRAM_HIGHLIGHTS = [
    "A keynote on current trends in technology and engineering",
    "Two focused talks on real-world systems and practice",
    "A hands-on workshop in Hall B",
    "Networking with delegates, speakers and organizers",
]

SCHEDULE = [
    # (time, title, location)
    ("9:00", "Registration & Check-In", "Gate A"),
    ("9:30", "Opening Remarks", "Main Auditorium"),
    ("10:00", "Keynote · [SPEAKER TBA]", "Main Auditorium"),
    ("11:00", "Session 1 · [TOPIC TBA]", "Main Auditorium"),
    ("12:00", "Lunch Break", "Foyer"),
    ("1:00", "Session 2 · [TOPIC TBA]", "Main Auditorium"),
    ("2:30", "Workshop · [TOPIC TBA]", "Hall B"),
    ("3:30", "Closing Remarks", "Main Auditorium"),
]

FAQS = [
    (
        "I didn’t receive my QR pass email",
        "Check your spam or promotions folder first, and make sure you typed your "
        "email correctly when you registered. If it still isn’t there, sign in "
        "with Find My Pass using your Pass ID and email, then click “Resend to "
        "Email”. You can also download the pass there as a PNG.",
    ),
    (
        "Can I use a screenshot of my pass?",
        "Yes. The scanner reads the QR code from a screenshot, the PNG download or a "
        "printed copy. Turn your screen brightness up and keep the code uncropped so "
        "it scans quickly at the gate.",
    ),
    (
        "My pass says already checked in",
        "Each pass can only be checked in once. If you haven’t entered yet, go "
        "to the Help Desk at Gate A with a valid ID. Staff can see when and where the "
        "pass was scanned and will sort it out with you.",
    ),
    (
        "I need to change my registration details",
        "Email {support_email} with your Pass ID and the correct details (name, "
        "organization or contact number). Your QR code stays the same, so you "
        "don’t need to register again.",
    ),
    (
        "Where is Gate A?",
        "Gate A is the main entrance of the Main Auditorium. Look for the "
        "registration desk and the NINE Tech Group signage. The Help Desk there "
        "opens at {help_desk_opens} on event day.",
    ),
    (
        "Can someone else attend in my place?",
        "Passes are issued to one registered person and can’t be transferred. "
        "Your replacement should register with their own details to get their own "
        "pass. Email {support_email} if you want your registration cancelled.",
    ),
]
