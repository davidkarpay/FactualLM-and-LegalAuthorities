"""
Pydantic data models for Florida Statutes crawler and search system.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, HttpUrl, validator


class SubSection(BaseModel):
    """Represents a subsection within a statute section."""
    label: str = Field(..., description="Subsection label (e.g., '1', 'a', 'i')")
    text: str = Field(..., description="Full text content of this subsection")
    subsections: List['SubSection'] = Field(default_factory=list, description="Nested subsections")
    
    @validator('label')
    def validate_label(cls, v: str) -> str:
        """Validate subsection label format."""
        if not v or not isinstance(v, str):
            raise ValueError("Label must be a non-empty string")
        return v.strip()


class SectionText(BaseModel):
    """Normalized, nested structure of a statute section's text."""
    subsections: List[SubSection] = Field(default_factory=list, description="Top-level subsections")


class RawSection(BaseModel):
    """Raw section data before normalization."""
    section: str = Field(..., description="Section number (e.g., '97.012')")
    name: str = Field(..., description="Section title/catchline")
    text: str = Field(..., description="Raw text content")
    history: Optional[str] = Field(None, description="Legislative history notes")
    source_url: HttpUrl = Field(..., description="Source URL from Florida Senate")
    retrieved_at: datetime = Field(..., description="Timestamp when scraped")
    citation: str = Field(..., description="Bluebook citation (e.g., 'Fla. Stat. § 97.012 (2024)')")


class NormalizedSection(BaseModel):
    """Normalized section with structured text."""
    section: str = Field(..., description="Section number (e.g., '97.012')")
    name: str = Field(..., description="Section title/catchline")
    text: SectionText = Field(..., description="Normalized, nested text structure")
    history: Optional[str] = Field(None, description="Legislative history notes")
    source_url: HttpUrl = Field(..., description="Source URL from Florida Senate")
    retrieved_at: datetime = Field(..., description="Timestamp when scraped")
    citation: str = Field(..., description="Bluebook citation")
    
    @validator('section')
    def validate_section_format(cls, v: str) -> str:
        """Validate section number format."""
        if not v or '.' not in v:
            raise ValueError("Section must contain a period (e.g., '97.012')")
        return v


class Part(BaseModel):
    """Optional Part grouping within a Chapter."""
    part: str = Field(..., description="Part identifier (e.g., 'I', 'II')")
    name: str = Field(..., description="Part title")
    sections: List[Union[RawSection, NormalizedSection]] = Field(
        default_factory=list, description="Sections within this part"
    )


class Chapter(BaseModel):
    """Chapter containing sections or parts."""
    chapter: int = Field(..., description="Chapter number")
    name: str = Field(..., description="Chapter title")
    parts: List[Part] = Field(default_factory=list, description="Optional parts within chapter")
    sections: List[Union[RawSection, NormalizedSection]] = Field(
        default_factory=list, description="Sections directly under chapter"
    )
    
    @validator('chapter')
    def validate_chapter_number(cls, v: int) -> int:
        """Validate chapter number is positive."""
        if v <= 0:
            raise ValueError("Chapter number must be positive")
        return v


class Title(BaseModel):
    """Title containing multiple chapters."""
    title: str = Field(..., description="Title identifier (e.g., 'IX')")
    name: str = Field(..., description="Title name")
    chapters: List[Chapter] = Field(default_factory=list, description="Chapters within this title")
    
    @validator('title')
    def validate_title_format(cls, v: str) -> str:
        """Validate title format (Roman numerals)."""
        if not v or not v.strip():
            raise ValueError("Title must be non-empty")
        return v.strip().upper()


class StatutesHierarchy(BaseModel):
    """Complete hierarchy of Florida Statutes."""
    edition_year: int = Field(2024, description="Statute edition year")
    edition_note: str = Field("Including 2025C", description="Edition notes")
    retrieved_at: datetime = Field(..., description="When the hierarchy was built")
    titles: List[Title] = Field(..., description="All titles in the statutes")
    
    class Config:
        """Pydantic configuration."""
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class AnalyticsSection(BaseModel):
    """Flattened section record for analytics export (Parquet format).
    
    Used for data/parquet/fl_statutes_sections.parquet export:
    title_roman, title_name, chapter_num, chapter_name, part_name?, 
    section_code, section_name, label_path, text, citation, source_url, 
    retrieved_at, edition_year
    """
    title_roman: str = Field(..., description="Title identifier (e.g., 'IX')")
    title_name: str = Field(..., description="Title name")
    chapter_num: int = Field(..., description="Chapter number")
    chapter_name: str = Field(..., description="Chapter name")
    part_name: Optional[str] = Field(None, description="Part name if applicable")
    section_code: str = Field(..., description="Section number (e.g., '97.012')")
    section_name: str = Field(..., description="Section title")
    label_path: str = Field(..., description="Subsection path (e.g., '97.012>(1)>(a)')")
    text: str = Field(..., description="Text content of this subsection node")
    citation: str = Field(..., description="Bluebook citation")
    source_url: HttpUrl = Field(..., description="Source URL")
    retrieved_at: datetime = Field(..., description="Retrieval timestamp")
    edition_year: int = Field(2024, description="Edition year")


