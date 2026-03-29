# 示例数据说明

本目录包含用于演示和测试的脱敏示例数据集。

## 文件列表

| 文件名 | 说明 |
|--------|------|
| `sample_nursing_records.csv` | 护理诊断记录（16条记录，8位患者） |
| `sample_medical_orders.csv` | 医嘱数据（19条记录，8位患者） |
| `sample_diagnoses.csv` | 医疗诊断数据（14条记录，8位患者） |

## 数据格式

### 护理诊断记录 (sample_nursing_records.csv)

| 字段 | 类型 | 说明 |
|------|------|------|
| patient_id | string | 患者ID |
| record_id | string | 护理记录ID |
| diagnosis_code | string | 护理诊断编码（如NANDA编码） |
| diagnosis_text | string | 护理诊断文本描述 |
| category | string | 分类（diet/activity/medication/monitoring等） |
| sub_category | string | 子分类（如low_salt/bed_rest等） |
| department | string | 科室 |
| nurse | string | 记录护士 |
| record_time | datetime | 记录时间 |
| start_time | datetime | 诊断开始时间 |
| end_time | datetime | 诊断结束时间 |
| related_factors | string | 相关因素（逗号分隔） |
| expected_outcomes | string | 预期结果 |
| interventions | string | 护理措施（逗号分隔） |
| notes | string | 备注 |

### 医嘱数据 (sample_medical_orders.csv)

| 字段 | 类型 | 说明 |
|------|------|------|
| patient_id | string | 患者ID |
| order_id | string | 医嘱ID |
| order_type | string | 医嘱类型（medication/lab/imaging/nursing/diet等） |
| order_text | string | 医嘱内容文本 |
| generic_name | string | 药品通用名 |
| brand_name | string | 商品名 |
| dosage | float | 剂量数值 |
| dosage_unit | string | 剂量单位 |
| route | string | 给药途径 |
| frequency | string | 用药频次 |
| start_time | datetime | 开始时间 |
| end_time | datetime | 结束时间 |
| doctor | string | 开嘱医生 |
| department | string | 科室 |
| executor | string | 执行护士 |
| status | string | 医嘱状态 |
| instructions | string | 注意事项 |
| notes | string | 备注 |

### 医疗诊断数据 (sample_diagnoses.csv)

| 字段 | 类型 | 说明 |
|------|------|------|
| patient_id | string | 患者ID |
| diagnosis_id | string | 诊断记录ID |
| icd_code | string | ICD-10编码 |
| diagnosis_text | string | 诊断文本 |
| diagnosis_type | string | 诊断类型（primary/secondary/complication等） |
| chapter | string | ICD-10章节 |
| department | string | 科室 |
| doctor | string | 诊断医生 |
| diagnosis_time | datetime | 诊断时间 |
| admission_diagnosis | bool | 是否入院诊断 |
| main_surgery | string | 主手术（如有） |
| complications | string | 并发症列表 |
| notes | string | 备注 |

## 患者与矛盾对照表

| 患者ID | 科室 | 护理记录矛盾 | 医嘱矛盾 | 矛盾规则 |
|--------|------|-------------|---------|----------|
| P001 | 心内科 | 低盐饮食 | 0.9%氯化钠注射液500mL（高盐输液） | DIET_001 |
| P001 | 心内科 | 绝对卧床 | 无下床活动相关医嘱 | ACTIVITY_001（无矛盾，但需确认） |
| P002 | 内分泌科 | 糖尿病饮食、监测血糖 | 5%葡萄糖注射液500mL | DIET_004 |
| P003 | 骨科 | 绝对卧床 | 协助下床活动 | ACTIVITY_001 |
| P003 | 骨科 | 低脂饮食 | 10%脂肪乳注射液 | DIET_002 |
| P004 | 消化内科 | 流食 | 普食医嘱 | DIET_005 |
| P005 | 心内科 | 心电监护 | 无凝血功能监测医嘱（口服可达龙） | MEDICATION_004 |
| P006 | 肾内科 | 低蛋白饮食 | 10%复方氨基酸注射液 | DIET_003 |
| P007 | 神经内科 | 抗凝护理 | 无凝血功能监测医嘱（口服华法林） | MEDICATION_004 |
| P007 | 神经内科 | 低盐低脂饮食 | 无明显矛盾 | - |
| P008 | 普外科 | 监测血糖4次/日 | 5%葡萄糖氯化钠注射液500mL（无糖尿病诊断） | DIET_004 + MONITORING_005 |

## 使用方式

```python
from src.normalizers.nursing_normalizer import load_nursing_records_from_file
from src.normalizers.order_normalizer import load_orders_from_file
from src.normalizers.diagnosis_normalizer import load_diagnoses_from_file

# 加载示例数据
nursing_records = load_nursing_records_from_file("data/sample_nursing_records.csv")
medical_orders = load_orders_from_file("data/sample_medical_orders.csv")
diagnoses = load_diagnoses_from_file("data/sample_diagnoses.csv")
```

## 注意事项

1. 所有数据均为模拟数据，已做脱敏处理
2. 数据中的矛盾案例是**故意设计**用于测试矛盾检测功能
3. 请勿将本数据用于真实临床决策
