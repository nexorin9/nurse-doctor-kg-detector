# Nurse-Doctor Record Consistency Knowledge Graph Detector

Build a three-layer knowledge graph connecting nursing diagnoses, medical diagnoses, and medical orders, automatically detecting cross-layer contradictions (e.g., nursing record says "low-salt diet" but order prescribes high-salt IV infusion), outputting contradiction lists and risk level assessments to help hospitals improve nurse-doctor record consistency and reduce patient safety risks.

## Project Overview

This tool addresses information inconsistency between nursing records, medical diagnoses, and orders in daily hospital operations. Using knowledge graph technology, it models three layers of information—nursing diagnosis, medical diagnosis, and orders—and employs rule engines and LLM-assisted semantic contradiction detection to help medical staff discover and correct inconsistencies in a timely manner, reducing patient safety risks.

## Core Features

- **Three-Layer Knowledge Graph**: Nursing Diagnosis Layer → Medical Diagnosis Layer → Order Execution Layer, supporting CRUD operations and visualization
- **Deterministic Contradiction Detection**: Based on business rules, directly identifies obvious contradictions (e.g., diet, activity, medication, monitoring types)
- **LLM-Assisted Semantic Detection**: For ambiguous cases that rule engines cannot determine, calls LLM to assess semantic consistency
- **Multi-Format Reports**: Supports JSON and Markdown output, including contradiction types, patients involved, risk levels, and handling suggestions
- **Multi-Source Data Support**: Supports importing data from HIS CSV/Excel, Nursing Information System (NIS), and more
- **Department/Patient Dimension Analysis**: Contradiction statistics by department and contradiction lists by patient

## Detailed Feature Description

### Contradiction Detection Types

| Type | Description | Example |
|------|-------------|---------|
| Diet | Nursing diet orders conflict with actual orders | Nursing record "low-salt diet" but order prescribes high-salt IV |
| Activity | Nursing activity requirements conflict with orders | Nursing record "complete bed rest" but order permits activity |
| Medication | Nursing monitoring conflicts with actual medication | Nursing record "blood glucose monitoring" but no related medication order |
| Monitoring | Nursing monitoring requirements don't match orders | Nursing record "record intake/output" but no related order |

### Knowledge Graph Structure

```
┌─────────────────┐
│   Nursing Dx    │  ← From Nursing Information System (NIS)
│   (Nursing Dx) │
└────────┬────────┘
         │ Semantic Association
         ▼
┌─────────────────┐
│  Medical Dx     │  ← From HIS/EMR
│ (Medical Dx)   │
└────────┬────────┘
         │ Treatment Association
         ▼
┌─────────────────┐
│  Medical Order  │  ← From HIS
│ (Medical Order) │
└─────────────────┘
```

### Contradiction Detection Flow

```
Input Data
    │
    ▼
┌──────────────────────────────────────┐
│  Data Standardization Module         │
│  - Nursing record standardization     │
│  - Order data standardization        │
│  - Diagnosis data standardization    │
└─────────────────┬────────────────────┘
                  │
                  ▼
┌──────────────────────────────────────┐
│  Three-Layer Knowledge Graph Build   │
│  - Nursing diagnosis nodes           │
│  - Medical diagnosis nodes          │
│  - Order nodes                      │
│  - Cross-layer edge relations        │
└─────────────────┬────────────────────┘
                  │
                  ▼
         ┌───────────────┐
         │ Contradiction │
         │   Detection   │
         └───────┬───────┘
                 │
        ┌────────┴────────┐
        ▼                 ▼
┌───────────────┐  ┌───────────────┐
│ Rule Engine   │  │ LLM-Assisted  │
│ (Deterministic)│  │ (Ambiguous)   │
└───────────────┘  └───────────────┘
        │                 │
        └────────┬────────┘
                 ▼
┌──────────────────────────────────────┐
│  Contradiction Report Generation     │
│  - Contradiction list               │
│  - Risk level                       │
│  - Handling suggestions            │
└──────────────────────────────────────┘
```

## Tech Stack

- **Python 3.11+**
- **NetworkX**: Knowledge graph construction
- **Pandas / OpenPyXL**: Data processing
- **FastAPI**: Web API service
- **OpenAI / Anthropic**: LLM semantic detection
- **Pytest**: Unit testing

## Quick Start

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Configure Environment Variables

```bash
cp .env.example .env
# Edit .env and fill in API keys
```

### CLI Usage

```bash
# One-click scan (sample data)
python -m src.cli.main \
  --nursing data/sample_nursing_records.csv \
  --orders data/sample_medical_orders.csv \
  --diagnoses data/sample_diagnoses.csv \
  --output report.json \
  --format json

# Demo mode only (no LLM calls)
python -m src.cli.main --dry-run --verbose

# Output Markdown format report
python -m src.cli.main \
  --nursing data/sample_nursing_records.csv \
  --orders data/sample_medical_orders.csv \
  --diagnoses data/sample_diagnoses.csv \
  --output report.md \
  --format markdown

# Rule engine only (skip LLM)
python -m src.cli.main \
  --nursing data/sample_nursing_records.csv \
  --orders data/sample_medical_orders.csv \
  --diagnoses data/sample_diagnoses.csv \
  --rules-only

# Verbose output mode
python -m src.cli.main \
  --nursing data/sample_nursing_records.csv \
  --orders data/sample_medical_orders.csv \
  --diagnoses data/sample_diagnoses.csv \
  --verbose
```

### API Service

