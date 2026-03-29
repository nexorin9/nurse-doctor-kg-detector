# 医护记录一致性知识图谱检测器

构建护理诊断→医疗诊断→医嘱用药三层知识图谱，自动检测跨层矛盾（如护理记录写了「低盐饮食」但医嘱是高盐输液），输出矛盾清单和风险等级评估，帮助医院提高医护记录一致性，降低患者安全风险。

## 项目简介

本工具旨在解决医院日常运营中护理记录与医疗诊断、医嘱之间的信息不一致问题。通过知识图谱技术，将护理诊断、医疗诊断和医嘱三层信息进行关联建模，并利用规则引擎和 LLM 辅助检测语义矛盾，帮助医护人员及时发现并纠正记录不一致，降低患者安全风险。

## 核心功能

- **三层知识图谱**：护理诊断层 → 医疗诊断层 → 医嘱执行层，支持增删改查和可视化
- **确定性矛盾检测**：基于业务规则，直接判定明显矛盾（如饮食类、活动类、用药类、监测类）
- **LLM 辅助语义检测**：对规则引擎无法判定的模糊情况，调用 LLM 判断语义一致性
- **多格式报告**：支持 JSON 和 Markdown 格式输出，含矛盾类型、涉及患者、风险等级、处理建议
- **多数据源支持**：支持从 HIS CSV/Excel、护理信息系统（NIS）等导入数据
- **科室/患者维度分析**：按科室汇总矛盾统计、按患者汇总矛盾清单

## 详细功能说明

### 矛盾检测类型

| 类型 | 说明 | 示例 |
|------|------|------|
| 饮食类 | 护理饮食医嘱与实际医嘱矛盾 | 护理记录「低盐饮食」但医嘱高盐输液 |
| 活动类 | 护理活动要求与医嘱矛盾 | 护理记录「绝对卧床」但医嘱活动许可 |
| 用药类 | 护理监测与实际用药矛盾 | 护理记录「监测血糖」但无相关药物医嘱 |
| 监测类 | 护理记录监测要求与医嘱不符 | 护理记录「记录出入量」但无相关医嘱 |

### 知识图谱结构

```
┌─────────────────┐
│   护理诊断层     │  ← 来自护理信息系统（NIS）
│  (Nursing Dx)   │
└────────┬────────┘
         │ 语义关联
         ▼
┌─────────────────┐
│   医疗诊断层     │  ← 来自 HIS/EMR
│ (Medical Dx)    │
└────────┬────────┘
         │ 治疗关联
         ▼
┌─────────────────┐
│    医嘱执行层    │  ← 来自 HIS
│ (Medical Order) │
└─────────────────┘
```

### 矛盾检测流程

```
输入数据
    │
    ▼
┌──────────────────────────────────────┐
│  数据标准化模块                        │
│  - 护理记录标准化                      │
│  - 医嘱数据标准化                      │
│  - 诊断数据标准化                      │
└─────────────────┬────────────────────┘
                  │
                  ▼
┌──────────────────────────────────────┐
│  三层知识图谱构建                      │
│  - 护理诊断节点                        │
│  - 医疗诊断节点                        │
│  - 医嘱节点                           │
│  - 层间边关系                          │
└─────────────────┬────────────────────┘
                  │
                  ▼
         ┌───────────────┐
         │  矛盾检测      │
         └───────┬───────┘
                 │
        ┌────────┴────────┐
        ▼                 ▼
┌───────────────┐  ┌───────────────┐
│ 规则引擎检测   │  │ LLM 辅助检测  │
│ (确定性矛盾)   │  │ (模糊情况)    │
└───────────────┘  └───────────────┘
        │                 │
        └────────┬────────┘
                 ▼
┌──────────────────────────────────────┐
│  矛盾报告生成                          │
│  - 矛盾清单                           │
│  - 风险等级                           │
│  - 处理建议                           │
└──────────────────────────────────────┘
```

## 技术栈

- **Python 3.11+**
- **NetworkX**：知识图谱构建
- **Pandas / OpenPyXL**：数据处理
- **FastAPI**：Web API 服务
- **OpenAI / Anthropic**：LLM 语义检测
- **Pytest**：单元测试

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入 API 密钥
```

### CLI 使用

```bash
# 一键扫描（示例数据）
python -m src.cli.main \
  --nursing data/sample_nursing_records.csv \
  --orders data/sample_medical_orders.csv \
  --diagnoses data/sample_diagnoses.csv \
  --output report.json \
  --format json

# 仅演示模式（不调用 LLM）
python -m src.cli.main --dry-run --verbose

# 输出 Markdown 格式报告
python -m src.cli.main \
  --nursing data/sample_nursing_records.csv \
  --orders data/sample_medical_orders.csv \
  --diagnoses data/sample_diagnoses.csv \
  --output report.md \
  --format markdown

# 指定规则引擎仅检测（跳过 LLM）
python -m src.cli.main \
  --nursing data/sample_nursing_records.csv \
  --orders data/sample_medical_orders.csv \
  --diagnoses data/sample_diagnoses.csv \
  --rules-only

# 详细输出模式
python -m src.cli.main \
  --nursing data/sample_nursing_records.csv \
  --orders data/sample_medical_orders.csv \
  --diagnoses data/sample_diagnoses.csv \
  --verbose
