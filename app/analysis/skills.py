"""Skill canonicalisation and deterministic extraction.

The lexicon serves two purposes:
* merging spelling variants ("Postgres", "postgresql" -> "PostgreSQL"), including
  variants the LLM returns, and
* a fallback extractor when the LLM is unavailable or fails for a batch.

Skills are always counted at most once per posting.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping

from app.schemas.analysis import SkillCount

# canonical name -> aliases (matched case-insensitively on word boundaries)
SKILL_LEXICON: dict[str, list[str]] = {
    # data & analytics
    "SQL": ["sql"],
    "PostgreSQL": ["postgresql", "postgres", "postgre sql", "psql"],
    "MySQL": ["mysql", "my sql"],
    "SQL Server": ["sql server", "mssql", "ms sql", "t-sql", "tsql"],
    "Oracle Database": ["oracle db", "oracle database", "pl/sql", "plsql"],
    "NoSQL": ["nosql"],
    "MongoDB": ["mongodb", "mongo db", "mongo"],
    "Excel": ["excel", "ms excel", "microsoft excel", "advanced excel", "spreadsheets"],
    "VBA": ["vba", "excel macros"],
    "Power BI": ["power bi", "powerbi", "power-bi", "pbi"],
    "Tableau": ["tableau"],
    "Looker": ["looker", "looker studio"],
    "Python": ["python", "python3"],
    "R": [],  # matched by a dedicated case-sensitive pattern below
    "SAS": ["sas"],
    "SPSS": ["spss"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "scikit-learn": ["scikit-learn", "scikit learn", "sklearn"],
    "Statistics": [
        "statistics",
        "statistical analysis",
        "statistical modelling",
        "statistical modeling",
        "hypothesis testing",
    ],
    "A/B Testing": ["a/b testing", "ab testing", "a/b tests", "experimentation"],
    "Data Visualization": [
        "data visualization",
        "data visualisation",
        "dashboards",
        "dashboarding",
    ],
    "Data Modeling": ["data modeling", "data modelling", "dimensional modeling"],
    "ETL": ["etl", "elt", "data pipelines", "data pipeline"],
    "Data Warehousing": ["data warehousing", "data warehouse"],
    "Snowflake": ["snowflake"],
    "BigQuery": ["bigquery", "big query"],
    "Redshift": ["redshift"],
    "Databricks": ["databricks"],
    "Apache Spark": ["spark", "pyspark", "apache spark"],
    "Apache Airflow": ["airflow", "apache airflow"],
    "dbt": ["dbt"],
    "Hadoop": ["hadoop", "hive"],
    "Apache Kafka": ["kafka", "apache kafka"],
    "Google Analytics": ["google analytics", "ga4"],
    "Machine Learning": ["machine learning", "ml models"],
    "Deep Learning": ["deep learning", "neural networks"],
    "NLP": ["nlp", "natural language processing"],
    "TensorFlow": ["tensorflow"],
    "PyTorch": ["pytorch"],
    "LLMs": ["llm", "llms", "large language models", "generative ai", "genai"],
    # software engineering
    "Java": ["java"],
    "JavaScript": ["javascript", "js", "ecmascript"],
    "TypeScript": ["typescript"],
    "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp"],
    ".NET": [".net", "dotnet", "asp.net", ".net core"],
    "Go": ["golang"],
    "Rust": [],
    "Ruby on Rails": ["ruby on rails", "rails"],
    "PHP": ["php"],
    "Kotlin": ["kotlin"],
    "Swift": ["swiftui"],
    "React": ["react", "react.js", "reactjs"],
    "Angular": ["angular", "angularjs"],
    "Vue.js": ["vue", "vue.js", "vuejs"],
    "Node.js": ["node.js", "nodejs"],
    "Django": ["django"],
    "Flask": ["flask"],
    "FastAPI": ["fastapi"],
    "Spring Boot": ["spring boot", "springboot", "spring framework"],
    "REST APIs": ["rest api", "rest apis", "restful", "restful apis", "rest services"],
    "GraphQL": ["graphql"],
    "Microservices": ["microservices", "micro-services", "microservice architecture"],
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure", "microsoft azure"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Docker": ["docker", "containerization", "containerisation"],
    "Kubernetes": ["kubernetes", "k8s", "eks", "aks", "gke"],
    "Terraform": ["terraform"],
    "CI/CD": ["ci/cd", "ci cd", "continuous integration", "github actions", "jenkins"],
    "Git": ["git", "github", "gitlab"],
    "Linux": ["linux", "unix"],
    "System Design": ["system design", "distributed systems"],
    "Testing": ["unit testing", "test automation", "tdd", "pytest", "junit"],
    # engineering disciplines
    "AutoCAD": ["autocad", "auto cad"],
    "Revit": ["revit"],
    "Civil 3D": ["civil 3d", "civil3d"],
    "STAAD Pro": ["staad pro", "staad.pro", "staad"],
    "ETABS": ["etabs"],
    "Structural Analysis": ["structural analysis", "structural design"],
    "Surveying": ["surveying", "land survey", "topographic survey"],
    "Cost Estimation": ["cost estimation", "estimating", "quantity takeoff", "boq"],
    "Primavera P6": ["primavera", "primavera p6", "p6"],
    "MS Project": ["ms project", "microsoft project"],
    "SolidWorks": ["solidworks", "solid works"],
    "CATIA": ["catia"],
    "Creo": ["creo", "pro/e", "pro engineer"],
    "ANSYS": ["ansys", "finite element analysis", "fea"],
    "MATLAB": ["matlab", "simulink"],
    "GD&T": ["gd&t", "geometric dimensioning"],
    "HVAC": ["hvac"],
    "PLC": ["plc", "programmable logic controller"],
    "SCADA": ["scada"],
    "Embedded C": ["embedded c", "embedded systems", "firmware"],
    "PCB Design": ["pcb design", "pcb layout", "altium"],
    "Circuit Design": ["circuit design", "analog design", "power electronics"],
    "Lean Manufacturing": ["lean manufacturing", "kaizen"],
    "Six Sigma": ["six sigma", "6 sigma", "dmaic"],
    "Quality Control": ["quality control", "qa/qc", "qc", "quality assurance"],
    "OSHA Compliance": ["osha", "health and safety", "hse"],
    # business & ways of working
    "Agile": ["agile", "scrum", "kanban"],
    "Jira": ["jira", "confluence"],
    "Project Management": ["project management", "pmp"],
    "Stakeholder Management": [
        "stakeholder management",
        "stakeholder engagement",
        "working with stakeholders",
    ],
    "Communication": [
        "communication skills",
        "written and verbal communication",
        "excellent communication",
        "strong communication",
    ],
    "Problem Solving": ["problem solving", "problem-solving", "analytical thinking"],
    "SAP": ["sap", "sap erp", "s/4hana"],
    "Salesforce": ["salesforce", "sfdc"],
    "Financial Modeling": ["financial modeling", "financial modelling"],
}

# Canonical names that are ordinary English words (or single letters) are not matched
# on their own; only their listed aliases, or a case-sensitive pattern, count.
_NO_BARE_CANONICAL = {"Go", "R", "Communication", "Testing", "Swift", "Rust"}
_CASE_SENSITIVE = {
    "Swift": re.compile(r"(?<![A-Za-z])Swift(?![A-Za-z])"),
    "Rust": re.compile(r"(?<![A-Za-z])Rust(?![A-Za-z])"),
}
# ...and only when the posting also has a programming context.
_REQUIRED_CONTEXT = {
    "Swift": re.compile(r"\b(iOS|Xcode|Objective-C|SwiftUI|Apple)\b"),
    "Rust": re.compile(r"\b(programming|systems|Cargo|backend|developer|software)\b", re.I),
}
_R_PATTERN = re.compile(r"(?<![A-Za-z0-9&/])R(?![A-Za-z0-9&+#/])(?=[\s,;.)]|$)")


def _squash(text: str) -> str:
    """Key used to merge spelling variants: lower-case, keep only letters, digits, + and #."""
    return re.sub(r"[^a-z0-9+#]", "", text.lower())