```bash
# Start service
uvicorn src.api.main:app --reload

# Upload nursing records
curl -X POST "http://localhost:8000/upload" \
  -F "file=@data/sample_nursing_records.csv" \
  -F "type=nursing"

# Upload order data
curl -X POST "http://localhost:8000/upload" \
  -F "file=@data/sample_medical_orders.csv" \
  -F "type=order"

# Upload diagnosis data
curl -X POST "http://localhost:8000/upload" \
  -F "file=@data/sample_diagnoses.csv" \
  -F "type=diagnosis"

# Execute contradiction detection
curl -X POST "http://localhost:8000/scan"

# Get report (JSON)
curl "http://localhost:8000/report/{task_id}"

# Get report (Markdown)
curl "http://localhost:8000/report/{task_id}?format=markdown"

# WebSocket real-time progress
ws://localhost:8000/ws/{task_id}
```

## API Documentation

### Endpoint Overview

| Method | Path | Description |
|--------|------|-------------|
| POST | /upload | Upload data file |
| POST | /scan | Trigger contradiction detection task |
| GET | /report/{task_id} | Get detection report |
| GET | /tasks/{task_id}/status | Get task status |
| GET | /health | Health check |

### POST /upload

Upload data files in CSV/Excel format.

**Request Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| file | file | Yes | Data file |
| type | string | Yes | Data type: `nursing`/`order`/`diagnosis` |

**Response:**

```json
{
  "task_id": "abc123",
  "status": "uploaded",
  "records_count": 50
}
```

### POST /scan

Trigger contradiction detection task.

**Request Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| use_llm | boolean | No | Enable LLM assistance (default true) |
| rules_only | boolean | No | Rule engine only (default false) |

**Response:**

```json
{
  "task_id": "abc123",
  "status": "queued"
}
```

### GET /report/{task_id}

Get contradiction detection report.

**Query Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| format | string | json | Report format: `json`/`markdown` |

**Response (JSON):**

```json
{
  "task_id": "abc123",
  "summary": {
    "total_contradictions": 5,
    "high_risk": 1,
    "medium_risk": 2,
    "low_risk": 2
  },
  "contradictions": [
    {
      "id": "C001",
      "type": "diet",
      "risk_level": "high",
      "patient_id": "P001",
      "patient_name": "Zhang San",
      "department": "Cardiology",
      "nursing_record": "low-salt diet",
      "medical_order": "5% glucose saline injection 500ml (high-salt)",
      "suggestion": "Please confirm if high-salt IV conflicts with low-salt diet order; reassess diet order if needed"
    }
  ],
  "by_department": {
    "Cardiology": {"total": 2, "high_risk": 1},
    "Gastroenterology": {"total": 3, "high_risk": 0}
  },
  "by_patient": {
    "P001": {"total": 1, "high_risk": 1},
    "P002": {"total": 4, "high_risk": 0}
  }
}
```

## Directory Structure

```
nurse-doctor-kg-detector/
├── .gitignore
├── README.md
├── README_EN.md
├── buymeacoffee.png
├── requirements.txt
├── .env.example            # Environment variable config example
├── Dockerfile
├── docker-compose.yml
├── data/                    # Sample data
│   ├── sample_nursing_records.csv
│   ├── sample_medical_orders.csv
│   └── sample_diagnoses.csv
├── templates/               # Report templates
└── src/
    ├── models/              # Data models
    ├── mappings/            # Vocabulary mappings
    ├── normalizers/         # Data standardization
    ├── graph/               # Knowledge graph
    ├── rules/               # Contradiction rule engine
    ├── llm/                 # LLM-assisted detection
    ├── reports/             # Report generation
    ├── visualize/           # Visualization
    ├── cli/                 # CLI interface
    └── api/                 # Web API
```

## Configuration

The project supports configuration via environment variables. Copy `.env.example` to `.env` to configure:

```bash
cp .env.example .env
```

### LLM Configuration

```bash
# Select LLM provider
LLM_PROVIDER=anthropic  # or openai

# Anthropic configuration
ANTHROPIC_API_KEY=your_anthropic_api_key_here
ANTHROPIC_MODEL=claude-sonnet-4-20250514

# OpenAI configuration (enable after commenting out Anthropic)
# OPENAI_API_KEY=your_openai_api_key_here
# OPENAI_MODEL=gpt-4o-mini

# LLM parameters
LLM_USE_CACHE=true           # Enable cache to avoid repeated calls
LLM_CACHE_DIR=data/llm_cache # Cache directory
LLM_TEMPERATURE=0.3          # Temperature parameter (0-1, lower is more deterministic)
```

### Contradiction Detection Rules Configuration

The rule engine supports YAML configuration file extension. Config file is located at `src/rules/contradiction_rules.yaml`.

### Data Import Configuration

Supports custom field mapping. Config files are located in respective modules under `src/normalizers/`.

## Use Cases

- **Quality Control Department**: Regularly scan hospital-wide nursing record and order consistency to discover systemic risks
- **Department Self-Inspection**: Internal department regular checks to identify high-frequency issues within the department
- **Patient Safety**: Focus monitoring on high-risk patients (e.g., critical patients, surgical patients)
- **Review Preparation**: Self-inspection and rectification before grade reviews or spot inspections

## Risk Level Description

| Level | Description |
|-------|-------------|
| High | May directly cause patient safety issues, requires immediate handling |
| Medium | May affect diagnosis/treatment quality, timely handling recommended |
| Low | Recording non-standard, rectification recommended |

---

## Support the Author

If you find this project helpful, your support is welcome!
Wechat: gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Currency | Address |
|----------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
