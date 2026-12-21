"""
writing.py - The words: rejection e-mails, one-liners and the credits.

Kept in one file so the jokes can be proof-read (and replaced) in one place.
"""

import random

TAGLINE = "Three graduates. Zero job offers. Eight banks."
CAREER_TITLE = "Specialist in unauthorised system access and unconventional asset acquisition"

# Shown on the briefing card while a job loads.
REJECTIONS = [
    ("Application #41: Junior Developer",
     "We were impressed by your profile. Unfortunately we are looking for a junior "
     "with seven years of experience in a framework released last year."),
    ("Application #58: Graduate Trainee",
     "Thank you for completing our five-round interview, take-home project and "
     "personality quiz. We have decided not to fill the position."),
    ("Application #73: Software Engineer",
     "Your solution was correct. However, our interviewer was hoping for the O(1) "
     "answer he had memorised. We wish you luck inverting other binary trees."),
    ("Application #89: Unpaid Internship",
     "After careful review we regret that we cannot offer you this unpaid role. "
     "The competition for working for free was extremely strong this year."),
    ("Application #102: Backend Developer",
     "We loved your enthusiasm. We have gone with a candidate who is, legally "
     "speaking, a language model."),
    ("Application #114: Data Analyst",
     "We will keep your CV on file. The file is called 'Recycle Bin'."),
    ("Application #126: Anything, Honestly",
     "Dear Applicant, we noticed you applied to all 37 of our openings, including "
     "'Head of Legal'. We admire the breadth-first approach."),
    ("Application #127: Bank Teller",
     "We hired our AI instead. Regards, the AI that got your job."),
]

CAUGHT_LINES = [
    "Uncle wants a word.",
    "Pakray gaye. Ammi ko mat batana.",
    "Segmentation fault (guard dumped).",
    "Oye hoye. Yeh plan mein nahi tha.",
    "Unhandled exception: GuardInTheWay.",
    "Beta, yeh kya ho raha hai?",
    "Have you tried not being seen?",
    "Null pointer. The pointer was you.",
]

GAME_OVER_LINES = [
    "Teen dafa pakray gaye. Ab ghar chalo.",
    "The bank thanks you for your application.",
    "Log kya kahenge? Even try/except has limits.",
]

WIN_LINES = {
    "laibah": ["Sole purpose achieved.", "Kaam ho gaya. Kisi ko pata bhi nahi chala.", "Silent exit, code 0."],
    "sarah": ["Roti pending. Guard done.", "Bounty mil gayi. Shukriya, bank walo.", "Severity: critical. Payout: satisfying."],
    "faiq": ["Mint condition.", "Application #128: accepted.", "Doston, paisa aa gaya."],
}

IDLE_LINES = [
    "One note. Even you can do this.",
    "CS lelo. Paisa hi paisa hai.",
    "Bas, confidence dekho.",
    "Jaldi karo, guard so nahi raha.",
    "A* would already be there.",
    "Ammi, aaj late ho jaunga. Office ka kaam hai.",
]

POWER_OUT_LINES = [
    "Bijli gayi! Sirf torch aur camera nazar aa rahe hain.",
    "Load-shedding. For once, on schedule.",
    "Andhera. Guards ki torch dekho aur bach ke niklo.",
]
POWER_BACK_LINES = [
    "Bijli aa gayi. Shukar hai.",
    "Lights on. Act natural.",
]

COACH_LINES = [
    "Dekho aur seekho. Emphasis on seekho.",
    "This is what a lot of practice games looks like.",
    "I picked a goal with my Q-table. You picked that wall.",
]

CREDITS = [
    ("GRAND THEFT ALGORITHM", "Cache Me If You Can"),
    ("A Data Structures + Artificial Intelligence project", "Semester 3"),
    ("Muhammad Faiq", "Security AI, game environment, integration"),
    ("Laibah Ansari", "Data structures, BFS / DFS / Greedy / A*, GlassBrain, Trap Detector"),
    ("Sarah Bilquees", "Q-learning and the learning thief"),
    ("Under the hood", "Our own Queue, Stack and MinHeap. Tabular Q-learning. A Random Forest risk model."),
    ("Fonts", "Bangers, Bebas Neue, Chakra Petch, Comic Neue (SIL Open Font License)"),
    ("No guards were harmed", "They were, at most, mildly inconvenienced."),
]


def pick(lines, seed=None):
    return random.Random(seed).choice(lines) if seed is not None else random.choice(lines)
