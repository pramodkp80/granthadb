"""
GranthaDB Models
================
SQLAlchemy ORM models.

Hierarchy:
  Grantha  (scripture / book)
    └─ Shloka     (verse)
         └─ Teeka      (commentary on a shloka)
              └─ Tippani   (annotation on a teeka, with its own author)
"""

from datetime import datetime
from sqlalchemy import (
    create_engine, Column, Integer, String, Text, DateTime,
    ForeignKey, UniqueConstraint, JSON
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

Base = declarative_base()


class Grantha(Base):
    """
    One row per scripture / book.
    The grantha_name is used as the logical 'table' identifier.
    """
    __tablename__ = "granthas"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    grantha_name = Column(String(200), unique=True, nullable=False)
    author       = Column(String(200), default="")
    description  = Column(Text, default="")
    register     = Column(String(40), default="")
    created_at   = Column(DateTime, default=datetime.utcnow)

    shlokas      = relationship("Shloka", back_populates="grantha",
                                cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Grantha id={self.id} name={self.grantha_name!r}>"


class Shloka(Base):
    """
    One row per shloka. All four major sections are stored as
    dedicated columns for easy retrieval and search.

    word_meanings is stored as a JSON list of dicts:
        [{"word": "Namah", "script_word": "ನಮಸ್", "meaning": "Salutations / Bowing down"}, ...]
    """
    __tablename__ = "shlokas"
    __table_args__ = (
        UniqueConstraint("grantha_id", "shloka_number", name="uq_grantha_shloka"),
    )

    id                  = Column(Integer, primary_key=True, autoincrement=True)
    grantha_id          = Column(Integer, ForeignKey("granthas.id"), nullable=False, index=True)
    shloka_number       = Column(String(20), nullable=False)        # e.g. "1", "2.3"

    # --- Original text ---
    original_text           = Column(Text, default="")                  # Devanagari / source script
    transliteration         = Column(Text, default="")                  # IAST / Roman
    kannada_transliteration = Column(Text, default="")                  # Kannada script transliteration

    padaccheda              = Column(Text, default="")
    anvaya                  = Column(Text, default="")

    # --- Translation sections ---
    english_translation     = Column(Text, default="")                  # full verse meaning
    kannada_anuvada         = Column(Text, default="")                  # Kannada translation / anuvada
    word_meanings           = Column(JSON, default=list)                # list of word dicts
    overall_summary         = Column(Text, default="")                  # paragraph summary

    # --- Metadata ---
    created_at          = Column(DateTime, default=datetime.utcnow)
    updated_at          = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    grantha             = relationship("Grantha", back_populates="shlokas")
    teekas              = relationship("Teeka", back_populates="shloka",
                                       cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Shloka grantha_id={self.grantha_id} no={self.shloka_number!r}>"


class Teeka(Base):
    """
    Commentary (Teeka) on a Shloka.
    Same content structure as Shloka; linked to a specific Shloka.
    """
    __tablename__ = "teekas"
    __table_args__ = (
        UniqueConstraint("shloka_id", "teeka_number", name="uq_shloka_teeka"),
    )

    id                  = Column(Integer, primary_key=True, autoincrement=True)
    shloka_id           = Column(Integer, ForeignKey("shlokas.id"), nullable=False, index=True)
    teeka_number        = Column(String(20), nullable=False)        # e.g. "1", "1.1"
    teeka_author        = Column(String(200), default="")           # author of this commentary
    discourse_role      = Column(String(40), default="")

    original_text           = Column(Text, default="")
    transliteration         = Column(Text, default="")
    kannada_transliteration = Column(Text, default="")
    padaccheda              = Column(Text, default="")
    anvaya                  = Column(Text, default="")
    english_translation     = Column(Text, default="")
    kannada_anuvada         = Column(Text, default="")
    word_meanings           = Column(JSON, default=list)
    overall_summary         = Column(Text, default="")

    created_at          = Column(DateTime, default=datetime.utcnow)
    updated_at          = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    shloka              = relationship("Shloka", back_populates="teekas")
    tippani_list        = relationship("Tippani", back_populates="teeka",
                                       cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Teeka shloka_id={self.shloka_id} no={self.teeka_number!r}>"


class Tippani(Base):
    """
    Annotation (Tippani) on a Teeka.
    Same content structure as Shloka/Teeka; has its own tippani_author field.
    Linked to a specific Teeka.
    """
    __tablename__ = "tippani"
    __table_args__ = (
        UniqueConstraint("teeka_id", "tippani_number", name="uq_teeka_tippani"),
    )

    id                  = Column(Integer, primary_key=True, autoincrement=True)
    teeka_id            = Column(Integer, ForeignKey("teekas.id"), nullable=False, index=True)
    tippani_number      = Column(String(20), nullable=False)        # e.g. "1", "1.1"
    tippani_author      = Column(String(200), default="")           # author of this annotation
    discourse_role      = Column(String(40), default="")

    original_text           = Column(Text, default="")
    transliteration         = Column(Text, default="")
    kannada_transliteration = Column(Text, default="")
    padaccheda              = Column(Text, default="")
    anvaya                  = Column(Text, default="")
    english_translation     = Column(Text, default="")
    kannada_anuvada         = Column(Text, default="")
    word_meanings           = Column(JSON, default=list)
    overall_summary         = Column(Text, default="")

    created_at          = Column(DateTime, default=datetime.utcnow)
    updated_at          = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    teeka               = relationship("Teeka", back_populates="tippani_list")

    def __repr__(self):
        return f"<Tippani teeka_id={self.teeka_id} no={self.tippani_number!r}>"


def get_engine(db_url: str):
    return create_engine(db_url, echo=False, future=True)


def init_db(db_url: str):
    """Create all tables if they don't exist yet."""
    engine = get_engine(db_url)
    Base.metadata.create_all(engine)
    return engine


def get_session(engine):
    Session = sessionmaker(bind=engine, autoflush=True, autocommit=False)
    return Session()