```

### API 服务

```bash
# 启动服务
uvicorn src.api.main:app --reload

# 上传护理记录
curl -X POST "http://localhost:8000/upload" \
  -F "file=@data/sample_nursing_records.csv" \
  -F "type=nursing"

# 上传医嘱数据
curl -X POST "http://localhost:8000/upload" \
  -F "file=@data/sample_medical_orders.csv" \
  -F "type=order"

# 上传诊断数据
curl -X POST "http://localhost:8000/upload" \
  -F "file=@data/sample_diagnoses.csv" \
  -F "type=diagnosis"

# 执行矛盾检测
curl -X POST "http://localhost:8000/scan"

# 获取报告（JSON）
curl "http://localhost:8000/report/{task_id}"

# 获取报告（Markdown）
curl "http://localhost:8000/report/{task_id}?format=markdown"

# WebSocket 实时进度
ws://localhost:8000/ws/{task_id}
```

## API 接口文档

### 端点概览

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /upload | 上传数据文件 |
| POST | /scan | 触发矛盾检测任务 |
| GET | /report/{task_id} | 获取检测报告 |
| GET | /tasks/{task_id}/status | 获取任务状态 |
| GET | /health | 健康检查 |

### POST /upload

上传数据文件，支持 CSV/Excel 格式。

**请求参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| file | file | 是 | 数据文件 |
| type | string | 是 | 数据类型：`nursing`/`order`/`diagnosis` |

**响应：**

```json
{
  "task_id": "abc123",
  "status": "uploaded",
  "records_count": 50
}
```

### POST /scan

触发矛盾检测任务。

**请求参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| use_llm | boolean | 否 | 是否启用 LLM 辅助（默认 true） |
| rules_only | boolean | 否 | 仅使用规则引擎（默认 false） |

**响应：**

```json
{
  "task_id": "abc123",
  "status": "queued"
}
```

### GET /report/{task_id}

获取矛盾检测报告。

**查询参数：**

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| format | string | json | 报告格式：`json`/`markdown` |

**响应（JSON）：**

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
      "type": "饮食类",
      "risk_level": "高危",
      "patient_id": "P001",
      "patient_name": "张三",
      "department": "心内科",
      "nursing_record": "低盐饮食",
      "medical_order": "5%葡萄糖氯化钠注射液 500ml（高盐）",
      "suggestion": "请确认高盐输液是否与低盐饮食医嘱冲突，如有需要请重新评估饮食医嘱"
    }
  ],
  "by_department": {
    "心内科": {"total": 2, "high_risk": 1},
    "消化科": {"total": 3, "high_risk": 0}
  },
  "by_patient": {
    "P001": {"total": 1, "high_risk": 1},
    "P002": {"total": 4, "high_risk": 0}
  }
}
```

## 目录结构

```
nurse-doctor-kg-detector/
├── .gitignore
├── README.md
├── buymeacoffee.png
├── requirements.txt
├── .env.example            # 环境变量配置示例
├── Dockerfile
├── docker-compose.yml
├── data/                    # 示例数据
│   ├── sample_nursing_records.csv
│   ├── sample_medical_orders.csv
│   └── sample_diagnoses.csv
├── templates/               # 报告模板
└── src/
    ├── models/              # 数据模型
    ├── mappings/            # 词汇映射
    ├── normalizers/         # 数据标准化
    ├── graph/               # 知识图谱
    ├── rules/               # 矛盾规则引擎
    ├── llm/                 # LLM 辅助检测
    ├── reports/             # 报告生成
    ├── visualize/           # 可视化
    ├── cli/                 # CLI 界面
    └── api/                 # Web API
```

## 配置说明

项目支持通过环境变量配置，可复制 `.env.example` 为 `.env` 进行配置：

```bash
cp .env.example .env
```

### LLM 配置

```bash
# 选择 LLM 提供商
LLM_PROVIDER=anthropic  # 或 openai

# Anthropic 配置
ANTHROPIC_API_KEY=your_anthropic_api_key_here
ANTHROPIC_MODEL=claude-sonnet-4-20250514

# OpenAI 配置（注释掉 Anthropic 后启用）
# OPENAI_API_KEY=your_openai_api_key_here
# OPENAI_MODEL=gpt-4o-mini

# LLM 参数
LLM_USE_CACHE=true           # 启用缓存避免重复调用
LLM_CACHE_DIR=data/llm_cache # 缓存目录
LLM_TEMPERATURE=0.3          # 温度参数（0-1，越低越确定性）
```

### 矛盾检测规则配置

规则引擎支持 YAML 配置文件扩展，配置文件位于 `src/rules/contradiction_rules.yaml`。

### 数据导入配置

支持自定义字段映射，配置文件位于 `src/normalizers/` 各模块中。

## 使用场景

- **质控科**：定期扫描全院护理记录与医嘱一致性，发现系统性风险
- **科室自查**：科室内部定期检查，发现本科室高频问题
- **患者安全**：针对高风险患者（如重病人、手术患者）重点监测
- **评审准备**：等级评审、飞行检查前自查整改

## 风险等级说明

| 等级 | 说明 |
|------|------|
| 高危 | 可能直接导致患者安全问题，需立即处理 |
| 中危 | 可能影响诊疗质量，建议及时处理 |
| 低危 | 记录不规范，建议整改 |

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
