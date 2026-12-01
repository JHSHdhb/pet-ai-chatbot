"""Bounded English rules for synthetic cases, not general clinical NLP.

Each user turn updates three covered concerns. A normal urinary report can
clear a urinary concern, but cannot clear a breathing or collapse concern.
"""

import re
from dataclasses import dataclass, field

from backend.schemas import ChatRequest


QUESTIONS = {
    "urination": "Is any urine coming out when your pet tries to pee?",
    "breathing": "Is your pet struggling to breathe right now?",
    "collapse": "Has your pet collapsed?",
}
REASONS = {
    "urination": "You reported that your pet cannot pass urine.",
    "breathing": "You reported difficulty breathing.",
    "collapse": "You reported that your pet collapsed.",
}
CLEAR_PATTERNS = {
    "urination": (
        r"\b(?:cannot|can not|unable to|not able to|could not) (?:pee|urinate|pass (?:any )?urine)\b",
        r"\bno urine (?:comes|is coming|is passing|passes|came)\b",
        r"\b(?:nothing|no urine) (?:is coming|coming|comes|came) out\b",
        r"\b(?:cannot|can not|could not|unable to) (?:do so )?(?:today|now)\b",
    ),
    "breathing": (
        r"\b(?:struggling to breathe|gasping for (?:air|breath)|cannot breathe|unable to breathe)\b",
        r"\b(?:trouble breathing|difficulty breathing|respiratory distress|labou?red breathing)\b",
    ),
    "collapse": (r"\bcollapsed\b", r"\bsudden(?:ly)? collaps(?:e|ing)\b"),
}
POSSIBLE_PATTERNS = {
    "urination": (
        r"\b(?:straining|struggling|trying|having trouble) (?:to |while )?(?:pee|urinate)\b",
        r"\bstraining (?:in|at) (?:the |her |his )?litter (?:box|tray)\b",
        r"\b(?:few|small|some|only) (?:a few )?drops (?:of urine|come out)\b",
        r"\b(?:has not|have not) (?:peed|urinated)\b",
        r"\b(?:not sure|unsure|uncertain)\b.{0,60}\b(?:pee|urinate|passing urine)\b",
    ),
    "breathing": (r"\bbreathing (?:fast|strangely|weirdly|oddly|hard)\b",),
    "collapse": (r"\b(?:might|may|almost) (?:have )?collaps(?:e|ed)\b",),
}
NORMAL_PATTERNS = {
    "urination": (
        r"\b(?:peed|urinated|peeing|urinating|urinates|pees) normally\b",
        r"\bpassing (?:a )?normal (?:amount of )?urine\b",
    ),
    "breathing": (r"\bbreathing normally\b",),
    "collapse": (),
}
PAST = re.compile(r"\b(?:yesterday|last (?:night|week|month|year)|previously|used to|in the past|\w+ ago)\b")
CURRENT = re.compile(r"\b(?:now|today|currently|still|since|this morning|just)\b")
UNCERTAIN = re.compile(r"\b(?:maybe|perhaps|might|may|almost|not sure|unsure|if|whether|could be)\b")
NEGATED_PREFIX = re.compile(
    r"\b(?:not|never|no|without|denies) "
    r"(?:(?:any|currently|having|have|showing|experiencing|signs|sign|of|longer) )*$"
)


def normalize(text: str) -> str:
    text = text.lower().replace("’", "'")
    for original, replacement in {
        "can't": "cannot", "couldn't": "could not", "isn't": "is not",
        "aren't": "are not", "hasn't": "has not", "haven't": "have not",
        "doesn't": "does not", "don't": "do not", "wasn't": "was not",
    }.items():
        text = text.replace(original, replacement)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class RuleAssessment:
    clear: set[str] = field(default_factory=set)
    possible: set[str] = field(default_factory=set)
    past: set[str] = field(default_factory=set)


def _is_negated(clause: str, start: int) -> bool:
    return bool(NEGATED_PREFIX.search(clause[:start]))


def _update(assessment: RuleAssessment, text: str) -> None:
    normalized = normalize(text)
    urinary_context = bool(re.search(r"\b(?:pee\w*|urin\w*|litter)\b", normalized))
    clauses = re.split(r"[.!?;]|\b(?:but|however|and|although|though)\b", normalized)
    for clause in clauses:
        historical = bool(PAST.search(clause) and not CURRENT.search(clause))
        uncertain = bool(UNCERTAIN.search(clause))
        for concern in QUESTIONS:
            for pattern in NORMAL_PATTERNS[concern]:
                for match in re.finditer(pattern, clause):
                    if not historical and not uncertain and not _is_negated(clause, match.start()):
                        assessment.clear.discard(concern)
                        assessment.possible.discard(concern)
            for level, patterns in (("clear", CLEAR_PATTERNS), ("possible", POSSIBLE_PATTERNS)):
                for pattern in patterns[concern]:
                    for match in re.finditer(pattern, clause):
                        # "Nothing coming out" needs urinary context, not vomiting.
                        if concern == "urination" and not urinary_context:
                            continue
                        if _is_negated(clause, match.start()):
                            if not historical and not uncertain:
                                assessment.clear.discard(concern)
                                assessment.possible.discard(concern)
                            continue
                        if historical:
                            assessment.past.add(concern)
                        elif uncertain or level == "possible":
                            assessment.possible.add(concern)
                        else:
                            assessment.clear.add(concern)


def assess(request: ChatRequest) -> RuleAssessment:
    assessment = RuleAssessment()
    for message in request.history:
        if message.role == "user":
            _update(assessment, message.content)

    # Interpret short replies only to a recognized question about a concern
    # already present in the user's previous description.
    if len(request.history) == 2:
        question = request.history[-1].content
        answer = normalize(request.message).strip(".! ")
        for concern, expected_question in QUESTIONS.items():
            if concern not in assessment.possible or question != expected_question:
                continue
            affirmative = answer in {"yes", "yes it is", "yes he is", "yes she is"}
            negative = answer in {"no", "none", "none at all", "no it is not"}
            if (concern == "urination" and negative) or (concern != "urination" and affirmative):
                assessment.clear.add(concern)
            elif concern != "urination" and negative:
                assessment.possible.discard(concern)

    _update(assessment, request.message)
    return assessment
