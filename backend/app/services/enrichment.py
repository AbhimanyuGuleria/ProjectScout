"""Deterministic rule-based enrichment and taxonomy tagging.

Separates derived tags (``project_technologies``, ``project_domains``,
``project_categories``) and heuristic estimates (``difficulty_*``,
``estimated_duration``, ``hardware_*``) from raw source facts. Raw
``project_sources`` rows and factual ``projects`` fields are never modified.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel, SourceName
from app.models.projects import (
    Project,
    ProjectCategory,
    ProjectDomain,
    ProjectSource,
    ProjectTechnology,
)
from app.models.taxonomy import Category, Domain, Skill

ENRICHMENT_METHOD = "rule-v1"

# Explicit language / topic / library aliases -> canonical skill slugs.
_LANGUAGE_TO_SKILL: dict[str, str] = {
    "python": "python",
    "jupyter notebook": "jupyter",
    "typescript": "typescript",
    "javascript": "javascript",
    "rust": "rust",
    "go": "go",
    "golang": "go",
    "c": "c",
    "c++": "cpp",
    "cpp": "cpp",
    "c#": "csharp",
    "java": "java",
    "r": "r-lang",
    "sql": "sql",
    "shell": "bash",
    "bash": "bash",
    "solidity": "solidity",
    "matlab": "matlab",
    "verilog": "verilog",
    "systemverilog": "systemverilog",
    "dart": "flutter",
}

_SKILL_PATTERNS: dict[str, tuple[str, ...]] = {
    "python": ("python", "python3"),
    "pytorch": ("pytorch", "torch", "timm"),
    "tensorflow": ("tensorflow", "keras"),
    "jax": ("jax", "flax"),
    "hugging-face-transformers": ("transformers", "huggingface", "hugging face", "bert", "vit"),
    "scikit-learn": ("scikit-learn", "sklearn"),
    "numpy": ("numpy",),
    "pandas": ("pandas",),
    "scipy": ("scipy",),
    "opencv": ("opencv", "cv2"),
    "docker": ("docker", "dockerfile", "containerized"),
    "kubernetes": ("kubernetes", "k8s", "helm"),
    "fastapi": ("fastapi",),
    "django": ("django",),
    "react": ("react", "reactjs"),
    "nextjs": ("next.js", "nextjs"),
    "typescript": ("typescript",),
    "javascript": ("javascript",),
    "nodejs": ("node.js", "nodejs"),
    "postgresql": ("postgresql", "postgres", "pgvector"),
    "mongodb": ("mongodb",),
    "redis": ("redis",),
    "rust": ("rust",),
    "go": ("golang",),
    "cpp": ("c++", "cpp"),
    "java": ("java",),
    "sql": ("sql",),
    "jupyter": ("jupyter", "notebook", "notebooks"),
    "mlflow": ("mlflow",),
    "aws": ("aws", "amazon web services"),
    "azure": ("azure",),
    "gcp": ("gcp", "google cloud"),
    "terraform": ("terraform",),
    "linux": ("linux",),
    "bash": ("bash", "shell"),
    "flutter": ("flutter",),
    "react-native": ("react-native", "react native"),
    "arduino": ("arduino",),
    "raspberry-pi": ("raspberry pi", "raspberry-pi"),
    "ros": ("ros2", "robot operating system"),
    "fpga": ("fpga",),
    "verilog": ("verilog",),
    "systemverilog": ("systemverilog",),
    "qiskit": ("qiskit",),
    "solidity": ("solidity",),
    "matlab": ("matlab",),
    "simulink": ("simulink",),
    "r-lang": ("rstudio",),
    "latex": ("latex",),
    "apache-spark": ("pyspark", "apache spark"),
    "apache-airflow": ("airflow", "apache airflow"),
    "dbt": ("dbt",),
}

_ARXIV_CATEGORY_TO_DOMAINS: dict[str, tuple[str, ...]] = {
    "cs.cv": ("computer-vision", "artificial-intelligence", "machine-learning"),
    "cs.cl": ("natural-language-processing", "artificial-intelligence", "machine-learning"),
    "cs.lg": ("machine-learning", "artificial-intelligence"),
    "cs.ai": ("artificial-intelligence", "machine-learning"),
    "cs.ir": ("natural-language-processing", "artificial-intelligence"),
    "cs.ro": ("robotics-control", "artificial-intelligence"),
    "cs.cr": ("cybersecurity",),
    "cs.db": ("databases-data-engineering",),
    "cs.dc": ("systems-networking", "cloud-devops"),
    "cs.ni": ("systems-networking", "wireless-communications"),
    "cs.se": ("software-engineering",),
    "cs.hc": ("human-computer-interaction",),
    "stat.ml": ("machine-learning", "data-science"),
    "eess.iv": ("signal-image-processing", "computer-vision"),
    "eess.sp": ("signal-image-processing",),
    "eess.sy": ("robotics-control", "power-energy"),
    "quant-ph": ("quantum-computing",),
    "math.oc": ("mathematics-optimization",),
    "physics.flu-dyn": ("mechanical-cad", "scientific-computing"),
    "physics.ao-ph": ("environmental-climate", "scientific-computing"),
    "physics.geo-ph": ("remote-sensing-gis", "environmental-climate"),
    "q-bio.bm": ("biomedical-engineering", "health-bioinformatics"),
    "q-bio.qm": ("biomedical-engineering", "health-bioinformatics"),
}

_HF_PIPELINE_TO_DOMAINS: dict[str, tuple[str, ...]] = {
    "text-classification": ("natural-language-processing", "machine-learning"),
    "fill-mask": ("natural-language-processing", "machine-learning"),
    "question-answering": ("natural-language-processing", "artificial-intelligence"),
    "token-classification": ("natural-language-processing", "machine-learning"),
    "text-generation": ("natural-language-processing", "artificial-intelligence"),
    "automatic-speech-recognition": ("signal-image-processing", "artificial-intelligence"),
    "text-to-speech": ("signal-image-processing", "artificial-intelligence"),
    "image-classification": ("computer-vision", "machine-learning"),
    "object-detection": ("computer-vision", "machine-learning"),
    "image-segmentation": ("computer-vision", "machine-learning"),
}

_DOMAIN_PATTERNS: dict[str, tuple[str, ...]] = {
    "artificial-intelligence": ("artificial intelligence", "agent", "agents", "llm", "llms", "rag"),
    "machine-learning": ("machine learning", "deep learning", "neural network", "transformer"),
    "natural-language-processing": (
        "nlp",
        "natural language",
        "retrieval augmented",
        "retrieval-augmented",
        "rag",
        "graphrag",
        "lightrag",
        "question answering",
        "squad",
        "bert",
        "language model",
        "llm",
        "lyrics",
        "speech",
        "vits",
        "tts",
    ),
    "computer-vision": (
        "computer vision",
        "vision transformer",
        "vit",
        "image classification",
        "image model",
        "grad-cam",
        "cam",
        "segmentation",
        "object detection",
        "multimodal",
        "image models",
    ),
    "medical-imaging": (
        "medical imaging",
        "x-ray",
        "mri",
        "ct scan",
        "radiology",
        "histopathology",
    ),
    "health-bioinformatics": ("bioinformatics", "genomics", "clinical", "healthcare"),
    "data-science": ("data science", "analytics", "dataset", "visualization", "tabular"),
    "databases-data-engineering": ("database", "pgvector", "vector database", "etl", "ragflow"),
    "cloud-devops": ("devops", "cloud", "kubernetes", "docker", "deployment"),
    "cybersecurity": ("cybersecurity", "security", "vulnerability", "intrusion", "malware"),
    "software-engineering": ("framework", "library", "sdk", "api", "tooling", "workflow"),
    "systems-networking": ("distributed", "systems", "networking", "ring buffer", "telemetry"),
    "robotics-control": ("robotics", "robot", "slam", "control"),
    "signal-image-processing": ("audio", "speech", "acoustic", "signal processing", "ctc"),
    "quantum-computing": ("quantum", "qubit", "qiskit"),
    "web-mobile": ("web app", "frontend", "mobile app", "react", "nextjs"),
    "scientific-computing": ("simulation", "scientific computing", "numerical"),
    "embedded-iot": ("embedded", "iot", "microcontroller", "firmware", "esp32", "arduino"),
    "blockchain-decentralized": ("blockchain", "smart contract", "ethereum", "web3", "solidity"),
    "mechanical-cad": (
        "mechanical",
        "freecad",
        "cad",
        "solidworks",
        "openscad",
        "finite element",
        "fea",
        "cfd",
        "openfoam",
        "cnc",
        "3d printing",
        "thermodynamics",
        "kinematics",
        "fluid dynamics",
        "structural mechanics",
    ),
    "civil-infrastructure": (
        "civil engineering",
        "structural analysis",
        "structural engineering",
        "bim",
        "ifc",
        "concrete",
        "bridge",
        "seismic",
        "earthquake",
        "construction",
        "traffic simulation",
        "urban planning",
        "hydrology",
        "geotechnical",
        "pavement",
        "truss",
    ),
    "power-energy": (
        "power grid",
        "power system",
        "smart grid",
        "solar",
        "photovoltaic",
        "battery management",
        "bms",
        "inverter",
        "microgrid",
        "wind turbine",
        "energy management",
        "motor control",
        "ev charging",
        "power electronics",
    ),
    "vlsi-hardware": (
        "vlsi",
        "fpga",
        "verilog",
        "systemverilog",
        "vhdl",
        "asic",
        "risc-v",
        "kicad",
        "pcb",
        "rtl",
        "chip design",
        "openlane",
    ),
    "biomedical-engineering": (
        "biomedical",
        "prosthetic",
        "ecg",
        "eeg",
        "emg",
        "wearable sensor",
        "biosensor",
        "medical device",
        "bioengineering",
        "biomechanics",
    ),
    "environmental-climate": (
        "climate",
        "environmental",
        "sustainability",
        "carbon",
        "air quality",
        "pollution",
        "water quality",
        "groundwater",
        "agriculture",
        "crop",
        "wildfire",
        "flood",
        "renewable energy",
    ),
    "remote-sensing-gis": (
        "gis",
        "remote sensing",
        "geospatial",
        "satellite",
        "qgis",
        "postgis",
        "leaflet",
        "shapefile",
        "lidar",
        "dem",
        "sentinel",
        "landsat",
    ),
    "mathematics-optimization": (
        "optimization",
        "linear programming",
        "convex optimization",
        "operations research",
        "stochastic",
        "numerical solver",
        "monte carlo",
        "differential equation",
        "graph theory",
    ),
}


@dataclass(frozen=True, slots=True)
class TagMatch:
    slug: str
    confidence: float


@dataclass(frozen=True, slots=True)
class EnrichmentResult:
    technologies: tuple[TagMatch, ...]
    domains: tuple[TagMatch, ...]
    categories: tuple[TagMatch, ...]
    difficulty_level: DifficultyLevel
    difficulty_confidence: float
    estimated_duration: DurationBucket
    duration_confidence: float
    hardware_level: HardwareLevel
    hardware_confidence: float
    method: str = ENRICHMENT_METHOD


@dataclass(frozen=True, slots=True)
class EnrichmentSummary:
    method: str
    examined: int
    enriched: int
    skipped: int
    tags_written: int
    project_ids: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "examined": self.examined,
            "enriched": self.enriched,
            "skipped": self.skipped,
            "tags_written": self.tags_written,
            "project_ids": self.project_ids,
        }


def _phrase_matches(text: str, phrase: str) -> bool:
    escaped = re.escape(phrase)
    return bool(re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", text))


def _record_best(target: dict[str, float], slug: str, confidence: float) -> None:
    if confidence > target.get(slug, 0.0):
        target[slug] = round(min(1.0, max(0.0, confidence)), 2)


def _collect_source_signals(
    sources: Sequence[tuple[SourceName, dict[str, Any] | None]],
) -> tuple[set[str], set[str], set[str], set[str], set[str]]:
    topics: set[str] = set()
    arxiv_cats: set[str] = set()
    hf_tags: set[str] = set()
    hf_libs: set[str] = set()
    hf_pipelines: set[str] = set()

    for source_name, attribution in sources:
        if not isinstance(attribution, dict):
            continue
        if source_name == SourceName.GITHUB:
            raw_topics = attribution.get("topics")
            if isinstance(raw_topics, list):
                for item in raw_topics:
                    if isinstance(item, str) and item.strip():
                        topics.add(item.strip().lower())
        elif source_name == SourceName.ARXIV:
            for key in ("primary_category",):
                val = attribution.get(key)
                if isinstance(val, str) and val.strip():
                    arxiv_cats.add(val.strip().lower())
            raw_cats = attribution.get("categories")
            if isinstance(raw_cats, list):
                for item in raw_cats:
                    if isinstance(item, str) and item.strip():
                        arxiv_cats.add(item.strip().lower())
        elif source_name == SourceName.HUGGINGFACE:
            raw_lib = attribution.get("library_name")
            if isinstance(raw_lib, str) and raw_lib.strip():
                hf_libs.add(raw_lib.strip().lower())
            raw_pipe = attribution.get("pipeline_tag")
            if isinstance(raw_pipe, str) and raw_pipe.strip():
                hf_pipelines.add(raw_pipe.strip().lower())
            raw_tags = attribution.get("tags")
            if isinstance(raw_tags, list):
                for item in raw_tags:
                    if isinstance(item, str) and item.strip():
                        hf_tags.add(item.strip().lower())

    return topics, arxiv_cats, hf_tags, hf_libs, hf_pipelines


def extract_enrichment(
    *,
    title: str,
    summary: str | None,
    description: str | None,
    primary_language: str | None,
    stars_count: int | None,
    sources: Sequence[tuple[SourceName, dict[str, Any] | None]],
    valid_skills: frozenset[str],
    valid_domains: frozenset[str],
    valid_categories: frozenset[str],
) -> EnrichmentResult:
    """Deterministically infer derived tags and heuristic estimates from stored facts."""
    combined_text = " ".join(
        part for part in (title, summary or "", description or "") if part
    ).lower()
    topics, arxiv_cats, hf_tags, hf_libs, hf_pipelines = _collect_source_signals(sources)
    structured_tokens = topics | hf_tags | hf_libs | hf_pipelines
    structured_blob = " ".join(sorted(structured_tokens))
    source_types = {source_name for source_name, _ in sources}
    hf_resource_types = {
        str(attr.get("resource_type", "")).lower()
        for src, attr in sources
        if src == SourceName.HUGGINGFACE and isinstance(attr, dict)
    }

    skills: dict[str, float] = {}
    domains: dict[str, float] = {}
    categories: dict[str, float] = {}

    # 1) Technologies / skills
    if primary_language:
        mapped = _LANGUAGE_TO_SKILL.get(primary_language.strip().lower())
        if mapped and mapped in valid_skills:
            _record_best(skills, mapped, 0.95)

    for lib in hf_libs:
        if lib in _SKILL_PATTERNS and lib in valid_skills:
            _record_best(skills, lib, 0.92)
        elif "transformers" in lib and "hugging-face-transformers" in valid_skills:
            _record_best(skills, "hugging-face-transformers", 0.94)
        elif lib in {"pytorch", "torch"} and "pytorch" in valid_skills:
            _record_best(skills, "pytorch", 0.94)

    for slug, patterns in _SKILL_PATTERNS.items():
        if slug not in valid_skills:
            continue
        for pat in patterns:
            if pat in structured_tokens or _phrase_matches(structured_blob, pat):
                _record_best(skills, slug, 0.88)
                break
            if _phrase_matches(combined_text, pat):
                _record_best(skills, slug, 0.76)

    # 2) Domains
    for cat in arxiv_cats:
        for dom_slug in _ARXIV_CATEGORY_TO_DOMAINS.get(cat, ()):
            if dom_slug in valid_domains:
                _record_best(domains, dom_slug, 0.92)

    for pipe in hf_pipelines:
        for dom_slug in _HF_PIPELINE_TO_DOMAINS.get(pipe, ()):
            if dom_slug in valid_domains:
                _record_best(domains, dom_slug, 0.90)

    for slug, patterns in _DOMAIN_PATTERNS.items():
        if slug not in valid_domains:
            continue
        for pat in patterns:
            if pat in structured_tokens or _phrase_matches(structured_blob, pat):
                _record_best(domains, slug, 0.86)
                break
            if _phrase_matches(combined_text, pat):
                _record_best(domains, slug, 0.74)

    # 3) Categories
    if SourceName.ARXIV in source_types and "research" in valid_categories:
        _record_best(categories, "research", 0.95)
    if "dataset" in hf_resource_types and "data" in valid_categories:
        _record_best(categories, "data", 0.95)
    if "model" in hf_resource_types and "research" in valid_categories:
        _record_best(categories, "research", 0.85)
    if (
        _phrase_matches(combined_text, "benchmark") or _phrase_matches(combined_text, "evaluation")
    ) and "benchmark" in valid_categories:
        _record_best(categories, "benchmark", 0.78)
    if (
        _phrase_matches(combined_text, "framework") or _phrase_matches(combined_text, "library")
    ) and "tooling" in valid_categories:
        _record_best(categories, "tooling", 0.76)
    if (
        _phrase_matches(combined_text, "application")
        or _phrase_matches(combined_text, "chatbot")
        or _phrase_matches(combined_text, "dashboard")
        or _phrase_matches(combined_text, "ragflow")
        or _phrase_matches(combined_text, "verba")
    ) and "application" in valid_categories:
        _record_best(categories, "application", 0.74)
    if (
        _phrase_matches(combined_text, "distributed") or _phrase_matches(combined_text, "database")
    ) and "systems" in valid_categories:
        _record_best(categories, "systems", 0.72)
    if not categories and SourceName.GITHUB in source_types and "tooling" in valid_categories:
        _record_best(categories, "tooling", 0.62)

    # 4) Heuristic difficulty / duration / hardware estimates (clearly non-factual)
    is_beginner = any(
        _phrase_matches(combined_text, kw)
        for kw in ("beginner", "tutorial", "learn ", "learn-", "introductory", "starter", "course")
    )
    is_research_or_large = (
        SourceName.ARXIV in source_types
        or (stars_count is not None and stars_count >= 15000)
        or any(
            _phrase_matches(combined_text, kw)
            for kw in ("production", "enterprise", "distributed", "pretraining", "fine-tuning")
        )
    )
    if is_beginner:
        difficulty = DifficultyLevel.BEGINNER
        diff_conf = 0.72
        duration = DurationBucket.UP_TO_1_MONTH
        dur_conf = 0.64
    elif is_research_or_large:
        difficulty = DifficultyLevel.ADVANCED
        diff_conf = 0.66
        duration = DurationBucket.THREE_PLUS_MONTHS
        dur_conf = 0.60
    else:
        difficulty = DifficultyLevel.INTERMEDIATE
        diff_conf = 0.58
        duration = DurationBucket.ONE_TO_3_MONTHS
        dur_conf = 0.56

    needs_gpu = any(
        slug in skills for slug in ("pytorch", "tensorflow", "jax", "hugging-face-transformers")
    ) or any(
        dom in domains
        for dom in ("computer-vision", "medical-imaging", "natural-language-processing")
    )
    if needs_gpu and "dataset" not in hf_resource_types:
        hardware = HardwareLevel.GPU
        hw_conf = 0.68
    elif SourceName.GITHUB in source_types or "dataset" in hf_resource_types:
        hardware = HardwareLevel.BASIC
        hw_conf = 0.64
    else:
        hardware = HardwareLevel.NONE
        hw_conf = 0.55

    return EnrichmentResult(
        technologies=tuple(TagMatch(k, v) for k, v in sorted(skills.items())),
        domains=tuple(TagMatch(k, v) for k, v in sorted(domains.items())),
        categories=tuple(TagMatch(k, v) for k, v in sorted(categories.items())),
        difficulty_level=difficulty,
        difficulty_confidence=diff_conf,
        estimated_duration=duration,
        duration_confidence=dur_conf,
        hardware_level=hardware,
        hardware_confidence=hw_conf,
    )


async def enrich_projects(
    db: AsyncSession,
    *,
    project_ids: Sequence[UUID] | None = None,
    limit: int = 100,
    force: bool = False,
) -> EnrichmentSummary:
    """Apply deterministic tags and heuristic estimates to stored projects."""
    skills_by_slug = {row.slug: row.id for row in (await db.scalars(select(Skill))).all()}
    domains_by_slug = {row.slug: row.id for row in (await db.scalars(select(Domain))).all()}
    categories_by_slug = {row.slug: row.id for row in (await db.scalars(select(Category))).all()}

    stmt = select(Project).order_by(Project.created_at.asc(), Project.id.asc())
    if project_ids:
        stmt = stmt.where(Project.id.in_(list(project_ids)))
    else:
        stmt = stmt.limit(max(1, limit))
    projects = (await db.scalars(stmt)).all()

    if not projects:
        return EnrichmentSummary(
            method=ENRICHMENT_METHOD,
            examined=0,
            enriched=0,
            skipped=0,
            tags_written=0,
            project_ids=[],
        )

    pids = [p.id for p in projects]
    sources = (
        await db.scalars(select(ProjectSource).where(ProjectSource.project_id.in_(pids)))
    ).all()
    sources_by_project: dict[UUID, list[tuple[SourceName, dict[str, Any] | None]]] = {}
    for src in sources:
        sources_by_project.setdefault(src.project_id, []).append((src.source, src.attribution))

    now = datetime.now(UTC)
    enriched = 0
    skipped = 0
    tags_written = 0
    enriched_ids: list[str] = []

    for project in projects:
        if not force and project.enrichment_method == ENRICHMENT_METHOD and project.enriched_at:
            skipped += 1
            continue

        result = extract_enrichment(
            title=project.title,
            summary=project.summary,
            description=project.description,
            primary_language=project.primary_language,
            stars_count=project.stars_count,
            sources=sources_by_project.get(project.id, ()),
            valid_skills=frozenset(skills_by_slug),
            valid_domains=frozenset(domains_by_slug),
            valid_categories=frozenset(categories_by_slug),
        )

        # Replace only rule-v1 derived tags so any future manual/other tags remain intact.
        await db.execute(
            delete(ProjectTechnology).where(
                ProjectTechnology.project_id == project.id,
                ProjectTechnology.derivation_method == ENRICHMENT_METHOD,
            )
        )
        await db.execute(
            delete(ProjectDomain).where(
                ProjectDomain.project_id == project.id,
                ProjectDomain.derivation_method == ENRICHMENT_METHOD,
            )
        )
        await db.execute(
            delete(ProjectCategory).where(
                ProjectCategory.project_id == project.id,
                ProjectCategory.derivation_method == ENRICHMENT_METHOD,
            )
        )

        for match in result.technologies:
            db.add(
                ProjectTechnology(
                    project_id=project.id,
                    skill_id=skills_by_slug[match.slug],
                    derivation_method=ENRICHMENT_METHOD,
                    confidence=match.confidence,
                    derived_at=now,
                )
            )
            tags_written += 1
        for match in result.domains:
            db.add(
                ProjectDomain(
                    project_id=project.id,
                    domain_id=domains_by_slug[match.slug],
                    derivation_method=ENRICHMENT_METHOD,
                    confidence=match.confidence,
                    derived_at=now,
                )
            )
            tags_written += 1
        for match in result.categories:
            db.add(
                ProjectCategory(
                    project_id=project.id,
                    category_id=categories_by_slug[match.slug],
                    derivation_method=ENRICHMENT_METHOD,
                    confidence=match.confidence,
                    derived_at=now,
                )
            )
            tags_written += 1

        project.difficulty_level = result.difficulty_level
        project.difficulty_confidence = result.difficulty_confidence
        project.estimated_duration = result.estimated_duration
        project.duration_confidence = result.duration_confidence
        project.hardware_level = result.hardware_level
        project.hardware_confidence = result.hardware_confidence
        project.enrichment_method = ENRICHMENT_METHOD
        project.enriched_at = now
        enriched += 1
        enriched_ids.append(str(project.id))

    await db.commit()
    return EnrichmentSummary(
        method=ENRICHMENT_METHOD,
        examined=len(projects),
        enriched=enriched,
        skipped=skipped,
        tags_written=tags_written,
        project_ids=enriched_ids,
    )
