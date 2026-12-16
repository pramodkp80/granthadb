"""Shared vocabulary for optional Grantha and commentary metadata."""

REGISTER_CHOICES = (
    ("", "Unspecified"),
    ("stotra", "Stotra / Kāvya"),
    ("shastra_prakarana", "Sarva Mūla · Śāstra Prakaraṇa"),
    ("upanishad", "Upaniṣad"),
    ("veda", "Veda / Saṁhitā"),
)
DISCOURSE_ROLE_CHOICES = (
    ("", "Unspecified"),
    ("mangala", "Maṅgala / Invocation"),
    ("purvapaksha", "Pūrvapakṣa / Objection"),
    ("siddhanta", "Siddhānta / Conclusion"),
    ("vyakhya", "Vyākhyā / Gloss"),
    ("pramana", "Śruti / Pramāṇa Citation"),
)
REGISTER_LABELS = dict(REGISTER_CHOICES)
DISCOURSE_ROLE_LABELS = dict(DISCOURSE_ROLE_CHOICES)
REGISTER_VALUES = frozenset(REGISTER_LABELS) - {""}
DISCOURSE_ROLE_VALUES = frozenset(DISCOURSE_ROLE_LABELS) - {""}