_ALIAS_TO_CANONICAL: dict[str, str] = {}
for _canonical, _aliases in SKILL_LEXICON.items():
    for _alias in [_canonical, *_aliases]:
        _ALIAS_TO_CANONICAL.setdefault(_squash(_alias), _canonical)


def _alias_pattern(alias: str) -> re.Pattern[str]:
    return re.compile(
        r"(?<![A-Za-z0-9+#.])" + re.escape(alias) + r"(?![A-Za-z0-9+#])", re.IGNORECASE
    )


_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (canonical, _alias_pattern(alias))
    for canonical, aliases in SKILL_LEXICON.items()
    for alias in sorted(
        set(aliases) | ({canonical.lower()} if canonical not in _NO_BARE_CANONICAL else set()),
        key=len,
        reverse=True,
    )
]


def canonicalize_skill(raw: str) -> str | None:
    """Map a skill string to its canonical display name; None if it is not usable."""
    text = " ".join(raw.strip().strip(".,;:-").split())
    if not text or len(text) > 60 or not re.search(r"[A-Za-z]", text):
        return None
    key = _squash(text)
    if key in _ALIAS_TO_CANONICAL:
        return _ALIAS_TO_CANONICAL[key]
    if len(key) > 4 and key.endswith("s") and not key.endswith("ss"):
        singular = key[:-1]
        if singular in _ALIAS_TO_CANONICAL:
            return _ALIAS_TO_CANONICAL[singular]
    # Unknown skill: keep acronyms/mixed case as written, otherwise title-case.
    return text if any(c.isupper() for c in text[1:]) or text.isupper() else text.title()


