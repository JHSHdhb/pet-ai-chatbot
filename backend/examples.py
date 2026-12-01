"""Synthetic walkthroughs shown in the /docs request-example selector."""


CHAT_EXAMPLES = {
    "emergency": {
        "summary": "1. Clear emergency",
        "value": {"species": "cat", "message": "My cat cannot urinate.", "history": []},
    },
    "followup_first": {
        "summary": "2. Unclear symptoms: ask one question",
        "value": {"species": "dog", "message": "My dog seems unwell.", "history": []},
    },
    "followup_second": {
        "summary": "3. Still unclear: contact a veterinarian",
        "value": {
            "species": "dog", "message": "I do not know.",
            "history": [
                {"role": "user", "content": "My dog seems unwell."},
                {"role": "assistant", "content": "What symptoms are you seeing right now?"},
            ],
        },
    },
    "urinary_followup": {
        "summary": "4. Possible emergency: urgent contact and a question",
        "value": {"species": "cat", "message": "My cat is straining in the litter box.", "history": []},
    },
    "urinary_confirmation": {
        "summary": "5. No urine confirmed on the second turn",
        "value": {
            "species": "cat", "message": "No.",
            "history": [
                {"role": "user", "content": "My cat is straining in the litter box."},
                {"role": "assistant", "content": "Is any urine coming out when your pet tries to pee?"},
            ],
        },
    },
    "ordinary": {
        "summary": "6. Ordinary case: medication list",
        "value": {
            "species": "dog",
            "message": "I'm taking my dog to the vet. Should I include supplements on my medication list?",
            "history": [],
        },
    },
}

RAG_EXAMPLES = {
    **CHAT_EXAMPLES,
    "vaccination_records": {
        "summary": "7. Knowledge: vaccination records",
        "value": {"species": "dog", "message": "Should I bring vaccination records to the vet visit?", "history": []},
    },
    "missing_evidence": {
        "summary": "8. Missing knowledge: insurance coverage",
        "value": {"species": "dog", "message": "Will my pet insurance cover dental cleaning?", "history": []},
    },
}

SEARCH_EXAMPLES = {
    "medication_list": {
        "summary": "1. Find evidence for supplements on a medication list",
        "value": {"species": "dog", "query": "Should supplements be included on the medication list for a vet visit?", "top_k": 3},
    },
    "symptom_notes": {
        "summary": "2. Find evidence for symptom notes",
        "value": {"species": "cat", "query": "What symptom timeline should I write down before the veterinary visit?", "top_k": 3},
    },
    "cat_lilies": {
        "summary": "3. Species-specific evidence for lilies",
        "value": {"species": "cat", "query": "My cat drank water from a vase with lilies.", "top_k": 3},
    },
}
