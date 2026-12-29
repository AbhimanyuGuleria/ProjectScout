"""Canonical seed data for ProjectScout's taxonomy.

Slugs are the stable identifiers used by connectors, enrichment, ranking, and
the frontend. Names and descriptions can be refined without breaking references.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TermSeed:
    slug: str
    name: str
    description: str | None = None


@dataclass(frozen=True, slots=True)
class SpecializationSeed:
    slug: str
    name: str
    description: str
    domain_slugs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class BranchSeed:
    slug: str
    name: str
    description: str
    domain_slugs: tuple[str, ...]
    specializations: tuple[SpecializationSeed, ...]


DOMAINS: tuple[TermSeed, ...] = (
    TermSeed(
        "artificial-intelligence",
        "Artificial Intelligence",
        "Intelligent agents, reasoning, planning, knowledge representation, and applied AI.",
    ),
    TermSeed(
        "machine-learning",
        "Machine Learning",
        "Supervised, unsupervised, and reinforcement learning models and training pipelines.",
    ),
    TermSeed(
        "natural-language-processing",
        "Natural Language Processing",
        "Text and speech processing, information retrieval, and language-model applications.",
    ),
    TermSeed(
        "computer-vision",
        "Computer Vision",
        "Image, video, and 3D understanding, detection, segmentation, and visual generation.",
    ),
    TermSeed(
        "data-science",
        "Data Science & Analytics",
        "Statistical analysis, visualization, predictive modeling, and decision support.",
    ),
    TermSeed(
        "web-mobile",
        "Web & Mobile Development",
        "Full-stack web applications, APIs, mobile apps, and cross-platform interfaces.",
    ),
    TermSeed(
        "software-engineering",
        "Software Engineering",
        "Architecture, testing, developer productivity, program analysis, and software process.",
    ),
    TermSeed(
        "cybersecurity",
        "Cybersecurity",
        "Application security, network defense, cryptography, privacy, and threat analysis.",
    ),
    TermSeed(
        "systems-networking",
        "Systems & Networking",
        "Operating systems, distributed systems, networking protocols, and performance.",
    ),
    TermSeed(
        "cloud-devops",
        "Cloud & DevOps",
        "Cloud infrastructure, containers, orchestration, observability, and delivery automation.",
    ),
    TermSeed(
        "databases-data-engineering",
        "Databases & Data Engineering",
        "Database internals, data pipelines, warehousing, and large-scale data processing.",
    ),
    TermSeed(
        "human-computer-interaction",
        "Human-Computer Interaction",
        "Usability, accessibility, interaction design, and user research.",
    ),
    TermSeed(
        "robotics-control",
        "Robotics & Control",
        "Autonomous robots, manipulation, navigation, control theory, and mechatronics.",
    ),
    TermSeed(
        "embedded-iot",
        "Embedded Systems & IoT",
        "Microcontrollers, firmware, sensor networks, edge devices, and real-time systems.",
    ),
    TermSeed(
        "signal-image-processing",
        "Signal & Image Processing",
        "Digital signal processing, communication signals, and computational imaging.",
    ),
    TermSeed(
        "vlsi-hardware",
        "VLSI & Hardware Design",
        "Digital design, FPGA prototyping, chip architecture, and electronic design automation.",
    ),
    TermSeed(
        "wireless-communications",
        "Wireless & Communication Systems",
        "Wireless links, RF systems, antennas, modulation, and communication networks.",
    ),
    TermSeed(
        "power-energy",
        "Power & Energy Systems",
        "Power electronics, smart grids, renewable integration, and energy management.",
    ),
    TermSeed(
        "mechanical-cad",
        "Mechanical Design & CAD",
        "CAD/CAE, manufacturing, thermofluids, materials, and mechanical systems.",
    ),
    TermSeed(
        "civil-infrastructure",
        "Civil Infrastructure & Structures",
        "Structural analysis, construction materials, transportation, and geotechnics.",
    ),
    TermSeed(
        "environmental-climate",
        "Environmental & Climate Science",
        "Climate modeling, environmental monitoring, water resources, and sustainability.",
    ),
    TermSeed(
        "remote-sensing-gis",
        "Remote Sensing & GIS",
        "Satellite imagery, geospatial analysis, mapping, and Earth observation.",
    ),
    TermSeed(
        "health-bioinformatics",
        "Health & Bioinformatics",
        "Computational biology, genomics, clinical informatics, and digital health.",
    ),
    TermSeed(
        "medical-imaging",
        "Medical Imaging",
        "Medical image analysis, diagnostic AI, and biomedical signal processing.",
    ),
    TermSeed(
        "biomedical-engineering",
        "Biomedical Devices & Bioengineering",
        "Wearable sensors, biosignal processing, prosthetics, and bioinstrumentation.",
    ),
    TermSeed(
        "scientific-computing",
        "Scientific Computing & Simulation",
        "Numerical methods, simulation, high-performance computing, and computational science.",
    ),
    TermSeed(
        "mathematics-optimization",
        "Mathematics & Optimization",
        "Applied mathematics, optimization, probability, and operations research.",
    ),
    TermSeed(
        "blockchain-decentralized",
        "Blockchain & Decentralized Systems",
        "Distributed ledgers, smart contracts, and decentralized applications.",
    ),
    TermSeed(
        "quantum-computing",
        "Quantum Computing",
        "Quantum algorithms, simulation, error correction, and quantum software.",
    ),
)

CATEGORIES: tuple[TermSeed, ...] = (
    TermSeed(
        "research",
        "Research & Reproduction",
        "Research-oriented projects, paper reproductions, and experimental studies.",
    ),
    TermSeed(
        "application",
        "Application & Product",
        "User-facing applications, services, and end-to-end product builds.",
    ),
    TermSeed(
        "tooling",
        "Tooling & Libraries",
        "Developer tools, libraries, frameworks, and productivity utilities.",
    ),
    TermSeed(
        "benchmark",
        "Benchmark & Evaluation",
        "Datasets, benchmarks, evaluation harnesses, and reproducibility studies.",
    ),
    TermSeed(
        "systems",
        "Systems & Infrastructure",
        "Operating systems, distributed systems, networking, and infrastructure.",
    ),
    TermSeed(
        "hardware",
        "Hardware & Embedded",
        "Circuits, PCBs, embedded firmware, robots, and physical computing.",
    ),
    TermSeed(
        "data",
        "Data & Analytics",
        "Data pipelines, datasets, analytics dashboards, and visualization.",
    ),
    TermSeed(
        "theory",
        "Theory & Algorithms",
        "Algorithms, formal methods, mathematical proofs, and theoretical analysis.",
    ),
)


def _skill(slug: str, name: str) -> TermSeed:
    return TermSeed(slug=slug, name=name, description=None)


SKILLS: tuple[TermSeed, ...] = (
    _skill("python", "Python"),
    _skill("javascript", "JavaScript"),
    _skill("typescript", "TypeScript"),
    _skill("c", "C"),
    _skill("cpp", "C++"),
    _skill("csharp", "C#"),
    _skill("java", "Java"),
    _skill("go", "Go"),
    _skill("rust", "Rust"),
    _skill("r-lang", "R"),
    _skill("matlab", "MATLAB"),
    _skill("sql", "SQL"),
    _skill("bash", "Bash / Shell"),
    _skill("react", "React"),
    _skill("nextjs", "Next.js"),
    _skill("nodejs", "Node.js"),
    _skill("fastapi", "FastAPI"),
    _skill("django", "Django"),
    _skill("flutter", "Flutter"),
    _skill("react-native", "React Native"),
    _skill("pytorch", "PyTorch"),
    _skill("tensorflow", "TensorFlow"),
    _skill("jax", "JAX"),
    _skill("scikit-learn", "scikit-learn"),
    _skill("hugging-face-transformers", "Hugging Face Transformers"),
    _skill("opencv", "OpenCV"),
    _skill("mlflow", "MLflow"),
    _skill("pandas", "pandas"),
    _skill("numpy", "NumPy"),
    _skill("scipy", "SciPy"),
    _skill("apache-spark", "Apache Spark"),
    _skill("apache-airflow", "Apache Airflow"),
    _skill("dbt", "dbt"),
    _skill("jupyter", "Jupyter"),
    _skill("postgresql", "PostgreSQL"),
    _skill("mongodb", "MongoDB"),
    _skill("redis", "Redis"),
    _skill("docker", "Docker"),
    _skill("kubernetes", "Kubernetes"),
    _skill("linux", "Linux"),
    _skill("git", "Git"),
    _skill("aws", "AWS"),
    _skill("gcp", "Google Cloud Platform"),
    _skill("azure", "Microsoft Azure"),
    _skill("terraform", "Terraform"),
    _skill("arduino", "Arduino"),
    _skill("raspberry-pi", "Raspberry Pi"),
    _skill("embedded-c", "Embedded C"),
    _skill("verilog", "Verilog"),
    _skill("systemverilog", "SystemVerilog"),
    _skill("fpga", "FPGA"),
    _skill("ros", "ROS (Robot Operating System)"),
    _skill("solidworks", "SolidWorks"),
    _skill("autocad", "AutoCAD"),
    _skill("ansys", "ANSYS"),
    _skill("simulink", "Simulink"),
    _skill("latex", "LaTeX"),
    _skill("qiskit", "Qiskit"),
    _skill("solidity", "Solidity"),
    _skill("qgis", "QGIS"),
)


def _spec(
    slug: str,
    name: str,
    description: str,
    *domains: str,
) -> SpecializationSeed:
    return SpecializationSeed(
        slug=slug,
        name=name,
        description=description,
        domain_slugs=domains,
    )


BRANCHES: tuple[BranchSeed, ...] = (
    BranchSeed(
        slug="computer-science",
        name="Computer Science & Engineering",
        description="Computing foundations, software, data, intelligent systems, and networks.",
        domain_slugs=(
            "artificial-intelligence",
            "machine-learning",
            "natural-language-processing",
            "computer-vision",
            "data-science",
            "web-mobile",
            "software-engineering",
            "cybersecurity",
            "systems-networking",
            "cloud-devops",
            "databases-data-engineering",
            "human-computer-interaction",
            "scientific-computing",
            "blockchain-decentralized",
            "quantum-computing",
        ),
        specializations=(
            _spec(
                "artificial-intelligence-ml",
                "Artificial Intelligence & Machine Learning",
                "Machine learning, deep learning, NLP, and computer vision.",
                "artificial-intelligence",
                "machine-learning",
                "natural-language-processing",
                "computer-vision",
            ),
            _spec(
                "data-science-analytics",
                "Data Science & Analytics",
                "Statistical modeling, analytics, and data-driven applications.",
                "data-science",
                "databases-data-engineering",
                "machine-learning",
            ),
            _spec(
                "software-engineering",
                "Software Engineering",
                "Software architecture, web and mobile systems, and developer practice.",
                "software-engineering",
                "web-mobile",
                "cloud-devops",
            ),
            _spec(
                "cybersecurity-privacy",
                "Cybersecurity & Privacy",
                "Application security, network defense, cryptography, and privacy.",
                "cybersecurity",
                "systems-networking",
            ),
            _spec(
                "systems-networks-cloud",
                "Systems, Networks & Cloud",
                "Operating systems, distributed systems, networking, and cloud platforms.",
                "systems-networking",
                "cloud-devops",
                "databases-data-engineering",
            ),
            _spec(
                "human-computer-interaction",
                "Human-Computer Interaction",
                "User experience, accessibility, and interactive system design.",
                "human-computer-interaction",
                "web-mobile",
            ),
            _spec(
                "computer-vision-graphics",
                "Computer Vision & Graphics",
                "Visual perception, imaging, and graphics pipelines.",
                "computer-vision",
                "machine-learning",
                "signal-image-processing",
            ),
            _spec(
                "quantum-computing",
                "Quantum Computing",
                "Quantum algorithms, simulation, and software stacks.",
                "quantum-computing",
                "scientific-computing",
                "mathematics-optimization",
            ),
        ),
    ),
    BranchSeed(
        slug="electronics-communication",
        name="Electronics & Communication Engineering",
        description=(
            "Circuits, embedded systems, signal processing, communication, and chip design."
        ),
        domain_slugs=(
            "embedded-iot",
            "signal-image-processing",
            "wireless-communications",
            "vlsi-hardware",
            "robotics-control",
            "systems-networking",
        ),
        specializations=(
            _spec(
                "embedded-systems-iot",
                "Embedded Systems & IoT",
                "Microcontrollers, firmware, sensor networks, and edge devices.",
                "embedded-iot",
                "systems-networking",
            ),
            _spec(
                "signal-processing-communication",
                "Signal Processing & Communication",
                "Digital signal processing, RF, and wireless communication systems.",
                "signal-image-processing",
                "wireless-communications",
                "scientific-computing",
            ),
            _spec(
                "vlsi-design",
                "VLSI & Chip Design",
                "Digital and analog VLSI, FPGA prototyping, and electronic design automation.",
                "vlsi-hardware",
                "embedded-iot",
            ),
            _spec(
                "robotics-mechatronics",
                "Robotics & Mechatronics",
                "Embedded control, robotics, and electromechanical systems.",
                "robotics-control",
                "embedded-iot",
            ),
        ),
    ),
    BranchSeed(
        slug="electrical-engineering",
        name="Electrical Engineering",
        description="Power systems, energy conversion, control, and automation.",
        domain_slugs=(
            "power-energy",
            "robotics-control",
            "embedded-iot",
            "signal-image-processing",
            "environmental-climate",
        ),
        specializations=(
            _spec(
                "power-systems",
                "Power Systems & Smart Grids",
                "Generation, transmission, distribution, and grid intelligence.",
                "power-energy",
                "embedded-iot",
                "data-science",
            ),
            _spec(
                "power-electronics-drives",
                "Power Electronics & Electric Drives",
                "Converters, motor drives, and energy conversion circuits.",
                "power-energy",
                "embedded-iot",
                "robotics-control",
            ),
            _spec(
                "control-automation",
                "Control Systems & Automation",
                "Feedback control, industrial automation, and cyber-physical systems.",
                "robotics-control",
                "embedded-iot",
                "power-energy",
            ),
            _spec(
                "renewable-energy",
                "Renewable Energy Systems",
                "Solar, wind, storage, and sustainable energy integration.",
                "power-energy",
                "environmental-climate",
                "embedded-iot",
            ),
        ),
    ),
    BranchSeed(
        slug="mechanical-mechatronics",
        name="Mechanical & Mechatronics Engineering",
        description="Mechanical design, manufacturing, thermal-fluid systems, and mechatronics.",
        domain_slugs=(
            "mechanical-cad",
            "robotics-control",
            "embedded-iot",
            "environmental-climate",
            "scientific-computing",
        ),
        specializations=(
            _spec(
                "design-manufacturing",
                "Design & Manufacturing",
                "CAD/CAE, product design, and advanced manufacturing.",
                "mechanical-cad",
                "scientific-computing",
            ),
            _spec(
                "robotics-mechatronics",
                "Robotics & Mechatronics",
                "Robotic mechanisms, actuators, and embedded control.",
                "robotics-control",
                "mechanical-cad",
                "embedded-iot",
            ),
            _spec(
                "thermal-fluids",
                "Thermal & Fluid Systems",
                "Heat transfer, fluid mechanics, and energy systems.",
                "mechanical-cad",
                "environmental-climate",
                "scientific-computing",
            ),
        ),
    ),
    BranchSeed(
        slug="civil-environmental",
        name="Civil & Environmental Engineering",
        description="Structures, water, transportation, geotechnics, and environmental systems.",
        domain_slugs=(
            "civil-infrastructure",
            "environmental-climate",
            "remote-sensing-gis",
            "scientific-computing",
            "data-science",
        ),
        specializations=(
            _spec(
                "structural-engineering",
                "Structural Engineering",
                "Structural analysis, design, and smart infrastructure.",
                "civil-infrastructure",
                "scientific-computing",
                "mechanical-cad",
            ),
            _spec(
                "environmental-engineering",
                "Environmental Engineering",
                "Water and air quality, waste treatment, and sustainability.",
                "environmental-climate",
                "scientific-computing",
                "data-science",
            ),
            _spec(
                "transportation-engineering",
                "Transportation & Mobility Engineering",
                "Traffic systems, mobility analytics, and transport planning.",
                "civil-infrastructure",
                "remote-sensing-gis",
                "data-science",
            ),
            _spec(
                "water-resources",
                "Water Resources & Climate Resilience",
                "Hydrology, flood modeling, and climate adaptation.",
                "environmental-climate",
                "remote-sensing-gis",
                "civil-infrastructure",
            ),
        ),
    ),
    BranchSeed(
        slug="biomedical-life-sciences",
        name="Biomedical & Life Sciences",
        description="Bioinformatics, medical imaging, biomedical devices, and digital health.",
        domain_slugs=(
            "health-bioinformatics",
            "medical-imaging",
            "biomedical-engineering",
            "data-science",
            "machine-learning",
        ),
        specializations=(
            _spec(
                "bioinformatics",
                "Bioinformatics & Computational Biology",
                "Genomic data, sequence analysis, and systems biology.",
                "health-bioinformatics",
                "data-science",
                "machine-learning",
            ),
            _spec(
                "medical-imaging",
                "Medical Imaging & Diagnostics",
                "Medical image analysis, computer-aided diagnosis, and imaging pipelines.",
                "medical-imaging",
                "computer-vision",
                "health-bioinformatics",
            ),
            _spec(
                "biomedical-devices",
                "Biomedical Devices & Biosignals",
                "Wearable sensors, biosignal processing, and bioinstrumentation.",
                "biomedical-engineering",
                "signal-image-processing",
                "embedded-iot",
            ),
            _spec(
                "health-informatics",
                "Health Informatics",
                "Clinical data systems, digital health, and decision support.",
                "health-bioinformatics",
                "data-science",
                "human-computer-interaction",
            ),
        ),
    ),
    BranchSeed(
        slug="mathematics-statistics",
        name="Mathematics & Statistics",
        description="Applied mathematics, statistics, optimization, and modeling.",
        domain_slugs=(
            "mathematics-optimization",
            "data-science",
            "scientific-computing",
            "machine-learning",
        ),
        specializations=(
            _spec(
                "applied-mathematics",
                "Applied Mathematics & Modeling",
                "Mathematical modeling, numerical analysis, and simulation.",
                "mathematics-optimization",
                "scientific-computing",
            ),
            _spec(
                "statistics-data-science",
                "Statistics & Data Science",
                "Statistical inference, probabilistic modeling, and analytics.",
                "data-science",
                "mathematics-optimization",
                "machine-learning",
            ),
            _spec(
                "optimization-operations-research",
                "Optimization & Operations Research",
                "Mathematical optimization, scheduling, and decision science.",
                "mathematics-optimization",
                "data-science",
                "scientific-computing",
            ),
        ),
    ),
    BranchSeed(
        slug="interdisciplinary-other",
        name="Other / Interdisciplinary",
        description="Cross-disciplinary projects or a branch not listed above.",
        domain_slugs=(
            "artificial-intelligence",
            "data-science",
            "environmental-climate",
            "health-bioinformatics",
            "human-computer-interaction",
            "scientific-computing",
            "web-mobile",
            "software-engineering",
        ),
        specializations=(
            _spec(
                "computational-science",
                "Computational Science & Simulation",
                "Simulation, numerical methods, and scientific software.",
                "scientific-computing",
                "mathematics-optimization",
                "data-science",
            ),
            _spec(
                "sustainability-climate-tech",
                "Sustainability & Climate Technology",
                "Climate data, clean technology, and sustainability tools.",
                "environmental-climate",
                "data-science",
                "remote-sensing-gis",
            ),
            _spec(
                "digital-health-assistive-tech",
                "Digital Health & Assistive Technology",
                "Accessible and health-focused digital tools.",
                "health-bioinformatics",
                "biomedical-engineering",
                "human-computer-interaction",
            ),
            _spec(
                "open-source-civic-tech",
                "Open Source & Civic Technology",
                "Public-interest software, open data, and community tools.",
                "software-engineering",
                "web-mobile",
                "data-science",
            ),
        ),
    ),
)


def validate_seed_data() -> None:
    """Fail fast if seed references are inconsistent (used by tests and seeding)."""

    def _unique(label: str, values: list[str]) -> None:
        if len(values) != len(set(values)):
            raise ValueError(f"Duplicate slugs in {label}")

    _unique("domains", [domain.slug for domain in DOMAINS])
    _unique("categories", [category.slug for category in CATEGORIES])
    _unique("skills", [skill.slug for skill in SKILLS])
    _unique("branches", [branch.slug for branch in BRANCHES])

    domain_slugs = {domain.slug for domain in DOMAINS}
    for branch in BRANCHES:
        _unique(f"branch {branch.slug} domains", list(branch.domain_slugs))
        _unique(
            f"branch {branch.slug} specializations",
            [spec.slug for spec in branch.specializations],
        )
        _unique(
            f"branch {branch.slug} specialization names",
            [spec.name for spec in branch.specializations],
        )
        missing = set(branch.domain_slugs) - domain_slugs
        if missing:
            raise ValueError(f"Branch {branch.slug} references unknown domains: {missing}")
        for spec in branch.specializations:
            _unique(f"specialization {spec.slug} domains", list(spec.domain_slugs))
            missing = set(spec.domain_slugs) - domain_slugs
            if missing:
                raise ValueError(
                    f"Specialization {spec.slug} references unknown domains: {missing}"
                )