def merge_key(skill: str) -> str:
    """Grouping key for unknown skills so 'Data-Ops' and 'data ops' land together."""
    key = _squash(skill)
    if len(key) > 4 and key.endswith("s") and not key.endswith("ss"):
        key = key[:-1]
    return key


def extract_skills_lexicon(text: str) -> set[str]:
    """Deterministic extraction: every lexicon skill mentioned in the text."""
    found = {canonical for canonical, pattern in _PATTERNS if pattern.search(text)}
    found |= {
        canonical
        for canonical, pattern in _CASE_SENSITIVE.items()
        if pattern.search(text) and _REQUIRED_CONTEXT[canonical].search(text)
    }
    if _R_PATTERN.search(text) and re.search(
        r"\b(Python|SQL|statistic|programming|SAS)", text, re.IGNORECASE
    ):
        found.add("R")
    return found


def skill_is_grounded(skill: str, text: str) -> bool:
    """True when the posting text actually mentions the skill (or a known alias).

    Used to drop LLM-extracted skills that do not appear in the posting.
    """
    canonical = canonicalize_skill(skill)
    if canonical is None:
        return False
    if canonical == "R":
        return bool(_R_PATTERN.search(text))
    if canonical in _CASE_SENSITIVE:
        return bool(_CASE_SENSITIVE[canonical].search(text))
    aliases = {skill, canonical, *SKILL_LEXICON.get(canonical, [])}
    if any(_alias_pattern(a).search(text) for a in aliases if a):
        return True
    # Unknown multi-word skills: accept if every word appears in the text.
    words = [w for w in re.findall(r"[a-z0-9+#]+", skill.lower()) if len(w) > 2]
    lowered = text.lower()
    return bool(words) and all(w in lowered for w in words)


def rank_skills(
    annotations: Mapping[str, Iterable[str]], total_postings: int, top_n: int = 15
) -> list[SkillCount]:
    """Count each skill once per posting, merge variants, and rank by posting count."""
    counts: Counter[str] = Counter()
    display: dict[str, str] = {}
    examples: dict[str, list[str]] = {}
    for posting_id, skills in annotations.items():
        per_posting: set[str] = set()
        for raw in skills:
            canonical = canonicalize_skill(raw)
            if canonical is None:
                continue
            key = merge_key(canonical)
            display.setdefault(key, canonical)
            per_posting.add(key)
        for key in per_posting:
            counts[key] += 1
            if len(examples.setdefault(key, [])) < 3:
                examples[key].append(posting_id)
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], display[kv[0]].lower()))
    denominator = max(total_postings, 1)
    return [
        SkillCount(
            skill=display[key],
            postings=count,
            share=round(count / denominator, 4),
            example_posting_ids=examples[key],
        )
        for key, count in ranked[:top_n]
    ]