class FlatSection(BaseModel):
    """Flattened section record for analytics and search indexing.
    
    Matches the exact data model from the specification:
    {
      "title": "IX",
      "title_name": "ELECTORS AND ELECTIONS",
      "chapter": 97,
      "chapter_name": "QUALIFICATION AND REGISTRATION OF ELECTORS",
      "section": "97.012",
      "name": "Secretary of State as chief election officer.",
      "history": "...",
      "text": "raw text as scraped BEFORE normalization",
      "text_nested": { "subsections":[...] },
      "citation": "Fla. Stat. § 97.012 (2024)",
      "source_url": "https://www.flsenate.gov/Laws/Statutes/2024/0097.012",
      "retrieved_at": "...",
      "edition_year": 2024,
      "edition_note": "Including 2025C"
    }
    """
    title: str = Field(..., description="Title identifier (e.g., 'IX')")
    title_name: str = Field(..., description="Title name")
    chapter: int = Field(..., description="Chapter number")
    chapter_name: str = Field(..., description="Chapter name")
    section: str = Field(..., description="Section number (e.g., '97.012')")
    name: str = Field(..., description="Section title/catchline")
    history: Optional[str] = Field(None, description="Legislative history notes")
    text: str = Field(..., description="Raw text as scraped BEFORE normalization")
    text_nested: SectionText = Field(..., description="Normalized nested subsection structure")
    citation: str = Field(..., description="Bluebook citation")
    source_url: HttpUrl = Field(..., description="Source URL")
    retrieved_at: datetime = Field(..., description="Retrieval timestamp")
    edition_year: int = Field(2024, description="Edition year")
    edition_note: str = Field("Including 2025C", description="Edition notes")
    
    # Search-specific fields
    label_path: Optional[str] = Field(None, description="Subsection path (e.g., '97.012>(1)>(a)')")
    doc_id: Optional[str] = Field(None, description="Unique document ID for search")
    
    @validator('doc_id')
    def validate_doc_id(cls, v: Optional[str]) -> Optional[str]:
        """Validate document ID format."""
        if v and '_' not in v:
            raise ValueError("Document ID must contain underscores")
        return v


class IndexMetadata(BaseModel):
    """Metadata for FAISS search index."""
    model_name: str = Field(..., description="Embedding model name")
    dimension: int = Field(..., description="Vector dimension")
    normalize: bool = Field(True, description="Whether vectors are normalized")
    index_type: str = Field("IndexFlatIP", description="FAISS index type")
    created_at: datetime = Field(..., description="Index creation timestamp")
    num_vectors: int = Field(..., description="Number of vectors in index")
    version: str = Field("1.0", description="Index format version")


class SearchResult(BaseModel):
    """Search result for a single document."""
    id: str = Field(..., description="Document ID")
    score: float = Field(..., description="Similarity score")
    citation: str = Field(..., description="Legal citation")
    title: str = Field(..., description="Section title")
    label_path: str = Field(..., description="Subsection path")
    text: str = Field(..., description="Text content")
    snippet: Optional[str] = Field(None, description="Highlighted snippet")
    source_url: HttpUrl = Field(..., description="Source URL")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class SearchResponse(BaseModel):
    """Response from search API."""
    query: str = Field(..., description="Original search query")
    k: int = Field(..., description="Number of results requested")
    results: List[SearchResult] = Field(..., description="Search results")
    total_time_ms: float = Field(..., description="Total search time in milliseconds")
    filters_applied: Dict[str, str] = Field(default_factory=dict, description="Applied filters")


class ValidationError(BaseModel):
    """Validation error report."""
    section_id: str = Field(..., description="Section identifier")
    error_type: str = Field(..., description="Type of validation error")
    message: str = Field(..., description="Error description")
    severity: str = Field(..., description="Error severity (warning, error, critical)")


class ValidationReport(BaseModel):
    """Complete validation report."""
    total_titles: int = Field(..., description="Number of titles processed")
    total_chapters: int = Field(..., description="Number of chapters processed")
    total_sections: int = Field(..., description="Number of sections processed")
    validation_errors: List[ValidationError] = Field(default_factory=list)
    structure_summary: Dict[str, Any] = Field(default_factory=dict)
    generated_at: datetime = Field(..., description="Report generation time")
    
    @property
    def critical_errors(self) -> List[ValidationError]:
        """Get only critical errors."""
        return [e for e in self.validation_errors if e.severity == "critical"]
    
    @property
    def error_rate(self) -> float:
        """Calculate error rate as percentage."""
        if self.total_sections == 0:
            return 0.0
        return (len(self.validation_errors) / self.total_sections) * 100


class CoverageStats(BaseModel):
    """Coverage statistics for crawled data."""
    title_stats: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    total_titles: int = Field(..., description="Total titles found")
    total_chapters: int = Field(..., description="Total chapters found")
    total_sections: int = Field(..., description="Total sections found")
    missing_titles: List[str] = Field(default_factory=list)
    zero_section_chapters: List[str] = Field(default_factory=list)
    generated_at: datetime = Field(..., description="Stats generation time")


# Update forward references for recursive model
SubSection.model_rebuild()